import calendar
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum, Count
from django.db.models.functions import TruncMonth
from django.utils import timezone
from django.utils.dateparse import parse_date

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.permissions import IsAuthenticated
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
    MovimentacaoCaixa,
    HistoricoFinanceiro,
    Caixa,
    ConferenciaCaixa,
    Fornecedor,
    CategoriaDespesa,
    Despesa,
    HistoricoDespesa,
    Unidade,
    ContaPagar,
    ParcelaPagar,
    PagamentoPagar,
    OperadoraCartao,
    Maquininha,
    TaxaCartao,
    RecebivelCartao,
    EstornoRecebivelCartao,
    EstornoAlocacao,
    EstornoPagamentoPagar,
)

from apps.financeiro.serializers import (
    ProcedimentoSerializer,
    ContaReceberSerializer,
    PagamentoSerializer,
    ParcelaSerializer,
    AlocacaoPagamentoSerializer,
    EstornoPagamentoSerializer,
    CancelamentoContaSerializer,
    MovimentacaoCaixaSerializer,
    RegistrarMovimentacaoCaixaSerializer,
    HistoricoFinanceiroSerializer,
    RegistrarEstornoPagamentoSerializer,
    RegistrarCancelamentoContaSerializer,
    AbrirCaixaSerializer,
    FecharCaixaSerializer,
    ConferenciaCaixaSerializer,
    CaixaSessaoSerializer,
    ResumoCaixaSerializer,
    FornecedorSerializer,
    CategoriaDespesaSerializer,
    DespesaSerializer,
    DespesaEntradaSerializer,
    HistoricoDespesaSerializer,
    UnidadeSerializer,
    ContaPagarSerializer,
    ParcelaPagarSerializer,
    GerarContaPagarSerializer,
    CancelarContaPagarSerializer,
    PagamentoPagarSerializer,
    EstornoPagamentoPagarSerializer,
    RegistrarPagamentoPagarSerializer,
    RegistrarEstornoPagamentoPagarSerializer,
    OperadoraCartaoSerializer,
    MaquininhaSerializer,
    TaxaCartaoSerializer,
    RecebivelCartaoSerializer,
    EstornoRecebivelCartaoSerializer,
)

from apps.financeiro.permissions import (
    PermissaoFinanceiro,
    PermissaoCatalogoProcedimentos,
    PermissaoEtapa3,
    PermissaoUnidade,
    PermissaoCartao,
    PermissaoDashboardFinanceiro,
    PermissaoRelatoriosFinanceiros,
)

from apps.financeiro.services import (
    abrir_caixa,
    registrar_estorno_pagamento,
    registrar_cancelamento_conta,
    fechar_caixa,
    resumo_caixa,
    confirmar_despesa,
    cancelar_despesa,
    criar_unidade,
    editar_unidade,
    desativar_unidade,
    gerar_conta_pagar,
    cancelar_conta_pagar,
    alocar_pagamentos_pendentes_conta,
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
        ).prefetch_related("estornos").all()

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

    @action(detail=False, methods=["post"], url_path="gerar")
    @transaction.atomic
    def gerar(self, request, *args, **kwargs):
        entrada = serializers.Serializer(data=request.data)
        entrada.fields["conta"] = serializers.IntegerField(min_value=1)
        entrada.fields["quantidade"] = serializers.IntegerField(
            min_value=1,
            max_value=120
        )
        entrada.fields["data_primeiro_vencimento"] = serializers.DateField()
        entrada.is_valid(raise_exception=True)

        dados = entrada.validated_data

        try:
            conta = ContaReceber.objects.select_for_update().get(
                pk=dados["conta"]
            )
        except ContaReceber.DoesNotExist:
            raise DRFValidationError({
                "conta": "Conta a receber não encontrada."
            })

        if conta.status == "CANCELADO":
            raise DRFValidationError({
                "conta": "Não é permitido parcelar uma conta cancelada."
            })

        parcelas_existentes = Parcela.objects.filter(conta=conta)
        total_existente = sum(
            parcelas_existentes.values_list("valor", flat=True),
            Decimal("0.00")
        )
        disponivel = conta.valor_liquido - total_existente

        if disponivel <= Decimal("0.00"):
            raise DRFValidationError({
                "conta": "A conta não possui saldo disponível para parcelamento."
            })

        quantidade = dados["quantidade"]
        total_centavos = int(
            (disponivel * 100).to_integral_value()
        )

        if total_centavos < quantidade:
            raise DRFValidationError({
                "quantidade": (
                    "A quantidade de parcelas é maior que o valor disponível "
                    "em centavos."
                )
            })

        maior_numero = parcelas_existentes.order_by(
            "-numero"
        ).values_list("numero", flat=True).first() or 0

        centavos_base, resto = divmod(total_centavos, quantidade)
        primeiro_vencimento = dados["data_primeiro_vencimento"]
        criadas = []

        for indice in range(quantidade):
            ano = primeiro_vencimento.year + (
                primeiro_vencimento.month - 1 + indice
            ) // 12
            mes = (primeiro_vencimento.month - 1 + indice) % 12 + 1
            ultimo_dia = calendar.monthrange(ano, mes)[1]
            dia = min(primeiro_vencimento.day, ultimo_dia)

            vencimento = date(ano, mes, dia)
            valor_centavos = centavos_base + (
                1 if indice < resto else 0
            )
            valor = Decimal(valor_centavos) / Decimal("100")

            parcela = Parcela(
                conta=conta,
                numero=maior_numero + indice + 1,
                valor=valor,
                data_vencimento=vencimento,
            )

            try:
                parcela.full_clean()
            except DjangoValidationError as erro:
                converter_erro_validacao(erro)

            parcela.save()

            HistoricoFinanceiro.objects.create(
                conta=conta,
                tipo_evento=HistoricoFinanceiro.TipoEvento.PARCELA_CRIADA,
                descricao=(
                    f"Parcela {parcela.numero} criada por "
                    f"{request.user.email}."
                ),
                usuario=request.user,
                dados={
                    "parcela_id": parcela.id,
                    "conta_id": conta.id,
                    "numero": parcela.numero,
                    "valor": str(parcela.valor),
                    "data_vencimento": str(parcela.data_vencimento),
                    "origem": "geracao_em_lote",
                },
            )

            criadas.append(parcela)

        try:
            alocar_pagamentos_pendentes_conta(
                conta_id=conta.pk,
                usuario=request.user,
            )
        except DjangoValidationError as erro:
            converter_erro_validacao(erro)

        saida = ParcelaSerializer(
            criadas,
            many=True,
            context=self.get_serializer_context()
        )

        return Response(
            {
                "quantidade_criada": len(criadas),
                "valor_total": str(disponivel),
                "parcelas": saida.data,
            },
            status=status.HTTP_201_CREATED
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


class MovimentacaoCaixaViewSet(viewsets.ModelViewSet):

    permission_classes = [IsAuthenticated]

    http_method_names = [
        "get",
        "post",
        "head",
        "options",
    ]

    def get_queryset(self):
        usuario = self.request.user

        if (
            not usuario.is_authenticated
            or not usuario.is_active
            or usuario.tipo not in ("ADMIN", "RECEP")
        ):
            return MovimentacaoCaixa.objects.none()

        return MovimentacaoCaixa.objects.select_related(
            "unidade",
            "caixa",
            "responsavel",
            "pagamento",
            "estorno",
        ).filter(
            unidade__acessos_caixa__usuario=usuario,
            unidade__acessos_caixa__ativo=True,
            unidade__ativo=True,
        ).distinct()

    def get_serializer_class(self):
        if self.action == "create":
            return RegistrarMovimentacaoCaixaSerializer

        return MovimentacaoCaixaSerializer

    def create(self, request, *args, **kwargs):
        entrada = self.get_serializer(data=request.data)
        entrada.is_valid(raise_exception=True)

        movimentacao = entrada.save()

        saida = MovimentacaoCaixaSerializer(
            movimentacao,
            context=self.get_serializer_context(),
        )

        return Response(
            saida.data,
            status=status.HTTP_201_CREATED,
        )

class CaixaViewSet(viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = FecharCaixaSerializer
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        usuario = self.request.user

        if (
            not usuario.is_authenticated
            or not usuario.is_active
            or usuario.tipo not in ("ADMIN", "RECEP")
        ):
            return Caixa.objects.none()

        return Caixa.objects.select_related("unidade").filter(
            unidade__acessos_caixa__usuario=usuario,
            unidade__acessos_caixa__ativo=True,
            unidade__ativo=True,
        ).distinct()

    @action(detail=False, methods=["get"], url_path="unidades-disponiveis")
    def unidades_disponiveis(self, request, *args, **kwargs):
        usuario = request.user
        if (
            not usuario.is_authenticated
            or not usuario.is_active
            or usuario.tipo not in ("ADMIN", "RECEP")
        ):
            return Response([], status=status.HTTP_200_OK)

        unidades = Unidade.objects.filter(
            ativo=True,
            acessos_caixa__usuario=usuario,
            acessos_caixa__ativo=True,
        ).order_by("nome").values("id", "nome", "codigo")

        return Response(list(unidades), status=status.HTTP_200_OK)

    @action(detail=False, methods=["post"], url_path="abrir")
    def abrir(self, request, *args, **kwargs):
        entrada = AbrirCaixaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)

        try:
            caixa = abrir_caixa(
                unidade_id=entrada.validated_data["unidade_id"],
                usuario=request.user,
                fundo_inicial=entrada.validated_data["fundo_inicial"],
                observacao=entrada.validated_data["observacao"],
            )
        except DjangoValidationError as erro:
            converter_erro_validacao(erro)

        saida = CaixaSessaoSerializer(
            caixa,
            context=self.get_serializer_context(),
        )
        return Response(saida.data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["get"], url_path="abertos")
    def abertos(self, request, *args, **kwargs):
        caixas = self.get_queryset().filter(
            status=Caixa.Status.ABERTO
        ).select_related(
            "unidade",
            "aberto_por",
            "responsavel_atual",
        )

        saida = CaixaSessaoSerializer(
            caixas,
            many=True,
            context=self.get_serializer_context(),
        )

        return Response(saida.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["get"], url_path="resumo")
    def resumo(self, request, *args, **kwargs):
        caixa = self.get_object()

        try:
            dados = resumo_caixa(
                caixa_id=caixa.pk,
                usuario=request.user,
            )
        except DjangoValidationError as erro:
            converter_erro_validacao(erro)

        saida = ResumoCaixaSerializer(
            instance=dados,
        )

        return Response(saida.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="fechar")
    def fechar(self, request, *args, **kwargs):
        caixa = self.get_object()

        entrada = FecharCaixaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)

        try:
            caixa = fechar_caixa(
                caixa_id=caixa.pk,
                usuario=request.user,
                **entrada.validated_data,
            )
        except DjangoValidationError as erro:
            converter_erro_validacao(erro)

        conferencia = ConferenciaCaixa.objects.get(caixa=caixa)
        saida = ConferenciaCaixaSerializer(
            conferencia,
            context=self.get_serializer_context(),
        )

        return Response(saida.data, status=status.HTTP_200_OK)




class UnidadeViewSet(viewsets.ModelViewSet):
    serializer_class = UnidadeSerializer
    permission_classes = [PermissaoUnidade]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        return Unidade.objects.all().order_by("nome")

    def create(self, request, *args, **kwargs):
        entrada = self.get_serializer(data=request.data)
        entrada.is_valid(raise_exception=True)

        try:
            unidade = criar_unidade(
                administrador=request.user,
                **entrada.validated_data,
            )
        except DjangoValidationError as erro:
            converter_erro_validacao(erro)

        return Response(
            self.get_serializer(unidade).data,
            status=status.HTTP_201_CREATED,
        )

    def partial_update(self, request, *args, **kwargs):
        unidade = self.get_object()
        entrada = self.get_serializer(
            unidade,
            data=request.data,
            partial=True,
        )
        entrada.is_valid(raise_exception=True)

        try:
            unidade = editar_unidade(
                unidade_id=unidade.pk,
                administrador=request.user,
                **entrada.validated_data,
            )
        except DjangoValidationError as erro:
            converter_erro_validacao(erro)

        return Response(
            self.get_serializer(unidade).data,
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="desativar")
    def desativar(self, request, pk=None):
        unidade = self.get_object()

        try:
            unidade = desativar_unidade(
                unidade_id=unidade.pk,
                administrador=request.user,
            )
        except DjangoValidationError as erro:
            converter_erro_validacao(erro)

        return Response(
            self.get_serializer(unidade).data,
            status=status.HTTP_200_OK,
        )


class FornecedorViewSet(viewsets.ModelViewSet):
    serializer_class = FornecedorSerializer
    permission_classes = [PermissaoEtapa3]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        return Fornecedor.objects.all()

    def perform_create(self, serializer):
        serializer.save(criado_por=self.request.user)


class CategoriaDespesaViewSet(viewsets.ModelViewSet):
    serializer_class = CategoriaDespesaSerializer
    permission_classes = [PermissaoEtapa3]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        return CategoriaDespesa.objects.all()


class OperadoraCartaoViewSet(viewsets.ModelViewSet):
    serializer_class = OperadoraCartaoSerializer
    permission_classes = [PermissaoCartao]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        return OperadoraCartao.objects.all()


class MaquininhaViewSet(viewsets.ModelViewSet):
    serializer_class = MaquininhaSerializer
    permission_classes = [PermissaoCartao]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        return Maquininha.objects.select_related(
            "unidade",
            "operadora",
            "criado_por",
        ).all()

    def perform_create(self, serializer):
        serializer.save(criado_por=self.request.user)


class TaxaCartaoViewSet(viewsets.ModelViewSet):
    serializer_class = TaxaCartaoSerializer
    permission_classes = [PermissaoCartao]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        return TaxaCartao.objects.select_related(
            "maquininha",
            "maquininha__unidade",
            "maquininha__operadora",
        ).all()


class DespesaViewSet(viewsets.ModelViewSet):
    permission_classes = [PermissaoEtapa3]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        return Despesa.objects.select_related(
            "fornecedor",
            "categoria",
            "criado_por",
        ).prefetch_related(
            "rateios__unidade",
            "historico__usuario",
        ).all()

    @action(detail=False, methods=["get"], url_path="unidades")
    def unidades(self, request):
        unidades = Unidade.objects.filter(
            ativo=True
        ).order_by("nome").values("id", "nome", "codigo")

        return Response(list(unidades), status=status.HTTP_200_OK)

    def get_serializer_class(self):
        if self.action in ("create", "update", "partial_update"):
            return DespesaEntradaSerializer
        return DespesaSerializer

    def create(self, request, *args, **kwargs):
        entrada = self.get_serializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        despesa = entrada.save()

        saida = DespesaSerializer(
            despesa,
            context=self.get_serializer_context(),
        )
        return Response(saida.data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instancia = self.get_object()

        entrada = self.get_serializer(
            instancia,
            data=request.data,
            partial=partial,
        )
        entrada.is_valid(raise_exception=True)
        despesa = entrada.save()

        saida = DespesaSerializer(
            despesa,
            context=self.get_serializer_context(),
        )
        return Response(saida.data, status=status.HTTP_200_OK)

    @action(
        detail=True,
        methods=["post"],
        url_path="gerar-conta-pagar",
    )
    def gerar_conta_pagar(self, request, pk=None):
        despesa = self.get_object()

        entrada = GerarContaPagarSerializer(
            data=request.data,
            context={
                **self.get_serializer_context(),
                "despesa_id": despesa.pk,
            },
        )
        entrada.is_valid(raise_exception=True)
        conta = entrada.save()

        saida = ContaPagarSerializer(
            conta,
            context=self.get_serializer_context(),
        )
        return Response(saida.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="confirmar")
    def confirmar(self, request, pk=None):
        despesa = self.get_object()

        try:
            despesa = confirmar_despesa(
                despesa_id=despesa.pk,
                usuario=request.user,
            )
        except DjangoValidationError as erro:
            converter_erro_validacao(erro)

        saida = DespesaSerializer(
            despesa,
            context=self.get_serializer_context(),
        )
        return Response(saida.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="cancelar")
    def cancelar(self, request, pk=None):
        despesa = self.get_object()
        motivo = request.data.get("motivo")

        if not isinstance(motivo, str) or not motivo.strip():
            raise DRFValidationError({
                "motivo": "Informe o motivo do cancelamento."
            })

        try:
            despesa = cancelar_despesa(
                despesa_id=despesa.pk,
                usuario=request.user,
                motivo=motivo.strip(),
            )
        except DjangoValidationError as erro:
            converter_erro_validacao(erro)

        saida = DespesaSerializer(
            despesa,
            context=self.get_serializer_context(),
        )
        return Response(saida.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["get"], url_path="historico")
    def historico(self, request, pk=None):
        despesa = self.get_object()
        eventos = despesa.historico.select_related("usuario").all()

        saida = HistoricoDespesaSerializer(
            eventos,
            many=True,
            context=self.get_serializer_context(),
        )
        return Response(saida.data, status=status.HTTP_200_OK)


class ContaPagarViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ContaPagarSerializer
    permission_classes = [PermissaoEtapa3]
    http_method_names = ["get", "post", "head", "options"]

    queryset = (
        ContaPagar.objects
        .select_related(
            "despesa",
            "despesa__fornecedor",
            "criado_por",
            "cancelado_por",
        )
        .prefetch_related(
            "parcelas",
            "historico__usuario",
        )
        .all()
    )

    @action(detail=True, methods=["post"], url_path="cancelar")
    def cancelar(self, request, pk=None):
        conta = self.get_object()

        entrada = CancelarContaPagarSerializer(
            data=request.data,
            context={
                **self.get_serializer_context(),
                "conta_id": conta.pk,
            },
        )
        entrada.is_valid(raise_exception=True)
        conta = entrada.save()

        saida = ContaPagarSerializer(
            conta,
            context=self.get_serializer_context(),
        )
        return Response(saida.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="registrar-pagamento")
    def registrar_pagamento(self, request, pk=None):
        conta = self.get_object()

        entrada = RegistrarPagamentoPagarSerializer(
            data=request.data,
            context=self.get_serializer_context(),
        )
        entrada.is_valid(raise_exception=True)

        parcela_id = entrada.validated_data["parcela_id"]
        if not ParcelaPagar.objects.filter(
            pk=parcela_id,
            conta_id=conta.pk,
        ).exists():
            raise DRFValidationError({
                "parcela_id": "A parcela informada não pertence a esta conta."
            })

        pagamento = entrada.save()
        saida = PagamentoPagarSerializer(
            pagamento,
            context=self.get_serializer_context(),
        )
        return Response(saida.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="estornar-pagamento")
    def estornar_pagamento(self, request, pk=None):
        conta = self.get_object()

        entrada = RegistrarEstornoPagamentoPagarSerializer(
            data=request.data,
            context=self.get_serializer_context(),
        )
        entrada.is_valid(raise_exception=True)

        pagamento_id = entrada.validated_data["pagamento_id"]
        if not PagamentoPagar.objects.filter(
            pk=pagamento_id,
            parcela__conta_id=conta.pk,
        ).exists():
            raise DRFValidationError({
                "pagamento_id": "O pagamento informado não pertence a esta conta."
            })

        estorno = entrada.save()
        saida = EstornoPagamentoPagarSerializer(
            estorno,
            context=self.get_serializer_context(),
        )
        return Response(saida.data, status=status.HTTP_201_CREATED)


class ParcelaPagarViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ParcelaPagarSerializer
    permission_classes = [PermissaoEtapa3]
    http_method_names = ["get", "head", "options"]

    queryset = (
        ParcelaPagar.objects
        .select_related(
            "conta",
            "conta__despesa",
        )
        .all()
    )


class RecebivelCartaoViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = RecebivelCartaoSerializer
    permission_classes = [PermissaoCartao]
    http_method_names = ["get", "head", "options"]

    queryset = (
        RecebivelCartao.objects
        .select_related(
            "pagamento",
            "maquininha",
            "maquininha__unidade",
            "maquininha__operadora",
            "taxa_cartao",
        )
        .all()
    )


class EstornoRecebivelCartaoViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = EstornoRecebivelCartaoSerializer
    permission_classes = [PermissaoCartao]
    http_method_names = ["get", "head", "options"]

    queryset = (
        EstornoRecebivelCartao.objects
        .select_related(
            "estorno",
            "recebivel",
            "recebivel__pagamento",
        )
        .all()
    )

class RelatoriosFinanceirosViewSet(viewsets.GenericViewSet):
    """
    Relatórios financeiros somente de leitura.
    """

    permission_classes = [PermissaoRelatoriosFinanceiros]
    http_method_names = ["get", "head", "options"]

    @action(detail=False, methods=["get"])
    def receitas(self, request):
        hoje = timezone.localtime(
            timezone.now(),
            timezone=ZoneInfo("America/Sao_Paulo"),
        ).date()

        inicio_param = request.query_params.get("inicio")
        fim_param = request.query_params.get("fim")

        indice_mes = hoje.year * 12 + hoje.month - 1 - 11
        ano_inicio, mes_zero = divmod(indice_mes, 12)
        inicio_padrao = date(ano_inicio, mes_zero + 1, 1)

        try:
            inicio = parse_date(inicio_param) if inicio_param else inicio_padrao
        except ValueError:
            inicio = None

        try:
            fim = parse_date(fim_param) if fim_param else hoje
        except ValueError:
            fim = None

        if inicio_param and inicio is None:
            raise DRFValidationError({
                "inicio": "Informe uma data válida no formato AAAA-MM-DD."
            })

        if fim_param and fim is None:
            raise DRFValidationError({
                "fim": "Informe uma data válida no formato AAAA-MM-DD."
            })

        if inicio > fim:
            raise DRFValidationError({
                "periodo": "A data inicial não pode ser posterior à data final."
            })

        zero = Decimal("0.00")

        pagamentos = Pagamento.objects.filter(
            data_pagamento__range=(inicio, fim)
        )
        estornos = EstornoPagamento.objects.filter(
            criado_em__date__range=(inicio, fim)
        )

        total_recebido = pagamentos.aggregate(
            total=Sum("valor")
        )["total"] or zero

        total_estornado = estornos.aggregate(
            total=Sum("valor")
        )["total"] or zero

        recebimentos_por_forma = {
            item["forma_pagamento"]: item
            for item in pagamentos.values("forma_pagamento").annotate(
                total=Sum("valor"),
                quantidade=Count("id"),
            )
        }

        estornos_por_forma = {
            item["pagamento__forma_pagamento"]: item
            for item in estornos.values(
                "pagamento__forma_pagamento"
            ).annotate(
                total=Sum("valor"),
                quantidade=Count("id"),
            )
        }

        formas_pagamento = []

        for codigo, descricao in Pagamento.FormaPagamento.choices:
            recebido = recebimentos_por_forma.get(codigo, {})
            estornado = estornos_por_forma.get(codigo, {})

            valor_bruto = recebido.get("total") or zero
            valor_estornado = estornado.get("total") or zero

            formas_pagamento.append({
                "forma_pagamento": codigo,
                "descricao": descricao,
                "recebimentos_brutos": valor_bruto,
                "estornos": valor_estornado,
                "recebimentos_liquidos": valor_bruto - valor_estornado,
                "quantidade_pagamentos": recebido.get("quantidade", 0),
                "quantidade_estornos": estornado.get("quantidade", 0),
            })

        return Response({
            "periodo": {
                "inicio": inicio,
                "fim": fim,
            },
            "resumo": {
                "recebimentos_brutos": total_recebido,
                "estornos": total_estornado,
                "recebimentos_liquidos": total_recebido - total_estornado,
                "quantidade_pagamentos": pagamentos.count(),
                "quantidade_estornos": estornos.count(),
            },
            "por_forma_pagamento": formas_pagamento,
        })


    @action(detail=False, methods=["get"])
    def despesas(self, request):
        hoje = timezone.localtime(
            timezone.now(),
            timezone=ZoneInfo("America/Sao_Paulo"),
        ).date()

        inicio_param = request.query_params.get("inicio")
        fim_param = request.query_params.get("fim")

        indice_mes = hoje.year * 12 + hoje.month - 1 - 11
        ano_inicio, mes_zero = divmod(indice_mes, 12)
        inicio_padrao = date(ano_inicio, mes_zero + 1, 1)

        try:
            inicio = parse_date(inicio_param) if inicio_param else inicio_padrao
        except ValueError:
            inicio = None

        try:
            fim = parse_date(fim_param) if fim_param else hoje
        except ValueError:
            fim = None

        if inicio_param and inicio is None:
            raise DRFValidationError({
                "inicio": "Informe uma data válida no formato AAAA-MM-DD."
            })

        if fim_param and fim is None:
            raise DRFValidationError({
                "fim": "Informe uma data válida no formato AAAA-MM-DD."
            })

        if inicio > fim:
            raise DRFValidationError({
                "periodo": "A data inicial não pode ser posterior à data final."
            })

        zero = Decimal("0.00")

        confirmacoes = list(
            HistoricoDespesa.objects.filter(
                tipo_evento=HistoricoDespesa.TipoEvento.DESPESA_CONFIRMADA,
                criado_em__date__range=(inicio, fim),
            ).select_related("despesa").order_by("criado_em", "id")
        )

        ids_despesas = list(dict.fromkeys(
            evento.despesa_id for evento in confirmacoes
        ))

        total_obrigacoes = zero
        por_categoria = {}
        por_fornecedor = {}
        por_unidade = {}

        for evento in confirmacoes:
            dados = evento.dados or {}
            snapshot = dados.get("depois") or {}
            valor = Decimal(str(snapshot.get("valor_total") or "0"))
            total_obrigacoes += valor

            categoria_id = snapshot.get("categoria_id")
            fornecedor_id = snapshot.get("fornecedor_id")

            categoria_nome = (
                evento.despesa.categoria.nome
                if evento.despesa.categoria_id == categoria_id
                else None
            )
            fornecedor_nome = (
                evento.despesa.fornecedor.nome
                if evento.despesa.fornecedor_id == fornecedor_id
                else None
            )

            chave_categoria = str(categoria_id or "SEM_CATEGORIA")
            item = por_categoria.setdefault(chave_categoria, {
                "categoria_id": categoria_id,
                "categoria": categoria_nome or "Categoria não identificada",
                "valor_confirmado": zero,
                "quantidade": 0,
            })
            item["valor_confirmado"] += valor
            item["quantidade"] += 1

            chave_fornecedor = str(fornecedor_id or "SEM_FORNECEDOR")
            item = por_fornecedor.setdefault(chave_fornecedor, {
                "fornecedor_id": fornecedor_id,
                "fornecedor": fornecedor_nome or "Fornecedor não identificado",
                "valor_confirmado": zero,
                "quantidade": 0,
            })
            item["valor_confirmado"] += valor
            item["quantidade"] += 1

            for rateio in snapshot.get("rateios") or []:
                unidade_id = rateio.get("unidade_id")
                chave_unidade = str(unidade_id or "SEM_UNIDADE")
                item = por_unidade.setdefault(chave_unidade, {
                    "unidade_id": unidade_id,
                    "unidade": rateio.get("unidade") or "Unidade não identificada",
                    "valor_rateado": zero,
                    "quantidade_rateios": 0,
                })
                item["valor_rateado"] += Decimal(
                    str(rateio.get("valor") or "0")
                )
                item["quantidade_rateios"] += 1

        eventos_cancelamento = HistoricoDespesa.objects.filter(
            tipo_evento=HistoricoDespesa.TipoEvento.DESPESA_CANCELADA,
            criado_em__date__range=(inicio, fim),
        ).only("dados")

        cancelamentos = [
            evento
            for evento in eventos_cancelamento
            if ((evento.dados or {}).get("antes") or {}).get("status")
            == "CONFIRMADA"
        ]

        total_cancelado = zero
        for evento in cancelamentos:
            antes = (evento.dados or {}).get("antes") or {}
            total_cancelado += Decimal(
                str(antes.get("valor_total") or "0")
            )

        contas_periodo = ContaPagar.objects.filter(
            despesa_id__in=ids_despesas
        ).exclude(status=ContaPagar.Status.CANCELADA)

        ids_contas = list(contas_periodo.values_list("id", flat=True))

        total_contas = contas_periodo.aggregate(
            total=Sum("valor_total")
        )["total"] or zero

        pagamentos_contas = PagamentoPagar.objects.filter(
            parcela__conta_id__in=ids_contas
        )
        estornos_contas = EstornoPagamentoPagar.objects.filter(
            pagamento__parcela__conta_id__in=ids_contas
        )

        total_pago_historico = pagamentos_contas.aggregate(
            total=Sum("valor")
        )["total"] or zero

        total_devolvido_historico = estornos_contas.aggregate(
            total=Sum("valor")
        )["total"] or zero

        saldo_atual_contas = max(
            total_contas - total_pago_historico + total_devolvido_historico,
            zero,
        )

        pagamentos = PagamentoPagar.objects.filter(
            data_pagamento__range=(inicio, fim)
        )
        estornos = EstornoPagamentoPagar.objects.filter(
            data_estorno__range=(inicio, fim)
        )

        total_pagamentos = pagamentos.aggregate(
            total=Sum("valor")
        )["total"] or zero

        total_estornos = estornos.aggregate(
            total=Sum("valor")
        )["total"] or zero

        pagamentos_por_origem = {
            item["origem"]: item
            for item in pagamentos.values("origem").annotate(
                total=Sum("valor"),
                quantidade=Count("id"),
            )
        }

        estornos_por_origem = {
            item["origem_devolucao"]: item
            for item in estornos.values("origem_devolucao").annotate(
                total=Sum("valor"),
                quantidade=Count("id"),
            )
        }

        pagamentos_por_forma = {
            item["forma_pagamento"]: item
            for item in pagamentos.values("forma_pagamento").annotate(
                total=Sum("valor"),
                quantidade=Count("id"),
            )
        }

        estornos_por_forma = {
            item["forma_devolucao"]: item
            for item in estornos.values("forma_devolucao").annotate(
                total=Sum("valor"),
                quantidade=Count("id"),
            )
        }

        por_origem = []
        for codigo, descricao in PagamentoPagar.Origem.choices:
            pago = pagamentos_por_origem.get(codigo, {})
            devolvido = estornos_por_origem.get(codigo, {})
            por_origem.append({
                "origem": codigo,
                "descricao": descricao,
                "pagamentos": pago.get("total") or zero,
                "estornos": devolvido.get("total") or zero,
                "quantidade_pagamentos": pago.get("quantidade", 0),
                "quantidade_estornos": devolvido.get("quantidade", 0),
            })

        por_forma_pagamento = []
        for codigo, descricao in PagamentoPagar.FormaPagamento.choices:
            pago = pagamentos_por_forma.get(codigo, {})
            devolvido = estornos_por_forma.get(codigo, {})
            por_forma_pagamento.append({
                "forma_pagamento": codigo,
                "descricao": descricao,
                "pagamentos": pago.get("total") or zero,
                "estornos": devolvido.get("total") or zero,
                "quantidade_pagamentos": pago.get("quantidade", 0),
                "quantidade_estornos": devolvido.get("quantidade", 0),
            })

        return Response({
            "periodo": {
                "inicio": inicio,
                "fim": fim,
            },
            "criterios": {
                "obrigacoes": "Data do evento de confirmação da despesa.",
                "cancelamentos": "Data do evento de cancelamento de despesas que já estavam confirmadas.",
                "pagamentos": "Data efetiva do pagamento ao fornecedor.",
                "estornos": "Data efetiva da devolução ao pagador.",
                "saldo_atual": "Saldo atual das contas a pagar vinculadas às despesas confirmadas no período.",
                "rateios": "Distribuição registrada no momento da confirmação da despesa.",
            },
            "resumo": {
                "obrigacoes_confirmadas": total_obrigacoes,
                "quantidade_despesas_confirmadas": len(confirmacoes),
                "cancelamentos_no_periodo": total_cancelado,
                "quantidade_cancelamentos": len(cancelamentos),
                "pagamentos_brutos": total_pagamentos,
                "estornos": total_estornos,
                "desembolsos_liquidos": total_pagamentos - total_estornos,
                "quantidade_pagamentos": pagamentos.count(),
                "quantidade_estornos": estornos.count(),
                "valor_contas_a_pagar_ativas": total_contas,
                "saldo_atual_contas_a_pagar": saldo_atual_contas,
                "quantidade_contas_a_pagar_ativas": contas_periodo.count(),
            },
            "por_categoria": sorted(
                por_categoria.values(),
                key=lambda item: item["categoria"].lower(),
            ),
            "por_fornecedor": sorted(
                por_fornecedor.values(),
                key=lambda item: item["fornecedor"].lower(),
            ),
            "por_unidade": sorted(
                por_unidade.values(),
                key=lambda item: item["unidade"].lower(),
            ),
            "por_origem": por_origem,
            "por_forma_pagamento": por_forma_pagamento,
        })


    @action(detail=False, methods=["get"])
    def resultado(self, request):
        hoje = timezone.localtime(
            timezone.now(),
            timezone=ZoneInfo("America/Sao_Paulo"),
        ).date()

        inicio_param = request.query_params.get("inicio")
        fim_param = request.query_params.get("fim")

        indice_mes = hoje.year * 12 + hoje.month - 1 - 11
        ano_inicio, mes_zero = divmod(indice_mes, 12)
        inicio_padrao = date(ano_inicio, mes_zero + 1, 1)

        try:
            inicio = parse_date(inicio_param) if inicio_param else inicio_padrao
        except ValueError:
            inicio = None

        try:
            fim = parse_date(fim_param) if fim_param else hoje
        except ValueError:
            fim = None

        if inicio_param and inicio is None:
            raise DRFValidationError({
                "inicio": "Informe uma data válida no formato AAAA-MM-DD."
            })

        if fim_param and fim is None:
            raise DRFValidationError({
                "fim": "Informe uma data válida no formato AAAA-MM-DD."
            })

        if inicio > fim:
            raise DRFValidationError({
                "periodo": "A data inicial não pode ser posterior à data final."
            })

        fuso_sp = ZoneInfo("America/Sao_Paulo")
        inicio_dt = datetime.combine(
            inicio,
            time.min,
            tzinfo=fuso_sp,
        )
        fim_exclusivo = datetime.combine(
            fim + timedelta(days=1),
            time.min,
            tzinfo=fuso_sp,
        )

        zero = Decimal("0.00")

        recebimentos = Pagamento.objects.filter(
            data_pagamento__range=(inicio, fim)
        )
        estornos_recebimentos = EstornoPagamento.objects.filter(
            criado_em__gte=inicio_dt,
            criado_em__lt=fim_exclusivo,
        )
        pagamentos_fornecedores = PagamentoPagar.objects.filter(
            data_pagamento__range=(inicio, fim)
        )
        estornos_fornecedores = EstornoPagamentoPagar.objects.filter(
            data_estorno__range=(inicio, fim)
        )

        total_recebido = recebimentos.aggregate(
            total=Sum("valor")
        )["total"] or zero

        total_estornado_recebimentos = estornos_recebimentos.aggregate(
            total=Sum("valor")
        )["total"] or zero

        total_pago_fornecedores = pagamentos_fornecedores.aggregate(
            total=Sum("valor")
        )["total"] or zero

        total_estornado_fornecedores = estornos_fornecedores.aggregate(
            total=Sum("valor")
        )["total"] or zero

        recebimentos_por_forma = {
            item["forma_pagamento"]: item
            for item in recebimentos.values("forma_pagamento").annotate(
                total=Sum("valor"),
                quantidade=Count("id"),
            )
        }

        estornos_recebimentos_por_forma = {
            item["pagamento__forma_pagamento"]: item
            for item in estornos_recebimentos.values(
                "pagamento__forma_pagamento"
            ).annotate(
                total=Sum("valor"),
                quantidade=Count("id"),
            )
        }

        por_forma_recebimento = []
        for codigo, descricao in Pagamento.FormaPagamento.choices:
            recebido = recebimentos_por_forma.get(codigo, {})
            estornado = estornos_recebimentos_por_forma.get(codigo, {})
            bruto = recebido.get("total") or zero
            devolvido = estornado.get("total") or zero

            por_forma_recebimento.append({
                "forma_pagamento": codigo,
                "descricao": descricao,
                "recebimentos_brutos": bruto,
                "estornos": devolvido,
                "recebimentos_liquidos": bruto - devolvido,
                "quantidade_pagamentos": recebido.get("quantidade", 0),
                "quantidade_estornos": estornado.get("quantidade", 0),
            })

        pagamentos_por_forma = {
            item["forma_pagamento"]: item
            for item in pagamentos_fornecedores.values(
                "forma_pagamento"
            ).annotate(
                total=Sum("valor"),
                quantidade=Count("id"),
            )
        }

        estornos_fornecedores_por_forma = {
            item["forma_devolucao"]: item
            for item in estornos_fornecedores.values(
                "forma_devolucao"
            ).annotate(
                total=Sum("valor"),
                quantidade=Count("id"),
            )
        }

        por_forma_pagamento_fornecedores = []
        for codigo, descricao in PagamentoPagar.FormaPagamento.choices:
            pago = pagamentos_por_forma.get(codigo, {})
            devolvido = estornos_fornecedores_por_forma.get(codigo, {})
            bruto = pago.get("total") or zero
            estornado = devolvido.get("total") or zero

            por_forma_pagamento_fornecedores.append({
                "forma_pagamento": codigo,
                "descricao": descricao,
                "pagamentos_brutos": bruto,
                "estornos": estornado,
                "pagamentos_liquidos": bruto - estornado,
                "quantidade_pagamentos": pago.get("quantidade", 0),
                "quantidade_estornos": devolvido.get("quantidade", 0),
            })

        pagamentos_por_origem = {
            item["origem"]: item
            for item in pagamentos_fornecedores.values("origem").annotate(
                total=Sum("valor"),
                quantidade=Count("id"),
            )
        }

        estornos_por_origem = {
            item["origem_devolucao"]: item
            for item in estornos_fornecedores.values(
                "origem_devolucao"
            ).annotate(
                total=Sum("valor"),
                quantidade=Count("id"),
            )
        }

        por_origem_fornecedores = []
        for codigo, descricao in PagamentoPagar.Origem.choices:
            pago = pagamentos_por_origem.get(codigo, {})
            devolvido = estornos_por_origem.get(codigo, {})

            por_origem_fornecedores.append({
                "origem": codigo,
                "descricao": descricao,
                "pagamentos": pago.get("total") or zero,
                "estornos": devolvido.get("total") or zero,
                "pagamentos_liquidos": (
                    (pago.get("total") or zero)
                    - (devolvido.get("total") or zero)
                ),
                "quantidade_pagamentos": pago.get("quantidade", 0),
                "quantidade_estornos": devolvido.get("quantidade", 0),
            })

        recebimentos_liquidos = (
            total_recebido - total_estornado_recebimentos
        )
        pagamentos_fornecedores_liquidos = (
            total_pago_fornecedores - total_estornado_fornecedores
        )

        # Evolução mensal pelo mesmo regime de caixa e critérios do resumo.
        receitas_por_mes = DashboardFinanceiroViewSet._agregado_mensal(
            recebimentos, "data_pagamento"
        )
        estornos_receitas_por_mes = DashboardFinanceiroViewSet._agregado_mensal(
            estornos_recebimentos, "criado_em"
        )
        pagamentos_por_mes = DashboardFinanceiroViewSet._agregado_mensal(
            pagamentos_fornecedores, "data_pagamento"
        )
        estornos_pagamentos_por_mes = DashboardFinanceiroViewSet._agregado_mensal(
            estornos_fornecedores, "data_estorno"
        )

        evolucao_mensal = []
        mes_atual = date(inicio.year, inicio.month, 1)
        ultimo_mes = date(fim.year, fim.month, 1)

        while mes_atual <= ultimo_mes:
            chave = (mes_atual.year, mes_atual.month)
            receita_liquida_mes = (
                receitas_por_mes.get(chave, zero)
                - estornos_receitas_por_mes.get(chave, zero)
            )
            despesas_liquidas_mes = (
                pagamentos_por_mes.get(chave, zero)
                - estornos_pagamentos_por_mes.get(chave, zero)
            )

            evolucao_mensal.append({
                "mes": mes_atual.strftime("%Y-%m"),
                "receita_liquida": receita_liquida_mes,
                "despesas_liquidas": despesas_liquidas_mes,
                "resultado": receita_liquida_mes - despesas_liquidas_mes,
            })

            if mes_atual.month == 12:
                mes_atual = date(mes_atual.year + 1, 1, 1)
            else:
                mes_atual = date(
                    mes_atual.year, mes_atual.month + 1, 1
                )

        return Response({
            "periodo": {
                "inicio": inicio,
                "fim": fim,
            },
            "criterios": {
                "recebimentos": "Data efetiva do recebimento do paciente.",
                "estornos_recebimentos": (
                    "Data de registro do estorno do recebimento."
                ),
                "pagamentos_fornecedores": (
                    "Data efetiva do pagamento ao fornecedor."
                ),
                "estornos_fornecedores": (
                    "Data efetiva da devolução ao fornecedor."
                ),
                "resultado": (
                    "Recebimentos líquidos menos pagamentos líquidos "
                    "a fornecedores. Regime de caixa."
                ),
                "movimentacoes_caixa": (
                    "Não são somadas novamente, pois representam "
                    "movimentações dos recebimentos e pagamentos."
                ),
            },
            "resumo": {
                "recebimentos_brutos": total_recebido,
                "estornos_recebimentos": total_estornado_recebimentos,
                "recebimentos_liquidos": recebimentos_liquidos,
                "quantidade_recebimentos": recebimentos.count(),
                "quantidade_estornos_recebimentos": (
                    estornos_recebimentos.count()
                ),
                "pagamentos_fornecedores_brutos": total_pago_fornecedores,
                "estornos_fornecedores": total_estornado_fornecedores,
                "pagamentos_fornecedores_liquidos": (
                    pagamentos_fornecedores_liquidos
                ),
                "quantidade_pagamentos_fornecedores": (
                    pagamentos_fornecedores.count()
                ),
                "quantidade_estornos_fornecedores": (
                    estornos_fornecedores.count()
                ),
                "resultado_liquido": (
                    recebimentos_liquidos
                    - pagamentos_fornecedores_liquidos
                ),
            },
            "recebimentos_por_forma_pagamento": por_forma_recebimento,
            "pagamentos_fornecedores_por_forma_pagamento": (
                por_forma_pagamento_fornecedores
            ),
            "pagamentos_fornecedores_por_origem": (
                por_origem_fornecedores
            ),
            "evolucao_mensal": evolucao_mensal,
        })


    @action(detail=False, methods=["get"])
    def cartoes(self, request):
        hoje = timezone.localtime(
            timezone.now(),
            timezone=ZoneInfo("America/Sao_Paulo"),
        ).date()

        inicio_param = request.query_params.get("inicio")
        fim_param = request.query_params.get("fim")

        indice_mes = hoje.year * 12 + hoje.month - 1 - 11
        ano_inicio, mes_zero = divmod(indice_mes, 12)
        inicio_padrao = date(ano_inicio, mes_zero + 1, 1)

        inicio = parse_date(inicio_param) if inicio_param else inicio_padrao
        fim = parse_date(fim_param) if fim_param else hoje

        if inicio_param and inicio is None:
            raise DRFValidationError({
                "inicio": "Informe uma data válida no formato AAAA-MM-DD."
            })

        if fim_param and fim is None:
            raise DRFValidationError({
                "fim": "Informe uma data válida no formato AAAA-MM-DD."
            })

        if inicio > fim:
            raise DRFValidationError({
                "periodo": "A data inicial não pode ser posterior à data final."
            })

        zero = Decimal("0.00")

        recebiveis_periodo = (
            RecebivelCartao.objects
            .filter(data_prevista_recebimento__range=(inicio, fim))
            .select_related(
                "pagamento",
                "maquininha",
                "maquininha__operadora",
                "taxa_cartao",
            )
        )

        recebiveis_validos = recebiveis_periodo.exclude(
            status=RecebivelCartao.Status.CANCELADO
        )

        fuso_sp = ZoneInfo("America/Sao_Paulo")
        inicio_estornos = datetime.combine(
            inicio,
            time.min,
            tzinfo=fuso_sp,
        )
        fim_estornos_exclusivo = datetime.combine(
            fim + timedelta(days=1),
            time.min,
            tzinfo=fuso_sp,
        )

        estornos_periodo = (
            EstornoRecebivelCartao.objects
            .filter(
                criado_em__gte=inicio_estornos,
                criado_em__lt=fim_estornos_exclusivo,
            )
            .select_related(
                "estorno",
                "recebivel",
                "recebivel__maquininha",
                "recebivel__maquininha__operadora",
                "recebivel__taxa_cartao",
            )
        )

        totais = recebiveis_validos.aggregate(
            valor_bruto=Sum("valor_bruto"),
            valor_taxas=Sum("valor_taxa"),
            valor_liquido_previsto=Sum("valor_liquido_previsto"),
        )

        total_bruto = totais["valor_bruto"] or zero
        total_taxas = totais["valor_taxas"] or zero
        total_liquido_previsto = (
            totais["valor_liquido_previsto"] or zero
        )

        totais_estornos = estornos_periodo.aggregate(
            valor=Sum("valor_bruto"),
            quantidade=Count("id"),
        )
        total_estornos = totais_estornos["valor"] or zero

        status_agregados = {
            item["status"]: item
            for item in recebiveis_periodo.values("status").annotate(
                quantidade=Count("id"),
                valor_bruto=Sum("valor_bruto"),
            )
        }

        recebiveis_por_status = []
        for codigo, descricao in RecebivelCartao.Status.choices:
            item = status_agregados.get(codigo, {})
            recebiveis_por_status.append({
                "status": codigo,
                "descricao": descricao,
                "quantidade": item.get("quantidade", 0),
                "valor_bruto": item.get("valor_bruto") or zero,
            })

        recebiveis_por_operadora = list(
            recebiveis_validos.values(
                "maquininha__operadora_id",
                "maquininha__operadora__nome",
            ).annotate(
                quantidade=Count("id"),
                valor_bruto=Sum("valor_bruto"),
                valor_taxas=Sum("valor_taxa"),
                valor_liquido_previsto=Sum("valor_liquido_previsto"),
            ).order_by("maquininha__operadora__nome")
        )

        recebiveis_por_maquininha = list(
            recebiveis_validos.values(
                "maquininha_id",
                "maquininha__identificacao",
                "maquininha__apelido",
                "maquininha__operadora__nome",
            ).annotate(
                quantidade=Count("id"),
                valor_bruto=Sum("valor_bruto"),
                valor_taxas=Sum("valor_taxa"),
                valor_liquido_previsto=Sum("valor_liquido_previsto"),
            ).order_by(
                "maquininha__operadora__nome",
                "maquininha__identificacao",
            )
        )

        modalidades_agregadas = {
            item["taxa_cartao__modalidade"]: item
            for item in recebiveis_validos.values(
                "taxa_cartao__modalidade"
            ).annotate(
                quantidade=Count("id"),
                valor_bruto=Sum("valor_bruto"),
                valor_taxas=Sum("valor_taxa"),
                valor_liquido_previsto=Sum("valor_liquido_previsto"),
            )
        }

        recebiveis_por_modalidade = []
        for codigo, descricao in TaxaCartao.Modalidade.choices:
            item = modalidades_agregadas.get(codigo, {})
            recebiveis_por_modalidade.append({
                "modalidade": codigo,
                "descricao": descricao,
                "quantidade": item.get("quantidade", 0),
                "valor_bruto": item.get("valor_bruto") or zero,
                "valor_taxas": item.get("valor_taxas") or zero,
                "valor_liquido_previsto": (
                    item.get("valor_liquido_previsto") or zero
                ),
            })

        recebiveis_por_parcelas = list(
            recebiveis_validos.values("total_parcelas").annotate(
                quantidade=Count("id"),
                valor_bruto=Sum("valor_bruto"),
                valor_taxas=Sum("valor_taxa"),
                valor_liquido_previsto=Sum("valor_liquido_previsto"),
            ).order_by("total_parcelas")
        )

        estornos_por_operadora = list(
            estornos_periodo.values(
                "recebivel__maquininha__operadora_id",
                "recebivel__maquininha__operadora__nome",
            ).annotate(
                quantidade=Count("id"),
                valor_estornado=Sum("valor_bruto"),
            ).order_by("recebivel__maquininha__operadora__nome")
        )

        estornos_por_maquininha = list(
            estornos_periodo.values(
                "recebivel__maquininha_id",
                "recebivel__maquininha__identificacao",
                "recebivel__maquininha__apelido",
                "recebivel__maquininha__operadora__nome",
            ).annotate(
                quantidade=Count("id"),
                valor_estornado=Sum("valor_bruto"),
            ).order_by(
                "recebivel__maquininha__operadora__nome",
                "recebivel__maquininha__identificacao",
            )
        )

        estornos_por_modalidade = list(
            estornos_periodo.values(
                "recebivel__taxa_cartao__modalidade"
            ).annotate(
                quantidade=Count("id"),
                valor_estornado=Sum("valor_bruto"),
            ).order_by("recebivel__taxa_cartao__modalidade")
        )

        estornos_por_parcelas = list(
            estornos_periodo.values(
                "recebivel__total_parcelas"
            ).annotate(
                quantidade=Count("id"),
                valor_estornado=Sum("valor_bruto"),
            ).order_by("recebivel__total_parcelas")
        )

        return Response({
            "periodo": {
                "inicio": inicio,
                "fim": fim,
            },
            "criterios": {
                "recebiveis": (
                    "Período baseado na data prevista de recebimento. "
                    "Recebíveis cancelados aparecem no detalhamento de "
                    "status, mas não entram nos totais financeiros."
                ),
                "status": (
                    "Situação atual dos recebíveis incluídos no período; "
                    "não representa necessariamente a situação histórica."
                ),
                "liquidacao": (
                    "O sistema ainda não registra a data efetiva de "
                    "liquidação dos recebíveis."
                ),
                "estornos": (
                    "Período baseado na data de registro das distribuições "
                    "de estorno, independentemente da data prevista "
                    "de recebimento do recebível."
                ),
                "taxas": (
                    "As taxas originais permanecem registradas no recebível. "
                    "O estorno não presume devolução automática da taxa "
                    "pela operadora."
                ),
            },
            "resumo": {
                "quantidade_recebiveis": recebiveis_validos.count(),
                "quantidade_cancelados": status_agregados.get(
                    RecebivelCartao.Status.CANCELADO, {}
                ).get("quantidade", 0),
                "valor_bruto": total_bruto,
                "valor_taxas": total_taxas,
                "valor_liquido_previsto": total_liquido_previsto,
                "quantidade_estornos": (
                    totais_estornos["quantidade"] or 0
                ),
                "valor_estornos": total_estornos,
            },
            "recebiveis_por_status": recebiveis_por_status,
            "recebiveis_por_operadora": recebiveis_por_operadora,
            "recebiveis_por_maquininha": recebiveis_por_maquininha,
            "recebiveis_por_modalidade": recebiveis_por_modalidade,
            "recebiveis_por_total_parcelas": recebiveis_por_parcelas,
            "estornos_por_operadora": estornos_por_operadora,
            "estornos_por_maquininha": estornos_por_maquininha,
            "estornos_por_modalidade": estornos_por_modalidade,
            "estornos_por_total_parcelas": estornos_por_parcelas,
        })


    @action(detail=False, methods=["get"])
    def inadimplencia(self, request):
        hoje = timezone.localtime(
            timezone.now(),
            timezone=ZoneInfo("America/Sao_Paulo"),
        ).date()

        inicio_param = request.query_params.get("inicio")
        fim_param = request.query_params.get("fim")

        indice_mes = hoje.year * 12 + hoje.month - 1 - 11
        ano_inicio, mes_zero = divmod(indice_mes, 12)
        inicio_padrao = date(ano_inicio, mes_zero + 1, 1)

        try:
            inicio = parse_date(inicio_param) if inicio_param else inicio_padrao
        except ValueError:
            inicio = None

        try:
            fim = parse_date(fim_param) if fim_param else hoje
        except ValueError:
            fim = None

        if inicio_param and inicio is None:
            raise DRFValidationError({
                "inicio": "Informe uma data válida no formato AAAA-MM-DD."
            })

        if fim_param and fim is None:
            raise DRFValidationError({
                "fim": "Informe uma data válida no formato AAAA-MM-DD."
            })

        if inicio > fim:
            raise DRFValidationError({
                "periodo": "A data inicial não pode ser posterior à data final."
            })

        zero = Decimal("0.00")

        parcelas = (
            Parcela.objects
            .filter(
                data_vencimento__range=(inicio, fim),
                data_vencimento__lt=hoje,
            )
            .exclude(conta__status="CANCELADO")
            .select_related(
                "conta",
                "conta__paciente",
            )
            .prefetch_related(
                "alocacoes__reversoes",
            )
            .order_by(
                "data_vencimento",
                "conta__paciente__nome_completo",
                "numero",
            )
        )

        itens = []
        por_paciente = {}
        total_original = zero
        total_pago = zero
        total_vencido = zero

        for parcela in parcelas:
            saldo = parcela.saldo_devedor

            if saldo <= zero:
                continue

            conta = parcela.conta
            paciente = conta.paciente
            dias_atraso = (hoje - parcela.data_vencimento).days
            valor_pago = parcela.valor_pago

            itens.append({
                "conta_id": conta.id,
                "parcela_id": parcela.id,
                "paciente_id": paciente.id,
                "paciente": paciente.nome_completo,
                "descricao": conta.descricao,
                "numero_parcela": parcela.numero,
                "data_vencimento": parcela.data_vencimento,
                "dias_atraso": dias_atraso,
                "valor_original": parcela.valor,
                "valor_pago_liquido": valor_pago,
                "saldo_devedor": saldo,
            })

            total_original += parcela.valor
            total_pago += valor_pago
            total_vencido += saldo

            item = por_paciente.setdefault(paciente.id, {
                "paciente_id": paciente.id,
                "paciente": paciente.nome_completo,
                "quantidade_parcelas": 0,
                "valor_vencido": zero,
            })

            item["quantidade_parcelas"] += 1
            item["valor_vencido"] += saldo

        pacientes = sorted(
            por_paciente.values(),
            key=lambda item: item["paciente"].lower(),
        )

        return Response({
            "periodo": {
                "inicio": inicio,
                "fim": fim,
                "data_referencia": hoje,
            },
            "criterios": {
                "vencimento": "Somente parcelas vencidas antes da data de referência.",
                "saldo": "Valor da parcela menos alocações líquidas de reversões.",
                "cancelamentos": "Contas com status CANCELADO são excluídas.",
                "inadimplencia": "Somente parcelas com saldo devedor positivo.",
            },
            "resumo": {
                "valor_original": total_original,
                "valor_pago_liquido": total_pago,
                "valor_total_vencido": total_vencido,
                "quantidade_parcelas": len(itens),
                "quantidade_pacientes": len(pacientes),
            },
            "por_paciente": pacientes,
            "parcelas": itens,
        })


    @action(detail=False, methods=["get"], url_path="fluxo-caixa")
    def fluxo_caixa(self, request):
        hoje = timezone.localtime(
            timezone.now(),
            timezone=ZoneInfo("America/Sao_Paulo"),
        ).date()

        inicio_param = request.query_params.get("inicio")
        fim_param = request.query_params.get("fim")

        indice_mes = hoje.year * 12 + hoje.month - 1 - 11
        ano_inicio, mes_zero = divmod(indice_mes, 12)
        inicio_padrao = date(ano_inicio, mes_zero + 1, 1)

        try:
            inicio = parse_date(inicio_param) if inicio_param else inicio_padrao
        except (ValueError, TypeError):
            inicio = None

        try:
            fim = parse_date(fim_param) if fim_param else hoje
        except (ValueError, TypeError):
            fim = None

        if inicio_param and inicio is None:
            raise DRFValidationError({
                "inicio": "Informe uma data válida no formato AAAA-MM-DD."
            })

        if fim_param and fim is None:
            raise DRFValidationError({
                "fim": "Informe uma data válida no formato AAAA-MM-DD."
            })

        if inicio > fim:
            raise DRFValidationError({
                "periodo": "A data inicial não pode ser posterior à data final."
            })

        fuso_sp = ZoneInfo("America/Sao_Paulo")
        inicio_dt = datetime.combine(
            inicio,
            time.min,
            tzinfo=fuso_sp,
        )
        fim_exclusivo = datetime.combine(
            fim + timedelta(days=1),
            time.min,
            tzinfo=fuso_sp,
        )

        unidade_param = request.query_params.get("unidade_id")
        unidade_id = None

        if unidade_param:
            try:
                unidade_id = int(unidade_param)
            except (ValueError, TypeError):
                raise DRFValidationError({
                    "unidade_id": "Informe um identificador de unidade válido."
                })

            if unidade_id <= 0 or not Unidade.objects.filter(pk=unidade_id).exists():
                raise DRFValidationError({
                    "unidade_id": "A unidade informada não existe."
                })

        zero = Decimal("0.00")
        natureza = MovimentacaoCaixa.Natureza
        forma = MovimentacaoCaixa.FormaPagamento
        origem = MovimentacaoCaixa.Origem

        movimentacoes = MovimentacaoCaixa.objects.filter(
            criado_em__gte=inicio_dt,
            criado_em__lt=fim_exclusivo,
        ).select_related(
            "unidade",
            "caixa",
            "responsavel",
        )

        caixas = Caixa.objects.filter(
            aberto_em__lt=fim_exclusivo,
        ).select_related("unidade")

        if unidade_id is not None:
            movimentacoes = movimentacoes.filter(unidade_id=unidade_id)
            caixas = caixas.filter(unidade_id=unidade_id)

        def agregar(queryset, campos):
            return list(
                queryset.values(*campos).annotate(
                    total=Sum("valor"),
                    quantidade=Count("id"),
                ).order_by(*campos)
            )

        por_natureza_dados = agregar(
            movimentacoes,
            ["natureza"],
        )
        por_forma_dados = agregar(
            movimentacoes,
            ["forma_pagamento"],
        )
        por_origem_dados = agregar(
            movimentacoes,
            ["origem"],
        )
        por_unidade_dados = agregar(
            movimentacoes,
            ["unidade_id", "unidade__nome", "natureza"],
        )

        totais_natureza = {
            item["natureza"]: item["total"] or zero
            for item in por_natureza_dados
        }

        total_entradas = (
            totais_natureza.get(natureza.ENTRADA, zero)
            + totais_natureza.get(natureza.SUPRIMENTO, zero)
        )
        total_saidas = (
            totais_natureza.get(natureza.SAIDA, zero)
            + totais_natureza.get(natureza.SANGRIA, zero)
            + totais_natureza.get(natureza.ESTORNO, zero)
        )

        por_natureza = [
            {
                "natureza": item["natureza"],
                "descricao": dict(natureza.choices).get(
                    item["natureza"], item["natureza"]
                ),
                "valor": item["total"] or zero,
                "quantidade": item["quantidade"],
            }
            for item in por_natureza_dados
        ]

        por_forma_pagamento = [
            {
                "forma_pagamento": item["forma_pagamento"],
                "descricao": dict(forma.choices).get(
                    item["forma_pagamento"], item["forma_pagamento"]
                ),
                "valor": item["total"] or zero,
                "quantidade": item["quantidade"],
            }
            for item in por_forma_dados
        ]

        por_origem = [
            {
                "origem": item["origem"],
                "descricao": dict(origem.choices).get(
                    item["origem"], item["origem"]
                ),
                "valor": item["total"] or zero,
                "quantidade": item["quantidade"],
            }
            for item in por_origem_dados
        ]

        unidades = {}
        for item in por_unidade_dados:
            unidade_item = unidades.setdefault(
                item["unidade_id"],
                {
                    "unidade_id": item["unidade_id"],
                    "unidade": item["unidade__nome"],
                    "entradas": zero,
                    "saidas": zero,
                    "saldo_liquido": zero,
                    "quantidade_movimentacoes": 0,
                },
            )

            valor = item["total"] or zero
            codigo = item["natureza"]

            if codigo in (natureza.ENTRADA, natureza.SUPRIMENTO):
                unidade_item["entradas"] += valor
            else:
                unidade_item["saidas"] += valor

            unidade_item["saldo_liquido"] = (
                unidade_item["entradas"] - unidade_item["saidas"]
            )
            unidade_item["quantidade_movimentacoes"] += item["quantidade"]

        aberturas = caixas.filter(
            aberto_em__gte=inicio_dt,
            aberto_em__lt=fim_exclusivo,
        )
        fundo_inicial_periodo = zero
        por_unidade_abertura = {}

        for caixa in aberturas:
            fundo = caixa.fundo_inicial or zero
            fundo_inicial_periodo += fundo

            item = por_unidade_abertura.setdefault(
                caixa.unidade_id,
                {
                    "unidade_id": caixa.unidade_id,
                    "unidade": caixa.unidade.nome,
                    "quantidade_caixas_abertos": 0,
                    "fundo_inicial": zero,
                },
            )
            item["quantidade_caixas_abertos"] += 1
            item["fundo_inicial"] += fundo

        movimentos_ate_fim = MovimentacaoCaixa.objects.filter(
            criado_em__lt=fim_exclusivo,
            forma_pagamento=forma.DINHEIRO,
        )

        if unidade_id is not None:
            movimentos_ate_fim = movimentos_ate_fim.filter(
                unidade_id=unidade_id
            )

        saldos_por_caixa = {}
        for item in movimentos_ate_fim.values(
            "caixa_id", "natureza"
        ).annotate(total=Sum("valor")):
            saldos_por_caixa.setdefault(item["caixa_id"], {})[
                item["natureza"]
            ] = item["total"] or zero

        saldo_fisico_por_caixa = []
        saldo_fisico_caixas_abertos = zero

        for caixa in caixas.order_by("unidade__nome", "aberto_em", "id"):
            totais = saldos_por_caixa.get(caixa.id, {})

            saldo = (
                (caixa.fundo_inicial or zero)
                + totais.get(natureza.ENTRADA, zero)
                + totais.get(natureza.SUPRIMENTO, zero)
                - totais.get(natureza.SAIDA, zero)
                - totais.get(natureza.SANGRIA, zero)
                - totais.get(natureza.ESTORNO, zero)
            )

            fechado_ate_fim = (
                caixa.fechado_em is not None
                and timezone.localtime(
                    caixa.fechado_em,
                    timezone=ZoneInfo("America/Sao_Paulo"),
                ).date() <= fim
            )
            status_na_data_fim = (
                Caixa.Status.FECHADO if fechado_ate_fim
                else Caixa.Status.ABERTO
            )

            if status_na_data_fim == Caixa.Status.ABERTO:
                saldo_fisico_caixas_abertos += saldo

            saldo_fisico_por_caixa.append({
                "caixa_id": caixa.id,
                "unidade_id": caixa.unidade_id,
                "unidade": caixa.unidade.nome,
                "status_atual": caixa.status,
                "status_na_data_fim": status_na_data_fim,
                "aberto_em": caixa.aberto_em,
                "fechado_em": caixa.fechado_em,
                "fundo_inicial": caixa.fundo_inicial,
                "saldo_fisico_teorico_ate_fim_periodo": saldo,
            })

        detalhes = [
            {
                "id": item.id,
                "data_hora": item.criado_em,
                "unidade_id": item.unidade_id,
                "unidade": item.unidade.nome,
                "caixa_id": item.caixa_id,
                "status_caixa": item.caixa.status,
                "natureza": item.natureza,
                "origem": item.origem,
                "forma_pagamento": item.forma_pagamento,
                "valor": item.valor,
                "descricao": item.descricao,
                "responsavel": str(item.responsavel),
            }
            for item in movimentacoes.order_by("criado_em", "id")
        ]

        return Response({
            "periodo": {
                "inicio": inicio,
                "fim": fim,
                "unidade_id": unidade_id,
            },
            "criterios": {
                "movimentacoes": "Somente eventos efetivamente registrados no caixa, pela data de registro.",
                "entradas": "Naturezas ENTRADA e SUPRIMENTO.",
                "saidas": "Naturezas SAIDA, SANGRIA e ESTORNO.",
                "fundo_inicial": "Informado separadamente; não é somado novamente às movimentações do período.",
                "saldo_fisico": "Fundo inicial mais movimentações em dinheiro acumuladas até o fim do período, por sessão de caixa.",
                "caixas": "Inclui sessões abertas e fechadas existentes até o fim do período.",
                "duplicidade": "Pagamentos e estornos não são consultados separadamente para evitar dupla contagem.",
            },
            "resumo": {
                "total_entradas": total_entradas,
                "total_saidas": total_saidas,
                "saldo_liquido_periodo": total_entradas - total_saidas,
                "fundo_inicial_em_caixas_abertos_no_periodo": fundo_inicial_periodo,
                "saldo_fisico_em_caixas_abertos_ate_fim": saldo_fisico_caixas_abertos,
                "quantidade_movimentacoes": len(detalhes),
                "quantidade_caixas_abertos_no_periodo": aberturas.count(),
            },
            "por_natureza": por_natureza,
            "por_forma_pagamento": por_forma_pagamento,
            "por_origem": por_origem,
            "por_unidade": sorted(
                unidades.values(),
                key=lambda item: item["unidade"].lower(),
            ),
            "fundos_iniciais_por_unidade": sorted(
                por_unidade_abertura.values(),
                key=lambda item: item["unidade"].lower(),
            ),
            "saldo_fisico_por_caixa": saldo_fisico_por_caixa,
            "movimentacoes": detalhes,
        })

    @action(detail=False, methods=["get"], url_path="producao-clinica")
    def producao_clinica(self, request):
        from datetime import datetime, time, timedelta

        from django.utils.timezone import make_aware
        from apps.odontograma.models import ProcedimentoOdontologico
        from apps.agenda.models import Consulta
        from apps.usuarios.access import usuario_tem_permissao_individual
        from apps.profissionais.access import obter_profissional_ativo

        fuso = ZoneInfo("America/Sao_Paulo")
        hoje = timezone.localtime(timezone.now(), timezone=fuso).date()

        inicio_param = request.query_params.get("inicio")
        fim_param = request.query_params.get("fim")

        indice_mes = hoje.year * 12 + hoje.month - 1 - 11
        ano_inicio, mes_zero = divmod(indice_mes, 12)
        inicio_padrao = date(ano_inicio, mes_zero + 1, 1)

        try:
            inicio = parse_date(inicio_param) if inicio_param else inicio_padrao
        except (TypeError, ValueError):
            inicio = None

        try:
            fim = parse_date(fim_param) if fim_param else hoje
        except (TypeError, ValueError):
            fim = None

        if inicio_param and inicio is None:
            raise DRFValidationError({
                "inicio": "Informe uma data válida no formato AAAA-MM-DD."
            })

        if fim_param and fim is None:
            raise DRFValidationError({
                "fim": "Informe uma data válida no formato AAAA-MM-DD."
            })

        if inicio is None or fim is None:
            raise DRFValidationError({
                "periodo": "Informe um período válido."
            })

        if inicio > fim:
            raise DRFValidationError({
                "periodo": "A data inicial não pode ser posterior à data final."
            })

        inicio_dt = make_aware(
            datetime.combine(inicio, time.min),
            timezone=fuso,
        )
        fim_exclusivo = make_aware(
            datetime.combine(fim + timedelta(days=1), time.min),
            timezone=fuso,
        )

        usuario = request.user
        eh_dentista = getattr(usuario, "tipo", None) == "DENTISTA"
        profissional_dentista = (
            obter_profissional_ativo(usuario) if eh_dentista else None
        )

        procedimentos = ProcedimentoOdontologico.objects.filter(
            status="CONCLUIDO",
            realizado_em__gte=inicio_dt,
            realizado_em__lt=fim_exclusivo,
        ).select_related(
            "profissional",
            "dente",
            "odontograma",
        )

        if eh_dentista:
            procedimentos = procedimentos.filter(
                profissional=profissional_dentista,
            )

        resumo = procedimentos.aggregate(
            quantidade_procedimentos=Count("id"),
            quantidade_profissionais=Count("profissional_id", distinct=True),
            quantidade_pacientes=Count(
                "odontograma__prontuario__paciente_id",
                distinct=True,
            ),
        )

        por_profissional = list(
            procedimentos.values(
                "profissional_id",
                "profissional__nome_completo",
            ).annotate(
                quantidade=Count("id"),
            ).order_by(
                "-quantidade",
                "profissional__nome_completo",
            )
        )

        producao_por_profissional = [
            {
                "profissional_id": item["profissional_id"],
                "profissional": item["profissional__nome_completo"],
                "quantidade": item["quantidade"],
            }
            for item in por_profissional
        ]

        por_procedimento_query = (
            procedimentos.values("descricao")
            .annotate(quantidade=Count("id"))
            .order_by("-quantidade", "descricao")
        )

        por_procedimento = [
            {
                "procedimento": item["descricao"],
                "quantidade": item["quantidade"],
            }
            for item in por_procedimento_query
        ]

        por_dente = list(
            procedimentos.values(
                "dente__codigo_fdi",
                "dente__nome",
            ).annotate(
                quantidade=Count("id"),
            ).order_by(
                "-quantidade",
                "dente__codigo_fdi",
            )
        )

        agregados_mensais = (
            procedimentos
            .annotate(mes=TruncMonth("realizado_em", tzinfo=fuso))
            .values("mes")
            .annotate(quantidade=Count("id"))
            .order_by("mes")
        )

        quantidade_por_mes = {
            item["mes"].strftime("%Y-%m"): item["quantidade"]
            for item in agregados_mensais
        }

        evolucao_mensal = []
        ano, mes = inicio.year, inicio.month

        while (ano, mes) <= (fim.year, fim.month):
            chave = f"{ano:04d}-{mes:02d}"
            evolucao_mensal.append({
                "mes": chave,
                "quantidade": quantidade_por_mes.get(chave, 0),
            })

            if mes == 12:
                ano += 1
                mes = 1
            else:
                mes += 1

        # A agenda é opcional e só aparece para quem tem permissão própria.
        if eh_dentista:
            acesso_agenda = usuario.user_permissions.filter(
                content_type__app_label="agenda",
                content_type__model="consulta",
                codename="view_consulta",
            ).exists()
        else:
            acesso_agenda = usuario_tem_permissao_individual(
                usuario,
                "agenda",
                "consulta",
                "view",
            )

        agenda = None

        if acesso_agenda:
            consultas = Consulta.objects.filter(
                data__range=(inicio, fim),
            ).select_related("profissional")

            if eh_dentista:
                consultas = consultas.filter(
                    profissional=profissional_dentista,
                )

            status_agenda = [
                {
                    "status": codigo,
                    "descricao": descricao,
                    "quantidade": consultas.filter(status=codigo).count(),
                }
                for codigo, descricao in Consulta.STATUS_CHOICES
            ]

            profissionais_agenda = list(
                consultas.values(
                    "profissional_id",
                    "profissional__nome_completo",
                ).annotate(
                    quantidade=Count("id"),
                ).order_by(
                    "-quantidade",
                    "profissional__nome_completo",
                )
            )

            evolucao_agenda_query = (
                consultas
                .annotate(mes=TruncMonth("data"))
                .values("mes")
                .annotate(quantidade=Count("id"))
                .order_by("mes")
            )

            agenda_por_mes = {
                item["mes"].strftime("%Y-%m"): item["quantidade"]
                for item in evolucao_agenda_query
            }

            evolucao_agenda = []
            ano, mes = inicio.year, inicio.month

            while (ano, mes) <= (fim.year, fim.month):
                chave = f"{ano:04d}-{mes:02d}"
                evolucao_agenda.append({
                    "mes": chave,
                    "quantidade": agenda_por_mes.get(chave, 0),
                })

                if mes == 12:
                    ano += 1
                    mes = 1
                else:
                    mes += 1

            agenda = {
                "quantidade_consultas": consultas.count(),
                "por_status": status_agenda,
                "por_profissional": [
                    {
                        "profissional_id": item["profissional_id"],
                        "profissional": item["profissional__nome_completo"],
                        "quantidade": item["quantidade"],
                    }
                    for item in profissionais_agenda
                ],
                "evolucao_mensal": evolucao_agenda,
                "criterio_data": "Data agendada da consulta.",
            }

        return Response({
            "periodo": {
                "inicio": inicio,
                "fim": fim,
            },
            "resumo": {
                "quantidade_procedimentos_concluidos":
                    resumo["quantidade_procedimentos"] or 0,
                "quantidade_profissionais":
                    resumo["quantidade_profissionais"] or 0,
                "quantidade_pacientes":
                    resumo["quantidade_pacientes"] or 0,
            },
            "producao_por_profissional": producao_por_profissional,
            "producao_por_procedimento": por_procedimento,
            "producao_por_dente": [
                {
                    "codigo_fdi": item["dente__codigo_fdi"],
                    "dente": item["dente__nome"],
                    "quantidade": item["quantidade"],
                }
                for item in por_dente
            ],
            "evolucao_mensal": evolucao_mensal,
            "agenda_disponivel": acesso_agenda,
            "agenda": agenda,
            "criterios": [
                "A produção clínica considera somente procedimentos com status CONCLUIDO.",
                "A data de referência da produção é realizado_em, convertida para o fuso de São Paulo.",
                "O profissional responsável é o vinculado ao procedimento odontológico.",
                "A agenda é apresentada separadamente e usa a data agendada da consulta.",
                "Os indicadores são agregados e não apresentam identificação individual de pacientes.",
                "Dentistas visualizam somente os registros do próprio cadastro profissional.",
            ],
        })

class DashboardFinanceiroViewSet(viewsets.GenericViewSet):
    """
    Dashboard financeiro agregado.
    Somente leitura; pagamentos e estornos são contabilizados
    pelas respectivas datas, sem somar movimentações de caixa.
    """

    permission_classes = [PermissaoDashboardFinanceiro]
    http_method_names = ["get", "head", "options"]

    @staticmethod
    def _agregado_mensal(queryset, campo_data):
        resultados = (
            queryset
            .annotate(mes=TruncMonth(campo_data))
            .values("mes")
            .annotate(total=Sum("valor"))
        )

        totais = {}
        for item in resultados:
            mes = item["mes"]
            if hasattr(mes, "date"):
                mes = mes.date()
            totais[(mes.year, mes.month)] = item["total"] or Decimal("0.00")

        return totais

    def list(self, request):
        hoje = timezone.localtime(
            timezone.now(),
            timezone=ZoneInfo("America/Sao_Paulo"),
        ).date()

        inicio_param = request.query_params.get("inicio")
        fim_param = request.query_params.get("fim")

        indice_mes = hoje.year * 12 + hoje.month - 1 - 11
        ano_inicio, mes_zero = divmod(indice_mes, 12)
        inicio_padrao = date(ano_inicio, mes_zero + 1, 1)

        try:
            inicio = parse_date(inicio_param) if inicio_param else inicio_padrao
        except ValueError:
            inicio = None

        try:
            fim = parse_date(fim_param) if fim_param else hoje
        except ValueError:
            fim = None

        if inicio_param and inicio is None:
            raise DRFValidationError({
                "inicio": "Informe uma data válida no formato AAAA-MM-DD."
            })

        if fim_param and fim is None:
            raise DRFValidationError({
                "fim": "Informe uma data válida no formato AAAA-MM-DD."
            })

        if inicio > fim:
            raise DRFValidationError({
                "periodo": "A data inicial não pode ser posterior à data final."
            })

        zero = Decimal("0.00")

        pagamentos = Pagamento.objects.filter(
            data_pagamento__range=(inicio, fim)
        )
        estornos = EstornoPagamento.objects.filter(
            criado_em__date__range=(inicio, fim)
        )
        pagamentos_fornecedores = PagamentoPagar.objects.filter(
            data_pagamento__range=(inicio, fim)
        )
        estornos_fornecedores = EstornoPagamentoPagar.objects.filter(
            data_estorno__range=(inicio, fim)
        )

        receita_bruta = pagamentos.aggregate(
            total=Sum("valor")
        )["total"] or zero

        estornos_recebimentos = estornos.aggregate(
            total=Sum("valor")
        )["total"] or zero

        despesas_brutas = pagamentos_fornecedores.aggregate(
            total=Sum("valor")
        )["total"] or zero

        devolucoes_despesas = estornos_fornecedores.aggregate(
            total=Sum("valor")
        )["total"] or zero

        receita_liquida = receita_bruta - estornos_recebimentos
        despesas_liquidas = despesas_brutas - devolucoes_despesas
        resultado = receita_liquida - despesas_liquidas

        # Saldo atual das contas a receber.
        contas = ContaReceber.objects.exclude(
            status="CANCELADO"
        ).values("id", "valor_original", "desconto")

        totais_pagamentos = dict(
            Pagamento.objects
            .values("conta_id")
            .annotate(total=Sum("valor"))
            .values_list("conta_id", "total")
        )

        totais_estornos = dict(
            EstornoPagamento.objects
            .values("pagamento__conta_id")
            .annotate(total=Sum("valor"))
            .values_list("pagamento__conta_id", "total")
        )

        saldo_a_receber = zero

        for conta in contas:
            pago = totais_pagamentos.get(conta["id"]) or zero
            estornado = totais_estornos.get(conta["id"]) or zero
            saldo = (
                conta["valor_original"]
                - conta["desconto"]
                - pago
                + estornado
            )
            saldo_a_receber += max(saldo, zero)

        # Saldo vencido das parcelas, descontando alocações
        # e reversões de estornos, sem multiplicar registros.
        parcelas_vencidas = Parcela.objects.filter(
            data_vencimento__lt=hoje
        ).exclude(
            conta__status="CANCELADO"
        ).values("id", "valor")

        alocado_por_parcela = dict(
            AlocacaoPagamento.objects
            .values("parcela_id")
            .annotate(total=Sum("valor"))
            .values_list("parcela_id", "total")
        )

        revertido_por_parcela = dict(
            EstornoAlocacao.objects
            .values("alocacao__parcela_id")
            .annotate(total=Sum("valor"))
            .values_list("alocacao__parcela_id", "total")
        )

        saldo_vencido = zero
        quantidade_parcelas_vencidas = 0

        for parcela in parcelas_vencidas:
            alocado = alocado_por_parcela.get(parcela["id"]) or zero
            revertido = revertido_por_parcela.get(parcela["id"]) or zero
            saldo = max(parcela["valor"] - alocado + revertido, zero)

            if saldo > zero:
                saldo_vencido += saldo
                quantidade_parcelas_vencidas += 1

        # Evolução mensal do período selecionado.
        receitas_por_mes = self._agregado_mensal(
            pagamentos, "data_pagamento"
        )
        estornos_por_mes = self._agregado_mensal(
            estornos, "criado_em"
        )
        despesas_por_mes = self._agregado_mensal(
            pagamentos_fornecedores, "data_pagamento"
        )
        devolucoes_por_mes = self._agregado_mensal(
            estornos_fornecedores, "data_estorno"
        )

        evolucao = []
        ano, mes = inicio.year, inicio.month

        while (ano, mes) <= (fim.year, fim.month):
            receita_mes = (
                receitas_por_mes.get((ano, mes), zero)
                - estornos_por_mes.get((ano, mes), zero)
            )
            despesa_mes = (
                despesas_por_mes.get((ano, mes), zero)
                - devolucoes_por_mes.get((ano, mes), zero)
            )

            evolucao.append({
                "mes": f"{ano:04d}-{mes:02d}",
                "receita_liquida": receita_mes,
                "despesas_liquidas": despesa_mes,
                "resultado": receita_mes - despesa_mes,
            })

            if mes == 12:
                ano += 1
                mes = 1
            else:
                mes += 1

        return Response({
            "periodo": {
                "inicio": inicio,
                "fim": fim,
            },
            "data_referencia_saldos": hoje,
            "resumo": {
                "receita_recebida_bruta": receita_bruta,
                "estornos_recebimentos": estornos_recebimentos,
                "receita_recebida_liquida": receita_liquida,
                "despesas_pagas_brutas": despesas_brutas,
                "devolucoes_despesas": devolucoes_despesas,
                "despesas_pagas_liquidas": despesas_liquidas,
                "resultado_financeiro": resultado,
                "saldo_a_receber": saldo_a_receber,
                "saldo_vencido": saldo_vencido,
                "quantidade_parcelas_vencidas": quantidade_parcelas_vencidas,
            },
            "evolucao_mensal": evolucao,
        })
