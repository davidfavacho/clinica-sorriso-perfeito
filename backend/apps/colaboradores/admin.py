from django.contrib import admin
from .models import Colaborador


@admin.register(Colaborador)
class ColaboradorAdmin(admin.ModelAdmin):
    list_display = (
        "nome_completo",
        "cargo",
        "departamento",
        "telefone",
        "ativo",
    )

    list_filter = (
        "cargo",
        "departamento",
        "ativo",
    )

    search_fields = (
        "nome_completo",
        "cpf",
        "email",
        "telefone",
    )

    ordering = ("nome_completo",)

    readonly_fields = (
        "criado_em",
        "atualizado_em",
    )
