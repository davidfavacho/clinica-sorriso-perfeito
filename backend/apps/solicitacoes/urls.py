from django.urls import path

from apps.solicitacoes.views import (
    SolicitacaoListCreateView,
    SolicitacaoStatusView,
    ConfirmarSolicitacaoView,
)

urlpatterns = [
    path(
        "solicitacoes/",
        SolicitacaoListCreateView.as_view(),
        name="solicitacao-list-create",
    ),
    path(
        "solicitacoes/<int:pk>/",
        SolicitacaoStatusView.as_view(),
        name="solicitacao-status",
    ),
    path(
        "solicitacoes/<int:pk>/confirmar/",
        ConfirmarSolicitacaoView.as_view(),
        name="solicitacao-confirmar",
    ),
]
