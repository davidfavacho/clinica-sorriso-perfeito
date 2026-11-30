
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


urlpatterns = router.urls
