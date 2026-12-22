from rest_framework import serializers

from apps.notificacoes.models import Notificacao


class NotificacaoSerializer(serializers.ModelSerializer):

    tipo_display = serializers.CharField(
        source="get_tipo_display",
        read_only=True,
    )

    class Meta:
        model = Notificacao
        fields = [
            "id",
            "tipo",
            "tipo_display",
            "titulo",
            "mensagem",
            "referencia_tipo",
            "referencia_id",
            "lida",
            "lida_em",
            "criada_em",
        ]
        read_only_fields = fields
