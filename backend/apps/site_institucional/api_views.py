from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError

from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from django.urls import reverse
from rest_framework.views import APIView

from apps.site_institucional.models import (
    ConteudoInstitucional,
    VersaoConteudoInstitucional,
    HistoricoConteudoInstitucional,
    VinculoImagemConteudo,
)
from apps.site_institucional.serializers import (
    ConteudoGestaoSerializer,
    ConteudoPublicoSerializer,
    HistoricoConteudoSerializer,
    VersaoConteudoSerializer,
)
from apps.site_institucional import services


class CriarConteudoInputSerializer(serializers.Serializer):
    tipo = serializers.ChoiceField(choices=ConteudoInstitucional.Tipo.choices)
    chave = serializers.SlugField(max_length=120)
    titulo = serializers.CharField(max_length=180)
    dados = serializers.JSONField()
    imagens = serializers.ListField(
        child=serializers.DictField(),
        required=False,
    )

    def validate_dados(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError(
                "Os dados devem ser um objeto JSON."
            )
        return value


class RascunhoInputSerializer(serializers.Serializer):
    dados = serializers.JSONField()
    imagens = serializers.ListField(
        child=serializers.DictField(),
        required=False,
    )
    titulo = serializers.CharField(
        max_length=180,
        required=False,
        allow_blank=False,
    )

    def validate_dados(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError(
                "Os dados devem ser um objeto JSON."
            )
        return value


class PublicarInputSerializer(serializers.Serializer):
    versao_id = serializers.IntegerField(min_value=1)


def executar_servico(funcao, **kwargs):
    """Converte exceções de domínio em respostas HTTP do DRF."""
    try:
        return funcao(**kwargs)
    except DjangoPermissionDenied as exc:
        raise PermissionDenied(str(exc))
    except DjangoValidationError as exc:
        mensagens = getattr(exc, "message_dict", None) or exc.messages
        texto = " ".join(str(item) for item in exc.messages)

        if (
            "Conteúdo institucional não encontrado." in texto
            or "A versão informada não pertence a este conteúdo." in texto
        ):
            raise NotFound(texto)

        raise ValidationError(mensagens)


class ConteudoGestaoListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        queryset = executar_servico(
            services.listar_conteudos_para_gestao,
            usuario=request.user,
            tipo=request.query_params.get("tipo"),
            status=request.query_params.get("status"),
        ).order_by("-atualizado_em", "-id")

        return Response(
            ConteudoGestaoSerializer(queryset, many=True).data
        )

    def post(self, request):
        entrada = CriarConteudoInputSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)

        conteudo = executar_servico(
            services.criar_conteudo,
            usuario=request.user,
            **entrada.validated_data,
        )

        return Response(
            ConteudoGestaoSerializer(conteudo).data,
            status=status.HTTP_201_CREATED,
        )


class ConteudoGestaoDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, conteudo_id):
        conteudo = executar_servico(
            services.obter_conteudo_para_gestao,
            conteudo_id=conteudo_id,
            usuario=request.user,
        )
        return Response(ConteudoGestaoSerializer(conteudo).data)


class ConteudoRascunhoAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, conteudo_id):
        entrada = RascunhoInputSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)

        versao = executar_servico(
            services.salvar_rascunho,
            conteudo_id=conteudo_id,
            usuario=request.user,
            **entrada.validated_data,
        )

        return Response(
            {
                "mensagem": "Nova versão de rascunho salva.",
                "versao": VersaoConteudoSerializer(versao).data,
            },
            status=status.HTTP_201_CREATED,
        )


class ConteudoPublicarAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, conteudo_id):
        entrada = PublicarInputSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)

        conteudo = executar_servico(
            services.publicar_versao,
            conteudo_id=conteudo_id,
            versao_id=entrada.validated_data["versao_id"],
            usuario=request.user,
        )

        return Response(ConteudoGestaoSerializer(conteudo).data)


class ConteudoDespublicarAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, conteudo_id):
        conteudo = executar_servico(
            services.despublicar_conteudo,
            conteudo_id=conteudo_id,
            usuario=request.user,
        )
        return Response(ConteudoGestaoSerializer(conteudo).data)


class ConteudoArquivarAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, conteudo_id):
        conteudo = executar_servico(
            services.arquivar_conteudo,
            conteudo_id=conteudo_id,
            usuario=request.user,
        )
        return Response(ConteudoGestaoSerializer(conteudo).data)


class ConteudoRestaurarAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, conteudo_id):
        conteudo = executar_servico(
            services.restaurar_conteudo,
            conteudo_id=conteudo_id,
            usuario=request.user,
        )
        return Response(ConteudoGestaoSerializer(conteudo).data)


class ConteudoRestaurarVersaoAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, conteudo_id, versao_id):
        versao = executar_servico(
            services.restaurar_versao_anterior,
            conteudo_id=conteudo_id,
            versao_id=versao_id,
            usuario=request.user,
        )

        return Response(
            VersaoConteudoSerializer(versao).data,
            status=status.HTTP_201_CREATED,
        )


class ConteudoHistoricoAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, conteudo_id):
        historico = executar_servico(
            services.obter_historico_conteudo,
            conteudo_id=conteudo_id,
            usuario=request.user,
        ).order_by("-criado_em", "-id")

        return Response(
            HistoricoConteudoSerializer(historico, many=True).data
        )


class ConteudoPreviewAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, conteudo_id):
        conteudo = executar_servico(
            services.obter_preview_conteudo,
            conteudo_id=conteudo_id,
            usuario=request.user,
        )

        rascunho = (
            VersaoConteudoInstitucional.objects
            .filter(
                conteudo=conteudo,
                status=VersaoConteudoInstitucional.Status.RASCUNHO,
            )
            .order_by("-numero")
            .first()
        )

        versao = rascunho or conteudo.versao_publicada

        if versao is None:
            raise NotFound("Não existe versão disponível para preview.")

        return Response({
            "conteudo_id": conteudo.pk,
            "tipo": conteudo.tipo,
            "chave": conteudo.chave,
            "status": conteudo.status,
            "versao_id": versao.pk,
            "numero_versao": versao.numero,
            "dados": versao.dados,
            "imagens": [
                {
                    "vinculo_id": vinculo.pk,
                    "campo": vinculo.campo,
                    "posicao": vinculo.posicao,
                    "versao_imagem_id": vinculo.versao_imagem_id,
                    "url": reverse(
                        "site-imagem-conteudo-preview-arquivo",
                        kwargs={
                            "conteudo_id": conteudo.pk,
                            "versao_id": versao.pk,
                            "vinculo_id": vinculo.pk,
                        },
                    ),
                }
                for vinculo in (
                    VinculoImagemConteudo.objects
                    .filter(versao_conteudo=versao)
                    .order_by("campo", "posicao", "pk")
                )
            ],
            "preview": True,
        })


class ConteudosPublicosAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        queryset = (
            ConteudoInstitucional.objects
            .filter(
                status=ConteudoInstitucional.Status.PUBLICADO,
                versao_publicada__isnull=False,
                versao_publicada__status=(
                    VersaoConteudoInstitucional.Status.PUBLICADA
                ),
            )
            .select_related("versao_publicada")
            .order_by("tipo", "id")
        )

        tipo = request.query_params.get("tipo")
        if tipo:
            tipos_validos = {
                valor for valor, _ in ConteudoInstitucional.Tipo.choices
            }
            if tipo not in tipos_validos:
                raise ValidationError({"tipo": "Tipo de conteúdo inválido."})
            queryset = queryset.filter(tipo=tipo)

        return Response(
            ConteudoPublicoSerializer(queryset, many=True).data
        )


class ConteudoPublicoDetailAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, chave):
        conteudo = (
            ConteudoInstitucional.objects
            .filter(
                chave=chave,
                status=ConteudoInstitucional.Status.PUBLICADO,
                versao_publicada__isnull=False,
                versao_publicada__status=(
                    VersaoConteudoInstitucional.Status.PUBLICADA
                ),
            )
            .select_related("versao_publicada")
            .first()
        )

        if conteudo is None:
            raise NotFound("Conteúdo público não encontrado.")

        return Response(ConteudoPublicoSerializer(conteudo).data)
