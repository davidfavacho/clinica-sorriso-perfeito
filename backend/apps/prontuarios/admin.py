
from django.contrib import admin

from apps.prontuarios.models import (
    Prontuario,
    EvolucaoClinica
)


class EvolucaoClinicaInline(admin.TabularInline):

    model = EvolucaoClinica

    extra = 0

    can_delete = False

    fields = (
        "data_registro",
        "profissional",
        "consulta",
        "queixa_principal",
        "diagnostico",
        "procedimento_realizado",
        "evolucao",
        "prescricao_orientacoes",
        "observacoes",
    )

    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_view_permission(self, request, obj=None):
        return True


@admin.register(Prontuario)
class ProntuarioAdmin(admin.ModelAdmin):

    list_display = (
        "id",
        "paciente",
        "criado_em",
        "atualizado_em",
    )

    search_fields = (
        "paciente__nome_completo",
        "paciente__cpf",
    )

    readonly_fields = (
        "criado_em",
        "atualizado_em",
    )

    inlines = [
        EvolucaoClinicaInline,
    ]

    def get_readonly_fields(self, request, obj=None):

        campos = list(
            super().get_readonly_fields(request, obj)
        )

        if obj:
            campos.append("paciente")

        return campos


@admin.register(EvolucaoClinica)
class EvolucaoClinicaAdmin(admin.ModelAdmin):

    list_display = (
        "id",
        "prontuario",
        "profissional",
        "data_registro",
    )

    search_fields = (
        "prontuario__paciente__nome_completo",
        "profissional__nome_completo",
        "diagnostico",
    )

    list_filter = (
        "data_registro",
        "profissional",
    )

    readonly_fields = (
        "prontuario",
        "consulta",
        "profissional",
        "data_registro",
        "queixa_principal",
        "diagnostico",
        "procedimento_realizado",
        "evolucao",
        "prescricao_orientacoes",
        "observacoes",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_view_permission(self, request, obj=None):
        return True
