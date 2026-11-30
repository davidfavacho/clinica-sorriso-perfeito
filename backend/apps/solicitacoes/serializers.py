from django.utils import timezone
from rest_framework import serializers

from apps.solicitacoes.models import SolicitacaoAgendamento
from apps.pacientes.models import Paciente
from apps.profissionais.models import Profissional


class SolicitacaoPublicaSerializer(serializers.ModelSerializer):
    class Meta:
        model = SolicitacaoAgendamento
        fields = [
            "nome_completo",
            "email",
            "telefone",
            "tratamento",
            "data_desejada",
            "horario_desejado",
            "observacoes",
            "consentimento",
        ]

    def validate_data_desejada(self, value):
        if value < timezone.localdate():
            raise serializers.ValidationError(
                "A data desejada não pode estar no passado."
            )
        return value

    def validate_consentimento(self, value):
        if value is not True:
            raise serializers.ValidationError(
                "É necessário aceitar a política de privacidade."
            )
        return value


class SolicitacaoInternaSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(
        source="get_status_display",
        read_only=True,
    )

    class Meta:
        model = SolicitacaoAgendamento
        fields = [
            "id",
            "nome_completo",
            "email",
            "telefone",
            "tratamento",
            "data_desejada",
            "horario_desejado",
            "observacoes",
            "consentimento",
            "status",
            "status_display",
            "consulta",
            "criado_em",
            "atualizado_em",
        ]
        read_only_fields = fields


class ConfirmacaoSolicitacaoSerializer(serializers.Serializer):
    paciente_id = serializers.PrimaryKeyRelatedField(
        source="paciente",
        queryset=Paciente.objects.filter(ativo=True),
        required=False,
    )
    criar_paciente = serializers.BooleanField(
        required=False,
        default=False,
    )
    profissional = serializers.PrimaryKeyRelatedField(
        queryset=Profissional.objects.filter(ativo=True),
    )
    data = serializers.DateField()
    horario_inicio = serializers.TimeField()
    horario_fim = serializers.TimeField()
    procedimento = serializers.CharField(max_length=150)
    observacoes = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
    )

    def validate(self, attrs):
        paciente = attrs.get("paciente")
        criar_paciente = attrs.get("criar_paciente", False)

        if bool(paciente) == criar_paciente:
            raise serializers.ValidationError({
                "paciente_id": (
                    "Selecione um paciente existente ou escolha "
                    "a criação de um novo paciente."
                )
            })

        if attrs["horario_fim"] <= attrs["horario_inicio"]:
            raise serializers.ValidationError({
                "horario_fim": (
                    "O horário de término deve ser posterior ao início."
                )
            })

        return attrs


class AtualizacaoStatusSerializer(serializers.ModelSerializer):
    TRANSICOES = {
        "PENDENTE": {"EM_CONTATO", "RECUSADA"},
        "EM_CONTATO": {"RECUSADA"},
        "CONFIRMADA": set(),
        "RECUSADA": set(),
    }

    class Meta:
        model = SolicitacaoAgendamento
        fields = ["status"]

    def validate_status(self, value):
        atual = self.instance.status
        permitidos = self.TRANSICOES.get(atual, set())

        if value not in permitidos:
            raise serializers.ValidationError(
                f"Não é permitido alterar o status de {atual} para {value}."
            )
        return value
