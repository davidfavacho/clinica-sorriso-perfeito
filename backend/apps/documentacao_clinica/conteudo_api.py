import logging
from contextlib import suppress

from django.db import transaction
from django.http import FileResponse
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.documentacao_clinica import storage
from apps.documentacao_clinica.models import (
    ArquivoClinico,
    HistoricoArquivoClinico,
)
from apps.documentacao_clinica.permissions import (
    PermissaoOperacaoArquivoClinico,
)
from apps.documentacao_clinica.services import (
    obter_usuario_com_permissao,
    registrar_historico,
    validar_escopo_arquivo_clinico,
)


logger = logging.getLogger(__name__)

MIMES_PERMITIDOS = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/tiff",
    "application/pdf",
}


class ArquivoClinicoConteudoAPIView(APIView):
    """
    Entrega conteúdo clínico privado após autorização individual,
    validação de escopo e registro de auditoria.
    """

    permission_classes = [
        IsAuthenticated,
        PermissaoOperacaoArquivoClinico,
    ]
    operacao_permissao = "view"

    def get(self, request, arquivo_id):
        valor_download = request.query_params.get("download", "0")

        if valor_download not in {"0", "1"}:
            raise ValidationError({
                "download": "Use 0 para visualizar ou 1 para baixar."
            })

        download = valor_download == "1"

        usuario = obter_usuario_com_permissao(
            usuario=request.user,
            operacao="view",
        )

        arquivo = (
            ArquivoClinico.objects
            .select_related("prontuario", "prontuario__paciente")
            .filter(
                pk=arquivo_id,
                status=ArquivoClinico.Status.ATIVO,
                excluido_em__isnull=True,
            )
            .first()
        )

        if not arquivo:
            raise NotFound("Arquivo clínico não encontrado.")

        validar_escopo_arquivo_clinico(
            arquivo=arquivo,
            usuario=usuario,
        )

        if arquivo.mime_type not in MIMES_PERMITIDOS:
            logger.warning(
                "Tipo MIME não permitido ao entregar arquivo clínico %s.",
                arquivo.pk,
            )
            raise NotFound("Arquivo clínico não encontrado.")

        try:
            conteudo = storage.abrir_arquivo(arquivo.storage_key)
        except FileNotFoundError:
            logger.error(
                "Conteúdo físico ausente para arquivo clínico %s.",
                arquivo.pk,
            )
            raise NotFound("Arquivo clínico não encontrado.")
        except storage.ErroArmazenamentoClinico:
            logger.exception(
                "Falha no armazenamento do arquivo clínico %s.",
                arquivo.pk,
            )
            raise NotFound("Arquivo clínico não encontrado.")

        evento = (
            HistoricoArquivoClinico.TipoEvento.DOWNLOAD
            if download
            else HistoricoArquivoClinico.TipoEvento.VISUALIZACAO
        )

        try:
            with transaction.atomic():
                registrar_historico(
                    arquivo=arquivo,
                    usuario=usuario,
                    tipo_evento=evento,
                    descricao=(
                        "Download do arquivo clínico."
                        if download
                        else "Visualização do arquivo clínico."
                    ),
                    dados={
                        "mime_type": arquivo.mime_type,
                        "tamanho_bytes": arquivo.tamanho_bytes,
                    },
                )
        except Exception:
            conteudo.close()
            raise

        resposta = FileResponse(
            conteudo,
            as_attachment=download,
            filename=arquivo.nome_original,
            content_type=arquivo.mime_type,
        )
        resposta["Cache-Control"] = "private, no-store, max-age=0"
        resposta["Pragma"] = "no-cache"
        resposta["X-Content-Type-Options"] = "nosniff"
        resposta["Referrer-Policy"] = "no-referrer"

        return resposta
