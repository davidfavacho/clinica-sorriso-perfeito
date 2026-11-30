from rest_framework import viewsets

from .models import Paciente
from .serializers import (
    PacienteSerializer,
    PacienteConsultaSerializer,
)
from .permissions import PermissaoPaciente

from apps.profissionais.access import obter_profissional_ativo


class PacienteViewSet(viewsets.ModelViewSet):

    permission_classes = [PermissaoPaciente]

    def get_queryset(self):
        usuario = self.request.user

        if usuario.is_superuser:
            return Paciente.objects.all()

        if usuario.tipo == "DENTISTA":
            profissional = obter_profissional_ativo(usuario)

            if profissional is None:
                return Paciente.objects.none()

            return Paciente.objects.filter(
                ativo=True,
                consultas__profissional=profissional,
            ).distinct()

        return Paciente.objects.all()

    def get_serializer_class(self):
        usuario = self.request.user

        if usuario.is_superuser or usuario.tipo in ["ADMIN", "RECEP"]:
            return PacienteSerializer

        return PacienteConsultaSerializer

    def perform_destroy(self, instance):
        # Desativação lógica: preserva os dados e o histórico do paciente.
        instance.ativo = False
        instance.save(update_fields=["ativo"])
