from rest_framework import viewsets

from .models import Paciente
from .serializers import (
    PacienteSerializer,
    PacienteConsultaSerializer,
)
from .permissions import PermissaoPaciente

from apps.profissionais.access import obter_profissional_ativo
from apps.prontuarios.access import (
    evolucoes_validas_do_profissional,
)


class PacienteViewSet(viewsets.ModelViewSet):

    permission_classes = [PermissaoPaciente]

    def get_queryset(self):
        usuario = self.request.user

        # A restrição clínica prevalece inclusive para superusuários.
        if usuario.tipo == "DENTISTA":
            profissional = obter_profissional_ativo(usuario)

            if profissional is None:
                return Paciente.objects.none()

            pacientes_validos = (
                evolucoes_validas_do_profissional(profissional)
                .values_list("prontuario__paciente_id", flat=True)
            )

            return Paciente.objects.filter(
                ativo=True,
                id__in=pacientes_validos,
            ).distinct()

        if usuario.is_superuser:
            return Paciente.objects.all()

        return Paciente.objects.all()

    def get_serializer_class(self):
        usuario = self.request.user

        if usuario.tipo == "DENTISTA":
            return PacienteConsultaSerializer

        if usuario.is_superuser or usuario.tipo in ["ADMIN", "RECEP"]:
            return PacienteSerializer

        return PacienteConsultaSerializer

    def perform_destroy(self, instance):
        # Desativação lógica: preserva dados e histórico.
        instance.ativo = False
        instance.save(update_fields=["ativo"])
