from django.urls import reverse
from rest_framework import serializers

from apps.site_institucional.models import (
    ConteudoInstitucional,
    VersaoConteudoInstitucional,
    HistoricoConteudoInstitucional,
    VinculoImagemConteudo,
)


class VersaoConteudoSerializer(serializers.ModelSerializer):
    criado_por_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = VersaoConteudoInstitucional
        fields = (
            "id",
            "numero",
            "dados",
            "status",
            "criado_por_id",
            "criado_em",
            "publicado_em",
        )
        read_only_fields = fields


class HistoricoConteudoSerializer(serializers.ModelSerializer):
    usuario_id = serializers.IntegerField(read_only=True)
    usuario_email = serializers.EmailField(
        source="usuario.email",
        read_only=True,
        allow_null=True,
    )
    versao_numero = serializers.IntegerField(
        source="versao.numero",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = HistoricoConteudoInstitucional
        fields = (
            "id",
            "versao_id",
            "versao_numero",
            "usuario_id",
            "usuario_email",
            "tipo_evento",
            "descricao",
            "campos_alterados",
            "dados_anteriores",
            "dados_novos",
            "criado_em",
        )
        read_only_fields = fields


class ConteudoGestaoSerializer(serializers.ModelSerializer):
    versao_publicada = VersaoConteudoSerializer(read_only=True)
    versoes = VersaoConteudoSerializer(many=True, read_only=True)
    criado_por_id = serializers.IntegerField(read_only=True)
    atualizado_por_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = ConteudoInstitucional
        fields = (
            "id",
            "tipo",
            "chave",
            "titulo",
            "status",
            "versao_publicada",
            "versoes",
            "controle_versao",
            "criado_por_id",
            "atualizado_por_id",
            "criado_em",
            "atualizado_em",
            "publicado_em",
            "arquivado_em",
        )
        read_only_fields = fields


class ConteudoPublicoSerializer(serializers.ModelSerializer):
    dados = serializers.JSONField(
        source="versao_publicada.dados",
        read_only=True,
    )
    numero_versao = serializers.IntegerField(
        source="versao_publicada.numero",
        read_only=True,
    )
    imagens = serializers.SerializerMethodField()

    def get_imagens(self, obj):
        if not obj.versao_publicada_id:
            return []

        vinculos = (
            VinculoImagemConteudo.objects
            .filter(versao_conteudo_id=obj.versao_publicada_id)
            .select_related("versao_imagem")
            .order_by("campo", "posicao", "pk")
        )

        return [
            {
                "vinculo_id": vinculo.pk,
                "campo": vinculo.campo,
                "posicao": vinculo.posicao,
                "versao_imagem_id": vinculo.versao_imagem_id,
                "url": reverse(
                    "site-imagem-conteudo-publico-arquivo",
                    kwargs={"vinculo_id": vinculo.pk},
                ),
            }
            for vinculo in vinculos
        ]

    class Meta:
        model = ConteudoInstitucional
        fields = (
            "tipo",
            "chave",
            "titulo",
            "dados",
            "numero_versao",
            "publicado_em",
            "imagens",
        )
        read_only_fields = fields
