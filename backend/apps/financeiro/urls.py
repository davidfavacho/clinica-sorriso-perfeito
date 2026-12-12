
from rest_framework.routers import DefaultRouter

from apps.financeiro.views import (
    ProcedimentoViewSet,
    ContaReceberViewSet,
    PagamentoViewSet,
    ParcelaViewSet,
    AlocacaoPagamentoViewSet,
    EstornoPagamentoViewSet,
    CancelamentoContaViewSet,
    HistoricoFinanceiroViewSet,
    MovimentacaoCaixaViewSet,
    CaixaViewSet,
    FornecedorViewSet,
    CategoriaDespesaViewSet,
    DespesaViewSet,
    UnidadeViewSet,
    ContaPagarViewSet,
    ParcelaPagarViewSet,
    OperadoraCartaoViewSet,
    MaquininhaViewSet,
    TaxaCartaoViewSet,
    RecebivelCartaoViewSet,
    EstornoRecebivelCartaoViewSet,
    DashboardFinanceiroViewSet,
    RelatoriosFinanceirosViewSet,
)


router = DefaultRouter()

router.register(
    r"procedimentos",
    ProcedimentoViewSet,
    basename="procedimento"
)

router.register(
    r"contas-receber",
    ContaReceberViewSet,
    basename="conta-receber"
)

router.register(
    r"pagamentos",
    PagamentoViewSet,
    basename="pagamento"
)

router.register(
    r"parcelas",
    ParcelaViewSet,
    basename="parcela"
)

router.register(
    r"alocacoes-pagamento",
    AlocacaoPagamentoViewSet,
    basename="alocacao-pagamento"
)


router.register(
    r"estornos",
    EstornoPagamentoViewSet,
    basename="estorno"
)

router.register(
    r"cancelamentos",
    CancelamentoContaViewSet,
    basename="cancelamento"
)

router.register(
    r"historico",
    HistoricoFinanceiroViewSet,
    basename="historico-financeiro"
)


router.register(
    r"movimentacoes-caixa",
    MovimentacaoCaixaViewSet,
    basename="movimentacao-caixa"
)

router.register(
    r"caixas",
    CaixaViewSet,
    basename="caixa"
)


router.register(
    r"unidades",
    UnidadeViewSet,
    basename="unidade"
)


router.register(
    r"fornecedores",
    FornecedorViewSet,
    basename="fornecedor"
)

router.register(
    r"categorias-despesa",
    CategoriaDespesaViewSet,
    basename="categoria-despesa"
)

router.register(
    r"despesas",
    DespesaViewSet,
    basename="despesa"
)

router.register(
    r"contas-pagar",
    ContaPagarViewSet,
    basename="conta-pagar"
)

router.register(
    r"parcelas-pagar",
    ParcelaPagarViewSet,
    basename="parcela-pagar"
)

router.register(
    r"operadoras-cartao",
    OperadoraCartaoViewSet,
    basename="operadora-cartao"
)

router.register(
    r"maquininhas",
    MaquininhaViewSet,
    basename="maquininha"
)

router.register(
    r"taxas-cartao",
    TaxaCartaoViewSet,
    basename="taxa-cartao"
)

router.register(
    r"recebiveis-cartao",
    RecebivelCartaoViewSet,
    basename="recebivel-cartao"
)

router.register(
    r"estornos-recebiveis-cartao",
    EstornoRecebivelCartaoViewSet,
    basename="estorno-recebivel-cartao"
)


router.register(
    r"dashboard-financeiro",
    DashboardFinanceiroViewSet,
    basename="dashboard-financeiro"
)

router.register(
    r"relatorios",
    RelatoriosFinanceirosViewSet,
    basename="relatorios-financeiros"
)


urlpatterns = router.urls
