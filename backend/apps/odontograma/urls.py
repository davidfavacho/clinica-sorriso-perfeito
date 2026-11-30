
from rest_framework.routers import DefaultRouter

from apps.odontograma.views import (
    OdontogramaViewSet,
    DenteViewSet,
    FaceDentariaViewSet,
    RegistroOdontologicoViewSet,
    ProcedimentoOdontologicoViewSet,
    HistoricoProcedimentoViewSet,
    HistoricoOdontogramaViewSet,
)


router = DefaultRouter()

router.register(
    r"odontogramas",
    OdontogramaViewSet,
    basename="odontograma"
)

router.register(
    r"dentes",
    DenteViewSet,
    basename="dente"
)

router.register(
    r"faces-dentarias",
    FaceDentariaViewSet,
    basename="face-dentaria"
)

router.register(
    r"registros-odontologicos",
    RegistroOdontologicoViewSet,
    basename="registro-odontologico"
)

router.register(
    r"procedimentos-odontologicos",
    ProcedimentoOdontologicoViewSet,
    basename="procedimento-odontologico"
)

router.register(
    r"historico-procedimentos",
    HistoricoProcedimentoViewSet,
    basename="historico-procedimento"
)


router.register(
    r"historico-odontogramas",
    HistoricoOdontogramaViewSet,
    basename="historico-odontograma"
)


urlpatterns = router.urls
