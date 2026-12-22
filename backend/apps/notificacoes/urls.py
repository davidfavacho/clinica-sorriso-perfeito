from django.urls import path

from apps.notificacoes.views import (
    ListaNotificacoesAPIView,
    ContagemNotificacoesNaoLidasAPIView,
    MarcarNotificacaoLidaAPIView,
    MarcarTodasNotificacoesLidasAPIView,
)


urlpatterns = [
    path(
        "notificacoes/",
        ListaNotificacoesAPIView.as_view(),
        name="notificacoes-lista",
    ),
    path(
        "notificacoes/nao-lidas/",
        ContagemNotificacoesNaoLidasAPIView.as_view(),
        name="notificacoes-nao-lidas",
    ),
    path(
        "notificacoes/marcar-todas-lidas/",
        MarcarTodasNotificacoesLidasAPIView.as_view(),
        name="notificacoes-marcar-todas-lidas",
    ),
    path(
        "notificacoes/<int:notificacao_id>/marcar-lida/",
        MarcarNotificacaoLidaAPIView.as_view(),
        name="notificacoes-marcar-lida",
    ),
]
