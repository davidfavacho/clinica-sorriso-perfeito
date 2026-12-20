from rest_framework import mixins, viewsets
from rest_framework.exceptions import ValidationError
from django.utils.dateparse import parse_date

from apps.documentacao_clinica.models import ArquivoClinico
from apps.documentacao_clinica.permissions import PermissaoArquivoClinico
from apps.documentacao_clinica.serializers import ArquivoClinicoSerializer
from apps.prontuarios.access import (
    dentista_tem_vinculo_assistencial,
    filtrar_arquivos_com_vinculo,
)


class ArquivoClinicoViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = ArquivoClinicoSerializer
    permission_classes = [PermissaoArquivoClinico]

    def get_queryset(self):
        user = self.request.user

        queryset = ArquivoClinico.objects.select_related(
            "prontuario",
            "prontuario__paciente",
            "profissional",
            "enviado_por",
            "evolucao",
            "consulta",
        ).filter(
            status=ArquivoClinico.Status.ATIVO,
            excluido_em__isnull=True,
        )

        if user.tipo == "ADMIN":
            autorizado = queryset
        elif user.tipo == "DENTISTA":
            from apps.profissionais.access import obter_profissional_ativo

            profissional = obter_profissional_ativo(user)
            if not profissional:
                return queryset.none()

            autorizado = filtrar_arquivos_com_vinculo(
                queryset,
                profissional,
            )
        else:
            return queryset.none()

        params = self.request.query_params

        if "prontuario" in params:
            prontuario_id = params.get("prontuario", "")
            if not prontuario_id.isdigit():
                raise ValidationError({
                    "prontuario": "Informe um identificador de prontuário válido."
                })
            autorizado = autorizado.filter(prontuario_id=int(prontuario_id))

        if "categoria" in params:
            categoria = params.get("categoria", "")
            categorias_validas = {
                valor for valor, _rotulo in ArquivoClinico.Categoria.choices
            }
            if categoria not in categorias_validas:
                raise ValidationError({
                    "categoria": "Categoria de arquivo inválida."
                })
            autorizado = autorizado.filter(categoria=categoria)

        data_inicio = None
        data_fim = None

        if "data_inicio" in params:
            valor = params.get("data_inicio", "")
            try:
                data_inicio = parse_date(valor)
            except ValueError:
                data_inicio = None

            if data_inicio is None:
                raise ValidationError({
                    "data_inicio": "Informe uma data válida no formato AAAA-MM-DD."
                })
            autorizado = autorizado.filter(data_documento__gte=data_inicio)

        if "data_fim" in params:
            valor = params.get("data_fim", "")
            try:
                data_fim = parse_date(valor)
            except ValueError:
                data_fim = None

            if data_fim is None:
                raise ValidationError({
                    "data_fim": "Informe uma data válida no formato AAAA-MM-DD."
                })
            autorizado = autorizado.filter(data_documento__lte=data_fim)

        if data_inicio and data_fim and data_inicio > data_fim:
            raise ValidationError({
                "data_fim": "A data final não pode ser anterior à data inicial."
            })

        return autorizado


# Operações especiais separadas da listagem, que permanece somente leitura.
from django.core.exceptions import (
    PermissionDenied as DjangoPermissionDenied,
    ValidationError as DjangoValidationError,
)
from rest_framework import status
from rest_framework.exceptions import (
    NotFound,
    PermissionDenied,
    ValidationError as DRFValidationError,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.documentacao_clinica.models import HistoricoArquivoClinico
from apps.documentacao_clinica.permissions import (
    PermissaoOperacaoArquivoClinico,
)
from apps.documentacao_clinica.serializers import (
    HistoricoArquivoClinicoSerializer,
)
from apps.documentacao_clinica.services import (
    excluir_arquivo_clinico,
    restaurar_arquivo_clinico,
)
from apps.profissionais.access import obter_profissional_ativo


class BaseOperacaoArquivoClinicoAPIView(APIView):
    permission_classes = [
        IsAuthenticated,
        PermissaoOperacaoArquivoClinico,
    ]

    def obter_arquivo_autorizado(self, arquivo_id):
        arquivo = (
            ArquivoClinico.objects
            .select_related("prontuario", "prontuario__paciente")
            .filter(
                pk=arquivo_id,
                status__in=[
                    ArquivoClinico.Status.ATIVO,
                    ArquivoClinico.Status.EXCLUIDO,
                ],
            )
            .first()
        )

        if not arquivo:
            raise NotFound("Arquivo clínico não encontrado.")

        user = self.request.user

        if user.tipo == "ADMIN":
            return arquivo

        profissional = obter_profissional_ativo(user)

        if not profissional:
            raise NotFound("Arquivo clínico não encontrado.")

        possui_vinculo = dentista_tem_vinculo_assistencial(
            prontuario_id=arquivo.prontuario_id,
            profissional=profissional,
        )

        if not possui_vinculo:
            raise NotFound("Arquivo clínico não encontrado.")

        return arquivo

    @staticmethod
    def validar_descricao(request):
        descricao = request.data.get("descricao", "")

        if descricao is None:
            descricao = ""

        if not isinstance(descricao, str):
            raise DRFValidationError({
                "descricao": "A descrição deve ser um texto."
            })

        if len(descricao) > 2000:
            raise DRFValidationError({
                "descricao": "A descrição deve ter no máximo 2000 caracteres."
            })

        return descricao




class ArquivoClinicoExcluidosAPIView(APIView):
    """
    Lista somente arquivos logicamente excluídos.
    A permissão de restauração é exigida também para superusuários.
    """

    permission_classes = [
        IsAuthenticated,
        PermissaoOperacaoArquivoClinico,
    ]
    operacao_permissao = "restaurar"

    def get(self, request):
        user = request.user

        queryset = ArquivoClinico.objects.select_related(
            "prontuario",
            "prontuario__paciente",
            "profissional",
            "enviado_por",
            "evolucao",
            "consulta",
        ).filter(
            status=ArquivoClinico.Status.EXCLUIDO,
            excluido_em__isnull=False,
        )

        if user.tipo == "ADMIN":
            autorizado = queryset
        elif user.tipo == "DENTISTA":
            profissional = obter_profissional_ativo(user)

            if not profissional:
                autorizado = queryset.none()
            else:
                autorizado = filtrar_arquivos_com_vinculo(
                    queryset,
                    profissional,
                )
        else:
            autorizado = queryset.none()

        params = request.query_params

        if "prontuario" in params:
            valor = params.get("prontuario", "")
            if not valor.isdigit():
                raise DRFValidationError({
                    "prontuario": (
                        "Informe um identificador de prontuário válido."
                    )
                })
            autorizado = autorizado.filter(prontuario_id=int(valor))

        if "categoria" in params:
            categoria = params.get("categoria", "")
            categorias_validas = {
                valor for valor, _rotulo in ArquivoClinico.Categoria.choices
            }
            if categoria not in categorias_validas:
                raise DRFValidationError({
                    "categoria": "Categoria de arquivo inválida."
                })
            autorizado = autorizado.filter(categoria=categoria)

        data_inicio = None
        data_fim = None

        if "data_inicio" in params:
            try:
                data_inicio = parse_date(params.get("data_inicio", ""))
            except (TypeError, ValueError):
                data_inicio = None

            if data_inicio is None:
                raise DRFValidationError({
                    "data_inicio": (
                        "Informe uma data válida no formato AAAA-MM-DD."
                    )
                })

            autorizado = autorizado.filter(
                data_documento__gte=data_inicio
            )

        if "data_fim" in params:
            try:
                data_fim = parse_date(params.get("data_fim", ""))
            except (TypeError, ValueError):
                data_fim = None

            if data_fim is None:
                raise DRFValidationError({
                    "data_fim": (
                        "Informe uma data válida no formato AAAA-MM-DD."
                    )
                })

            autorizado = autorizado.filter(
                data_documento__lte=data_fim
            )

        if data_inicio and data_fim and data_inicio > data_fim:
            raise DRFValidationError({
                "data_fim": (
                    "A data final não pode ser anterior à data inicial."
                )
            })

        serializer = ArquivoClinicoSerializer(
            autorizado.order_by("-excluido_em", "-id"),
            many=True,
        )
        return Response(serializer.data)


class ArquivoClinicoHistoricoAPIView(BaseOperacaoArquivoClinicoAPIView):
    operacao_permissao = "visualizar_historico"

    def get(self, request, arquivo_id):
        arquivo = self.obter_arquivo_autorizado(arquivo_id)

        historico = (
            HistoricoArquivoClinico.objects
            .filter(arquivo=arquivo)
            .order_by("-criado_em", "-id")
        )

        serializer = HistoricoArquivoClinicoSerializer(
            historico,
            many=True,
        )

        return Response(serializer.data)


class ArquivoClinicoExcluirAPIView(BaseOperacaoArquivoClinicoAPIView):
    operacao_permissao = "excluir"

    def post(self, request, arquivo_id):
        self.obter_arquivo_autorizado(arquivo_id)
        descricao = self.validar_descricao(request)

        try:
            arquivo = excluir_arquivo_clinico(
                arquivo_id=arquivo_id,
                usuario=request.user,
                descricao=descricao,
            )
        except DjangoPermissionDenied as exc:
            raise PermissionDenied(str(exc))
        except DjangoValidationError as exc:
            raise DRFValidationError(
                getattr(exc, "message_dict", None) or exc.messages
            )

        return Response(
            {
                "id": arquivo.pk,
                "status": arquivo.status,
                "excluido_em": arquivo.excluido_em,
                "mensagem": "Arquivo excluído logicamente.",
            },
            status=status.HTTP_200_OK,
        )


class ArquivoClinicoRestaurarAPIView(BaseOperacaoArquivoClinicoAPIView):
    operacao_permissao = "restaurar"

    def post(self, request, arquivo_id):
        self.obter_arquivo_autorizado(arquivo_id)
        descricao = self.validar_descricao(request)

        try:
            arquivo = restaurar_arquivo_clinico(
                arquivo_id=arquivo_id,
                usuario=request.user,
                descricao=descricao,
            )
        except DjangoPermissionDenied as exc:
            raise PermissionDenied(str(exc))
        except DjangoValidationError as exc:
            raise DRFValidationError(
                getattr(exc, "message_dict", None) or exc.messages
            )

        return Response(
            {
                "id": arquivo.pk,
                "status": arquivo.status,
                "excluido_em": arquivo.excluido_em,
                "mensagem": "Arquivo restaurado.",
            },
            status=status.HTTP_200_OK,
        )
