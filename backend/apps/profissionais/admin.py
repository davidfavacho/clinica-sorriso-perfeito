
from django.contrib import admin
from .models import Profissional


@admin.register(Profissional)
class ProfissionalAdmin(admin.ModelAdmin):

    list_display = (
        "nome_completo",
        "cro",
        "especialidade",
        "telefone",
        "email",
        "ativo",
    )

    list_filter = (
        "especialidade",
        "ativo",
    )

    search_fields = (
        "nome_completo",
        "cpf",
        "cro",
        "email",
        "telefone",
    )

    ordering = ("nome_completo",)

    readonly_fields = (
        "criado_em",
        "atualizado_em",
    )

    fieldsets = (
        ("Dados pessoais", {
            "fields": (
                "nome_completo",
                "cpf",
                "telefone",
                "email",
            )
        }),

        ("Dados profissionais", {
            "fields": (
                "cro",
                "especialidade",
            )
        }),

        ("Informações adicionais", {
            "fields": (
                "observacoes",
                "ativo",
            )
        }),

        ("Controle do sistema", {
            "fields": (
                "criado_em",
                "atualizado_em",
            )
        }),
    )
