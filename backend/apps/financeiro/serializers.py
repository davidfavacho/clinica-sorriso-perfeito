
from decimal import Decimal

from django.db import transaction
from django.core.exceptions import ValidationError as DjangoValidationError

from rest_framework import serializers

from apps.financeiro.models import (
    Procedimento,
    ContaReceber,
    Pagamento,
    Parcela,
    AlocacaoPagamento,
    CancelamentoConta,
    EstornoPagamento,
    EstornoAlocacao,
    HistoricoFinanceiro,
)


class ProcedimentoSerializer(serializers.ModelSerializer):

    class Meta:
        model = Procedimento

        fields = [
            "id",
            "nome",
            "descricao",
            "valor",
            "duracao_minutos",
            "ativo",
            "criado_em",
            "atualizado_em",
        ]

        read_only_fields = [
            "id",
            "criado_em",
            "atualizado_em",
        ]


class ContaReceberSerializer(serializers.ModelSerializer):

    valor_liquido = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        read_only=True
    )

    class Meta:
        model = ContaReceber

        fields = [
            "id",
            "paciente",
            "consulta",
            "procedimento",
            "descricao",
            "valor_original",
            "desconto",
            "valor_liquido",
            "data_emissao",
            "data_vencimento",
            "status",
            "criado_em",
            "atualizado_em",
        ]

        read_only_fields = [
            "id",
            "valor_liquido",
            "data_emissao",
            "status",
            "criado_em",
            "atualizado_em",
        ]

    def validate(self, attrs):

        instance = self.instance

        paciente = attrs.get(
            "paciente",
            instance.paciente if instance else None
        )

        consulta = attrs.get(
            "consulta",
            instance.consulta if instance else None
        )

        valor_original = attrs.get(
            "valor_original",
            instance.valor_original if instance else None
        )

        desconto = attrs.get(
            "desconto",
            instance.desconto if instance else None
        )

        if (
            desconto is not None
            and valor_original is not None
            and desconto > valor_original
        ):
            raise serializers.ValidationError({
                "desconto": (
                    "O desconto não pode ser maior que "
                    "o valor original."
                )
            })

        if (
            consulta
            and paciente
            and consulta.paciente_id != paciente.id
        ):
            raise serializers.ValidationError({
                "consulta": (
                    "A consulta não pertence ao paciente informado."
                )
            })

        if instance and (
            instance.pagamentos.exists()
            or instance.parcelas.exists()
        ):

            campos_protegidos = [
                "paciente",
                "consulta",
                "procedimento",
                "descricao",
                "valor_original",
                "desconto",
                "data_vencimento",
            ]

            for campo in campos_protegidos:

                if campo not in attrs:
                    continue

                valor_atual = getattr(instance, campo)
                novo_valor = attrs[campo]

                if campo in [
                    "paciente",
                    "consulta",
                    "procedimento",
                ]:
                    valor_atual = (
                        getattr(instance, f"{campo}_id")
                    )

                    novo_valor = (
                        novo_valor.pk
                        if novo_valor is not None
                        else None
                    )

                if valor_atual != novo_valor:
                    raise serializers.ValidationError({
                        campo: (
                            "Este campo não pode ser alterado "
                            "porque a conta já possui movimentações "
                            "financeiras ou parcelas."
                        )
                    })

        return attrs

    @transaction.atomic
    def create(self, validated_data):

        request = self.context.get("request")

        if not request or not request.user.is_authenticated:
            raise serializers.ValidationError(
                "Usuário autenticado não identificado."
            )

        usuario = request.user

        conta = ContaReceber(**validated_data)

        try:
            conta.full_clean()
        except DjangoValidationError as erro:
            raise serializers.ValidationError(
                getattr(erro, "message_dict", erro.messages)
            )

        conta.save()

        HistoricoFinanceiro.objects.create(
            conta=conta,
            tipo_evento=HistoricoFinanceiro.TipoEvento.CONTA_CRIADA,
            descricao=(
                f"Conta a receber criada por {usuario.email}."
            ),
            usuario=usuario,
            dados={
                "conta_id": conta.id,
                "paciente_id": conta.paciente_id,
                "consulta_id": conta.consulta_id,
                "procedimento_id": conta.procedimento_id,
                "descricao": conta.descricao,
                "valor_original": str(conta.valor_original),
                "desconto": str(conta.desconto),
                "valor_liquido": str(conta.valor_liquido),
                "data_vencimento": str(conta.data_vencimento),
            },
        )

        return conta

    def update(self, instance, validated_data):

        for campo, valor in validated_data.items():
            setattr(instance, campo, valor)

        try:
            instance.full_clean()
        except DjangoValidationError as erro:
            raise serializers.ValidationError(
                getattr(erro, "message_dict", erro.messages)
            )

        instance.save()

        return instance


class PagamentoSerializer(serializers.ModelSerializer):

    registrado_por = serializers.StringRelatedField(
        read_only=True
    )

    class Meta:
        model = Pagamento

        fields = [
            "id",
            "conta",
            "valor",
            "forma_pagamento",
            "data_pagamento",
            "referencia",
            "observacoes",
            "registrado_por",
            "criado_em",
        ]

        read_only_fields = [
            "id",
            "registrado_por",
            "criado_em",
        ]

    @transaction.atomic
    def create(self, validated_data):

        request = self.context.get("request")

        if not request or not request.user.is_authenticated:
            raise serializers.ValidationError(
                "Usuário autenticado não identificado."
            )

        usuario = request.user
        validated_data["registrado_por"] = usuario

        pagamento = Pagamento.objects.create(**validated_data)

        HistoricoFinanceiro.objects.create(
            conta=pagamento.conta,
            tipo_evento=(
                HistoricoFinanceiro.TipoEvento.PAGAMENTO_REGISTRADO
            ),
            descricao=(
                f"Pagamento de R$ {pagamento.valor} "
                f"registrado por {usuario.email}."
            ),
            usuario=usuario,
            dados={
                "pagamento_id": pagamento.id,
                "valor": str(pagamento.valor),
                "forma_pagamento": pagamento.forma_pagamento,
                "data_pagamento": str(pagamento.data_pagamento),
            },
        )

        return pagamento

    def update(self, instance, validated_data):

        raise serializers.ValidationError(
            "Pagamentos não podem ser alterados. "
            "Utilize o procedimento de estorno."
        )


class ParcelaSerializer(serializers.ModelSerializer):

    valor_pago = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        read_only=True
    )

    saldo_devedor = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        read_only=True
    )

    class Meta:
        model = Parcela

        fields = [
            "id",
            "conta",
            "numero",
            "valor",
            "valor_pago",
            "saldo_devedor",
            "data_vencimento",
            "status",
            "criado_em",
            "atualizado_em",
        ]

        read_only_fields = [
            "id",
            "valor_pago",
            "saldo_devedor",
            "status",
            "criado_em",
            "atualizado_em",
        ]

    @transaction.atomic
    def create(self, validated_data):

        request = self.context.get("request")

        if not request or not request.user.is_authenticated:
            raise serializers.ValidationError(
                "Usuário autenticado não identificado."
            )

        usuario = request.user

        parcela = Parcela.objects.create(**validated_data)

        HistoricoFinanceiro.objects.create(
            conta=parcela.conta,
            tipo_evento=HistoricoFinanceiro.TipoEvento.PARCELA_CRIADA,
            descricao=(
                f"Parcela {parcela.numero} criada por {usuario.email}."
            ),
            usuario=usuario,
            dados={
                "parcela_id": parcela.id,
                "conta_id": parcela.conta_id,
                "numero": parcela.numero,
                "valor": str(parcela.valor),
                "data_vencimento": str(parcela.data_vencimento),
            },
        )

        return parcela

    def validate(self, attrs):

        if self.instance and self.instance.alocacoes.exists():

            campos_protegidos = [
                "conta",
                "numero",
                "valor",
                "data_vencimento",
            ]

            for campo in campos_protegidos:

                if campo not in attrs:
                    continue

                valor_atual = getattr(
                    self.instance,
                    campo
                )

                novo_valor = attrs[campo]

                if campo == "conta":
                    valor_atual = self.instance.conta_id
                    novo_valor = novo_valor.pk

                if valor_atual != novo_valor:
                    raise serializers.ValidationError({
                        campo: (
                            "Não é possível alterar os dados "
                            "de uma parcela que já recebeu "
                            "pagamentos."
                        )
                    })

        return attrs


class AlocacaoPagamentoSerializer(serializers.ModelSerializer):

    class Meta:
        model = AlocacaoPagamento

        fields = [
            "id",
            "pagamento",
            "parcela",
            "valor",
            "criado_em",
        ]

        read_only_fields = [
            "id",
            "criado_em",
        ]

    def validate(self, attrs):

        alocacao = AlocacaoPagamento(**attrs)

        try:
            alocacao.full_clean()
        except DjangoValidationError as erro:
            raise serializers.ValidationError(
                getattr(erro, "message_dict", erro.messages)
            )

        return attrs

    @transaction.atomic
    def create(self, validated_data):

        request = self.context.get("request")

        if not request or not request.user.is_authenticated:
            raise serializers.ValidationError(
                "Usuário autenticado não identificado."
            )

        usuario = request.user

        alocacao = AlocacaoPagamento.objects.create(**validated_data)

        HistoricoFinanceiro.objects.create(
            conta=alocacao.pagamento.conta,
            tipo_evento=HistoricoFinanceiro.TipoEvento.ALOCACAO_REALIZADA,
            descricao=(
                f"Alocação de R$ {alocacao.valor} realizada "
                f"por {usuario.email}."
            ),
            usuario=usuario,
            dados={
                "alocacao_id": alocacao.id,
                "pagamento_id": alocacao.pagamento_id,
                "parcela_id": alocacao.parcela_id,
                "conta_id": alocacao.pagamento.conta_id,
                "valor": str(alocacao.valor),
            },
        )

        return alocacao

    def update(self, instance, validated_data):

        raise serializers.ValidationError(
            "Alocações não podem ser alteradas. "
            "Utilize o procedimento de estorno."
        )


class EstornoAlocacaoSerializer(serializers.ModelSerializer):

    class Meta:
        model = EstornoAlocacao

        fields = [
            "id",
            "estorno",
            "alocacao",
            "valor",
            "criado_em",
        ]

        read_only_fields = fields


class EstornoPagamentoSerializer(serializers.ModelSerializer):

    registrado_por = serializers.StringRelatedField(read_only=True)

    alocacoes_estornadas = EstornoAlocacaoSerializer(
        many=True,
        read_only=True
    )

    class Meta:
        model = EstornoPagamento

        fields = [
            "id",
            "pagamento",
            "valor",
            "valor_nao_alocado",
            "motivo",
            "registrado_por",
            "criado_em",
            "alocacoes_estornadas",
        ]

        read_only_fields = fields


class CancelamentoContaSerializer(serializers.ModelSerializer):

    cancelado_por = serializers.StringRelatedField(read_only=True)

    class Meta:
        model = CancelamentoConta

        fields = [
            "id",
            "conta",
            "motivo",
            "cancelado_por",
            "cancelado_em",
        ]

        read_only_fields = fields


class HistoricoFinanceiroSerializer(serializers.ModelSerializer):

    usuario = serializers.StringRelatedField(read_only=True)

    class Meta:
        model = HistoricoFinanceiro

        fields = [
            "id",
            "conta",
            "tipo_evento",
            "descricao",
            "usuario",
            "dados",
            "criado_em",
        ]

        read_only_fields = fields


class RegistrarEstornoPagamentoSerializer(serializers.Serializer):

    pagamento_id = serializers.IntegerField(min_value=1)

    valor = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0.01")
    )

    motivo = serializers.CharField(
        allow_blank=False,
        trim_whitespace=True
    )


class RegistrarCancelamentoContaSerializer(serializers.Serializer):

    conta_id = serializers.IntegerField(min_value=1)

    motivo = serializers.CharField(
        allow_blank=False,
        trim_whitespace=True
    )
