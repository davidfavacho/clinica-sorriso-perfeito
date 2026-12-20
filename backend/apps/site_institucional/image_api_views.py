import logging
import os
import re

from django.conf import settings
from django.core.exceptions import (
    PermissionDenied as DjangoPermissionDenied,
    ValidationError as DjangoValidationError,
)

from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.site_institucional.models import (
    ConteudoInstitucional,
    ImagemInstitucional,
    VersaoConteudoInstitucional,
    VinculoImagemConteudo,
)

from apps.site_institucional import (
    image_processing,
    image_services,
    image_storage_backend,
)
from apps.site_institucional.image_api_serializers import (
    ImagemBibliotecaSerializer,
    UploadImagemInputSerializer,
    SubstituirImagemInputSerializer,
    HistoricoImagemBibliotecaSerializer,
    VincularImagemConteudoInputSerializer,
    VinculoImagemConteudoSerializer,
)


logger = logging.getLogger(__name__)


def _converter_erro_dominio(exc):
    mensagens = getattr(exc, "message_dict", None) or exc.messages
    raise ValidationError(mensagens)


def _nome_arquivo_seguro(nome):
    nome = os.path.basename(str(nome).replace("\\", "/"))
    nome = re.sub(r"[\x00-\x1f\x7f]", "", nome).strip()

    if not nome:
        nome = "imagem"

    return nome[:255]


def _limpar_upload_confirmado(storage_key):
    try:
        image_storage_backend.excluir_arquivo_fisico(storage_key)
    except Exception:
        # Não mascara a falha original. A limpeza pode ser reconciliada
        # posteriormente sem apagar versões históricas.
        logger.exception(
            "Falha ao limpar arquivo de upload institucional não registrado."
        )


class ImagemInstitucionalUploadAPIView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        entrada = UploadImagemInputSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)

        arquivo = entrada.validated_data["arquivo"]
        nome_arquivo = _nome_arquivo_seguro(arquivo.name)

        try:
            conteudo_original = arquivo.read()

            processada = image_processing.processar_imagem_institucional(
                conteudo_original
            )

            storage_key = image_storage_backend.gerar_storage_key(
                processada["extensao"]
            )

            # Se o backend confirmar o upload, a limpeza em caso de
            # falha posterior no banco poderá usar esta chave exclusiva.
            image_storage_backend.salvar_arquivo(
                storage_key,
                processada["conteudo"],
                processada["mime_type"],
            )

            try:
                imagem = image_services.criar_imagem(
                    usuario=request.user,
                    titulo=entrada.validated_data["titulo"],
                    descricao=entrada.validated_data.get("descricao", ""),
                    storage_key=storage_key,
                    nome_arquivo=nome_arquivo,
                    mime_type=processada["mime_type"],
                    tamanho_bytes=processada["tamanho_bytes"],
                    largura=processada["largura"],
                    altura=processada["altura"],
                    checksum_sha256=processada["checksum_sha256"],
                )
            except Exception:
                _limpar_upload_confirmado(storage_key)
                raise

        except DjangoPermissionDenied as exc:
            raise PermissionDenied(str(exc))
        except DjangoValidationError as exc:
            _converter_erro_dominio(exc)

        return Response(
            ImagemBibliotecaSerializer(imagem).data,
            status=status.HTTP_201_CREATED,
        )


class ImagemInstitucionalListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        situacao = request.query_params.get("status", "ATIVA")

        try:
            imagens = image_services.listar_imagens(
                usuario=request.user,
                status=situacao,
            )
        except DjangoPermissionDenied as exc:
            raise PermissionDenied(str(exc))
        except DjangoValidationError as exc:
            _converter_erro_dominio(exc)

        return Response(
            ImagemBibliotecaSerializer(imagens, many=True).data
        )


class ImagemInstitucionalDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, imagem_id):
        try:
            imagem = image_services.obter_imagem(
                imagem_id=imagem_id,
                usuario=request.user,
            )
        except DjangoPermissionDenied as exc:
            raise PermissionDenied(str(exc))
        except DjangoValidationError as exc:
            texto = " ".join(str(item) for item in exc.messages)
            if "Imagem institucional não encontrada." in texto:
                from rest_framework.exceptions import NotFound
                raise NotFound("Imagem institucional não encontrada.")
            _converter_erro_dominio(exc)
        except ImagemInstitucional.DoesNotExist:
            from rest_framework.exceptions import NotFound
            raise NotFound("Imagem institucional não encontrada.")

        return Response(ImagemBibliotecaSerializer(imagem).data)


class ImagemInstitucionalArquivoAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, imagem_id):
        from django.http import FileResponse
        from rest_framework.exceptions import NotFound
        from apps.site_institucional.models import ImagemInstitucional

        try:
            imagem = image_services.obter_imagem(
                imagem_id=imagem_id,
                usuario=request.user,
            )
        except DjangoPermissionDenied as exc:
            raise PermissionDenied(str(exc))
        except DjangoValidationError as exc:
            texto = " ".join(str(item) for item in exc.messages)
            if "Imagem institucional não encontrada." in texto:
                raise NotFound("Imagem institucional não encontrada.")
            _converter_erro_dominio(exc)
        except ImagemInstitucional.DoesNotExist:
            raise NotFound("Imagem institucional não encontrada.")

        if imagem.status != ImagemInstitucional.Status.ATIVA:
            raise NotFound("Imagem institucional não encontrada.")

        versao = imagem.versao_atual
        if versao is None:
            raise NotFound("Imagem institucional não encontrada.")

        storage_key = versao.storage_key

        try:
            if not image_storage_backend.arquivo_existe(storage_key):
                raise NotFound("Arquivo da imagem não encontrado.")

            arquivo = image_storage_backend.abrir_arquivo(storage_key)

        except FileNotFoundError:
            raise NotFound("Arquivo da imagem não encontrado.")
        except DjangoValidationError as exc:
            texto = " ".join(str(item) for item in exc.messages)
            if "Imagem institucional não encontrada." in texto:
                raise NotFound("Arquivo da imagem não encontrado.")
            _converter_erro_dominio(exc)

        resposta = FileResponse(
            arquivo,
            as_attachment=False,
            filename=_nome_arquivo_seguro(versao.nome_arquivo),
            content_type=versao.mime_type,
        )
        resposta["Cache-Control"] = "private, no-store, max-age=0"
        resposta["Pragma"] = "no-cache"
        resposta["X-Content-Type-Options"] = "nosniff"
        resposta["Content-Security-Policy"] = "default-src 'none'; sandbox"

        return resposta



def _responder_arquivo_vinculado(vinculo):
    """
    Entrega a versão física exata do vínculo.
    Não consulta versao_atual nem exige que a imagem continue ativa:
    uma publicação existente preserva seu arquivo histórico.
    """
    from django.http import FileResponse
    from rest_framework.exceptions import NotFound

    versao = vinculo.versao_imagem

    try:
        if not image_storage_backend.arquivo_existe(versao.storage_key):
            raise NotFound("Arquivo da imagem não encontrado.")

        arquivo = image_storage_backend.abrir_arquivo(
            versao.storage_key
        )
    except FileNotFoundError:
        raise NotFound("Arquivo da imagem não encontrado.")
    except NotFound:
        raise
    except DjangoValidationError:
        logger.exception(
            "Erro de validação ao acessar imagem institucional vinculada."
        )
        from rest_framework.exceptions import APIException
        raise APIException(
            "Não foi possível disponibilizar a imagem no momento."
        )
    except Exception:
        logger.exception(
            "Falha ao abrir arquivo de imagem institucional vinculada."
        )
        from rest_framework.exceptions import APIException
        raise APIException(
            "Não foi possível disponibilizar a imagem no momento."
        )

    resposta = FileResponse(
        arquivo,
        as_attachment=False,
        filename=_nome_arquivo_seguro(versao.nome_arquivo),
        content_type=versao.mime_type,
    )
    resposta["Cache-Control"] = "no-store"
    resposta["X-Content-Type-Options"] = "nosniff"
    resposta["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return resposta


class ImagemConteudoPublicoArquivoAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, vinculo_id):
        from rest_framework.exceptions import NotFound

        vinculo = (
            VinculoImagemConteudo.objects
            .filter(
                pk=vinculo_id,
                versao_conteudo__status=(
                    VersaoConteudoInstitucional.Status.PUBLICADA
                ),
                versao_conteudo__conteudo__status=(
                    ConteudoInstitucional.Status.PUBLICADO
                ),
            )
            .select_related(
                "versao_conteudo",
                "versao_conteudo__conteudo",
                "versao_imagem",
            )
            .first()
        )

        if (
            vinculo is None
            or vinculo.versao_conteudo.conteudo.versao_publicada_id
            != vinculo.versao_conteudo_id
        ):
            raise NotFound("Imagem pública não encontrada.")

        return _responder_arquivo_vinculado(vinculo)


class ImagemConteudoPreviewArquivoAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, conteudo_id, versao_id, vinculo_id):
        from rest_framework.exceptions import NotFound
        from apps.site_institucional import services

        try:
            conteudo = services.obter_preview_conteudo(
                conteudo_id=conteudo_id,
                usuario=request.user,
            )
        except DjangoPermissionDenied as exc:
            raise PermissionDenied(str(exc))
        except DjangoValidationError as exc:
            texto = " ".join(str(item) for item in exc.messages)
            if (
                "Conteúdo institucional não encontrado." in texto
                or "arquivados não podem ser pré-visualizados" in texto
            ):
                raise NotFound("Preview não encontrado.")
            _converter_erro_dominio(exc)

        rascunho = (
            VersaoConteudoInstitucional.objects
            .filter(
                conteudo=conteudo,
                status=VersaoConteudoInstitucional.Status.RASCUNHO,
            )
            .order_by("-numero")
            .first()
        )
        versao_selecionada = rascunho or conteudo.versao_publicada

        if (
            versao_selecionada is None
            or versao_selecionada.pk != versao_id
        ):
            raise NotFound("Imagem do preview não encontrada.")

        vinculo = (
            VinculoImagemConteudo.objects
            .filter(
                pk=vinculo_id,
                versao_conteudo_id=versao_selecionada.pk,
            )
            .select_related("versao_imagem")
            .first()
        )

        if vinculo is None:
            raise NotFound("Imagem do preview não encontrada.")

        return _responder_arquivo_vinculado(vinculo)


class ImagemInstitucionalSubstituirAPIView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, imagem_id):
        entrada = SubstituirImagemInputSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)

        arquivo = entrada.validated_data["arquivo"]
        nome_arquivo = _nome_arquivo_seguro(arquivo.name)

        try:
            conteudo_original = arquivo.read()

            processada = image_processing.processar_imagem_institucional(
                conteudo_original
            )

            storage_key = image_storage_backend.gerar_storage_key(
                processada["extensao"]
            )

            # Só haverá tentativa de limpeza depois que o upload
            # tiver sido confirmado pelo backend.
            image_storage_backend.salvar_arquivo(
                storage_key,
                processada["conteudo"],
                processada["mime_type"],
            )

            try:
                imagem = image_services.substituir_imagem(
                    imagem_id=imagem_id,
                    usuario=request.user,
                    storage_key=storage_key,
                    nome_arquivo=nome_arquivo,
                    mime_type=processada["mime_type"],
                    tamanho_bytes=processada["tamanho_bytes"],
                    largura=processada["largura"],
                    altura=processada["altura"],
                    checksum_sha256=processada["checksum_sha256"],
                )
            except Exception:
                # A versão anterior nunca é removida aqui.
                _limpar_upload_confirmado(storage_key)
                raise

        except DjangoPermissionDenied as exc:
            raise PermissionDenied(str(exc))
        except DjangoValidationError as exc:
            _converter_erro_dominio(exc)

        return Response(
            ImagemBibliotecaSerializer(imagem).data,
            status=status.HTTP_200_OK,
        )


class ImagemInstitucionalArquivarAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, imagem_id):
        try:
            imagem = image_services.arquivar_imagem(
                imagem_id=imagem_id,
                usuario=request.user,
            )
        except DjangoPermissionDenied as exc:
            raise PermissionDenied(str(exc))
        except DjangoValidationError as exc:
            _converter_erro_dominio(exc)

        return Response(ImagemBibliotecaSerializer(imagem).data)


class ImagemInstitucionalRestaurarAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, imagem_id):
        try:
            imagem = image_services.restaurar_imagem(
                imagem_id=imagem_id,
                usuario=request.user,
            )
        except DjangoPermissionDenied as exc:
            raise PermissionDenied(str(exc))
        except DjangoValidationError as exc:
            _converter_erro_dominio(exc)

        return Response(ImagemBibliotecaSerializer(imagem).data)


class ImagemInstitucionalHistoricoAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, imagem_id):
        from rest_framework.exceptions import NotFound

        try:
            historico = image_services.obter_historico_imagem(
                imagem_id=imagem_id,
                usuario=request.user,
            )
        except DjangoPermissionDenied as exc:
            raise PermissionDenied(str(exc))
        except DjangoValidationError as exc:
            texto = " ".join(str(item) for item in exc.messages)
            if "Imagem institucional não encontrada." in texto:
                raise NotFound("Imagem institucional não encontrada.")
            _converter_erro_dominio(exc)

        return Response(
            HistoricoImagemBibliotecaSerializer(
                historico,
                many=True,
            ).data
        )


class ConteudoVersaoImagensAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, conteudo_id, versao_id):
        from rest_framework.exceptions import NotFound

        try:
            vinculos = image_services.listar_imagens_da_versao_conteudo(
                versao_conteudo_id=versao_id,
                usuario=request.user,
            )
        except DjangoPermissionDenied as exc:
            raise PermissionDenied(str(exc))
        except DjangoValidationError as exc:
            _converter_erro_dominio(exc)

        pertence = VersaoConteudoInstitucional.objects.filter(
            pk=versao_id,
            conteudo_id=conteudo_id,
        ).exists()

        if not pertence:
            raise NotFound("Versão de conteúdo não encontrada.")

        return Response(
            VinculoImagemConteudoSerializer(vinculos, many=True).data
        )

    def post(self, request, conteudo_id, versao_id):
        from rest_framework.exceptions import NotFound
        from apps.site_institucional.services import _validar_usuario

        entrada = VincularImagemConteudoInputSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)

        try:
            _validar_usuario(
                request.user,
                modelo="conteudoinstitucional",
                operacao="change",
            )
        except DjangoPermissionDenied as exc:
            raise PermissionDenied(str(exc))
        except DjangoValidationError as exc:
            _converter_erro_dominio(exc)

        pertence = VersaoConteudoInstitucional.objects.filter(
            pk=versao_id,
            conteudo_id=conteudo_id,
        ).exists()

        if not pertence:
            raise NotFound("Versão de conteúdo não encontrada.")

        try:
            vinculo = image_services.vincular_imagem_a_versao_conteudo(
                versao_conteudo_id=versao_id,
                versao_imagem_id=entrada.validated_data["versao_imagem_id"],
                usuario=request.user,
                campo=entrada.validated_data["campo"],
                posicao=entrada.validated_data["posicao"],
            )
        except DjangoPermissionDenied as exc:
            raise PermissionDenied(str(exc))
        except DjangoValidationError as exc:
            _converter_erro_dominio(exc)

        return Response(
            VinculoImagemConteudoSerializer(vinculo).data,
            status=status.HTTP_201_CREATED,
        )
