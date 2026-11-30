
from django.contrib import admin

from apps.financeiro.models import (
    Procedimento,
    ContaReceber,
    Pagamento,
    Parcela,
    AlocacaoPagamento,
)


@admin.register(Procedimento)
class ProcedimentoAdmin(admin.ModelAdmin):

    list_display = (
        "id",
        "nome",
        "valor",
        "duracao_minutos",
        "ativo",
        "criado_em",
    )

    search_fields = (
        "nome",
        "descricao",
    )

    list_filter = (
        "ativo",
        "criado_em",
    )

    list_editable = (
        "valor",
        "ativo",
    )

    readonly_fields = (
        "criado_em",
        "atualizado_em",
    )

    ordering = ("nome",)


@admin.register(ContaReceber)
class ContaReceberAdmin(admin.ModelAdmin):
 
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False



    list_display = (
        "id",
        "paciente",
        "descricao",
        "valor_original",
        "desconto",
        "valor_liquido",
        "data_vencimento",
        "status",
    )

    search_fields = (
        "paciente__nome_completo",
        "descricao",
    )

    list_filter = (
        "status",
        "data_emissao",
        "data_vencimento",
    )

    readonly_fields = (
        "data_emissao",
        "criado_em",
        "atualizado_em",
        "status",
    )

    ordering = (
        "data_vencimento",
        "id",
    )

    def get_readonly_fields(self, request, obj=None):

        campos = list(
            super().get_readonly_fields(request, obj)
        )

        if obj and (
            obj.pagamentos.exists()
            or obj.parcelas.exists()
        ):
            campos.extend([
                "paciente",
                "consulta",
                "procedimento",
                "descricao",
                "valor_original",
                "desconto",
                "data_vencimento",
            ])

        return campos


@admin.register(Pagamento)
class PagamentoAdmin(admin.ModelAdmin):

    list_display = (
        "id",
        "conta",
        "valor",
        "forma_pagamento",
        "data_pagamento",
        "registrado_por",
        "criado_em",
    )

    search_fields = (
        "conta__paciente__nome_completo",
        "conta__descricao",
        "referencia",
        "registrado_por__email",
    )

    list_filter = (
        "forma_pagamento",
        "data_pagamento",
        "criado_em",
    )

    readonly_fields = (
        "conta",
        "valor",
        "forma_pagamento",
        "data_pagamento",
        "referencia",
        "observacoes",
        "registrado_por",
        "criado_em",
    )

    ordering = (
        "-data_pagamento",
        "-id",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Parcela)
class ParcelaAdmin(admin.ModelAdmin):
 
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False



    list_display = (
        "id",
        "conta",
        "numero",
        "valor",
        "valor_pago",
        "saldo_devedor",
        "data_vencimento",
        "status",
    )

    search_fields = (
        "conta__paciente__nome_completo",
        "conta__descricao",
    )

    list_filter = (
        "status",
        "data_vencimento",
    )

    readonly_fields = (
        "status",
        "valor_pago",
        "saldo_devedor",
        "criado_em",
        "atualizado_em",
    )

    ordering = (
        "data_vencimento",
        "numero",
    )

    def get_readonly_fields(self, request, obj=None):

        campos = list(
            super().get_readonly_fields(request, obj)
        )

        if obj and obj.alocacoes.exists():
            campos.extend([
                "conta",
                "numero",
                "valor",
                "data_vencimento",
            ])

        return campos


@admin.register(AlocacaoPagamento)
class AlocacaoPagamentoAdmin(admin.ModelAdmin):

    list_display = (
        "id",
        "pagamento",
        "parcela",
        "valor",
        "criado_em",
    )

    search_fields = (
        "pagamento__conta__paciente__nome_completo",
        "pagamento__conta__descricao",
    )

    list_filter = (
        "criado_em",
    )

    readonly_fields = (
        "pagamento",
        "parcela",
        "valor",
        "criado_em",
    )

    ordering = (
        "-criado_em",
        "-id",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
