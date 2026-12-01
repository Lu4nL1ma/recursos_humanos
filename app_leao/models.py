from django.db import models
from django.utils import timezone


class Unidade(models.Model):
    nome = models.CharField(max_length=100, unique=True, verbose_name="Nome da Unidade")
    email_gerente = models.EmailField(blank=True, null=True, verbose_name="E-mail do Gerente")

    class Meta:
        verbose_name = "Unidade"
        verbose_name_plural = "Unidades"
        ordering = ['nome']

    def __str__(self):
        return self.nome


class Colaborador(models.Model):
    matricula = models.CharField(
        max_length=10, 
        unique=True, 
        blank=True, 
        null=True, 
        verbose_name="Matrícula Interna"
    )
    nome = models.CharField(max_length=150, verbose_name="Nome Completo")
    cpf = models.CharField(max_length=14, blank=True, null=True, verbose_name="CPF")
    cargo = models.CharField(max_length=100, blank=True, null=True, verbose_name="Cargo")
    unidade = models.CharField(max_length=100, verbose_name="Unidade")
    email = models.EmailField(blank=True, null=True, verbose_name="E-mail")
    pix = models.CharField(max_length=100, blank=True, null=True, verbose_name="Chave PIX")
    vinculo = models.CharField(
        max_length=50, 
        default='CELETISTA',
        verbose_name="Vínculo Empregatício"
    )
    status = models.CharField(
        max_length=20, 
        default='ATIVO',
        verbose_name="Status"
    )

    class Meta:
        verbose_name = "Colaborador"
        verbose_name_plural = "Colaboradores"
        ordering = ['nome']

    def save(self, *args, **kwargs):
        if not self.matricula:
            ano_atual = timezone.now().year
            prefixo_ano = str(ano_atual)
            
            ultimos_colabs = Colaborador.objects.filter(
                matricula__startswith=prefixo_ano
            ).order_by('-matricula')

            if ultimos_colabs.exists():
                try:
                    ultima_matricula = int(ultimos_colabs.first().matricula)
                    proxima_seq = ultima_matricula + 1
                except ValueError:
                    proxima_seq = int(f"{prefixo_ano}01")
            else:
                proxima_seq = int(f"{prefixo_ano}01")

            self.matricula = str(proxima_seq)

        super().save(*args, **kwargs)

    def __str__(self):
        return f"[{self.matricula or 'SEM MATRÍCULA'}] {self.nome}"