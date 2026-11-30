
from rest_framework import serializers

from apps.profissionais.access import obter_profissional_ativo

from apps.prontuarios.models import (
    Prontuario,
    EvolucaoClinica
)


class ProntuarioSerializer(serializers.ModelSerializer):

    paciente_nome = serializers.CharField(
        source="paciente.nome_completo",
        read_only=True
    )

    class Meta:

        model = Prontuario

        fields = [
            "id",
            "paciente",
            "paciente_nome",
            "anamnese",
            "historico_medico",
            "alergias",
            "medicamentos_em_uso",
            "observacoes_clinicas",
            "criado_em",
            "atualizado_em",
        ]

        read_only_fields = [
            "id",
            "criado_em",
            "atualizado_em",
        ]

    def validate(self, attrs):

        paciente = attrs.get(
            "paciente",
            self.instance.paciente if self.instance else None
        )

        if self.instance and "paciente" in attrs:

            novo_paciente = attrs["paciente"]

            if novo_paciente.pk != self.instance.paciente_id:

                raise serializers.ValidationError({
                    "paciente": (
                        "Não é permitido transferir um prontuário "
                        "já existente para outro paciente."
                    )
                })

        if not self.instance and paciente:
            if Prontuario.objects.filter(paciente=paciente).exists():
                raise serializers.ValidationError({
                    "paciente": (
                        "Este paciente já possui um prontuário cadastrado."
                    )
                })

        return attrs


class EvolucaoClinicaSerializer(serializers.ModelSerializer):

    paciente_nome = serializers.CharField(
        source="prontuario.paciente.nome_completo",
        read_only=True
    )

    profissional_nome = serializers.CharField(
        source="profissional.nome_completo",
        read_only=True
    )

    registrado_por_email = serializers.EmailField(
        source="registrado_por.email",
        read_only=True,
        allow_null=True
    )

    class Meta:

        model = EvolucaoClinica

        fields = [
            "id",
            "prontuario",
            "paciente_nome",
            "consulta",
            "profissional",
            "profissional_nome",
            "registrado_por_email",
            "data_registro",
            "queixa_principal",
            "diagnostico",
            "procedimento_realizado",
            "evolucao",
            "prescricao_orientacoes",
            "observacoes",
        ]

        read_only_fields = [
            "id",
            "data_registro",
            "profissional",
        ]

    def validate(self, attrs):

        request = self.context.get("request")

        if not request or not request.user.is_authenticated:
            raise serializers.ValidationError(
                "É necessário estar autenticado para registrar uma evolução."
            )

        user = request.user

        if user.tipo != "DENTISTA":
            raise serializers.ValidationError(
                "Somente dentistas podem registrar evoluções clínicas."
            )

        profissional = obter_profissional_ativo(user)

        if not profissional:
            raise serializers.ValidationError({
                "profissional": (
                    "Seu cadastro profissional está inativo "
                    "ou não possui vínculo ativo."
                )
            })

        prontuario = attrs.get(
            "prontuario",
            getattr(self.instance, "prontuario", None)
        )

        consulta = attrs.get(
            "consulta",
            getattr(self.instance, "consulta", None)
        )

        if not prontuario:
            raise serializers.ValidationError({
                "prontuario": "Informe o prontuário do paciente."
            })

        possui_vinculo = prontuario.paciente.consultas.filter(
            profissional=profissional,
            profissional__ativo=True,
        ).exists()

        if not possui_vinculo:
            raise serializers.ValidationError({
                "prontuario": (
                    "Você não possui atendimento vinculado "
                    "a este paciente."
                )
            })

        if consulta and consulta.paciente_id != prontuario.paciente_id:
            raise serializers.ValidationError({
                "consulta": (
                    "A consulta não pertence ao paciente "
                    "deste prontuário."
                )
            })

        if consulta and consulta.profissional_id != profissional.id:
            raise serializers.ValidationError({
                "consulta": (
                    "A consulta não pertence ao dentista autenticado."
                )
            })

        attrs["profissional"] = profissional

        return attrs
