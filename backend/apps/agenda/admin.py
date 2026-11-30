
from django.contrib import admin
from .models import Consulta


@admin.register(Consulta)
class ConsultaAdmin(admin.ModelAdmin):

    list_display = (
        "paciente",
        "profissional",
        "data",
        "horario_inicio",
        "horario_fim",
        "procedimento",
        "status",
    )

    list_filter = (
        "status",
        "data",
        "profissional",
    )

    search_fields = (
        "paciente__nome_completo",
        "profissional__nome_completo",
        "procedimento",
    )

    ordering = (
        "data",
        "horario_inicio",
    )

    readonly_fields = (
        "criado_em",
        "atualizado_em",
    )

    fieldsets = (
        ("Agendamento", {
            "fields": (
                "paciente",
                "profissional",
                "data",
                "horario_inicio",
                "horario_fim",
            )
        }),

        ("Detalhes da consulta", {
            "fields": (
                "procedimento",
                "observacoes",
                "status",
            )
        }),

        ("Controle do sistema", {
            "fields": (
                "criado_em",
                "atualizado_em",
            )
        }),
    )
