
from django.contrib import admin
from .models import Paciente


@admin.register(Paciente)
class PacienteAdmin(admin.ModelAdmin):

    list_display = (
        "nome_completo",
        "cpf",
        "telefone",
        "email",
        "ativo",
        "criado_em",
    )

    list_filter = (
        "ativo",
        "criado_em",
    )

    search_fields = (
        "nome_completo",
        "cpf",
        "telefone",
        "email",
    )

    ordering = (
        "nome_completo",
    )

    list_per_page = 20

    readonly_fields = (
        "criado_em",
        "atualizado_em",
    )

    fieldsets = (
        ("Dados pessoais", {
            "fields": (
                "nome_completo",
                "cpf",
                "data_nascimento",
            )
        }),

        ("Contato", {
            "fields": (
                "telefone",
                "email",
            )
        }),

        ("Endereço", {
            "fields": (
                "cep",
                "endereco",
                "numero",
                "complemento",
                "bairro",
                "cidade",
                "estado",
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
