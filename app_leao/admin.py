from django.contrib import admin
from app_leao.models import Colaborador, Unidade


@admin.register(Unidade)
class UnidadeAdmin(admin.ModelAdmin):
    list_display = ('nome', 'email_gerente', 'total_colaboradores')
    search_fields = ('nome', 'email_gerente')
    ordering = ['nome']

    def total_colaboradores(self, obj):
        # Conta quantos colaboradores possuem esta unidade cadastrada
        return Colaborador.objects.filter(unidade__iexact=obj.nome).count()

    total_colaboradores.short_description = "Colaboradores Atrelados"


@admin.register(Colaborador)
class ColaboradorAdmin(admin.ModelAdmin):
    list_display = (
        'matricula',
        'nome',
        'unidade',
        'cargo',
        'vinculo',
        'email',
        'pix',
        'status',
    )
    search_fields = ('matricula', 'nome', 'unidade', 'email', 'cpf', 'cargo')
    list_filter = ('unidade', 'status', 'vinculo')
    readonly_fields = ('matricula',)
    ordering = ['nome']