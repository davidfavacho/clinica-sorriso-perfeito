from django.db import transaction
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.generics import get_object_or_404

from apps.solicitacoes.models import SolicitacaoAgendamento
from apps.solicitacoes.permissions import (
    PermissaoSolicitacao,
    PermissaoConfirmarSolicitacao,
)
from apps.solicitacoes.serializers import (
    SolicitacaoPublicaSerializer,
    SolicitacaoInternaSerializer,
    AtualizacaoStatusSerializer,
    ConfirmacaoSolicitacaoSerializer,
)
from apps.solicitacoes.throttles import SolicitacaoAnonimaThrottle
from apps.usuarios.access import usuario_tem_permissao_individual
from apps.pacientes.models import Paciente
from apps.agenda.models import Consulta, HistoricoConsulta
from apps.agenda.serializers import ConsultaSerializer


@method_decorator(csrf_protect, name="dispatch")
class SolicitacaoListCreateView(APIView):
    permission_classes = [PermissaoSolicitacao]
    throttle_classes = [SolicitacaoAnonimaThrottle]

    def get(self, request):
        solicitacoes = SolicitacaoAgendamento.objects.all()
        serializer = SolicitacaoInternaSerializer(
            solicitacoes,
            many=True,
        )
        return Response(serializer.data)

    def post(self, request):
        serializer = SolicitacaoPublicaSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        solicitacao = serializer.save()

        return Response(
            {
                "detail": (
                    "Solicitação recebida. A clínica entrará em contato "
                    "para confirmar a disponibilidade."
                ),
                "solicitacao_id": solicitacao.pk,
            },
            status=status.HTTP_201_CREATED,
        )


@method_decorator(csrf_protect, name="dispatch")
class SolicitacaoStatusView(APIView):
    permission_classes = [PermissaoSolicitacao]

    def patch(self, request, pk):
        solicitacao = get_object_or_404(
            SolicitacaoAgendamento,
            pk=pk,
        )
        serializer = AtualizacaoStatusSerializer(
            solicitacao,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response(
            SolicitacaoInternaSerializer(solicitacao).data,
            status=status.HTTP_200_OK,
        )


@method_decorator(csrf_protect, name="dispatch")
class ConfirmarSolicitacaoView(APIView):
    permission_classes = [PermissaoConfirmarSolicitacao]

    def post(self, request, pk):
        dados = ConfirmacaoSolicitacaoSerializer(data=request.data)
        dados.is_valid(raise_exception=True)
        valores = dados.validated_data

        paciente_existente = valores.get("paciente")
        criar_paciente = valores.get("criar_paciente", False)

        if paciente_existente:
            operacao_paciente = "view"
        elif criar_paciente:
            operacao_paciente = "add"
        else:
            return Response(
                {"paciente_id": "Selecione um paciente ou escolha criar um novo."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        pode_operar_paciente = usuario_tem_permissao_individual(
            usuario=request.user,
            app_label="pacientes",
            modelo="paciente",
            operacao=operacao_paciente,
        )

        if not pode_operar_paciente:
            return Response(
                {"detail": "Você não possui permissão para essa operação de pacientes."},
                status=status.HTTP_403_FORBIDDEN,
            )

        with transaction.atomic():
            solicitacao = get_object_or_404(
                SolicitacaoAgendamento.objects.select_for_update(),
                pk=pk,
            )

            if solicitacao.consulta_id or solicitacao.status == "CONFIRMADA":
                return Response(
                    {"detail": "Esta solicitação já possui uma consulta confirmada."},
                    status=status.HTTP_409_CONFLICT,
                )

            if solicitacao.status not in {"PENDENTE", "EM_CONTATO"}:
                return Response(
                    {"detail": "Somente solicitações pendentes ou em contato podem ser confirmadas."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if paciente_existente:
                paciente = paciente_existente
            else:
                paciente = Paciente.objects.create(
                    nome_completo=solicitacao.nome_completo,
                    telefone=solicitacao.telefone,
                    email=solicitacao.email,
                    ativo=True,
                )

            dados_consulta = {
                "paciente": paciente.pk,
                "profissional": valores["profissional"].pk,
                "data": valores["data"],
                "horario_inicio": valores["horario_inicio"],
                "horario_fim": valores["horario_fim"],
                "procedimento": valores["procedimento"],
                "observacoes": valores.get("observacoes", ""),
            }

            consulta_serializer = ConsultaSerializer(
                data=dados_consulta,
                context={"request": request},
            )
            consulta_serializer.is_valid(raise_exception=True)
            consulta = consulta_serializer.save()

            valores_novos = {
                "paciente": consulta.paciente_id,
                "profissional": consulta.profissional_id,
                "data": consulta.data.isoformat(),
                "horario_inicio": consulta.horario_inicio.isoformat(),
                "horario_fim": consulta.horario_fim.isoformat(),
                "procedimento": consulta.procedimento,
                "observacoes": consulta.observacoes,
                "status": consulta.status,
            }

            HistoricoConsulta.objects.create(
                consulta=consulta,
                usuario=request.user,
                acao="CRIACAO",
                campos_alterados=list(valores_novos.keys()),
                valores_anteriores={},
                valores_novos=valores_novos,
            )

            solicitacao.consulta = consulta
            solicitacao.status = "CONFIRMADA"
            solicitacao.save(
                update_fields=["consulta", "status", "atualizado_em"]
            )

        return Response(
            {
                "detail": "Solicitação confirmada e consulta criada com sucesso.",
                "consulta_id": consulta.pk,
                "solicitacao": SolicitacaoInternaSerializer(solicitacao).data,
            },
            status=status.HTTP_201_CREATED,
        )
