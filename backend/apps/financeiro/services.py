
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum

from apps.financeiro.models import (
    ContaReceber,
    CancelamentoConta,
    Pagamento,
    Parcela,
    EstornoPagamento,
    EstornoAlocacao,
    HistoricoFinanceiro,
)


def registrar_estorno_pagamento(
    *,
    pagamento_id,
    valor,
    motivo,
    usuario
):
    """
    Registra um estorno preservando o pagamento original,
    revertendo as alocações necessárias e atualizando
    os saldos e o histórico financeiro.
    """

    try:
        valor = Decimal(str(valor))
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError({
            "valor": "Informe um valor válido para o estorno."
        })

    if valor <= Decimal("0.00"):
        raise ValidationError({
            "valor": "O estorno deve ser maior que zero."
        })

    if not motivo or not motivo.strip():
        raise ValidationError({
            "motivo": "Informe o motivo do estorno."
        })

    if not usuario or not usuario.is_authenticated:
        raise ValidationError(
            "É necessário identificar o usuário responsável."
        )

    with transaction.atomic():

        pagamento = Pagamento.objects.select_for_update().get(
            pk=pagamento_id
        )

        conta = ContaReceber.objects.select_for_update().get(
            pk=pagamento.conta_id
        )

        pagamento.conta = conta

        if conta.status == "CANCELADO":
            raise ValidationError(
                "Não é permitido estornar pagamentos "
                "de contas canceladas."
            )

        # Calcula os estornos anteriores.
        total_estornado_anterior = (
            pagamento.estornos.aggregate(
                total=Sum("valor")
            )["total"] or Decimal("0.00")
        )

        # Soma das alocações originalmente registradas.
        total_alocado_original = (
            pagamento.alocacoes.aggregate(
                total=Sum("valor")
            )["total"] or Decimal("0.00")
        )

        # Soma das reversões já realizadas.
        total_revertido_anterior = (
            EstornoAlocacao.objects.filter(
                estorno__pagamento=pagamento
            ).aggregate(
                total=Sum("valor")
            )["total"] or Decimal("0.00")
        )

        # Parte dos estornos anteriores que atingiu
        # valores originalmente não alocados.
        total_estornado_nao_alocado = (
            total_estornado_anterior
            - total_revertido_anterior
        )

        saldo_nao_alocado = (
            pagamento.valor
            - total_alocado_original
            - total_estornado_nao_alocado
        )

        if saldo_nao_alocado < Decimal("0.00"):
            raise ValidationError(
                "O saldo não alocado do pagamento está inconsistente."
            )

        # Primeiro utiliza o valor não alocado.
        valor_para_alocacoes = max(
            Decimal("0.00"),
            valor - saldo_nao_alocado
        )

        # Calcula quanto ainda pode ser revertido
        # nas alocações existentes.
        saldo_alocado = Decimal("0.00")

        alocacoes = list(
            pagamento.alocacoes.select_for_update()
            .select_related("parcela")
            .prefetch_related("reversoes")
            .order_by("-criado_em", "-id")
        )

        for alocacao in alocacoes:
            total_revertido = sum(
                (
                    reversao.valor
                    for reversao in alocacao.reversoes.all()
                ),
                Decimal("0.00")
            )

            saldo_alocado += (
                alocacao.valor - total_revertido
            )

        if valor_para_alocacoes > saldo_alocado:
            raise ValidationError({
                "valor": (
                    "O estorno ultrapassa o saldo disponível "
                    "do pagamento."
                )
            })

        # Registra o estorno original.
        valor_nao_alocado = valor - valor_para_alocacoes

        estorno = EstornoPagamento.objects.create(
            pagamento=pagamento,
            valor=valor,
            valor_nao_alocado=valor_nao_alocado,
            motivo=motivo.strip(),
            registrado_por=usuario
        )
        # Reverte as alocações mais recentes primeiro.
        restante = valor_para_alocacoes
        parcelas_afetadas = set()
        reversoes_realizadas = []

        for alocacao in alocacoes:

            if restante <= Decimal("0.00"):
                break

            total_revertido = sum(
                (
                    reversao.valor
                    for reversao in alocacao.reversoes.all()
                ),
                Decimal("0.00")
            )

            disponivel = (
                alocacao.valor - total_revertido
            )

            if disponivel <= Decimal("0.00"):
                continue

            valor_reversao = min(
                restante,
                disponivel
            )

            reversao = EstornoAlocacao.objects.create(
                estorno=estorno,
                alocacao=alocacao,
                valor=valor_reversao
            )

            reversoes_realizadas.append({
                "estorno_alocacao_id": reversao.id,
                "alocacao_id": alocacao.id,
                "parcela_id": alocacao.parcela_id,
                "valor_revertido": str(valor_reversao),
            })

            parcelas_afetadas.add(alocacao.parcela_id)
            restante -= valor_reversao

        if restante > Decimal("0.00"):
            raise ValidationError(
                "Não foi possível concluir todas as reversões."
            )

        # Atualiza os saldos e status das parcelas.
        for parcela_id in parcelas_afetadas:

            parcela = Parcela.objects.select_for_update().get(
                pk=parcela_id
            )

            total_pago = parcela.valor_pago

            if total_pago >= parcela.valor:
                parcela.status = "PAGA"

            elif total_pago > Decimal("0.00"):
                parcela.status = "PARCIAL"

            else:
                parcela.status = "PENDENTE"

            parcela.save(
                update_fields=[
                    "status",
                    "atualizado_em"
                ]
            )

        # Recalcula o status da conta considerando
        # todos os pagamentos e estornos.
        total_bruto = (
            conta.pagamentos.aggregate(
                total=Sum("valor")
            )["total"] or Decimal("0.00")
        )

        total_estornado = (
            EstornoPagamento.objects.filter(
                pagamento__conta=conta
            ).aggregate(
                total=Sum("valor")
            )["total"] or Decimal("0.00")
        )

        total_pago_liquido = (
            total_bruto - total_estornado
        )

        if total_pago_liquido >= conta.valor_liquido:
            conta.status = "PAGO"

        elif total_pago_liquido > Decimal("0.00"):
            conta.status = "PARCIAL"

        else:
            conta.status = "PENDENTE"

        conta.save(
            update_fields=[
                "status",
                "atualizado_em"
            ]
        )

        # Registra o evento no histórico financeiro.
        HistoricoFinanceiro.objects.create(
            conta=conta,
            tipo_evento=(
                HistoricoFinanceiro.TipoEvento.PAGAMENTO_ESTORNADO
            ),
            descricao=(
                f"Estorno de R$ {valor} no pagamento "
                f"{pagamento.id}. Motivo: {motivo.strip()}"
            ),
            usuario=usuario,
            dados={
                "pagamento_id": pagamento.id,
                "estorno_id": estorno.id,
                "valor": str(valor),
                "valor_revertido_alocacoes": str(
                    valor_para_alocacoes
                ),
                "valor_nao_alocado": str(
                    valor - valor_para_alocacoes
                ),
                "reversoes_alocacoes": reversoes_realizadas,
                "motivo": motivo.strip()
            }
        )

        return estorno



def registrar_cancelamento_conta(
    *,
    conta_id,
    motivo,
    usuario
):
    """
    Cancela uma conta a receber de forma transacional,
    preservando o registro e registrando o responsável
    no histórico financeiro.
    """

    if not motivo or not motivo.strip():
        raise ValidationError({
            "motivo": "Informe o motivo do cancelamento."
        })

    if not usuario or not usuario.is_authenticated:
        raise ValidationError(
            "É necessário identificar o usuário responsável."
        )

    with transaction.atomic():

        conta = ContaReceber.objects.select_for_update().get(
            pk=conta_id
        )

        if conta.status == "CANCELADO":
            raise ValidationError(
                "Esta conta já está cancelada."
            )

        cancelamento = CancelamentoConta.objects.create(
            conta=conta,
            motivo=motivo.strip(),
            cancelado_por=usuario
        )

        HistoricoFinanceiro.objects.create(
            conta=conta,
            tipo_evento=HistoricoFinanceiro.TipoEvento.CONTA_CANCELADA,
            descricao=(
                f"Conta {conta.id} cancelada. "
                f"Motivo: {motivo.strip()}"
            ),
            usuario=usuario,
            dados={
                "conta_id": conta.id,
                "cancelamento_id": cancelamento.id,
                "motivo": motivo.strip()
            }
        )

        return cancelamento
