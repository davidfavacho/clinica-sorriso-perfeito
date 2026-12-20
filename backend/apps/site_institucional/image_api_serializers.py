from rest_framework import serializers

from apps.site_institucional.models import (
    ImagemInstitucional,
    VersaoImagemInstitucional,
    VinculoImagemConteudo,
)


class VersaoImagemBibliotecaSerializer(serializers.ModelSerializer):
    criado_por_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = VersaoImagemInstitucional
        fields = (
            "id",
            "numero",
            "nome_arquivo",
            "mime_type",
            "tamanho_bytes",
            "largura",
            "altura",
            "criado_por_id",
            "criado_em",
        )
        read_only_fields = fields


class ImagemBibliotecaSerializer(serializers.ModelSerializer):
    versao_atual = VersaoImagemBibliotecaSerializer(read_only=True)
    criado_por_id = serializers.IntegerField(read_only=True)
    atualizado_por_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = ImagemInstitucional
        fields = (
            "id",
            "titulo",
            "descricao",
            "status",
            "versao_atual",
            "criado_por_id",
            "atualizado_por_id",
            "criado_em",
            "atualizado_em",
        )
        read_only_fields = fields


class UploadImagemInputSerializer(serializers.Serializer):
    titulo = serializers.CharField(max_length=180)
    descricao = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=10000,
    )
    arquivo = serializers.FileField(
        allow_empty_file=False,
        use_url=False,
    )

    def validate_titulo(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError(
                "Informe o título da imagem."
            )
        return value

    def validate_arquivo(self, arquivo):
        from django.conf import settings

        limite = settings.INSTITUTIONAL_IMAGE_MAX_BYTES

        if arquivo.size <= 0:
            raise serializers.ValidationError(
                "O arquivo enviado está vazio."
            )

        if arquivo.size > limite:
            raise serializers.ValidationError(
                "O arquivo excede o limite configurado."
            )

        return arquivo


class SubstituirImagemInputSerializer(serializers.Serializer):
    arquivo = serializers.FileField(
        allow_empty_file=False,
        use_url=False,
    )

    def validate_arquivo(self, arquivo):
        from django.conf import settings

        limite = settings.INSTITUTIONAL_IMAGE_MAX_BYTES

        if arquivo.size <= 0:
            raise serializers.ValidationError(
                "O arquivo enviado está vazio."
            )

        if arquivo.size > limite:
            raise serializers.ValidationError(
                "O arquivo excede o limite configurado."
            )

        return arquivo


class HistoricoImagemBibliotecaSerializer(serializers.ModelSerializer):
    versao = VersaoImagemBibliotecaSerializer(read_only=True)
    usuario_id = serializers.IntegerField(read_only=True)
    dados_anteriores = serializers.SerializerMethodField()
    dados_novos = serializers.SerializerMethodField()

    CAMPOS_SNAPSHOT_SEGUROS = (
        "id",
        "titulo",
        "descricao",
        "status",
        "versao_atual",
        "nome_arquivo",
        "mime_type",
        "tamanho_bytes",
        "largura",
        "altura",
    )

    @classmethod
    def _snapshot_seguro(cls, dados):
        if not isinstance(dados, dict):
            return None

        return {
            campo: dados[campo]
            for campo in cls.CAMPOS_SNAPSHOT_SEGUROS
            if campo in dados
        }

    def get_dados_anteriores(self, obj):
        return self._snapshot_seguro(obj.dados_anteriores)

    def get_dados_novos(self, obj):
        return self._snapshot_seguro(obj.dados_novos)

    class Meta:
        from apps.site_institucional.models import HistoricoImagemInstitucional

        model = HistoricoImagemInstitucional
        fields = (
            "id",
            "versao",
            "usuario_id",
            "tipo_evento",
            "descricao",
            "dados_anteriores",
            "dados_novos",
            "criado_em",
        )
        read_only_fields = fields


class VincularImagemConteudoInputSerializer(serializers.Serializer):
    versao_imagem_id = serializers.IntegerField(min_value=1)
    campo = serializers.CharField(max_length=100, trim_whitespace=True)
    posicao = serializers.IntegerField(min_value=0, required=False, default=0)


class VinculoImagemConteudoSerializer(serializers.ModelSerializer):
    imagem_id = serializers.UUIDField(
        source="versao_imagem.imagem_id",
        read_only=True,
    )
    imagem_titulo = serializers.CharField(
        source="versao_imagem.imagem.titulo",
        read_only=True,
    )
    imagem_status = serializers.CharField(
        source="versao_imagem.imagem.status",
        read_only=True,
    )
    versao_imagem = VersaoImagemBibliotecaSerializer(read_only=True)

    class Meta:
        model = VinculoImagemConteudo
        fields = (
            "id",
            "campo",
            "posicao",
            "criado_em",
            "imagem_id",
            "imagem_titulo",
            "imagem_status",
            "versao_imagem",
        )
        read_only_fields = fields
