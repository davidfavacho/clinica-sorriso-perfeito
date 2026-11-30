from rest_framework import serializers

from .models import Paciente


class PacienteSerializer(serializers.ModelSerializer):

    class Meta:
        model = Paciente

        fields = [
            "id",
            "nome_completo",
            "cpf",
            "rg",
            "data_nascimento",
            "sexo",
            "estado_civil",
            "telefone",
            "whatsapp",
            "email",
            "preferencia_contato",
            "cep",
            "endereco",
            "numero",
            "complemento",
            "bairro",
            "cidade",
            "estado",
            "pais",
            "possui_responsavel",
            "responsavel_nome",
            "responsavel_cpf",
            "responsavel_telefone",
            "responsavel_parentesco",
            "observacoes",
            "ativo",
            "criado_em",
            "atualizado_em",
        ]

        read_only_fields = [
            "id",
            "criado_em",
            "atualizado_em",
        ]


class PacienteConsultaSerializer(serializers.ModelSerializer):

    class Meta:
        model = Paciente

        fields = [
            "id",
            "nome_completo",
            "data_nascimento",
            "telefone",
            "email",
        ]

        read_only_fields = fields
