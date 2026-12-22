from django.core.exceptions import PermissionDenied as DjangoPermissionDenied

from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.notificacoes import services
from apps.notificacoes.serializers import NotificacaoSerializer


def executar_servico(funcao, **kwargs):
    try:
        return funcao(**kwargs)
    except DjangoPermissionDenied as exc:
        raise PermissionDenied(str(exc))


class ListaNotificacoesAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        notificacoes = executar_servico(
            services.listar_notificacoes_usuario,
            usuario=request.user,
        )

        return Response({
            "resultados": NotificacaoSerializer(
                notificacoes,
                many=True,
            ).data,
        })


class ContagemNotificacoesNaoLidasAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        quantidade = executar_servico(
            services.contar_notificacoes_nao_lidas,
            usuario=request.user,
        )

        return Response({
            "nao_lidas": quantidade,
        })


class MarcarNotificacaoLidaAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, notificacao_id):
        notificacao = executar_servico(
            services.marcar_notificacao_lida,
            usuario=request.user,
            notificacao_id=notificacao_id,
        )

        if notificacao is None:
            return Response(
                {"detail": "Notificação não encontrada."},
                status=404,
            )

        return Response({
            "mensagem": "Notificação marcada como lida.",
            "notificacao": NotificacaoSerializer(notificacao).data,
        })


class MarcarTodasNotificacoesLidasAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        quantidade = executar_servico(
            services.marcar_todas_notificacoes_lidas,
            usuario=request.user,
        )

        return Response({
            "mensagem": "Notificações marcadas como lidas.",
            "quantidade": quantidade,
        })
