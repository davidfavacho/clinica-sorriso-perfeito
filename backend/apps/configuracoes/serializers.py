from rest_framework import serializers

from apps.configuracoes.models import (
    ConfiguracaoClinica,
    HistoricoConfiguracaoClinica,
)


class ConfiguracaoClinicaSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConfiguracaoClinica
        fields = [
            "id",
            "chave",
            "dados",
            "revisao",
            "criado_por",
            "atualizado_por",
            "criado_em",
            "atualizado_em",
        ]
        read_only_fields = fields


class HistoricoConfiguracaoClinicaSerializer(serializers.ModelSerializer):
    class Meta:
        model = HistoricoConfiguracaoClinica
        fields = [
            "id",
            "usuario",
            "tipo_evento",
            "motivo",
            "revisao_anterior",
            "revisao_nova",
            "campos_alterados",
            "dados_anteriores",
            "dados_novos",
            "criado_em",
        ]
        read_only_fields = fields


class AlterarConfiguracaoInputSerializer(serializers.Serializer):
    dados = serializers.JSONField()
    motivo = serializers.CharField(
        max_length=500,
        allow_blank=False,
        trim_whitespace=True,
    )

    def validate_dados(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError(
                "As configurações devem ser um objeto JSON."
            )
        return value


class RestaurarConfiguracaoInputSerializer(serializers.Serializer):
    historico_id = serializers.IntegerField(min_value=1)
    motivo = serializers.CharField(
        max_length=500,
        allow_blank=False,
        trim_whitespace=True,
    )


class LimiteHistoricoInputSerializer(serializers.Serializer):
    limite = serializers.IntegerField(
        min_value=1,
        max_value=200,
        default=50,
    )
