from rest_framework import serializers

from .models import HistoricoPermissaoUsuario


class AlteracaoPermissaoSerializer(serializers.Serializer):
    permission_id = serializers.IntegerField(min_value=1)

    acao = serializers.ChoiceField(
        choices=[
            ("conceder", "Conceder"),
            ("revogar", "Revogar"),
        ]
    )


class PermissaoIndividualSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    app_label = serializers.CharField()
    model = serializers.CharField()
    codename = serializers.CharField()
    nome = serializers.CharField()
    concedida = serializers.BooleanField()
    especial = serializers.BooleanField()
    concedivel = serializers.BooleanField()


class HistoricoPermissaoSerializer(serializers.ModelSerializer):
    permissao = serializers.SerializerMethodField()
    alterado_por = serializers.SerializerMethodField()
    usuario_afetado = serializers.SerializerMethodField()

    class Meta:
        model = HistoricoPermissaoUsuario
        fields = [
            "id",
            "usuario_afetado",
            "permissao",
            "alterado_por",
            "permissao_anterior",
            "permissao_nova",
            "criado_em",
        ]
        read_only_fields = fields

    def get_permissao(self, obj):
        return {
            "id": obj.permissao_id,
            "nome": obj.permissao.name,
            "codename": obj.permissao.codename,
            "app_label": obj.permissao.content_type.app_label,
            "model": obj.permissao.content_type.model,
        }

    def get_alterado_por(self, obj):
        if obj.alterado_por_id is None:
            return None

        return {
            "id": obj.alterado_por_id,
            "email": obj.alterado_por.email,
            "nome": (
                obj.alterado_por.get_full_name()
                or obj.alterado_por.email
            ),
        }

    def get_usuario_afetado(self, obj):
        return {
            "id": obj.usuario_afetado_id,
            "email": obj.usuario_afetado.email,
            "nome": (
                obj.usuario_afetado.get_full_name()
                or obj.usuario_afetado.email
            ),
        }
