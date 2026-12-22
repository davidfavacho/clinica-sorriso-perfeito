from django.urls import path

from apps.configuracoes.api_views import (
    ConfiguracaoClinicaAPIView,
    HistoricoConfiguracaoClinicaAPIView,
    RestaurarConfiguracaoClinicaAPIView,
)


urlpatterns = [
    path(
        "configuracoes/",
        ConfiguracaoClinicaAPIView.as_view(),
        name="configuracoes-clinica",
    ),
    path(
        "configuracoes/historico/",
        HistoricoConfiguracaoClinicaAPIView.as_view(),
        name="configuracoes-clinica-historico",
    ),
    path(
        "configuracoes/restaurar/",
        RestaurarConfiguracaoClinicaAPIView.as_view(),
        name="configuracoes-clinica-restaurar",
    ),
]
