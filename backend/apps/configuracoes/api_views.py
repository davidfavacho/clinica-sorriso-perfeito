from django.core.exceptions import (
    PermissionDenied as DjangoPermissionDenied,
    ValidationError as DjangoValidationError,
)

from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.configuracoes import services
from apps.configuracoes.serializers import (
    ConfiguracaoClinicaSerializer,
    HistoricoConfiguracaoClinicaSerializer,
    AlterarConfiguracaoInputSerializer,
    RestaurarConfiguracaoInputSerializer,
    LimiteHistoricoInputSerializer,
)


def executar_servico(funcao, **kwargs):
    """Converte exceções dos serviços em respostas HTTP do DRF."""
    try:
        return funcao(**kwargs)

    except DjangoPermissionDenied as exc:
        raise PermissionDenied(str(exc))

    except DjangoValidationError as exc:
        mensagens = (
            getattr(exc, "message_dict", None)
            or exc.messages
        )
        raise ValidationError(mensagens)


class ConfiguracaoClinicaAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        configuracao = executar_servico(
            services.obter_configuracao,
            usuario=request.user,
        )

        return Response({
            "configuracao": (
                ConfiguracaoClinicaSerializer(configuracao).data
                if configuracao is not None
                else None
            )
        })

    def put(self, request):
        entrada = AlterarConfiguracaoInputSerializer(
            data=request.data
        )
        entrada.is_valid(raise_exception=True)

        configuracao = executar_servico(
            services.alterar_configuracao,
            usuario=request.user,
            **entrada.validated_data,
        )

        return Response({
            "mensagem": "Configurações salvas com sucesso.",
            "configuracao": ConfiguracaoClinicaSerializer(
                configuracao
            ).data,
        })


class HistoricoConfiguracaoClinicaAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        entrada = LimiteHistoricoInputSerializer(
            data={"limite": request.query_params.get("limite", 50)}
        )
        entrada.is_valid(raise_exception=True)

        historico = executar_servico(
            services.obter_historico,
            usuario=request.user,
            limite=entrada.validated_data["limite"],
        )

        return Response({
            "resultados": HistoricoConfiguracaoClinicaSerializer(
                historico,
                many=True,
            ).data
        })


class RestaurarConfiguracaoClinicaAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        entrada = RestaurarConfiguracaoInputSerializer(
            data=request.data
        )
        entrada.is_valid(raise_exception=True)

        configuracao = executar_servico(
            services.restaurar_configuracao,
            usuario=request.user,
            **entrada.validated_data,
        )

        return Response({
            "mensagem": "Configurações restauradas com sucesso.",
            "configuracao": ConfiguracaoClinicaSerializer(
                configuracao
            ).data,
        })
