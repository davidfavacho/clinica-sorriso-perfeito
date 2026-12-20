from rest_framework import viewsets, mixins
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied

from apps.profissionais.access import obter_profissional_ativo
from apps.agenda.models import Consulta
from apps.prontuarios.access import filtrar_prontuarios_com_vinculo

from apps.prontuarios.models import (
    Prontuario,
    EvolucaoClinica
)

from apps.prontuarios.serializers import (
    ProntuarioSerializer,
    EvolucaoClinicaSerializer
)

from apps.prontuarios.permissions import (
    PermissaoProntuario,
    PermissaoEvolucaoClinica
)


class ProntuarioViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet
):

    serializer_class = ProntuarioSerializer
    permission_classes = [PermissaoProntuario]

    def perform_create(self, serializer):
        profissional = obter_profissional_ativo(self.request.user)

        if not profissional:
            raise PermissionDenied(
                "É necessário possuir cadastro profissional ativo."
            )

        paciente = serializer.validated_data["paciente"]

        possui_consulta_de_outro_profissional = (
            paciente.consultas.filter(
                profissional__ativo=True,
            )
            .exclude(profissional=profissional)
            .exists()
        )

        if possui_consulta_de_outro_profissional:
            raise PermissionDenied(
                "Não é possível criar prontuário para paciente vinculado "
                "a outro profissional."
            )

        serializer.save()

    @action(
        detail=False,
        methods=["get"],
        url_path="disponiveis-para-evolucao",
    )
    def disponiveis_para_evolucao(self, request):
        """
        Lista somente prontuários identificados por consultas concluídas
        do dentista autenticado. Não expõe dados clínicos do prontuário.
        """
        if request.user.tipo != "DENTISTA":
            return Response([])

        profissional = obter_profissional_ativo(request.user)

        if not profissional:
            raise PermissionDenied(
                "É necessário possuir cadastro profissional ativo."
            )

        consultas = (
            Consulta.objects.filter(
                profissional=profissional,
                profissional__ativo=True,
                status="CONCLUIDA",
                paciente__prontuario__isnull=False,
            )
            .select_related("paciente", "paciente__prontuario")
            .order_by("-data", "-horario_inicio", "-id")
        )

        resultado = [
            {
                "prontuario": consulta.paciente.prontuario.id,
                "paciente": consulta.paciente_id,
                "paciente_nome": consulta.paciente.nome_completo,
                "consulta": consulta.id,
                "data": consulta.data.isoformat(),
                "horario_inicio": consulta.horario_inicio.isoformat(),
                "horario_fim": consulta.horario_fim.isoformat(),
                "procedimento": consulta.procedimento,
            }
            for consulta in consultas
        ]

        return Response(resultado)

    def get_queryset(self):
        user = self.request.user

        queryset = Prontuario.objects.select_related("paciente")

        if user.tipo == "ADMIN":
            return queryset

        if user.tipo == "DENTISTA":
            profissional = obter_profissional_ativo(user)
            if not profissional:
                return queryset.none()

            return filtrar_prontuarios_com_vinculo(
                queryset,
                profissional,
            )

        return queryset.none()


class EvolucaoClinicaViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet
):

    serializer_class = EvolucaoClinicaSerializer
    permission_classes = [PermissaoEvolucaoClinica]

    def perform_create(self, serializer):
        profissional = obter_profissional_ativo(self.request.user)

        if not profissional:
            raise PermissionDenied(
                "É necessário possuir cadastro profissional ativo."
            )

        serializer.save(
            profissional=profissional,
            registrado_por=self.request.user,
        )

    def get_queryset(self):
        user = self.request.user

        queryset = EvolucaoClinica.objects.select_related(
            "prontuario",
            "prontuario__paciente",
            "profissional",
            "consulta",
            "registrado_por"
        )

        if user.tipo == "ADMIN":
            return queryset

        if user.tipo == "DENTISTA":
            return queryset.filter(
                profissional__usuario=user,
                profissional__ativo=True,
            )

        return queryset.none()
