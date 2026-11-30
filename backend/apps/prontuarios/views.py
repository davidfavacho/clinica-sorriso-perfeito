from rest_framework import viewsets, mixins
from rest_framework.exceptions import PermissionDenied

from apps.profissionais.access import obter_profissional_ativo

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

        possui_consulta = paciente.consultas.filter(
            profissional=profissional,
            profissional__ativo=True,
        ).exists()

        if not possui_consulta:
            raise PermissionDenied(
                "Só é possível criar prontuário para paciente com consulta "
                "vinculada ao dentista autenticado."
            )

        serializer.save()

    def get_queryset(self):
        user = self.request.user

        queryset = Prontuario.objects.select_related("paciente")

        if user.tipo == "ADMIN":
            return queryset

        if user.tipo == "DENTISTA":
            return queryset.filter(
                paciente__consultas__profissional__usuario=user,
                paciente__consultas__profissional__ativo=True,
            ).distinct()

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
