from django.core.exceptions import ValidationError as DjangoValidationError

from rest_framework import viewsets, serializers
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.response import Response
from rest_framework import status

from apps.financeiro.models import (
    Procedimento,
    ContaReceber,
    Pagamento,
    Parcela,
    AlocacaoPagamento,
    EstornoPagamento,
    CancelamentoConta,
    HistoricoFinanceiro,
)

from apps.financeiro.serializers import (
    ProcedimentoSerializer,
    ContaReceberSerializer,
    PagamentoSerializer,
    ParcelaSerializer,
    AlocacaoPagamentoSerializer,
    EstornoPagamentoSerializer,
    CancelamentoContaSerializer,
    HistoricoFinanceiroSerializer,
    RegistrarEstornoPagamentoSerializer,
    RegistrarCancelamentoContaSerializer,
)

from apps.financeiro.permissions import (
    PermissaoFinanceiro,
    PermissaoCatalogoProcedimentos,
)

from apps.financeiro.services import (
    registrar_estorno_pagamento,
    registrar_cancelamento_conta,
)


def converter_erro_validacao(erro):
    detalhe = getattr(erro, "message_dict", None)

    if detalhe is None:
        detalhe = erro.messages

    raise DRFValidationError(detalhe)


class ProcedimentoViewSet(viewsets.ModelViewSet):

    serializer_class = ProcedimentoSerializer
    permission_classes = [PermissaoCatalogoProcedimentos]

    def get_queryset(self):
        usuario = self.request.user
        queryset = Procedimento.objects.all()

        if not usuario.is_superuser and usuario.tipo != "ADMIN":
            queryset = queryset.filter(ativo=True)

        return queryset


class ContaReceberViewSet(viewsets.ModelViewSet):

    serializer_class = ContaReceberSerializer
    permission_classes = [PermissaoFinanceiro]

    def get_queryset(self):
        return ContaReceber.objects.select_related(
            "paciente",
            "consulta",
            "procedimento",
        ).all()

    def perform_destroy(self, instance):
        raise MethodNotAllowed(
            "DELETE",
            detail=(
                "Contas a receber não podem ser excluídas. "
                "Utilize o procedimento de cancelamento."
            )
        )

    @action(detail=True, methods=["post"], url_path="cancelar")
    def cancelar(self, request, pk=None):
        conta = self.get_object()

        dados = {
            **request.data,
            "conta_id": conta.pk,
        }

        entrada = RegistrarCancelamentoContaSerializer(data=dados)
        entrada.is_valid(raise_exception=True)

        try:
            cancelamento = registrar_cancelamento_conta(
                conta_id=conta.pk,
                motivo=entrada.validated_data["motivo"],
                usuario=request.user,
            )
        except DjangoValidationError as erro:
            converter_erro_validacao(erro)

        saida = CancelamentoContaSerializer(cancelamento)

        return Response(
            saida.data,
            status=status.HTTP_201_CREATED
        )


class PagamentoViewSet(viewsets.ModelViewSet):

    serializer_class = PagamentoSerializer
    permission_classes = [PermissaoFinanceiro]

    http_method_names = [
        "get",
        "post",
        "head",
        "options",
    ]

    def get_queryset(self):
        return Pagamento.objects.select_related(
            "conta",
            "conta__paciente",
            "registrado_por",
        ).all()

    @action(detail=True, methods=["post"], url_path="estornar")
    def estornar(self, request, pk=None):
        pagamento = self.get_object()

        dados = {
            **request.data,
            "pagamento_id": pagamento.pk,
        }

        entrada = RegistrarEstornoPagamentoSerializer(data=dados)
        entrada.is_valid(raise_exception=True)

        try:
            estorno = registrar_estorno_pagamento(
                pagamento_id=pagamento.pk,
                valor=entrada.validated_data["valor"],
                motivo=entrada.validated_data["motivo"],
                usuario=request.user,
            )
        except DjangoValidationError as erro:
            converter_erro_validacao(erro)

        saida = EstornoPagamentoSerializer(estorno)

        return Response(
            saida.data,
            status=status.HTTP_201_CREATED
        )


class ParcelaViewSet(viewsets.ModelViewSet):

    serializer_class = ParcelaSerializer
    permission_classes = [PermissaoFinanceiro]

    def get_queryset(self):
        return Parcela.objects.select_related(
            "conta",
            "conta__paciente",
        ).all()

    def perform_destroy(self, instance):
        raise MethodNotAllowed(
            "DELETE",
            detail=(
                "Parcelas não podem ser excluídas. "
                "O histórico financeiro deve ser preservado."
            )
        )


class AlocacaoPagamentoViewSet(viewsets.ModelViewSet):

    serializer_class = AlocacaoPagamentoSerializer
    permission_classes = [PermissaoFinanceiro]

    http_method_names = [
        "get",
        "post",
        "head",
        "options",
    ]

    def get_queryset(self):
        return AlocacaoPagamento.objects.select_related(
            "pagamento",
            "pagamento__conta",
            "parcela",
            "parcela__conta",
        ).all()


class EstornoPagamentoViewSet(viewsets.ReadOnlyModelViewSet):

    serializer_class = EstornoPagamentoSerializer
    permission_classes = [PermissaoFinanceiro]

    def get_queryset(self):
        return EstornoPagamento.objects.select_related(
            "pagamento",
            "pagamento__conta",
            "registrado_por",
        ).prefetch_related(
            "alocacoes_estornadas"
        ).all()


class CancelamentoContaViewSet(viewsets.ReadOnlyModelViewSet):

    serializer_class = CancelamentoContaSerializer
    permission_classes = [PermissaoFinanceiro]

    def get_queryset(self):
        return CancelamentoConta.objects.select_related(
            "conta",
            "cancelado_por",
        ).all()


class HistoricoFinanceiroViewSet(viewsets.ReadOnlyModelViewSet):

    serializer_class = HistoricoFinanceiroSerializer
    permission_classes = [PermissaoFinanceiro]

    def get_queryset(self):
        return HistoricoFinanceiro.objects.select_related(
            "conta",
            "usuario",
        ).all()
