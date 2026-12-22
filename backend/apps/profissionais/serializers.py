from django.db import transaction
from rest_framework import serializers

from .models import Profissional, DisponibilidadeProfissional
from apps.usuarios.access import usuario_tem_permissao_individual


class DisponibilidadeProfissionalSerializer(serializers.ModelSerializer):

    dia_semana_display = serializers.CharField(
        source="get_dia_semana_display",
        read_only=True
    )

    class Meta:
        model = DisponibilidadeProfissional
        fields = [
            "id",
            "dia_semana",
            "dia_semana_display",
            "horario_inicio",
            "horario_fim",
            "ativo",
        ]
        read_only_fields = ["id", "dia_semana_display"]

    def validate(self, attrs):
        inicio = attrs.get(
            "horario_inicio",
            getattr(self.instance, "horario_inicio", None)
        )
        fim = attrs.get(
            "horario_fim",
            getattr(self.instance, "horario_fim", None)
        )

        if inicio and fim and fim <= inicio:
            raise serializers.ValidationError({
                "horario_fim": "O término deve ser posterior ao início."
            })

        return attrs


class ProfissionalSerializer(serializers.ModelSerializer):

    usuario = serializers.PrimaryKeyRelatedField(read_only=True)

    usuario_email = serializers.EmailField(
        source="usuario.email",
        read_only=True,
        allow_null=True
    )

    especialidade_display = serializers.CharField(
        source="get_especialidade_display",
        read_only=True
    )

    disponibilidades = DisponibilidadeProfissionalSerializer(
        many=True,
        required=False
    )

    class Meta:
        model = Profissional
        fields = [
            "id",
            "usuario",
            "usuario_email",
            "nome_completo",
            "cpf",
            "data_nascimento",
            "sexo",
            "cro",
            "cro_uf",
            "especialidade",
            "especialidade_display",
            "telefone",
            "email",
            "cep",
            "cidade",
            "estado",
            "bairro",
            "endereco",
            "numero",
            "complemento",
            "observacoes",
            "disponibilidades",
            "ativo",
            "criado_em",
            "atualizado_em",
        ]
        read_only_fields = [
            "id",
            "criado_em",
            "atualizado_em",
            "especialidade_display",
            "usuario_email",
        ]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")

        pode_visualizar = (
            request is not None
            and usuario_tem_permissao_individual(
                request.user,
                "profissionais",
                "disponibilidadeprofissional",
                "view",
            )
        )

        if not pode_visualizar:
            data.pop("disponibilidades", None)

        return data

    def validate_disponibilidades(self, disponibilidades):
        dias = [item["dia_semana"] for item in disponibilidades]

        if len(dias) != len(set(dias)):
            raise serializers.ValidationError(
                "Não é permitido cadastrar o mesmo dia mais de uma vez."
            )

        return disponibilidades

    @transaction.atomic
    def create(self, validated_data):
        disponibilidades = validated_data.pop("disponibilidades", [])

        profissional = Profissional.objects.create(**validated_data)

        for disponibilidade in disponibilidades:
            DisponibilidadeProfissional.objects.create(
                profissional=profissional,
                **disponibilidade
            )

        return profissional

    @transaction.atomic
    def update(self, instance, validated_data):
        disponibilidades = validated_data.pop(
            "disponibilidades",
            None
        )

        for campo, valor in validated_data.items():
            setattr(instance, campo, valor)

        instance.save()

        if disponibilidades is not None:
            instance.disponibilidades.all().delete()

            for disponibilidade in disponibilidades:
                DisponibilidadeProfissional.objects.create(
                    profissional=instance,
                    **disponibilidade
                )

        return instance

class ProfissionalResumoSerializer(serializers.ModelSerializer):
    """
    Dados necessários à consulta e às telas de listagem.
    Não expõe documentos, nascimento ou endereço.
    """

    especialidade_display = serializers.CharField(
        source="get_especialidade_display",
        read_only=True
    )

    class Meta:
        model = Profissional
        fields = [
            "id",
            "nome_completo",
            "email",
            "telefone",
            "cro",
            "cro_uf",
            "especialidade",
            "especialidade_display",
            "ativo",
        ]
        read_only_fields = fields



class ProfissionalResumoComDisponibilidadeSerializer(
    ProfissionalResumoSerializer
):
    """
    Detalhe cadastral resumido com disponibilidades.
    Não expõe documentos, nascimento ou endereço.
    """

    disponibilidades = DisponibilidadeProfissionalSerializer(
        many=True,
        read_only=True,
    )

    class Meta(ProfissionalResumoSerializer.Meta):
        fields = ProfissionalResumoSerializer.Meta.fields + [
            "disponibilidades",
        ]
