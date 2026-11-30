from rest_framework import serializers

from .models import Colaborador


class ColaboradorSerializer(serializers.ModelSerializer):

    usuario = serializers.PrimaryKeyRelatedField(read_only=True)

    usuario_email = serializers.EmailField(
        source="usuario.email",
        read_only=True,
        allow_null=True
    )

    cargo_display = serializers.CharField(
        source="get_cargo_display",
        read_only=True
    )

    departamento_display = serializers.CharField(
        source="get_departamento_display",
        read_only=True
    )

    class Meta:
        model = Colaborador

        fields = [
            "id",
            "usuario",
            "usuario_email",
            "nome_completo",
            "cpf",
            "data_nascimento",
            "sexo",
            "cargo",
            "cargo_display",
            "departamento",
            "departamento_display",
            "data_contratacao",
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
            "ativo",
            "criado_em",
            "atualizado_em",
        ]

        read_only_fields = [
            "id",
            "criado_em",
            "atualizado_em",
            "usuario_email",
            "usuario",
            "cargo_display",
            "departamento_display",
        ]

    def validate_cpf(self, value):

        if not value:
            return None

        cpf = "".join(
            caractere for caractere in value
            if caractere.isdigit()
        )

        if len(cpf) != 11 or cpf == cpf[0] * 11:
            raise serializers.ValidationError("CPF inválido.")

        soma = sum(
            int(cpf[indice]) * (10 - indice)
            for indice in range(9)
        )

        digito = (soma * 10) % 11
        if digito == 10:
            digito = 0

        if digito != int(cpf[9]):
            raise serializers.ValidationError("CPF inválido.")

        soma = sum(
            int(cpf[indice]) * (11 - indice)
            for indice in range(10)
        )

        digito = (soma * 10) % 11
        if digito == 10:
            digito = 0

        if digito != int(cpf[10]):
            raise serializers.ValidationError("CPF inválido.")

        queryset = Colaborador.objects.filter(cpf=cpf)

        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)

        if queryset.exists():
            raise serializers.ValidationError(
                "Este CPF já está cadastrado."
            )

        return cpf
