
from rest_framework import serializers

from apps.odontograma.models import (
    Odontograma,
    Dente,
    FaceDentaria,
    RegistroOdontologico,
    ProcedimentoOdontologico,
    HistoricoProcedimentoOdontologico,
    HistoricoOdontograma,
)


class FaceDentariaSerializer(serializers.ModelSerializer):

    nome_display = serializers.CharField(
        source="get_nome_display",
        read_only=True
    )

    class Meta:
        model = FaceDentaria
        fields = [
            "id",
            "dente",
            "nome",
            "nome_display",
        ]
        read_only_fields = fields


class DenteSerializer(serializers.ModelSerializer):

    faces = FaceDentariaSerializer(
        many=True,
        read_only=True
    )

    denticao_display = serializers.CharField(
        source="get_denticao_display",
        read_only=True
    )

    class Meta:
        model = Dente
        fields = [
            "id",
            "codigo_fdi",
            "nome",
            "denticao",
            "denticao_display",
            "posicao",
            "ativo",
            "faces",
        ]
        read_only_fields = fields


class OdontogramaSerializer(serializers.ModelSerializer):

    paciente_nome = serializers.CharField(
        source="prontuario.paciente.nome_completo",
        read_only=True
    )

    class Meta:
        model = Odontograma
        fields = [
            "id",
            "prontuario",
            "paciente_nome",
            "observacoes",
            "criado_em",
            "atualizado_em",
        ]

        read_only_fields = [
            "id",
            "criado_em",
            "atualizado_em",
        ]

    def validate(self, attrs):

        if self.instance and "prontuario" in attrs:

            novo_prontuario = attrs["prontuario"]

            if novo_prontuario.pk != self.instance.prontuario_id:
                raise serializers.ValidationError({
                    "prontuario": (
                        "Não é permitido transferir um odontograma "
                        "para outro prontuário."
                    )
                })

        return attrs


class RegistroOdontologicoSerializer(serializers.ModelSerializer):

    dente_codigo = serializers.CharField(
        source="dente.codigo_fdi",
        read_only=True
    )

    face_nome = serializers.CharField(
        source="face.get_nome_display",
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

    tipo_display = serializers.CharField(
        source="get_tipo_display",
        read_only=True
    )

    status_display = serializers.CharField(
        source="get_status_display",
        read_only=True
    )

    class Meta:
        model = RegistroOdontologico

        fields = [
            "id",
            "odontograma",
            "dente",
            "dente_codigo",
            "face",
            "face_nome",
            "profissional",
            "profissional_nome",
            "registrado_por",
            "registrado_por_email",
            "tipo",
            "tipo_display",
            "descricao",
            "status",
            "status_display",
            "registrado_em",
        ]

        read_only_fields = [
            "id",
            "profissional",
            "registrado_por",
            "registrado_por_email",
            "registrado_em",
        ]

    def validate(self, attrs):

        odontograma = attrs.get(
            "odontograma",
            getattr(self.instance, "odontograma", None)
        )

        dente = attrs.get(
            "dente",
            getattr(self.instance, "dente", None)
        )

        face = attrs.get(
            "face",
            getattr(self.instance, "face", None)
        )

        profissional = attrs.get(
            "profissional",
            getattr(self.instance, "profissional", None)
        )

        if dente and not dente.ativo:
            raise serializers.ValidationError({
                "dente": "O dente selecionado não está ativo."
            })

        if face and dente and face.dente_id != dente.id:
            raise serializers.ValidationError({
                "face": "A face selecionada não pertence ao dente informado."
            })

        if odontograma and dente and not dente.ativo:
            raise serializers.ValidationError({
                "dente": "Não é possível registrar em um dente inativo."
            })

        if profissional and not profissional.ativo:
            raise serializers.ValidationError({
                "profissional": "O profissional informado está inativo."
            })

        if self.instance:
            raise serializers.ValidationError(
                "Registros clínicos não podem ser editados. "
                "Crie um novo registro para documentar uma alteração."
            )

        return attrs


class HistoricoProcedimentoOdontologicoSerializer(
    serializers.ModelSerializer
):

    profissional_nome = serializers.CharField(
        source="profissional.nome_completo",
        read_only=True
    )

    registrado_por_email = serializers.EmailField(
        source="registrado_por.email",
        read_only=True,
        allow_null=True
    )

    status_anterior_display = serializers.CharField(
        source="get_status_anterior_display",
        read_only=True
    )

    status_novo_display = serializers.CharField(
        source="get_status_novo_display",
        read_only=True
    )

    class Meta:
        model = HistoricoProcedimentoOdontologico

        fields = [
            "id",
            "procedimento",
            "status_anterior",
            "status_anterior_display",
            "status_novo",
            "status_novo_display",
            "profissional",
            "profissional_nome",
            "registrado_por",
            "registrado_por_email",
            "observacao",
            "registrado_em",
        ]

        read_only_fields = fields


class ProcedimentoOdontologicoSerializer(serializers.ModelSerializer):

    dente_codigo = serializers.CharField(
        source="dente.codigo_fdi",
        read_only=True
    )

    profissional_nome = serializers.CharField(
        source="profissional.nome_completo",
        read_only=True
    )

    status_display = serializers.CharField(
        source="get_status_display",
        read_only=True
    )

    registrado_por_email = serializers.EmailField(
        source="registrado_por.email",
        read_only=True,
        allow_null=True
    )

    historico = HistoricoProcedimentoOdontologicoSerializer(
        many=True,
        read_only=True
    )

    class Meta:
        model = ProcedimentoOdontologico

        fields = [
            "id",
            "odontograma",
            "dente",
            "dente_codigo",
            "profissional",
            "profissional_nome",
            "registrado_por",
            "registrado_por_email",
            "descricao",
            "observacoes",
            "status",
            "status_display",
            "realizado_em",
            "criado_em",
            "atualizado_em",
            "historico",
        ]

        read_only_fields = [
            "id",
            "profissional",
            "registrado_por",
            "status",
            "realizado_em",
            "criado_em",
            "atualizado_em",
            "historico",
        ]

    def validate(self, attrs):

        dente = attrs.get(
            "dente",
            getattr(self.instance, "dente", None)
        )

        profissional = attrs.get(
            "profissional",
            getattr(self.instance, "profissional", None)
        )

        if dente and not dente.ativo:
            raise serializers.ValidationError({
                "dente": "O dente selecionado não está ativo."
            })

        if profissional and not profissional.ativo:
            raise serializers.ValidationError({
                "profissional": "O profissional informado está inativo."
            })

        if self.instance:
            raise serializers.ValidationError(
                "Os dados do procedimento não podem ser alterados "
                "diretamente. Utilize a operação de mudança de status."
            )

        return attrs



class HistoricoOdontogramaSerializer(serializers.ModelSerializer):

    profissional_nome = serializers.CharField(
        source="profissional.nome_completo",
        read_only=True,
        allow_null=True
    )

    usuario_email = serializers.EmailField(
        source="usuario.email",
        read_only=True
    )

    acao_display = serializers.CharField(
        source="get_acao_display",
        read_only=True
    )

    class Meta:
        model = HistoricoOdontograma

        fields = [
            "id",
            "odontograma",
            "profissional",
            "profissional_nome",
            "usuario",
            "usuario_email",
            "observacoes_anteriores",
            "observacoes_novas",
            "acao",
            "acao_display",
            "registrado_em",
        ]

        read_only_fields = fields
