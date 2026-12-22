from django.db import transaction
from apps.notificacoes.services import agendar_notificacao_apos_commit
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework import status

from apps.agenda.models import (
    Consulta,
    CancelamentoConsulta,
    HistoricoConsulta,
)
from apps.agenda.serializers import (
    ConsultaSerializer,
    ProfissionalAgendaSerializer,
)
from apps.profissionais.models import Profissional
from apps.agenda.permissions import (
    PermissaoAgenda,
    PermissaoProfissionaisAgenda,
)


class ConsultaViewSet(viewsets.ModelViewSet):

    serializer_class = ConsultaSerializer
    permission_classes = [PermissaoAgenda]

    @action(
        detail=False,
        methods=["get"],
        url_path="profissionais",
        permission_classes=[PermissaoProfissionaisAgenda],
    )
    def profissionais(self, request):
        queryset = Profissional.objects.filter(
            ativo=True
        ).order_by("nome_completo")

        if request.user.tipo == "DENTISTA":
            queryset = queryset.filter(usuario=request.user)

        serializer = ProfissionalAgendaSerializer(
            queryset,
            many=True,
        )
        return Response(serializer.data)

    def get_queryset(self):

        user = self.request.user

        queryset = Consulta.objects.select_related(
            "paciente",
            "profissional",
            "profissional__usuario"
        )

        # O perfil DENTISTA mantém o próprio escopo,
        # inclusive quando a conta também é superusuária.
        if user.tipo == "DENTISTA":
            return queryset.filter(
                profissional__usuario=user,
                profissional__ativo=True,
            )

        if user.is_superuser or user.tipo == "ADMIN":
            return queryset

        return queryset

    @staticmethod
    def snapshot(consulta):

        return {
            "paciente": consulta.paciente_id,
            "profissional": consulta.profissional_id,
            "data": consulta.data.isoformat(),
            "horario_inicio": consulta.horario_inicio.isoformat(),
            "horario_fim": consulta.horario_fim.isoformat(),
            "procedimento": consulta.procedimento,
            "observacoes": consulta.observacoes,
            "status": consulta.status,
        }

    def perform_create(self, serializer):

        with transaction.atomic():

            consulta = serializer.save()
            valores_novos = self.snapshot(consulta)

            HistoricoConsulta.objects.create(
                consulta=consulta,
                usuario=self.request.user,
                acao="CRIACAO",
                campos_alterados=list(valores_novos.keys()),
                valores_anteriores={},
                valores_novos=valores_novos,
            )

            agendar_notificacao_apos_commit(
                tipo="AGENDAMENTO",
                titulo="Novo agendamento",
                mensagem=(
                    f"Uma nova consulta foi agendada para "
                    f"{consulta.data.strftime('%d/%m/%Y')} "
                    f"às {consulta.horario_inicio.strftime('%H:%M')}."
                ),
                chave_unica=f"AGENDAMENTO:CONSULTA:{consulta.pk}",
                referencia_tipo="Consulta",
                referencia_id=consulta.pk,
            )

    def perform_update(self, serializer):

        with transaction.atomic():

            consulta = Consulta.objects.select_for_update().get(
                pk=serializer.instance.pk
            )

            serializer.instance = consulta

            valores_anteriores = self.snapshot(consulta)

            consulta = serializer.save()

            valores_novos = self.snapshot(consulta)

            campos_alterados = [
                campo
                for campo in valores_novos
                if valores_anteriores[campo] != valores_novos[campo]
            ]

            if campos_alterados:

                HistoricoConsulta.objects.create(
                    consulta=consulta,
                    usuario=self.request.user,
                    acao="ALTERACAO",
                    campos_alterados=campos_alterados,
                    valores_anteriores={
                        campo: valores_anteriores[campo]
                        for campo in campos_alterados
                    },
                    valores_novos={
                        campo: valores_novos[campo]
                        for campo in campos_alterados
                    },
                )

    def destroy(self, request, *args, **kwargs):

        motivo = request.data.get("motivo", "")

        if not isinstance(motivo, str) or not motivo.strip():
            return Response(
                {"motivo": "Informe o motivo do cancelamento."},
                status=status.HTTP_400_BAD_REQUEST
            )

        with transaction.atomic():

            consulta = self.get_object()

            consulta = Consulta.objects.select_for_update().get(
                pk=consulta.pk
            )

            status_permitidos = ["AGENDADA", "CONFIRMADA"]

            if consulta.status not in status_permitidos:
                return Response(
                    {
                        "detail": (
                            "Não é possível cancelar uma consulta "
                            "com o status atual."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            valores_anteriores = self.snapshot(consulta)

            cancelamento = CancelamentoConsulta.objects.create(
                consulta=consulta,
                responsavel=request.user,
                motivo=motivo.strip()
            )

            consulta.status = "CANCELADA"
            consulta.save(update_fields=["status", "atualizado_em"])

            valores_novos = self.snapshot(consulta)

            HistoricoConsulta.objects.create(
                consulta=consulta,
                usuario=request.user,
                acao="ALTERACAO",
                campos_alterados=["status"],
                valores_anteriores={
                    "status": valores_anteriores["status"]
                },
                valores_novos={
                    "status": valores_novos["status"]
                },
            )

            agendar_notificacao_apos_commit(
                tipo="CANCELAMENTO",
                titulo="Consulta cancelada",
                mensagem="Uma consulta agendada foi cancelada.",
                chave_unica=f"CANCELAMENTO:CONSULTA:{cancelamento.pk}",
                referencia_tipo="CancelamentoConsulta",
                referencia_id=cancelamento.pk,
            )

        return Response(
            {
                "detail": "Consulta cancelada com sucesso.",
                "cancelamento_id": cancelamento.id
            },
            status=status.HTTP_200_OK
        )
