from django.shortcuts import render
from django.contrib import messages
from django.core.mail import send_mail
from django.db.models import Q
from app_leao.models import Unidade
from app_leao.services.ponto_parser import ler_e_auditar_planilha_ponto


def auditoria_espelho_ponto(request):
    """
    View de auditoria de ponto eletrônico com upload dinâmico,
    Matriz Semanal de Escala, Resumo Agregado Consolidado por Unidade
    e disparo de e-mail em formato HTML com tabela para os gerentes.
    """
    # 1. TRATAMENTO DO DISPARO DE E-MAIL DE COBRANÇA
    if request.method == 'POST' and 'unidade_notificar' in request.POST:
        unidade_notificar = request.POST.get('unidade_notificar')
        relatorio_salvo = request.session.get('ultimo_relatorio_auditoria', [])

        if not relatorio_salvo:
            messages.error(
                request,
                "Sessão expirada ou nenhum relatório auditado disponível. Envie a planilha novamente."
            )
        else:
            _disparar_email_gerente(request, unidade_notificar, relatorio_salvo)

        # Reexibe a tela com o relatório auditado mantido em sessão
        context = request.session.get('dados_contexto_auditoria', {})
        return render(request, 'auditoria_ponto.html', context)

    # 2. TRATAMENTO DO UPLOAD DA PLANILHA (.XLSX)
    relatorio_colaboradores = []
    matriz_escala = {}
    resumo_agregado = {}
    nome_arquivo = None
    unidades = set()

    tipos_divergencia = {
        'Falta Integral',
        'Escala Alternada Não Cadastrada',
        'Rodízio de Domingo Não Cadastrado (DSR)',
        'Marcação Ímpar / Falta de Batida',
        'Marcação Incompleta (Sem Batida de Almoço)',
        'Jornada Incompleta',
        'Intervalo Sub-1h',
    }

    if request.method == 'POST' and request.FILES.get('arquivo_ponto'):
        arquivo = request.FILES['arquivo_ponto']
        nome_arquivo = arquivo.name

        # Processa o arquivo Excel pelo parser
        relatorio_colaboradores, matriz_escala, resumo_agregado = ler_e_auditar_planilha_ponto(arquivo)

        for colab in relatorio_colaboradores:
            if colab.get('unidade'):
                unidades.add(colab['unidade'])
            for inc in colab.get('inconsistencias', []):
                if inc.get('tipo'):
                    tipos_divergencia.add(inc['tipo'])

        # Salva em sessão para permitir múltiplos disparos de e-mail sem re-upload
        request.session['ultimo_relatorio_auditoria'] = relatorio_colaboradores

        context = {
            'titulo': 'Auditoria de Espelho de Ponto',
            'relatorio': relatorio_colaboradores,
            'matriz_escala': matriz_escala,
            'resumo_agregado': resumo_agregado,
            'nome_arquivo': nome_arquivo,
            'total_colaboradores': len(relatorio_colaboradores),
            'unidades': sorted(list(unidades)),
            'tipos_divergencia': sorted(list(tipos_divergencia)),
        }
        request.session['dados_contexto_auditoria'] = context

        return render(request, 'auditoria_ponto.html', context)

    # Renderização inicial vazia (GET)
    return render(request, 'auditoria_ponto.html', {
        'titulo': 'Auditoria de Espelho de Ponto',
        'relatorio': [],
        'matriz_escala': {},
        'resumo_agregado': {},
        'nome_arquivo': None,
        'unidades': [],
        'tipos_divergencia': [],
    })


def _disparar_email_gerente(request, unidade_nome, relatorio_colaboradores):
    """
    Formata e envia o e-mail de cobrança para o gerente em formato HTML
    com tabela responsiva e conversão cravada do código da unidade para nome fantasia.
    """
    MAPA_UNIDADES = {
        'LEAO AZUL WEBSTORE 02-00': 'AEROPORTO',
        'LEAO AZUL WEBSTORE 01-20': 'E-COMMERCE',
        'LEAO AZUL WEBSTORE 04-72': 'BAENÃO',
        'LEAO AZUL WEBSTORE 03-91': 'CASTANHEIRA',
        'LEAO AZUL WEBSTORE 05-53': 'PÁTIO',
    }

    # 1. NORMALIZAÇÃO E CONVERSÃO DO NOME DA UNIDADE
    unidade_raw = str(unidade_nome or '').strip().upper()
    unidade_limpa = ' '.join(unidade_raw.split())

    # Busca exata no dicionário
    unidade_exibicao = MAPA_UNIDADES.get(unidade_limpa)

    # Fallback por busca parcial (caso haja código parcial como '02-00' ou '04-72')
    if not unidade_exibicao:
        for chave_cod, nome_fantasia in MAPA_UNIDADES.items():
            if chave_cod in unidade_limpa or unidade_limpa in chave_cod:
                unidade_exibicao = nome_fantasia
                break

    # Se não encontrar no mapa, utiliza a string original
    if not unidade_exibicao:
        unidade_exibicao = unidade_nome

    # 2. BUSCA DO E-MAIL DO GERENTE NO BANCO
    try:
        unidade_obj = Unidade.objects.filter(
            Q(nome__iexact=unidade_nome)
            | Q(nome__iexact=unidade_exibicao)
            | Q(nome__icontains=unidade_exibicao)
        ).first()

        email_gerente = unidade_obj.email_gerente if unidade_obj else None
    except Exception:
        email_gerente = None

    if not email_gerente:
        messages.error(
            request,
            f"Nenhum e-mail de gerente cadastrado no banco para a unidade '{unidade_exibicao}' ({unidade_nome}). Cadastre no Admin.",
        )
        return

    # 3. FILTRAGEM DOS COLABORADORES DA UNIDADE
    colabs_unidade = [
        c
        for c in relatorio_colaboradores
        if ' '.join(str(c.get('unidade', '')).strip().upper().split())
        == unidade_limpa
    ]
    colabs_com_erro = [
        c for c in colabs_unidade if c.get('total_inconsistencias', 0) > 0
    ]

    # 4. VERSÃO EM TEXTO SIMPLES (FALLBACK)
    corpo_texto = f"Olá, Gerência ({unidade_exibicao}).\n\n"
    corpo_texto += f"Relatório de Ocorrências de Ponto - {unidade_exibicao}\n"
    corpo_texto += f"Total de colaboradores auditados: {len(colabs_unidade)}\n"
    corpo_texto += f"Colaboradores com pendências: {len(colabs_com_erro)}\n\n"

    if not colabs_com_erro:
        corpo_texto += "Parabéns! Nenhuma ocorrência registrada para esta unidade."
    else:
        for c in colabs_com_erro:
            corpo_texto += f"Colaborador: {c['nome']} ({c.get('cargo', 'N/I')})\n"
            for inc in c.get('inconsistencias', []):
                corpo_texto += (
                    f"  - [{inc['dia']}] {inc['tipo']}: {inc['detalhe']}\n"
                )
            corpo_texto += "\n"

    # 5. VERSÃO EM HTML (TABELA FORMATADA TIPO PLANILHA)
    html_linhas = ""
    if not colabs_com_erro:
        html_linhas = """
        <tr>
            <td colspan="4" style="text-align: center; color: #198754; padding: 15px; font-weight: bold;">
                ✓ Nenhuma ocorrência registrada para esta unidade. Todos os pontos estão conformes!
            </td>
        </tr>
        """
    else:
        for c in colabs_com_erro:
            nome_colab = c['nome']
            cargo_colab = c.get('cargo', 'N/I')
            inconsistencias = c.get('inconsistencias', [])
            qtd_inc = len(inconsistencias)

            for idx, inc in enumerate(inconsistencias):
                bg_linha = "#f8f9fa" if idx % 2 == 0 else "#ffffff"

                td_colaborador = ""
                if idx == 0:
                    td_colaborador = f"""
                    <td rowspan="{qtd_inc}" style="padding: 10px; border: 1px solid #dee2e6; vertical-align: top; background-color: #ffffff;">
                        <strong>{nome_colab}</strong><br>
                        <small style="color: #6c757d;">{cargo_colab}</small>
                    </td>
                    """

                html_linhas += f"""
                <tr style="background-color: {bg_linha};">
                    {td_colaborador}
                    <td style="padding: 10px; border: 1px solid #dee2e6; white-space: nowrap; text-align: center; font-size: 13px;">
                        {inc['dia']}
                    </td>
                    <td style="padding: 10px; border: 1px solid #dee2e6; font-size: 13px; font-weight: bold; color: #dc3545;">
                        {inc['tipo']}
                    </td>
                    <td style="padding: 10px; border: 1px solid #dee2e6; font-size: 13px; color: #495057;">
                        {inc['detalhe']}
                    </td>
                </tr>
                """

    corpo_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
    </head>
    <body style="font-family: Arial, sans-serif; background-color: #f4f6f9; margin: 0; padding: 20px;">
        <div style="max-width: 800px; margin: 0 auto; background-color: #ffffff; padding: 25px; border-radius: 8px; box-shadow: 0 2px 5px rgba(0,0,0,0.1);">
            
            <!-- Cabeçalho -->
            <div style="background-color: #212529; color: #ffffff; padding: 15px 20px; border-radius: 6px 6px 0 0; margin: -25px -25px 20px -25px;">
                <h2 style="margin: 0; font-size: 18px; color: #0d6efd;">
                    🛡️ LeãoFin RH — Relatório de Auditoria de Ponto
                </h2>
                <p style="margin: 5px 0 0 0; font-size: 14px; color: #adb5bd;">
                    Unidade: <strong>{unidade_exibicao}</strong>
                </p>
            </div>

            <p style="font-size: 14px; color: #333333;">
                Olá, <strong>Gerência ({unidade_exibicao})</strong>,
            </p>
            <p style="font-size: 14px; color: #555555;">
                Abaixo está o resumo consolidado das pendências e ocorrências identificadas na folha de ponto da sua loja. Favor alinhar com a equipe para a devida regularização.
            </p>

            <!-- Indicadores -->
            <table style="width: 100%; border-collapse: separate; border-spacing: 10px; margin-bottom: 20px;">
                <tr>
                    <td style="background-color: #e9ecef; padding: 12px; border-radius: 6px; text-align: center; width: 50%;">
                        <span style="display: block; font-size: 11px; color: #6c757d; font-weight: bold;">COLABORADORES AUDITADOS</span>
                        <span style="font-size: 20px; font-weight: bold; color: #212529;">{len(colabs_unidade)}</span>
                    </td>
                    <td style="background-color: #f8d7da; padding: 12px; border-radius: 6px; text-align: center; width: 50%;">
                        <span style="display: block; font-size: 11px; color: #842029; font-weight: bold;">COM PENDÊNCIAS</span>
                        <span style="font-size: 20px; font-weight: bold; color: #842029;">{len(colabs_com_erro)}</span>
                    </td>
                </tr>
            </table>

            <!-- Tabela de Ocorrências -->
            <table style="width: 100%; border-collapse: collapse; margin-top: 15px; font-family: Arial, sans-serif;">
                <thead>
                    <tr style="background-color: #0d6efd; color: #ffffff; text-align: left; font-size: 13px;">
                        <th style="padding: 10px; border: 1px solid #0d6efd; width: 25%;">Colaborador</th>
                        <th style="padding: 10px; border: 1px solid #0d6efd; width: 15%; text-align: center;">Data</th>
                        <th style="padding: 10px; border: 1px solid #0d6efd; width: 25%;">Problema Identificado</th>
                        <th style="padding: 10px; border: 1px solid #0d6efd; width: 35%;">Detalhamento</th>
                    </tr>
                </thead>
                <tbody>
                    {html_linhas}
                </tbody>
            </table>

            <!-- Rodapé -->
            <div style="margin-top: 30px; padding-top: 15px; border-top: 1px solid #eee; font-size: 12px; color: #888888; text-align: center;">
                <p style="margin: 0;">Mensagem automática gerada pelo sistema <strong>LeãoFin RH</strong>.</p>
            </div>
        </div>
    </body>
    </html>
    """

    # 6. DISPARO DE E-MAIL
    try:
        send_mail(
            subject=f"[LeãoFin RH] Cobrança de Ocorrências de Ponto - {unidade_exibicao}",
            message=corpo_texto,
            from_email=None,
            recipient_list=[email_gerente],
            html_message=corpo_html,
            fail_silently=False,
        )
        messages.success(
            request,
            f"Relatório de cobrança enviado com sucesso para a gerência de {unidade_exibicao} ({email_gerente})!",
        )
    except Exception as e:
        messages.error(request, f"Falha ao enviar e-mail: {str(e)}")