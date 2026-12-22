from apps.notificacoes.services import agendar_notificacao_apos_commit

from decimal import Decimal

from django.db import transaction
from django.core.exceptions import ValidationError as DjangoValidationError

from rest_framework import serializers

from apps.financeiro.services import (
    registrar_movimentacao_caixa,
    fechar_caixa,
    criar_despesa,
    editar_despesa,
    gerar_conta_pagar,
    cancelar_conta_pagar,
    registrar_pagamento_pagar,
    estornar_pagamento_pagar,
    gerar_recebiveis_cartao,
    validar_permissao_registro_pagamento_com_parcelas,
    alocar_pagamentos_pendentes_conta,
)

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
    MovimentacaoCaixa,
    ConferenciaCaixa,
    Caixa,
    Unidade,
    OperadoraCartao,
    Maquininha,
    TaxaCartao,
    Fornecedor,
    CategoriaDespesa,
    Despesa,
    RateioDespesa,
    HistoricoDespesa,
    ContaPagar,
    ParcelaPagar,
    HistoricoContaPagar,
    PagamentoPagar,
    EstornoPagamentoPagar,
    RecebivelCartao,
    EstornoRecebivelCartao,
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

    registrado_por = serializers.StringRelatedField(read_only=True)
    estornos = serializers.SerializerMethodField(read_only=True)
    caixa_id = serializers.IntegerField(write_only=True, required=False)
    unidade_id = serializers.IntegerField(write_only=True, required=False)
    maquininha_id = serializers.IntegerField(write_only=True, required=False)
    numero_parcelas = serializers.IntegerField(
        write_only=True,
        required=False,
        min_value=1,
    )

    class Meta:
        model = Pagamento
        fields = [
            "id", "conta", "valor", "forma_pagamento", "data_pagamento",
            "referencia", "observacoes", "registrado_por", "criado_em",
            "estornos",
            "caixa_id", "unidade_id", "maquininha_id", "numero_parcelas",
        ]
        read_only_fields = ["id", "registrado_por", "criado_em"]

    def get_estornos(self, obj):
        return EstornoPagamentoSerializer(
            obj.estornos.all(),
            many=True,
            context=self.context,
        ).data

    def validate(self, attrs):
        forma = attrs.get("forma_pagamento")
        caixa_id = attrs.get("caixa_id")
        unidade_id = attrs.get("unidade_id")
        maquininha_id = attrs.get("maquininha_id")
        numero_parcelas = attrs.get("numero_parcelas")
        formas_cartao = {
            Pagamento.FormaPagamento.CARTAO_DEBITO,
            Pagamento.FormaPagamento.CARTAO_CREDITO,
        }
        if forma in formas_cartao and not maquininha_id:
            raise serializers.ValidationError({
                "maquininha_id": "Informe a maquininha utilizada no pagamento com cartão."
            })
        if forma not in formas_cartao and maquininha_id is not None:
            raise serializers.ValidationError({
                "maquininha_id": "A maquininha só deve ser informada para pagamentos com cartão."
            })

        if forma == Pagamento.FormaPagamento.CARTAO_CREDITO:
            if numero_parcelas is None:
                raise serializers.ValidationError({
                    "numero_parcelas": "Informe a quantidade de parcelas do cartão de crédito."
                })
        elif forma == Pagamento.FormaPagamento.CARTAO_DEBITO:
            if numero_parcelas not in (None, 1):
                raise serializers.ValidationError({
                    "numero_parcelas": "Pagamento no débito deve possuir uma parcela."
                })
            attrs["numero_parcelas"] = 1
        elif numero_parcelas is not None:
            raise serializers.ValidationError({
                "numero_parcelas": "Informe parcelas somente para pagamentos com cartão."
            })

        formas_presenciais = {
            Pagamento.FormaPagamento.DINHEIRO,
            Pagamento.FormaPagamento.PIX,
            Pagamento.FormaPagamento.CARTAO_DEBITO,
            Pagamento.FormaPagamento.CARTAO_CREDITO,
        }

        if forma in formas_presenciais:
            if not caixa_id:
                raise serializers.ValidationError({
                    "caixa_id": "Informe a sessão de caixa para recebimentos presenciais."
                })
            if unidade_id is not None:
                raise serializers.ValidationError({
                    "unidade_id": "A unidade é determinada pela sessão de caixa."
                })

        elif forma == Pagamento.FormaPagamento.TRANSFERENCIA:
            if not unidade_id:
                raise serializers.ValidationError({
                    "unidade_id": "Informe a unidade para transferência bancária."
                })
            if caixa_id is not None:
                raise serializers.ValidationError({
                    "caixa_id": "Transferências bancárias são registradas fora do caixa."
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

        try:
            conta = ContaReceber.objects.select_for_update().get(
                pk=validated_data["conta"].pk
            )
        except ContaReceber.DoesNotExist:
            raise serializers.ValidationError({
                "conta": "A conta a receber informada não existe mais."
            })

        validated_data["conta"] = conta

        try:
            validar_permissao_registro_pagamento_com_parcelas(
                conta=conta,
                usuario=usuario,
            )
        except DjangoValidationError as erro:
            raise serializers.ValidationError(
                getattr(erro, "message_dict", erro.messages)
            )

        caixa_id = validated_data.pop("caixa_id", None)
        unidade_id = validated_data.pop("unidade_id", None)
        maquininha_id = validated_data.pop("maquininha_id", None)
        numero_parcelas = validated_data.pop("numero_parcelas", None)
        forma = validated_data.get("forma_pagamento")
        maquininha = None

        if forma in {
            Pagamento.FormaPagamento.CARTAO_DEBITO,
            Pagamento.FormaPagamento.CARTAO_CREDITO,
        }:
            try:
                caixa = Caixa.objects.select_for_update().get(pk=caixa_id)
            except Caixa.DoesNotExist:
                raise serializers.ValidationError({
                    "caixa_id": "A sessão de caixa informada não existe."
                })

            try:
                maquininha = Maquininha.objects.select_for_update().get(
                    pk=maquininha_id
                )
            except Maquininha.DoesNotExist:
                raise serializers.ValidationError({
                    "maquininha_id": "A maquininha informada não existe."
                })

            if not maquininha.ativo:
                raise serializers.ValidationError({
                    "maquininha_id": "A maquininha selecionada está inativa."
                })
            if maquininha.unidade_id != caixa.unidade_id:
                raise serializers.ValidationError({
                    "maquininha_id": "A maquininha deve pertencer à mesma unidade do caixa."
                })

        if forma == Pagamento.FormaPagamento.TRANSFERENCIA:
            if not usuario.is_active or usuario.tipo != "ADMIN":
                raise serializers.ValidationError({
                    "forma_pagamento": "Somente ADMIN ativo pode registrar transferência bancária."
                })

            if not Unidade.objects.filter(pk=unidade_id, ativo=True).exists():
                raise serializers.ValidationError({
                    "unidade_id": "A unidade informada não existe ou está inativa."
                })

        validated_data["registrado_por"] = usuario

        try:
            pagamento = Pagamento.objects.create(**validated_data)
        except DjangoValidationError as erro:
            raise serializers.ValidationError(
                getattr(erro, "message_dict", erro.messages)
            )

        if forma in {
            Pagamento.FormaPagamento.CARTAO_DEBITO,
            Pagamento.FormaPagamento.CARTAO_CREDITO,
        }:
            try:
                gerar_recebiveis_cartao(
                    pagamento=pagamento,
                    maquininha=maquininha,
                    numero_parcelas=numero_parcelas,
                )
            except DjangoValidationError as erro:
                raise serializers.ValidationError(
                    getattr(erro, "message_dict", erro.messages)
                )

        if forma != Pagamento.FormaPagamento.TRANSFERENCIA:
            formas_movimentacao = {
                Pagamento.FormaPagamento.DINHEIRO: MovimentacaoCaixa.FormaPagamento.DINHEIRO,
                Pagamento.FormaPagamento.PIX: MovimentacaoCaixa.FormaPagamento.PIX,
                Pagamento.FormaPagamento.CARTAO_DEBITO: MovimentacaoCaixa.FormaPagamento.DEBITO,
                Pagamento.FormaPagamento.CARTAO_CREDITO: MovimentacaoCaixa.FormaPagamento.CREDITO,
            }

            try:
                registrar_movimentacao_caixa(
                    caixa_id=caixa_id,
                    usuario=usuario,
                    natureza=MovimentacaoCaixa.Natureza.ENTRADA,
                    origem=MovimentacaoCaixa.Origem.PAGAMENTO_PACIENTE,
                    forma_pagamento=formas_movimentacao[forma],
                    valor=pagamento.valor,
                    descricao=f"Recebimento do pagamento #{pagamento.pk}",
                    pagamento_id=pagamento.pk,
                )
            except DjangoValidationError as erro:
                raise serializers.ValidationError(
                    getattr(erro, "message_dict", erro.messages)
                )

        HistoricoFinanceiro.objects.create(
            conta=pagamento.conta,
            tipo_evento=HistoricoFinanceiro.TipoEvento.PAGAMENTO_REGISTRADO,
            descricao=f"Pagamento de R$ {pagamento.valor} registrado por {usuario.email}.",
            usuario=usuario,
            dados={
                "pagamento_id": pagamento.id,
                "valor": str(pagamento.valor),
                "forma_pagamento": pagamento.forma_pagamento,
                "data_pagamento": str(pagamento.data_pagamento),
                "caixa_id": caixa_id,
                "unidade_id": unidade_id,
                "maquininha_id": maquininha_id,
                "numero_parcelas": numero_parcelas,
            },
        )

        try:
            alocar_pagamentos_pendentes_conta(
                conta_id=pagamento.conta_id,
                usuario=usuario,
            )
        except DjangoValidationError as erro:
            raise serializers.ValidationError(
                getattr(erro, "message_dict", erro.messages)
            )

        agendar_notificacao_apos_commit(
            tipo="PAGAMENTO",
            titulo="Pagamento registrado",
            mensagem="Um pagamento de paciente foi registrado.",
            chave_unica=f"PAGAMENTO:{pagamento.pk}",
            referencia_tipo="Pagamento",
            referencia_id=pagamento.pk,
        )

        return pagamento

    def update(self, instance, validated_data):
        raise serializers.ValidationError(
            "Pagamentos não podem ser alterados. Utilize o procedimento de estorno."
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
class MovimentacaoCaixaSerializer(serializers.ModelSerializer):

    unidade = serializers.StringRelatedField(read_only=True)
    responsavel = serializers.StringRelatedField(read_only=True)

    class Meta:
        model = MovimentacaoCaixa
        fields = [
            "id",
            "caixa",
            "unidade",
            "natureza",
            "origem",
            "forma_pagamento",
            "valor",
            "saldo_dinheiro_apos",
            "alerta_limite_dinheiro",
            "descricao",
            "responsavel",
            "pagamento",
            "estorno",
            "destino_sangria",
            "recebedor_sangria",
            "entregue_a_terceiro",
            "origem_suprimento",
            "entregador_suprimento",
            "criado_em",
        ]
        read_only_fields = fields


class RegistrarMovimentacaoCaixaSerializer(serializers.Serializer):

    caixa_id = serializers.IntegerField(min_value=1)
    natureza = serializers.ChoiceField(
        choices=[
            MovimentacaoCaixa.Natureza.ENTRADA,
            MovimentacaoCaixa.Natureza.SAIDA,
            MovimentacaoCaixa.Natureza.SUPRIMENTO,
            MovimentacaoCaixa.Natureza.SANGRIA,
        ]
    )
    valor = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )
    descricao = serializers.CharField()
    destino_sangria = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
    )
    recebedor_sangria = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
    )
    entregue_a_terceiro = serializers.BooleanField(
        required=False,
        default=False,
    )
    origem_suprimento = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
    )
    entregador_suprimento = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
    )

    def validate(self, attrs):
        natureza = attrs["natureza"]

        if natureza == MovimentacaoCaixa.Natureza.SANGRIA:
            if not attrs["destino_sangria"].strip():
                raise serializers.ValidationError({
                    "destino_sangria": "Informe o destino da sangria."
                })

            if (
                attrs["entregue_a_terceiro"]
                and not attrs["recebedor_sangria"].strip()
            ):
                raise serializers.ValidationError({
                    "recebedor_sangria": (
                        "Informe quem recebeu a sangria entregue a terceiro."
                    )
                })

        elif attrs["entregue_a_terceiro"] or attrs["recebedor_sangria"].strip():
            raise serializers.ValidationError({
                "entregue_a_terceiro": (
                    "Este campo só pode ser utilizado em uma sangria."
                )
            })

        if natureza == MovimentacaoCaixa.Natureza.SUPRIMENTO:
            if not attrs["origem_suprimento"].strip():
                raise serializers.ValidationError({
                    "origem_suprimento": "Informe a origem do suprimento."
                })

            if not attrs["entregador_suprimento"].strip():
                raise serializers.ValidationError({
                    "entregador_suprimento": (
                        "Informe quem entregou o suprimento."
                    )
                })

        elif (
            attrs["origem_suprimento"].strip()
            or attrs["entregador_suprimento"].strip()
        ):
            raise serializers.ValidationError({
                "origem_suprimento": (
                    "Estes campos só podem ser utilizados em um suprimento."
                )
            })

        return attrs

    def create(self, validated_data):
        request = self.context.get("request")

        if not request or not request.user.is_authenticated:
            raise serializers.ValidationError(
                "Usuário autenticado não identificado."
            )

        dados = {
            **validated_data,
            "usuario": request.user,
            "origem": MovimentacaoCaixa.Origem.MOVIMENTACAO_AVULSA,
            "forma_pagamento": MovimentacaoCaixa.FormaPagamento.DINHEIRO,
        }

        try:
            return registrar_movimentacao_caixa(**dados)
        except DjangoValidationError as erro:
            raise serializers.ValidationError(
                getattr(erro, "message_dict", erro.messages)
            )

class AbrirCaixaSerializer(serializers.Serializer):
    unidade_id = serializers.IntegerField(min_value=1)
    fundo_inicial = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.00"),
    )
    observacao = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
    )


class FecharCaixaSerializer(serializers.Serializer):
    saldo_dinheiro_contado = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.00"),
    )
    justificativa_divergencia = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
    )
    observacao = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
    )


class ConferenciaCaixaSerializer(serializers.ModelSerializer):

    class Meta:
        model = ConferenciaCaixa
        fields = [
            "id",
            "caixa",
            "dinheiro_entradas",
            "dinheiro_suprimentos",
            "dinheiro_saidas",
            "dinheiro_sangrias",
            "dinheiro_estornos",
            "saldo_dinheiro_esperado",
            "saldo_dinheiro_contado",
            "diferenca_dinheiro",
            "pix_entradas",
            "pix_estornos",
            "pix_liquido",
            "debito_entradas",
            "debito_estornos",
            "debito_liquido",
            "credito_entradas",
            "credito_estornos",
            "credito_liquido",
            "observacao",
            "justificativa_divergencia",
            "criado_em",
        ]
        read_only_fields = fields



class CaixaSessaoSerializer(serializers.ModelSerializer):
    unidade_nome = serializers.CharField(source="unidade.nome", read_only=True)
    unidade_codigo = serializers.CharField(source="unidade.codigo", read_only=True)
    aberto_por_nome = serializers.SerializerMethodField()
    responsavel_atual_nome = serializers.SerializerMethodField()

    class Meta:
        model = Caixa
        fields = [
            "id",
            "status",
            "unidade",
            "unidade_nome",
            "unidade_codigo",
            "aberto_por",
            "aberto_por_nome",
            "responsavel_atual",
            "responsavel_atual_nome",
            "fundo_inicial",
            "observacao_abertura",
            "aberto_em",
        ]
        read_only_fields = fields

    def get_aberto_por_nome(self, obj):
        return obj.aberto_por.get_full_name() or obj.aberto_por.email

    def get_responsavel_atual_nome(self, obj):
        return (
            obj.responsavel_atual.get_full_name()
            or obj.responsavel_atual.email
        )


class ResumoCaixaSerializer(serializers.Serializer):
    caixa_id = serializers.IntegerField(read_only=True)
    status = serializers.CharField(read_only=True)
    fundo_inicial = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True
    )

    dinheiro_entradas = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True
    )
    dinheiro_suprimentos = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True
    )
    dinheiro_saidas = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True
    )
    dinheiro_sangrias = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True
    )
    dinheiro_estornos = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True
    )
    saldo_dinheiro_esperado = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True
    )

    pix_entradas = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True
    )
    pix_estornos = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True
    )
    pix_liquido = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True
    )

    debito_entradas = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True
    )
    debito_estornos = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True
    )
    debito_liquido = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True
    )

    credito_entradas = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True
    )
    credito_estornos = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True
    )
    credito_liquido = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True
    )


class UnidadeSerializer(serializers.ModelSerializer):

    class Meta:
        model = Unidade
        fields = [
            "id", "nome", "codigo", "endereco", "telefone",
            "ativo", "criado_por", "criado_em", "atualizado_em",
        ]
        read_only_fields = [
            "id", "ativo", "criado_por", "criado_em", "atualizado_em",
        ]


class FornecedorSerializer(serializers.ModelSerializer):

    class Meta:
        model = Fornecedor
        fields = [
            "id", "tipo_pessoa", "documento", "nome", "nome_fantasia",
            "telefone", "email", "cep", "estado", "cidade", "bairro",
            "endereco", "numero", "complemento", "observacoes", "ativo",
            "criado_por", "criado_em", "atualizado_em",
        ]
        read_only_fields = [
            "id", "criado_por", "criado_em", "atualizado_em",
        ]

    def validate_documento(self, value):
        documento = "".join(
            caractere
            for caractere in (value or "").upper()
            if caractere.isalnum()
        )

        consulta = Fornecedor.objects.filter(documento=documento)

        if self.instance:
            consulta = consulta.exclude(pk=self.instance.pk)

        if consulta.exists():
            raise serializers.ValidationError(
                "Já existe um fornecedor cadastrado com este CPF/CNPJ."
            )

        return documento

    @staticmethod
    def _converter_erro_modelo(exc):
        erros = (
            exc.message_dict
            if hasattr(exc, "message_dict")
            else exc.messages
        )
        raise serializers.ValidationError(erros) from exc

    def create(self, validated_data):
        try:
            return super().create(validated_data)
        except DjangoValidationError as exc:
            self._converter_erro_modelo(exc)

    def update(self, instance, validated_data):
        try:
            return super().update(instance, validated_data)
        except DjangoValidationError as exc:
            self._converter_erro_modelo(exc)


class CategoriaDespesaSerializer(serializers.ModelSerializer):

    class Meta:
        model = CategoriaDespesa
        fields = [
            "id", "nome", "descricao", "ativo", "criado_em",
            "atualizado_em",
        ]
        read_only_fields = ["id", "criado_em", "atualizado_em"]


class OperadoraCartaoSerializer(serializers.ModelSerializer):

    class Meta:
        model = OperadoraCartao
        fields = [
            "id", "nome", "ativo", "criado_em", "atualizado_em",
        ]
        read_only_fields = [
            "id", "criado_em", "atualizado_em",
        ]


class MaquininhaSerializer(serializers.ModelSerializer):
    unidade_nome = serializers.CharField(
        source="unidade.nome",
        read_only=True,
    )
    operadora_nome = serializers.CharField(
        source="operadora.nome",
        read_only=True,
    )
    criado_por = serializers.PrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = Maquininha
        fields = [
            "id", "unidade", "unidade_nome",
            "operadora", "operadora_nome",
            "identificacao", "apelido", "ativo",
            "criado_por", "criado_em", "atualizado_em",
        ]
        read_only_fields = [
            "id", "criado_por", "criado_em", "atualizado_em",
        ]

    def validate(self, attrs):
        candidato = self.instance or Maquininha()

        for campo, valor in attrs.items():
            setattr(candidato, campo, valor)

        try:
            candidato.clean()
        except DjangoValidationError as exc:
            erros = (
                exc.message_dict
                if hasattr(exc, "message_dict")
                else exc.messages
            )
            raise serializers.ValidationError(erros)

        return attrs


class TaxaCartaoSerializer(serializers.ModelSerializer):
    numero_parcelas = serializers.IntegerField(
        min_value=1,
        default=1,
    )
    percentual = serializers.DecimalField(
        max_digits=7,
        decimal_places=4,
        min_value=Decimal("0.00"),
        max_value=Decimal("100.00"),
    )
    percentual_antecipacao = serializers.DecimalField(
        max_digits=7,
        decimal_places=4,
        min_value=Decimal("0.00"),
        max_value=Decimal("100.00"),
        required=False,
        allow_null=True,
    )
    maquininha_nome = serializers.SerializerMethodField()

    class Meta:
        model = TaxaCartao
        fields = [
            "id", "maquininha", "maquininha_nome",
            "modalidade", "numero_parcelas",
            "percentual", "tarifa_fixa",
            "prazo_recebimento_dias",
            "percentual_antecipacao", "prazo_antecipacao_dias",
            "vigencia_inicio", "vigencia_fim",
            "criado_em", "atualizado_em",
        ]
        read_only_fields = [
            "id", "criado_em", "atualizado_em",
        ]

    def validate(self, attrs):
        if self.instance:
            candidato = TaxaCartao.objects.get(pk=self.instance.pk)

            campos_imutaveis = (
                "maquininha",
                "modalidade",
                "numero_parcelas",
                "percentual",
                "tarifa_fixa",
                "prazo_recebimento_dias",
                "percentual_antecipacao",
                "prazo_antecipacao_dias",
                "vigencia_inicio",
            )

            for campo in campos_imutaveis:
                if campo in attrs and getattr(candidato, campo) != attrs[campo]:
                    raise serializers.ValidationError({
                        campo: (
                            "As condições de uma taxa cadastrada são imutáveis. "
                            "Cadastre uma nova taxa para condições diferentes."
                        )
                    })

            if (
                candidato.vigencia_fim is not None
                and "vigencia_fim" in attrs
                and candidato.vigencia_fim != attrs["vigencia_fim"]
            ):
                raise serializers.ValidationError({
                    "vigencia_fim": (
                        "Uma vigência encerrada não pode ser alterada ou reaberta."
                    )
                })

        else:
            candidato = TaxaCartao()

        for campo, valor in attrs.items():
            setattr(candidato, campo, valor)

        try:
            candidato.clean()
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise serializers.ValidationError(exc.message_dict)
            raise serializers.ValidationError(exc.messages)

        return attrs

    def get_maquininha_nome(self, obj):
        return str(obj.maquininha)


class RateioDespesaSerializer(serializers.ModelSerializer):
    unidade_nome = serializers.CharField(
        source="unidade.nome",
        read_only=True,
    )

    class Meta:
        model = RateioDespesa
        fields = [
            "id", "unidade", "unidade_nome", "valor", "criado_em",
        ]
        read_only_fields = fields


class HistoricoDespesaSerializer(serializers.ModelSerializer):
    usuario_nome = serializers.SerializerMethodField()

    class Meta:
        model = HistoricoDespesa
        fields = [
            "id", "tipo_evento", "descricao", "usuario",
            "usuario_nome", "motivo", "dados", "criado_em",
        ]
        read_only_fields = fields

    def get_usuario_nome(self, obj):
        return obj.usuario.get_full_name() or obj.usuario.email


class DespesaSerializer(serializers.ModelSerializer):
    fornecedor_nome = serializers.CharField(
        source="fornecedor.nome",
        read_only=True,
    )
    categoria_nome = serializers.CharField(
        source="categoria.nome",
        read_only=True,
    )
    criado_por_nome = serializers.SerializerMethodField()
    rateios = RateioDespesaSerializer(many=True, read_only=True)

    class Meta:
        model = Despesa
        fields = [
            "id", "fornecedor", "fornecedor_nome", "categoria",
            "categoria_nome", "descricao", "valor_total",
            "data_emissao", "data_vencimento", "status",
            "observacoes", "criado_por", "criado_por_nome",
            "criado_em", "atualizado_em", "rateios",
        ]
        read_only_fields = fields

    def get_criado_por_nome(self, obj):
        return obj.criado_por.get_full_name() or obj.criado_por.email


class RateioDespesaEntradaSerializer(serializers.Serializer):
    unidade_id = serializers.IntegerField(min_value=1)
    valor = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )


class DespesaEntradaSerializer(serializers.Serializer):
    fornecedor_id = serializers.IntegerField(min_value=1, required=False)
    categoria_id = serializers.IntegerField(min_value=1, required=False)
    descricao = serializers.CharField(max_length=200, required=False)
    valor_total = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
        required=False,
    )
    data_emissao = serializers.DateField(required=False)
    data_vencimento = serializers.DateField(required=False)
    observacoes = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
    )
    rateios = RateioDespesaEntradaSerializer(many=True, required=False)

    def validate(self, attrs):
        if self.instance is None:
            obrigatorios = (
                "fornecedor_id",
                "categoria_id",
                "descricao",
                "valor_total",
                "data_vencimento",
                "rateios",
            )
            ausentes = [
                campo for campo in obrigatorios
                if campo not in attrs
            ]
            if ausentes:
                raise serializers.ValidationError({
                    campo: "Este campo é obrigatório."
                    for campo in ausentes
                })

        return attrs

    def create(self, validated_data):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            raise serializers.ValidationError(
                "Usuário autenticado não identificado."
            )

        try:
            return criar_despesa(
                usuario=request.user,
                **validated_data,
            )
        except DjangoValidationError as erro:
            raise serializers.ValidationError(
                getattr(erro, "message_dict", erro.messages)
            )

    def update(self, instance, validated_data):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            raise serializers.ValidationError(
                "Usuário autenticado não identificado."
            )

        try:
            return editar_despesa(
                despesa_id=instance.pk,
                usuario=request.user,
                **validated_data,
            )
        except DjangoValidationError as erro:
            raise serializers.ValidationError(
                getattr(erro, "message_dict", erro.messages)
            )


class EstornoPagamentoPagarSerializer(serializers.ModelSerializer):
    class Meta:
        model = EstornoPagamentoPagar
        fields = [
            "id", "pagamento", "valor", "motivo",
            "origem_devolucao", "forma_devolucao", "unidade",
            "data_estorno", "registrado_por", "criado_em",
        ]
        read_only_fields = fields


class PagamentoPagarSerializer(serializers.ModelSerializer):
    estornos = EstornoPagamentoPagarSerializer(many=True, read_only=True)

    class Meta:
        model = PagamentoPagar
        fields = [
            "id", "parcela", "valor", "forma_pagamento", "origem",
            "unidade", "data_pagamento", "referencia", "observacoes",
            "registrado_por", "criado_em", "estornos",
        ]
        read_only_fields = fields


class ParcelaPagarSerializer(serializers.ModelSerializer):
    pagamentos = PagamentoPagarSerializer(many=True, read_only=True)

    class Meta:
        model = ParcelaPagar
        fields = [
            "id", "numero", "valor", "data_vencimento",
            "status", "criado_em", "atualizado_em", "pagamentos",
        ]
        read_only_fields = fields


class HistoricoContaPagarSerializer(serializers.ModelSerializer):
    usuario_nome = serializers.SerializerMethodField()

    class Meta:
        model = HistoricoContaPagar
        fields = [
            "id", "tipo_evento", "descricao", "usuario",
            "usuario_nome", "motivo", "dados", "criado_em",
        ]
        read_only_fields = fields

    def get_usuario_nome(self, obj):
        return obj.usuario.get_full_name() or obj.usuario.email


class ContaPagarSerializer(serializers.ModelSerializer):
    despesa_descricao = serializers.CharField(
        source="despesa.descricao",
        read_only=True,
    )
    fornecedor_nome = serializers.CharField(
        source="despesa.fornecedor.nome",
        read_only=True,
    )
    criado_por_nome = serializers.SerializerMethodField()
    cancelado_por_nome = serializers.SerializerMethodField()
    parcelas = ParcelaPagarSerializer(many=True, read_only=True)
    historico = HistoricoContaPagarSerializer(many=True, read_only=True)

    class Meta:
        model = ContaPagar
        fields = [
            "id", "despesa", "despesa_descricao", "fornecedor_nome",
            "valor_total", "status", "criado_por", "criado_por_nome",
            "motivo_cancelamento", "cancelado_por",
            "cancelado_por_nome", "cancelado_em", "criado_em",
            "atualizado_em", "parcelas", "historico",
        ]
        read_only_fields = fields

    def get_criado_por_nome(self, obj):
        return obj.criado_por.get_full_name() or obj.criado_por.email

    def get_cancelado_por_nome(self, obj):
        if not obj.cancelado_por:
            return ""
        return (
            obj.cancelado_por.get_full_name()
            or obj.cancelado_por.email
        )


class ParcelaPagarEntradaSerializer(serializers.Serializer):
    numero = serializers.IntegerField(min_value=1)
    valor = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )
    data_vencimento = serializers.DateField()


class GerarContaPagarSerializer(serializers.Serializer):
    parcelas = ParcelaPagarEntradaSerializer(
        many=True,
        allow_empty=False,
    )

    def create(self, validated_data):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            raise serializers.ValidationError(
                "Usuário autenticado não identificado."
            )

        try:
            return gerar_conta_pagar(
                despesa_id=self.context["despesa_id"],
                usuario=request.user,
                **validated_data,
            )
        except DjangoValidationError as erro:
            raise serializers.ValidationError(
                getattr(erro, "message_dict", erro.messages)
            )


class CancelarContaPagarSerializer(serializers.Serializer):
    motivo = serializers.CharField(
        allow_blank=False,
        trim_whitespace=True,
    )

    def save(self, **kwargs):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            raise serializers.ValidationError(
                "Usuário autenticado não identificado."
            )

        try:
            return cancelar_conta_pagar(
                conta_id=self.context["conta_id"],
                motivo=self.validated_data["motivo"],
                usuario=request.user,
            )
        except DjangoValidationError as erro:
            raise serializers.ValidationError(
                getattr(erro, "message_dict", erro.messages)
            )


class RegistrarPagamentoPagarSerializer(serializers.Serializer):
    parcela_id = serializers.IntegerField(min_value=1)
    valor = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.01")
    )
    forma_pagamento = serializers.ChoiceField(
        choices=PagamentoPagar.FormaPagamento.choices
    )
    origem = serializers.ChoiceField(choices=PagamentoPagar.Origem.choices)
    unidade_id = serializers.IntegerField(
        min_value=1, required=False, allow_null=True
    )
    data_pagamento = serializers.DateField(required=False)
    referencia = serializers.CharField(
        max_length=150, required=False, allow_blank=True, default=""
    )
    observacoes = serializers.CharField(
        required=False, allow_blank=True, default=""
    )
    caixa_id = serializers.IntegerField(
        min_value=1, required=False, allow_null=True
    )

    def create(self, validated_data):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            raise serializers.ValidationError(
                "Usuário autenticado não identificado."
            )
        try:
            return registrar_pagamento_pagar(
                usuario=request.user,
                **validated_data,
            )
        except DjangoValidationError as erro:
            raise serializers.ValidationError(
                getattr(erro, "message_dict", erro.messages)
            )


class RegistrarEstornoPagamentoPagarSerializer(serializers.Serializer):
    pagamento_id = serializers.IntegerField(min_value=1)
    valor = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.01")
    )
    motivo = serializers.CharField(allow_blank=False, trim_whitespace=True)
    origem_devolucao = serializers.ChoiceField(
        choices=EstornoPagamentoPagar.OrigemDevolucao.choices
    )
    forma_devolucao = serializers.ChoiceField(
        choices=PagamentoPagar.FormaPagamento.choices
    )
    unidade_id = serializers.IntegerField(
        min_value=1, required=False, allow_null=True
    )
    data_estorno = serializers.DateField(required=False)
    referencia = serializers.CharField(
        max_length=150, required=False, allow_blank=True, default=""
    )
    observacoes = serializers.CharField(
        required=False, allow_blank=True, default=""
    )
    caixa_id = serializers.IntegerField(
        min_value=1, required=False, allow_null=True
    )

    def create(self, validated_data):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            raise serializers.ValidationError(
                "Usuário autenticado não identificado."
            )
        try:
            return estornar_pagamento_pagar(
                usuario=request.user,
                **validated_data,
            )
        except DjangoValidationError as erro:
            raise serializers.ValidationError(
                getattr(erro, "message_dict", erro.messages)
            )


class RecebivelCartaoSerializer(serializers.ModelSerializer):
    maquininha_nome = serializers.SerializerMethodField()
    unidade_nome = serializers.CharField(
        source="maquininha.unidade.nome",
        read_only=True,
    )
    pagamento_data_pagamento = serializers.DateField(
        source="pagamento.data_pagamento",
        read_only=True,
    )
    pagamento_forma_pagamento = serializers.CharField(
        source="pagamento.forma_pagamento",
        read_only=True,
    )

    class Meta:
        model = RecebivelCartao
        fields = [
            "id",
            "pagamento",
            "pagamento_data_pagamento",
            "pagamento_forma_pagamento",
            "maquininha",
            "maquininha_nome",
            "unidade_nome",
            "taxa_cartao",
            "numero_parcela",
            "total_parcelas",
            "valor_bruto",
            "percentual_taxa",
            "tarifa_fixa_rateada",
            "valor_taxa",
            "valor_liquido_previsto",
            "prazo_recebimento_dias",
            "data_prevista_recebimento",
            "status",
            "criado_em",
        ]
        read_only_fields = fields

    def get_maquininha_nome(self, obj):
        return obj.maquininha.apelido or obj.maquininha.identificacao


class EstornoRecebivelCartaoSerializer(serializers.ModelSerializer):
    pagamento = serializers.IntegerField(
        source="recebivel.pagamento_id",
        read_only=True,
    )

    class Meta:
        model = EstornoRecebivelCartao
        fields = [
            "id",
            "estorno",
            "recebivel",
            "pagamento",
            "valor_bruto",
            "status_recebivel_no_estorno",
            "criado_em",
        ]
        read_only_fields = fields
