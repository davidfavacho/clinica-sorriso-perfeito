from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.documentacao_clinica.upload_api import ArquivoClinicoUploadAPIView
from apps.documentacao_clinica.conteudo_api import ArquivoClinicoConteudoAPIView

from apps.documentacao_clinica.views import (
    ArquivoClinicoViewSet,
    ArquivoClinicoHistoricoAPIView,
    ArquivoClinicoExcluirAPIView,
    ArquivoClinicoRestaurarAPIView,
    ArquivoClinicoExcluidosAPIView,
)


router = DefaultRouter()
router.register(
    r"arquivos-clinicos",
    ArquivoClinicoViewSet,
    basename="arquivo-clinico",
)

urlpatterns = [
    path(
        "arquivos-clinicos/<int:arquivo_id>/conteudo/",
        ArquivoClinicoConteudoAPIView.as_view(),
        name="arquivo-clinico-conteudo",
    ),
    path(
        "arquivos-clinicos/excluidos/",
        ArquivoClinicoExcluidosAPIView.as_view(),
        name="arquivo-clinico-excluidos",
    ),
    path(
        "arquivos-clinicos/<int:arquivo_id>/historico/",
        ArquivoClinicoHistoricoAPIView.as_view(),
        name="arquivo-clinico-historico",
    ),
    path(
        "arquivos-clinicos/<int:arquivo_id>/excluir/",
        ArquivoClinicoExcluirAPIView.as_view(),
        name="arquivo-clinico-excluir",
    ),
    path(
        "arquivos-clinicos/<int:arquivo_id>/restaurar/",
        ArquivoClinicoRestaurarAPIView.as_view(),
        name="arquivo-clinico-restaurar",
    ),
    path(
        "arquivos-clinicos/upload/",
        ArquivoClinicoUploadAPIView.as_view(),
        name="arquivo-clinico-upload",
    ),
] + router.urls
