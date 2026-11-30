
from rest_framework.routers import DefaultRouter

from apps.prontuarios.views import (
    ProntuarioViewSet,
    EvolucaoClinicaViewSet
)


router = DefaultRouter()

router.register(
    r"prontuarios",
    ProntuarioViewSet,
    basename="prontuario"
)

router.register(
    r"evolucoes-clinicas",
    EvolucaoClinicaViewSet,
    basename="evolucao-clinica"
)


urlpatterns = router.urls
