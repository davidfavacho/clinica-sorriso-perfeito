from rest_framework import serializers

from apps.documentacao_clinica.models import ArquivoClinico


class ArquivoClinicoSerializer(serializers.ModelSerializer):
    paciente_nome = serializers.CharField(
        source="prontuario.paciente.nome_completo",
        read_only=True,
    )
    categoria_display = serializers.CharField(
        source="get_categoria_display",
        read_only=True,
    )
    profissional_nome = serializers.CharField(
        source="profissional.nome_completo",
        read_only=True,
    )
    evolucao_id = serializers.IntegerField(read_only=True)
    consulta_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = ArquivoClinico
        fields = [
            "id",
            "prontuario",
            "paciente_nome",
            "evolucao_id",
            "consulta_id",
            "profissional",
            "profissional_nome",
            "categoria",
            "categoria_display",
            "data_documento",
            "dente_regiao",
            "descricao",
            "nome_original",
            "mime_type",
            "tamanho_bytes",
            "status",
            "criado_em",
            "atualizado_em",
        ]
        read_only_fields = fields


class HistoricoArquivoClinicoSerializer(serializers.ModelSerializer):
    class Meta:
        from apps.documentacao_clinica.models import HistoricoArquivoClinico

        model = HistoricoArquivoClinico
        fields = [
            "id",
            "usuario",
            "tipo_evento",
            "descricao",
            "dados",
            "criado_em",
        ]
        read_only_fields = fields
