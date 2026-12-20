import hashlib
import logging
import os
import re
import uuid
import warnings

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from PIL import Image
from pypdf import PdfReader

from apps.agenda.models import Consulta
from apps.documentacao_clinica.models import (
    ArquivoClinico,
    HistoricoArquivoClinico,
)
from apps.documentacao_clinica.permissions import (
    PermissaoOperacaoArquivoClinico,
)
from apps.documentacao_clinica.serializers import ArquivoClinicoSerializer
from apps.documentacao_clinica import storage
from apps.documentacao_clinica.services import registrar_historico
from apps.profissionais.access import obter_profissional_ativo
from apps.profissionais.models import Profissional
from apps.prontuarios.access import (
    dentista_tem_vinculo_assistencial,
    evolucoes_validas_do_profissional,
)
from apps.prontuarios.models import EvolucaoClinica, Prontuario


logger = logging.getLogger(__name__)

LIMITE_ARQUIVO = 50 * 1024 * 1024

FORMATOS_IMAGEM = {
    "JPEG": ("image/jpeg", ".jpg"),
    "PNG": ("image/png", ".png"),
    "WEBP": ("image/webp", ".webp"),
    "TIFF": ("image/tiff", ".tiff"),
}


def _inteiro_obrigatorio(valor, campo):
    try:
        numero = int(valor)
        if numero <= 0:
            raise ValueError
        return numero
    except (TypeError, ValueError):
        raise ValidationError({
            campo: "Informe um identificador válido."
        })


def _nome_seguro(nome):
    nome = str(nome or "").replace("\\", "/").rsplit("/", 1)[-1]
    nome = "".join(
        caractere for caractere in nome
        if ord(caractere) >= 32 and ord(caractere) != 127
    ).strip()
    return (nome or "arquivo")[:255]


def _validar_e_identificar_arquivo(arquivo):
    if not arquivo:
        raise ValidationError({
            "arquivo": "Selecione um arquivo para enviar."
        })

    if arquivo.size <= 0:
        raise ValidationError({
            "arquivo": "O arquivo está vazio."
        })

    if arquivo.size > LIMITE_ARQUIVO:
        raise ValidationError({
            "arquivo": "O tamanho máximo permitido é 50 MB."
        })

    arquivo.seek(0)
    assinatura = arquivo.read(8)
    arquivo.seek(0)

    if assinatura.startswith(b"%PDF-"):
        try:
            arquivo.seek(0)
            leitor = PdfReader(arquivo, strict=True)

            if leitor.is_encrypted:
                raise ValueError("PDF protegido por senha.")

            paginas = leitor.pages

            if len(paginas) == 0:
                raise ValueError("PDF sem páginas.")

            for pagina in paginas:
                pagina.get_contents()

        except Exception:
            raise ValidationError({
                "arquivo": "O PDF está inválido, corrompido, protegido por senha ou sem páginas."
            })
        finally:
            arquivo.seek(0)

        return "application/pdf", ".pdf"

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            imagem = Image.open(arquivo)
            formato = imagem.format
            imagem.verify()
    except Exception:
        raise ValidationError({
            "arquivo": "O conteúdo não é uma imagem válida ou PDF aceito."
        })
    finally:
        arquivo.seek(0)

    if formato not in FORMATOS_IMAGEM:
        raise ValidationError({
            "arquivo": "Formato não permitido. Use JPEG, PNG, WEBP, TIFF ou PDF."
        })

    return FORMATOS_IMAGEM[formato]


def _calcular_hash_e_validar_tamanho(arquivo):
    sha256 = hashlib.sha256()
    total = 0

    arquivo.seek(0)

    for bloco in arquivo.chunks():
        total += len(bloco)

        if total > LIMITE_ARQUIVO:
            raise ValidationError({
                "arquivo": "O tamanho máximo permitido é 50 MB."
            })

        sha256.update(bloco)

    arquivo.seek(0)

    if total == 0:
        raise ValidationError({"arquivo": "O arquivo está vazio."})

    return total, sha256.hexdigest()


class ArquivoClinicoUploadAPIView(APIView):
    """
    Recebe arquivos clínicos e grava o binário no armazenamento privado.
    A autorização é individual e exige a permissão add_arquivoclinico.
    """

    permission_classes = [
        IsAuthenticated,
        PermissaoOperacaoArquivoClinico,
    ]
    parser_classes = [MultiPartParser, FormParser]
    operacao_permissao = "add"

    def post(self, request):
        usuario = request.user

        arquivo_enviado = request.FILES.get("arquivo")
        mime_type, extensao = _validar_e_identificar_arquivo(
            arquivo_enviado
        )

        prontuario_id = _inteiro_obrigatorio(
            request.data.get("prontuario"),
            "prontuario",
        )

        try:
            prontuario = Prontuario.objects.select_related(
                "paciente"
            ).get(pk=prontuario_id)
        except Prontuario.DoesNotExist:
            raise NotFound("Prontuário não encontrado.")

        if usuario.tipo == "DENTISTA":
            profissional = obter_profissional_ativo(usuario)

            if not profissional:
                raise NotFound("Cadastro profissional ativo não encontrado.")

            possui_vinculo = dentista_tem_vinculo_assistencial(
                prontuario_id=prontuario.pk,
                profissional=profissional,
            )

            if not possui_vinculo:
                raise NotFound("Prontuário não encontrado.")

        else:
            profissional_id = _inteiro_obrigatorio(
                request.data.get("profissional"),
                "profissional",
            )

            try:
                profissional = Profissional.objects.get(
                    pk=profissional_id,
                    ativo=True,
                )
            except Profissional.DoesNotExist:
                raise ValidationError({
                    "profissional": "Profissional ativo não encontrado."
                })

        categoria = request.data.get("categoria", "")
        categorias_validas = {
            valor for valor, _rotulo in ArquivoClinico.Categoria.choices
        }

        if categoria not in categorias_validas:
            raise ValidationError({
                "categoria": "Informe uma categoria válida."
            })

        consulta = None
        consulta_id = request.data.get("consulta")

        if consulta_id not in (None, ""):
            consulta_id = _inteiro_obrigatorio(
                consulta_id, "consulta"
            )
            try:
                consulta = Consulta.objects.get(pk=consulta_id)
            except Consulta.DoesNotExist:
                raise ValidationError({
                    "consulta": "Consulta não encontrada."
                })

        evolucao = None
        evolucao_id = request.data.get("evolucao")

        if evolucao_id not in (None, ""):
            evolucao_id = _inteiro_obrigatorio(
                evolucao_id, "evolucao"
            )
            try:
                evolucao = EvolucaoClinica.objects.get(pk=evolucao_id)
            except EvolucaoClinica.DoesNotExist:
                raise ValidationError({
                    "evolucao": "Evolução clínica não encontrada."
                })

        if usuario.tipo == "DENTISTA":
            if not evolucao:
                raise ValidationError({
                    "evolucao": (
                        "É obrigatório vincular o arquivo a uma evolução "
                        "clínica válida."
                    )
                })

            if (
                evolucao.prontuario_id != prontuario.pk
                or evolucao.profissional_id != profissional.pk
            ):
                raise ValidationError({
                    "evolucao": (
                        "A evolução deve pertencer ao prontuário "
                        "e ao dentista autenticado."
                    )
                })

            if (
                not isinstance(evolucao.evolucao, str)
                or not evolucao.evolucao.strip()
            ):
                raise ValidationError({
                    "evolucao": "A evolução clínica não possui conteúdo válido."
                })

            evolucao_valida = (
                evolucoes_validas_do_profissional(profissional)
                .filter(pk=evolucao.pk)
                .exists()
            )

            if not evolucao_valida:
                raise ValidationError({
                    "evolucao": (
                        "A evolução não atende aos critérios de vínculo "
                        "assistencial para envio de documentos."
                    )
                })

            if evolucao.consulta_id:
                if consulta and consulta.pk != evolucao.consulta_id:
                    raise ValidationError({
                        "consulta": (
                            "A consulta informada deve ser a mesma "
                            "vinculada à evolução clínica."
                        )
                    })

                consulta = evolucao.consulta
            elif consulta:
                raise ValidationError({
                    "consulta": (
                        "Uma evolução sem consulta não pode ser vinculada "
                        "a outra consulta no arquivo."
                    )
                })

        descricao = request.data.get("descricao", "") or ""
        dente_regiao = request.data.get("dente_regiao", "") or ""

        if not isinstance(descricao, str) or len(descricao) > 2000:
            raise ValidationError({
                "descricao": "A descrição deve ter no máximo 2000 caracteres."
            })

        if not isinstance(dente_regiao, str) or len(dente_regiao) > 30:
            raise ValidationError({
                "dente_regiao": "Informe até 30 caracteres."
            })

        data_documento = request.data.get("data_documento")

        if data_documento in (None, ""):
            from django.utils import timezone
            data_documento = timezone.localdate()
        else:
            try:
                data_documento = serializers.DateField().to_internal_value(
                    data_documento
                )
            except serializers.ValidationError:
                raise ValidationError({
                    "data_documento": "Informe uma data válida (AAAA-MM-DD)."
                })

        tamanho, checksum = _calcular_hash_e_validar_tamanho(
            arquivo_enviado
        )

        nome_original = _nome_seguro(arquivo_enviado.name)
        storage_key = f"{uuid.uuid4().hex}{extensao}"

        objeto = ArquivoClinico(
            prontuario=prontuario,
            evolucao=evolucao,
            consulta=consulta,
            profissional=profissional,
            enviado_por=usuario,
            categoria=categoria,
            data_documento=data_documento,
            dente_regiao=dente_regiao,
            descricao=descricao,
            nome_original=nome_original,
            storage_key=storage_key,
            mime_type=mime_type,
            tamanho_bytes=tamanho,
            checksum_sha256=checksum,
            status=ArquivoClinico.Status.ATIVO,
        )

        try:
            objeto.full_clean()
        except DjangoValidationError as exc:
            raise ValidationError(
                getattr(exc, "message_dict", None) or exc.messages
            )

        if consulta and (
            consulta.paciente_id != prontuario.paciente_id
            or consulta.profissional_id != profissional.pk
        ):
            raise ValidationError({
                "consulta": "A consulta deve pertencer ao paciente e profissional informados."
            })

        if evolucao and (
            evolucao.prontuario_id != prontuario.pk
            or evolucao.profissional_id != profissional.pk
        ):
            raise ValidationError({
                "evolucao": "A evolução deve pertencer ao prontuário e profissional informados."
            })

        # O binário é enviado antes da transação do banco.
        try:
            storage.salvar_arquivo(
                storage_key,
                arquivo_enviado,
                content_type=mime_type,
            )

        except storage.ErroUploadArmazenamentoClinico as exc:
            if exc.objeto_pode_existir:
                try:
                    storage.excluir_arquivo_fisico(storage_key)
                except Exception:
                    logger.exception(
                        "Falha ao compensar upload remoto ambíguo: %s",
                        storage_key,
                    )
            else:
                logger.exception(
                    "Upload clínico falhou sem possibilidade de objeto remoto; "
                    "nenhuma exclusão compensatória foi tentada: %s",
                    storage_key,
                )
            raise

        except Exception:
            logger.exception(
                "Falha antes da confirmação do upload clínico: %s",
                storage_key,
            )
            raise

        # O upload foi confirmado. Se o banco ou o histórico falhar,
        # removemos o objeto criado, sem mascarar a exceção original.
        try:
            with transaction.atomic():
                objeto.save()

                registrar_historico(
                    arquivo=objeto,
                    usuario=usuario,
                    tipo_evento=HistoricoArquivoClinico.TipoEvento.CADASTRO,
                    descricao="Arquivo clínico cadastrado por envio.",
                    dados={
                        "nome_original": nome_original,
                        "mime_type": mime_type,
                        "tamanho_bytes": tamanho,
                    },
                )

                registrar_historico(
                    arquivo=objeto,
                    usuario=usuario,
                    tipo_evento=HistoricoArquivoClinico.TipoEvento.ATIVACAO,
                    descricao="Arquivo clínico ativado após validação.",
                    dados={"status": ArquivoClinico.Status.ATIVO},
                )

        except Exception:
            try:
                storage.excluir_arquivo_fisico(storage_key)
            except Exception:
                logger.exception(
                    "Falha ao compensar arquivo após erro no banco: %s",
                    storage_key,
                )
            raise

        serializer = ArquivoClinicoSerializer(objeto)

        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED,
        )
