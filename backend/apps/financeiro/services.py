
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone
from django.utils.dateparse import parse_date

from apps.usuarios.access import usuario_tem_permissao_individual

from apps.financeiro.models import (
    ContaReceber,
    AlocacaoPagamento,
    CancelamentoConta,
    Pagamento,
    Parcela,
    EstornoPagamento,
    EstornoAlocacao,
    HistoricoFinanceiro,
    Unidade,
    HistoricoConfiguracaoUnidade,
    AcessoCaixa,
    HistoricoAcessoCaixa,
    Caixa,
    ConferenciaCaixa,
    HistoricoTurnoCaixa,
    MovimentacaoCaixa,
    OperadoraCartao,
    Maquininha,
    TaxaCartao,
    RecebivelCartao,
    EstornoRecebivelCartao,
    OcorrenciaFinanceiraExterna,
    Fornecedor,
    CategoriaDespesa,
    Despesa,
    RateioDespesa,
    HistoricoDespesa,
    ContaPagar,
    ParcelaPagar,
    PagamentoPagar,
    EstornoPagamentoPagar,
    HistoricoContaPagar,
    RegistroFinanceiroExternoPagar,
    RegistroEstornoExternoPagar,
    ZERO,
)


def gerar_recebiveis_cartao(*, pagamento, maquininha, numero_parcelas):
    """
    Gera um recebível por parcela de cartão, preservando os valores
    e as condições da taxa vigentes na data do pagamento.
    """

    centavo = Decimal("0.01")

    if pagamento.forma_pagamento not in (
        Pagamento.FormaPagamento.CARTAO_DEBITO,
        Pagamento.FormaPagamento.CARTAO_CREDITO,
    ):
        raise ValidationError({
            "forma_pagamento": "O pagamento não utiliza cartão."
        })

    try:
        numero_parcelas = int(numero_parcelas)
    except (TypeError, ValueError):
        raise ValidationError({
            "numero_parcelas": "Informe uma quantidade válida de parcelas."
        })

    if numero_parcelas < 1:
        raise ValidationError({
            "numero_parcelas": "A quantidade de parcelas deve ser positiva."
        })

    if (
        pagamento.forma_pagamento == Pagamento.FormaPagamento.CARTAO_DEBITO
        and numero_parcelas != 1
    ):
        raise ValidationError({
            "numero_parcelas": "Pagamento no débito deve possuir uma parcela."
        })

    modalidade = (
        TaxaCartao.Modalidade.DEBITO
        if pagamento.forma_pagamento == Pagamento.FormaPagamento.CARTAO_DEBITO
        else TaxaCartao.Modalidade.CREDITO
    )

    with transaction.atomic():
        pagamento = Pagamento.objects.select_for_update().get(
            pk=pagamento.pk
        )

        maquininha = Maquininha.objects.select_for_update().get(
            pk=maquininha.pk
        )

        if not maquininha.ativo:
            raise ValidationError({
                "maquininha_id": "A maquininha selecionada está inativa."
            })

        if RecebivelCartao.objects.filter(pagamento=pagamento).exists():
            raise ValidationError({
                "pagamento": "Este pagamento já possui recebíveis de cartão."
            })

        taxa = (
            TaxaCartao.objects.select_for_update()
            .filter(
                maquininha=maquininha,
                modalidade=modalidade,
                numero_parcelas=numero_parcelas,
                vigencia_inicio__lte=pagamento.data_pagamento,
            )
            .filter(
                Q(vigencia_fim__isnull=True)
                | Q(vigencia_fim__gte=pagamento.data_pagamento)
            )
            .first()
        )

        if not taxa:
            raise ValidationError({
                "taxa_cartao": (
                    "Não existe taxa vigente para esta maquininha, "
                    "modalidade e quantidade de parcelas na data do pagamento."
                )
            })

        valor_total = Decimal(str(pagamento.valor)).quantize(centavo)

        if valor_total <= ZERO:
            raise ValidationError({
                "valor": "O valor do pagamento deve ser positivo."
            })

        if valor_total < centavo * numero_parcelas:
            raise ValidationError({
                "numero_parcelas": (
                    "O valor não permite gerar parcelas com valores positivos."
                )
            })

        valor_base = (
            valor_total / Decimal(numero_parcelas)
        ).quantize(centavo, rounding=ROUND_HALF_UP)

        valores_brutos = []
        acumulado = ZERO

        for indice in range(numero_parcelas):
            if indice == numero_parcelas - 1:
                valor_parcela = valor_total - acumulado
            else:
                valor_parcela = valor_base
                acumulado += valor_parcela

            valores_brutos.append(valor_parcela)

        taxa_percentual_total = (
            valor_total * taxa.percentual / Decimal("100")
        ).quantize(centavo, rounding=ROUND_HALF_UP)

        taxas_percentuais = []
        acumulado_percentual = ZERO

        for indice, valor_bruto in enumerate(valores_brutos):
            if indice == numero_parcelas - 1:
                valor_taxa_percentual = (
                    taxa_percentual_total - acumulado_percentual
                )
            else:
                valor_taxa_percentual = (
                    valor_bruto * taxa.percentual / Decimal("100")
                ).quantize(centavo, rounding=ROUND_HALF_UP)
                acumulado_percentual += valor_taxa_percentual

            taxas_percentuais.append(valor_taxa_percentual)

        tarifa_base = (
            taxa.tarifa_fixa / Decimal(numero_parcelas)
        ).quantize(centavo, rounding=ROUND_HALF_UP)

        tarifas_rateadas = []
        acumulado_tarifa = ZERO

        for indice in range(numero_parcelas):
            if indice == numero_parcelas - 1:
                tarifa = taxa.tarifa_fixa - acumulado_tarifa
            else:
                tarifa = tarifa_base
                acumulado_tarifa += tarifa

            tarifas_rateadas.append(tarifa)

        recebiveis = []

        for indice in range(numero_parcelas):
            valor_bruto = valores_brutos[indice]
            tarifa_rateada = tarifas_rateadas[indice]
            valor_taxa = taxas_percentuais[indice] + tarifa_rateada
            valor_liquido = valor_bruto - valor_taxa

            if valor_liquido < ZERO:
                raise ValidationError({
                    "taxa_cartao": (
                        "As taxas cadastradas superam o valor bruto "
                        "de uma das parcelas."
                    )
                })

            data_prevista = pagamento.data_pagamento + timedelta(
                days=taxa.prazo_recebimento_dias + (30 * indice)
            )

            recebivel = RecebivelCartao(
                pagamento=pagamento,
                maquininha=maquininha,
                taxa_cartao=taxa,
                numero_parcela=indice + 1,
                total_parcelas=numero_parcelas,
                valor_bruto=valor_bruto,
                percentual_taxa=taxa.percentual,
                tarifa_fixa_rateada=tarifa_rateada,
                valor_taxa=valor_taxa,
                valor_liquido_previsto=valor_liquido,
                prazo_recebimento_dias=taxa.prazo_recebimento_dias,
                data_prevista_recebimento=data_prevista,
            )
            recebivel.save()
            recebiveis.append(recebivel)

        return recebiveis



def _distribuir_estorno_recebiveis_cartao(*, estorno):
    """
    Distribui o estorno bruto entre os recebíveis do pagamento.
    Prioriza PREVISTO e depois LIQUIDADO, sempre da última
    parcela para a primeira.
    """

    pagamento = estorno.pagamento

    recebiveis = list(
        RecebivelCartao.objects.select_for_update()
        .filter(pagamento=pagamento)
        .exclude(status=RecebivelCartao.Status.CANCELADO)
    )

    if not recebiveis:
        raise ValidationError({
            "pagamento": (
                "O pagamento com cartão não possui recebíveis "
                "registrados. Não é possível distribuir o estorno."
            )
        })

    distribuicoes = []
    restante = estorno.valor

    ordem_status = (
        RecebivelCartao.Status.PREVISTO,
        RecebivelCartao.Status.LIQUIDADO,
    )

    for status in ordem_status:
        grupo = sorted(
            (
                recebivel for recebivel in recebiveis
                if recebivel.status == status
            ),
            key=lambda item: (item.numero_parcela, item.pk),
            reverse=True,
        )

        for recebivel in grupo:
            if restante <= ZERO:
                break

            total_estornado = (
                EstornoRecebivelCartao.objects.filter(
                    recebivel=recebivel
                ).aggregate(
                    total=Sum("valor_bruto")
                )["total"] or ZERO
            )

            saldo_disponivel = (
                recebivel.valor_bruto - total_estornado
            )

            if saldo_disponivel <= ZERO:
                continue

            valor_distribuido = min(restante, saldo_disponivel)

            distribuicao = EstornoRecebivelCartao.objects.create(
                estorno=estorno,
                recebivel=recebivel,
                valor_bruto=valor_distribuido,
                status_recebivel_no_estorno=recebivel.status,
            )

            distribuicoes.append({
                "distribuicao_id": distribuicao.pk,
                "recebivel_id": recebivel.pk,
                "numero_parcela": recebivel.numero_parcela,
                "status_no_estorno": recebivel.status,
                "valor_bruto": str(valor_distribuido),
            })

            restante -= valor_distribuido

        if restante <= ZERO:
            break

    if restante > ZERO:
        raise ValidationError({
            "valor": (
                "O estorno ultrapassa o saldo bruto disponível "
                "nos recebíveis de cartão."
            )
        })

    return distribuicoes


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

        pagamento_referencia = Pagamento.objects.only(
            "conta_id"
        ).get(pk=pagamento_id)

        conta = ContaReceber.objects.select_for_update().get(
            pk=pagamento_referencia.conta_id
        )

        pagamento = Pagamento.objects.select_for_update().get(
            pk=pagamento_id,
            conta_id=conta.pk,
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

        distribuicoes_recebiveis_cartao = []
        pagamento_cartao_legado_sem_recebiveis = False

        if pagamento.forma_pagamento in (
            Pagamento.FormaPagamento.CARTAO_DEBITO,
            Pagamento.FormaPagamento.CARTAO_CREDITO,
        ):
            possui_recebiveis = (
                RecebivelCartao.objects.filter(
                    pagamento=pagamento
                ).exists()
            )

            if possui_recebiveis:
                distribuicoes_recebiveis_cartao = (
                    _distribuir_estorno_recebiveis_cartao(
                        estorno=estorno
                    )
                )
            else:
                pagamento_cartao_legado_sem_recebiveis = True
        # Recupera os dados financeiros originais do pagamento.
        movimentacao_original = (
            MovimentacaoCaixa.objects
            .select_related("caixa", "unidade")
            .filter(pagamento=pagamento)
            .first()
        )

        caixa_para_estorno = None
        unidade_ocorrencia = None
        movimentacao_estorno = None
        ocorrencia_externa = None
        caixa_id_historico = None

        historicos_pagamento = HistoricoFinanceiro.objects.filter(
            conta=conta,
            tipo_evento=(
                HistoricoFinanceiro.TipoEvento.PAGAMENTO_REGISTRADO
            ),
        ).order_by("-criado_em", "-id")

        for historico_pagamento in historicos_pagamento:
            dados_pagamento = historico_pagamento.dados or {}

            if dados_pagamento.get("pagamento_id") != pagamento.pk:
                continue

            unidade_id = dados_pagamento.get("unidade_id")
            caixa_id_historico = dados_pagamento.get("caixa_id")

            if unidade_id:
                unidade_ocorrencia = (
                    Unidade.objects.select_for_update()
                    .filter(pk=unidade_id)
                    .first()
                )

            break

        if (
            movimentacao_original
            and pagamento.forma_pagamento
            != Pagamento.FormaPagamento.TRANSFERENCIA
        ):
            unidade_ocorrencia = movimentacao_original.unidade

            if movimentacao_original.caixa.status == Caixa.Status.ABERTO:
                caixa_para_estorno = movimentacao_original.caixa

        elif (
            caixa_id_historico
            and pagamento.forma_pagamento
            != Pagamento.FormaPagamento.TRANSFERENCIA
        ):
            caixa_para_estorno = (
                Caixa.objects.select_for_update()
                .filter(
                    pk=caixa_id_historico,
                    status=Caixa.Status.ABERTO,
                )
                .first()
            )

        if (
            not caixa_para_estorno
            and unidade_ocorrencia
            and pagamento.forma_pagamento
            != Pagamento.FormaPagamento.TRANSFERENCIA
        ):
            caixa_para_estorno = (
                Caixa.objects.select_for_update()
                .filter(
                    unidade_id=unidade_ocorrencia.pk,
                    status=Caixa.Status.ABERTO,
                )
                .first()
            )

        if caixa_para_estorno:
            movimentacao_estorno = registrar_movimentacao_caixa(
                caixa_id=caixa_para_estorno.pk,
                usuario=usuario,
                natureza=MovimentacaoCaixa.Natureza.ESTORNO,
                origem=MovimentacaoCaixa.Origem.ESTORNO,
                forma_pagamento=pagamento.forma_pagamento,
                valor=valor,
                descricao=(
                    f"Estorno do pagamento #{pagamento.pk}: "
                    f"{motivo.strip()}"
                ),
                estorno_id=estorno.pk,
            )
        else:
            usuario_externo = (
                get_user_model().objects.select_for_update()
                .filter(pk=usuario.pk)
                .first()
            )

            if (
                not usuario_externo
                or not usuario_externo.is_active
                or usuario_externo.tipo != "ADMIN"
            ):
                raise ValidationError(
                    "Somente um ADMIN ativo pode registrar "
                    "estorno sem sessão de caixa aberta."
                )

            ocorrencia_externa = OcorrenciaFinanceiraExterna(
                unidade=unidade_ocorrencia,
                estorno=estorno,
                valor=valor,
                forma_pagamento=pagamento.forma_pagamento,
                motivo=motivo.strip(),
                responsavel=usuario_externo,
            )
            ocorrencia_externa._criada_por_servico = True
            ocorrencia_externa.save()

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
                "distribuicoes_recebiveis_cartao": (
                    distribuicoes_recebiveis_cartao
                ),
                "pagamento_cartao_legado_sem_recebiveis": (
                    pagamento_cartao_legado_sem_recebiveis
                ),
                "movimentacao_caixa_id": (
                    movimentacao_estorno.pk
                    if movimentacao_estorno else None
                ),
                "caixa_id": (
                    movimentacao_estorno.caixa_id
                    if movimentacao_estorno else None
                ),
                "ocorrencia_financeira_externa_id": (
                    ocorrencia_externa.pk
                    if ocorrencia_externa else None
                ),
                "unidade_id": (
                    movimentacao_estorno.unidade_id
                    if movimentacao_estorno
                    else (
                        ocorrencia_externa.unidade_id
                        if ocorrencia_externa else None
                    )
                ),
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


def _validar_administrador_caixa(usuario):
    """Valida quem pode administrar unidades e acessos ao caixa."""

    if (
        not usuario
        or not getattr(usuario, "is_authenticated", False)
        or not getattr(usuario, "is_active", False)
    ):
        raise ValidationError(
            "É necessário um usuário ativo e autenticado."
        )

    if getattr(usuario, "is_superuser", False):
        return

    if getattr(usuario, "tipo", None) != "ADMIN":
        raise ValidationError(
            "Somente administradores podem gerenciar acessos ao caixa."
        )

    if not usuario_tem_permissao_individual(
        usuario=usuario,
        app_label="financeiro",
        modelo="acessocaixa",
        operacao="change",
    ):
        raise ValidationError(
            "Você não possui permissão para gerenciar acessos ao caixa."
        )


def _salvar_acesso_caixa_por_servico(acesso):
    """Permite salvar o acesso somente durante a execução do serviço."""

    acesso._alteracao_autorizada_por_servico = True
    try:
        acesso.save()
    finally:
        del acesso._alteracao_autorizada_por_servico


def conceder_acesso_caixa(
    *,
    unidade_id,
    usuario_id,
    administrador,
    motivo="",
):
    """
    Concede ou reativa acesso operacional a uma unidade.
    Cada concessão gera um evento imutável de histórico.
    """

    _validar_administrador_caixa(administrador)

    with transaction.atomic():
        unidade = Unidade.objects.select_for_update().get(
            pk=unidade_id
        )

        usuario_alvo = get_user_model().objects.select_for_update().get(
            pk=usuario_id
        )

        acesso = (
            AcessoCaixa.objects.select_for_update()
            .filter(unidade=unidade, usuario=usuario_alvo)
            .first()
        )

        if acesso and acesso.ativo:
            raise ValidationError(
                "Este usuário já possui acesso ativo a esta unidade."
            )

        if acesso:
            acesso.ativo = True
            acesso.concedido_por = administrador
            acesso.concedido_em = timezone.now()
            acesso.revogado_por = None
            acesso.revogado_em = None
        else:
            acesso = AcessoCaixa(
                unidade=unidade,
                usuario=usuario_alvo,
                concedido_por=administrador,
            )

        _salvar_acesso_caixa_por_servico(acesso)

        HistoricoAcessoCaixa.objects.create(
            acesso=acesso,
            unidade=unidade,
            usuario=usuario_alvo,
            alterado_por=administrador,
            acao=HistoricoAcessoCaixa.Acao.CONCEDIDO,
            motivo=(motivo or "").strip(),
        )

        return acesso


def revogar_acesso_caixa(
    *,
    acesso_id,
    administrador,
    motivo="",
):
    """
    Revoga acesso operacional sem excluir o registro.
    A revogação e seu histórico são gravados na mesma transação.
    """

    _validar_administrador_caixa(administrador)

    with transaction.atomic():
        acesso = (
            AcessoCaixa.objects.select_for_update()
            .select_related("unidade", "usuario")
            .get(pk=acesso_id)
        )

        if not acesso.ativo:
            raise ValidationError(
                "Este acesso já está revogado."
            )

        acesso.ativo = False
        acesso.revogado_por = administrador
        acesso.revogado_em = timezone.now()

        _salvar_acesso_caixa_por_servico(acesso)

        HistoricoAcessoCaixa.objects.create(
            acesso=acesso,
            unidade=acesso.unidade,
            usuario=acesso.usuario,
            alterado_por=administrador,
            acao=HistoricoAcessoCaixa.Acao.REVOGADO,
            motivo=(motivo or "").strip(),
        )

        return acesso


def _obter_usuario_operador_caixa(
    usuario, *, bloqueado=True, permitir_financeiro=False
):
    """Obtém o usuário atual e valida seu perfil operacional."""

    if hasattr(usuario, "is_authenticated") and not usuario.is_authenticated:
        raise ValidationError("É necessário um usuário autenticado.")

    usuario_id = getattr(usuario, "pk", usuario)
    if not usuario_id:
        raise ValidationError("Usuário inválido.")

    User = get_user_model()
    consulta = User.objects.select_for_update() if bloqueado else User.objects

    try:
        operador = consulta.get(pk=usuario_id)
    except User.DoesNotExist:
        raise ValidationError("O usuário informado não existe.")

    if not operador.is_active:
        raise ValidationError("Usuários inativos não podem operar o caixa.")

    perfis_permitidos = ("ADMIN", "RECEP")
    if permitir_financeiro:
        perfis_permitidos += ("FINANCEIRO",)

    if operador.tipo not in perfis_permitidos:
        raise ValidationError(
            "Perfil sem autorização para esta operação de caixa."
        )

    return operador


def _obter_acesso_operacional_caixa(*, unidade, usuario, bloqueado=True):
    consulta = (
        AcessoCaixa.objects.select_for_update()
        if bloqueado
        else AcessoCaixa.objects
    )
    acesso = (
        consulta.filter(unidade=unidade, usuario=usuario, ativo=True)
        .first()
    )
    if not acesso:
        raise ValidationError(
            "O usuário não possui acesso operacional ativo a esta unidade."
        )
    return acesso


def abrir_caixa(*, unidade_id, usuario, fundo_inicial, observacao=""):
    """Abre uma sessão para um usuário autorizado na unidade."""

    try:
        valor_inicial = Decimal(str(fundo_inicial))
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError("Informe um fundo inicial válido.")

    if not valor_inicial.is_finite() or valor_inicial < Decimal("0"):
        raise ValidationError("O fundo inicial não pode ser negativo ou inválido.")

    with transaction.atomic():
        try:
            unidade = Unidade.objects.select_for_update().get(pk=unidade_id)
        except Unidade.DoesNotExist:
            raise ValidationError("A unidade informada não existe.")

        if not unidade.ativo:
            raise ValidationError("Não é possível abrir caixa em unidade inativa.")

        configuracoes_obrigatorias = {
            "limite_dinheiro_fisico": "limite de dinheiro físico",
            "limite_comprovante_despesa": "limite para exigência de comprovantes",
            "prazo_prestacao_adiantamento_dias": "prazo de prestação de adiantamentos",
        }
        configuracoes_pendentes = [
            descricao
            for campo, descricao in configuracoes_obrigatorias.items()
            if getattr(unidade, campo) is None
        ]

        if configuracoes_pendentes:
            raise ValidationError(
                "Configure a unidade antes de abrir o caixa. "
                "Parâmetros pendentes: "
                + ", ".join(configuracoes_pendentes)
                + "."
            )

        operador = _obter_usuario_operador_caixa(usuario)
        _obter_acesso_operacional_caixa(unidade=unidade, usuario=operador)

        caixa = Caixa(
            unidade=unidade,
            status=Caixa.Status.ABERTO,
            aberto_por=operador,
            responsavel_atual=operador,
            fundo_inicial=valor_inicial,
            observacao_abertura=(observacao or "").strip(),
        )
        caixa._alteracao_autorizada_por_servico = True
        try:
            caixa.save()
        finally:
            del caixa._alteracao_autorizada_por_servico

        return caixa


def transferir_responsabilidade_caixa(
    *,
    caixa_id,
    novo_responsavel_id,
    transferido_por,
    observacao="",
):
    """Transfere a responsabilidade e registra o histórico atomicamente."""

    with transaction.atomic():
        try:
            caixa = Caixa.objects.select_for_update().get(pk=caixa_id)
        except Caixa.DoesNotExist:
            raise ValidationError("A sessão de caixa informada não existe.")

        if caixa.status != Caixa.Status.ABERTO:
            raise ValidationError("Só é possível transferir um caixa aberto.")

        unidade = Unidade.objects.select_for_update().get(pk=caixa.unidade_id)
        operador = _obter_usuario_operador_caixa(transferido_por)
        novo_responsavel = _obter_usuario_operador_caixa(novo_responsavel_id)

        acesso_atual = (
            AcessoCaixa.objects.select_for_update()
            .filter(
                unidade=unidade,
                usuario_id=caixa.responsavel_atual_id,
                ativo=True,
            )
            .first()
        )

        _obter_acesso_operacional_caixa(unidade=unidade, usuario=operador)
        _obter_acesso_operacional_caixa(
            unidade=unidade,
            usuario=novo_responsavel,
        )

        if acesso_atual and operador.pk != caixa.responsavel_atual_id:
            raise ValidationError(
                "A transferência deve ser realizada pelo responsável atual."
            )

        if novo_responsavel.pk == caixa.responsavel_atual_id:
            raise ValidationError(
                "O novo responsável precisa ser diferente do atual."
            )

        historico = HistoricoTurnoCaixa(
            caixa=caixa,
            responsavel_anterior_id=caixa.responsavel_atual_id,
            novo_responsavel=novo_responsavel,
            transferido_por=operador,
            observacao=(observacao or "").strip(),
        )
        historico.save()

        caixa.responsavel_atual = novo_responsavel
        caixa._alteracao_autorizada_por_servico = True
        try:
            caixa.save()
        finally:
            del caixa._alteracao_autorizada_por_servico

        return caixa


def configurar_unidade(
    *,
    unidade_id,
    administrador,
    limite_dinheiro_fisico,
    limite_comprovante_despesa,
    prazo_prestacao_adiantamento_dias,
    motivo,
):
    """Altera configurações da unidade e registra histórico atomicamente."""

    motivo = (motivo or "").strip()
    if not motivo:
        raise ValidationError("O motivo da configuração é obrigatório.")

    try:
        limite_dinheiro = Decimal(str(limite_dinheiro_fisico))
        limite_comprovante = Decimal(str(limite_comprovante_despesa))
        prazo_decimal = Decimal(str(prazo_prestacao_adiantamento_dias))
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError("Informe valores válidos para as configurações.")

    if (
        not limite_dinheiro.is_finite()
        or limite_dinheiro < Decimal("0.00")
        or not limite_comprovante.is_finite()
        or limite_comprovante < Decimal("0.00")
    ):
        raise ValidationError(
            "Os limites financeiros devem ser válidos e não negativos."
        )

    if (
        not prazo_decimal.is_finite()
        or prazo_decimal != prazo_decimal.to_integral_value()
        or prazo_decimal < Decimal("1")
    ):
        raise ValidationError(
            "O prazo deve ser um número inteiro de dias, no mínimo 1."
        )

    prazo = int(prazo_decimal)

    with transaction.atomic():
        User = get_user_model()

        try:
            administrador_atual = User.objects.select_for_update().get(
                pk=administrador.pk
            )
        except (AttributeError, User.DoesNotExist):
            raise ValidationError("Administrador inválido.")

        if (
            not administrador_atual.is_authenticated
            or not administrador_atual.is_active
        ):
            raise ValidationError(
                "É necessário um usuário ativo e autenticado."
            )

        if administrador_atual.tipo != "ADMIN":
            raise ValidationError(
                "Somente usuários ADMIN podem configurar unidades."
            )

        if not usuario_tem_permissao_individual(
            usuario=administrador_atual,
            app_label="financeiro",
            modelo="unidade",
            operacao="change",
        ):
            raise ValidationError(
                "Você não possui permissão para configurar unidades."
            )

        try:
            unidade = Unidade.objects.select_for_update().get(pk=unidade_id)
        except Unidade.DoesNotExist:
            raise ValidationError("A unidade informada não existe.")

        configuracoes = (
            (
                HistoricoConfiguracaoUnidade.Configuracao.LIMITE_DINHEIRO,
                "limite_dinheiro_fisico",
                limite_dinheiro,
            ),
            (
                HistoricoConfiguracaoUnidade.Configuracao.LIMITE_COMPROVANTE,
                "limite_comprovante_despesa",
                limite_comprovante,
            ),
            (
                HistoricoConfiguracaoUnidade.Configuracao.PRAZO_ADIANTAMENTO,
                "prazo_prestacao_adiantamento_dias",
                prazo,
            ),
        )

        alteracoes = []

        for tipo, campo, novo_valor in configuracoes:
            valor_anterior = getattr(unidade, campo)
            if valor_anterior != novo_valor:
                alteracoes.append((tipo, campo, valor_anterior, novo_valor))

        if not alteracoes:
            raise ValidationError("Nenhuma configuração foi alterada.")

        unidade._configuracao_autorizada_por_servico = True
        try:
            for _, campo, _, novo_valor in alteracoes:
                setattr(unidade, campo, novo_valor)
            unidade.save()
        finally:
            del unidade._configuracao_autorizada_por_servico

        for tipo, _, valor_anterior, novo_valor in alteracoes:
            anterior = (
                format(valor_anterior, ".2f")
                if isinstance(valor_anterior, Decimal)
                else "" if valor_anterior is None else str(valor_anterior)
            )
            novo = (
                format(novo_valor, ".2f")
                if isinstance(novo_valor, Decimal)
                else str(novo_valor)
            )

            HistoricoConfiguracaoUnidade.objects.create(
                unidade=unidade,
                configuracao=tipo,
                valor_anterior=anterior,
                valor_novo=novo,
                motivo=motivo,
                alterado_por=administrador_atual,
            )

        return unidade


def _validar_administrador_unidade(administrador, operacao):
    """Valida ADMIN ativo e sua permissão individual sobre unidades."""

    if not administrador or not getattr(administrador, "pk", None):
        raise ValidationError("Administrador inválido.")

    User = get_user_model()

    try:
        atual = User.objects.select_for_update().get(pk=administrador.pk)
    except User.DoesNotExist:
        raise ValidationError("Administrador não encontrado.")

    if not atual.is_active:
        raise ValidationError("É necessário um usuário ativo.")

    if atual.tipo != "ADMIN":
        raise ValidationError("Somente usuários ADMIN podem administrar unidades.")

    if not usuario_tem_permissao_individual(
        usuario=atual,
        app_label="financeiro",
        modelo="unidade",
        operacao=operacao,
    ):
        raise ValidationError("Você não possui permissão para esta operação.")

    return atual


def criar_unidade(*, administrador, nome, codigo="", endereco="", telefone=""):
    """Cria uma unidade sem configurar automaticamente seus limites financeiros."""

    with transaction.atomic():
        atual = _validar_administrador_unidade(administrador, "add")

        nome = (nome or "").strip()
        if not nome:
            raise ValidationError("O nome da unidade é obrigatório.")

        unidade = Unidade(
            nome=nome,
            codigo=(codigo or "").strip(),
            endereco=(endereco or "").strip(),
            telefone=(telefone or "").strip(),
            criado_por=atual,
        )
        unidade.save()
        return unidade


def editar_unidade(*, unidade_id, administrador, nome=None, codigo=None,
                   endereco=None, telefone=None):
    """Edita somente os dados cadastrais básicos da unidade."""

    with transaction.atomic():
        _validar_administrador_unidade(administrador, "change")

        try:
            unidade = Unidade.objects.select_for_update().get(pk=unidade_id)
        except Unidade.DoesNotExist:
            raise ValidationError("A unidade informada não existe.")

        alteracoes = {
            "nome": nome,
            "codigo": codigo,
            "endereco": endereco,
            "telefone": telefone,
        }

        mudou = False
        for campo, valor in alteracoes.items():
            if valor is None:
                continue
            if isinstance(valor, str):
                valor = valor.strip()
            if getattr(unidade, campo) != valor:
                setattr(unidade, campo, valor)
                mudou = True

        if not mudou:
            raise ValidationError("Nenhum dado cadastral foi alterado.")

        unidade.save()
        return unidade


def desativar_unidade(*, unidade_id, administrador):
    """Desativa a unidade sem excluir seus registros ou histórico."""

    with transaction.atomic():
        _validar_administrador_unidade(administrador, "change")

        try:
            unidade = Unidade.objects.select_for_update().get(pk=unidade_id)
        except Unidade.DoesNotExist:
            raise ValidationError("A unidade informada não existe.")

        if not unidade.ativo:
            raise ValidationError("Esta unidade já está desativada.")

        unidade.ativo = False
        unidade.save()
        return unidade


def _saldo_dinheiro_caixa(*, caixa):
    """Calcula o saldo físico, sem incluir PIX, cartões ou transferências."""

    saldo = caixa.fundo_inicial or Decimal("0.00")

    movimentacoes = MovimentacaoCaixa.objects.filter(
        caixa=caixa,
        forma_pagamento=MovimentacaoCaixa.FormaPagamento.DINHEIRO,
    ).values_list("natureza", "valor")

    entradas = {
        MovimentacaoCaixa.Natureza.ENTRADA,
        MovimentacaoCaixa.Natureza.SUPRIMENTO,
    }
    saidas = {
        MovimentacaoCaixa.Natureza.SAIDA,
        MovimentacaoCaixa.Natureza.SANGRIA,
        MovimentacaoCaixa.Natureza.ESTORNO,
    }

    for natureza, valor in movimentacoes:
        if natureza in entradas:
            saldo += valor
        elif natureza in saidas:
            saldo -= valor

    return saldo


def registrar_movimentacao_caixa(
    *,
    caixa_id,
    usuario,
    natureza,
    origem,
    forma_pagamento,
    valor,
    descricao,
    pagamento_id=None,
    estorno_id=None,
    pagamento_pagar_id=None,
    estorno_pagar_id=None,
    destino_sangria="",
    recebedor_sangria="",
    entregue_a_terceiro=False,
    origem_suprimento="",
    entregador_suprimento="",
):
    """Registra movimentação imutável com validação transacional."""

    try:
        valor = Decimal(str(valor))
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError({"valor": "Informe um valor válido."})

    if not valor.is_finite() or valor <= Decimal("0.00"):
        raise ValidationError({"valor": "O valor deve ser maior que zero."})

    descricao = (descricao or "").strip()
    if not descricao:
        raise ValidationError({"descricao": "Informe a descrição ou justificativa."})

    with transaction.atomic():
        try:
            caixa = Caixa.objects.select_for_update().get(pk=caixa_id)
        except Caixa.DoesNotExist:
            raise ValidationError({"caixa_id": "A sessão de caixa não existe."})

        unidade = Unidade.objects.select_for_update().get(pk=caixa.unidade_id)

        if not unidade.ativo:
            raise ValidationError("A unidade está inativa.")
        if caixa.status != Caixa.Status.ABERTO:
            raise ValidationError("Não é possível movimentar um caixa fechado.")

        permitir_financeiro = origem in (
            MovimentacaoCaixa.Origem.PAGAMENTO_FORNECEDOR,
            MovimentacaoCaixa.Origem.DEVOLUCAO_FORNECEDOR,
        )
        operador = _obter_usuario_operador_caixa(
            usuario,
            permitir_financeiro=permitir_financeiro,
        )
        _obter_acesso_operacional_caixa(
            unidade=unidade,
            usuario=operador,
        )

        pagamento = None
        if pagamento_id is not None:
            try:
                pagamento = Pagamento.objects.select_for_update().get(
                    pk=pagamento_id
                )
            except Pagamento.DoesNotExist:
                raise ValidationError({"pagamento_id": "Pagamento não encontrado."})

        estorno = None
        if estorno_id is not None:
            try:
                estorno = EstornoPagamento.objects.select_for_update().get(
                    pk=estorno_id
                )
            except EstornoPagamento.DoesNotExist:
                raise ValidationError({"estorno_id": "Estorno não encontrado."})

        pagamento_pagar = None
        if pagamento_pagar_id is not None:
            try:
                pagamento_pagar = (
                    PagamentoPagar.objects.select_for_update().get(
                        pk=pagamento_pagar_id
                    )
                )
            except PagamentoPagar.DoesNotExist:
                raise ValidationError({
                    "pagamento_pagar_id": "Pagamento de fornecedor não encontrado."
                })

        estorno_pagar = None
        if estorno_pagar_id is not None:
            try:
                estorno_pagar = (
                    EstornoPagamentoPagar.objects.select_for_update().get(
                        pk=estorno_pagar_id
                    )
                )
            except EstornoPagamentoPagar.DoesNotExist:
                raise ValidationError({
                    "estorno_pagar_id": "Estorno de fornecedor não encontrado."
                })

        movimentacao = MovimentacaoCaixa(
            unidade=unidade,
            caixa=caixa,
            natureza=natureza,
            origem=origem,
            forma_pagamento=forma_pagamento,
            valor=valor,
            descricao=descricao,
            responsavel=operador,
            pagamento=pagamento,
            estorno=estorno,
            pagamento_pagar=pagamento_pagar,
            estorno_pagar=estorno_pagar,
            destino_sangria=(destino_sangria or "").strip(),
            recebedor_sangria=(recebedor_sangria or "").strip(),
            entregue_a_terceiro=entregue_a_terceiro,
            origem_suprimento=(origem_suprimento or "").strip(),
            entregador_suprimento=(entregador_suprimento or "").strip(),
        )

        saldo_atual = _saldo_dinheiro_caixa(caixa=caixa)
        saldo_projetado = saldo_atual

        if forma_pagamento == MovimentacaoCaixa.FormaPagamento.DINHEIRO:
            if natureza in (
                MovimentacaoCaixa.Natureza.ENTRADA,
                MovimentacaoCaixa.Natureza.SUPRIMENTO,
            ):
                saldo_projetado += valor
            elif natureza in (
                MovimentacaoCaixa.Natureza.SAIDA,
                MovimentacaoCaixa.Natureza.SANGRIA,
                MovimentacaoCaixa.Natureza.ESTORNO,
            ):
                saldo_projetado -= valor

            if saldo_projetado < Decimal("0.00"):
                raise ValidationError({
                    "valor": "A movimentação deixaria o dinheiro físico negativo."
                })

        limite = unidade.limite_dinheiro_fisico
        movimentacao.saldo_dinheiro_apos = saldo_projetado
        movimentacao.alerta_limite_dinheiro = (
            limite is not None and saldo_projetado > limite
        )

        movimentacao._criada_por_servico = True
        movimentacao.save()

        return movimentacao

def fechar_caixa(
    *,
    caixa_id,
    usuario,
    saldo_dinheiro_contado,
    justificativa_divergencia="",
    observacao="",
):
    """Confere e fecha uma sessão de caixa em uma única transação."""

    try:
        saldo_dinheiro_contado = Decimal(str(saldo_dinheiro_contado))
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError({
            "saldo_dinheiro_contado": "Informe um valor válido."
        })

    if (
        not saldo_dinheiro_contado.is_finite()
        or saldo_dinheiro_contado < Decimal("0.00")
    ):
        raise ValidationError({
            "saldo_dinheiro_contado": "O dinheiro contado não pode ser negativo."
        })

    justificativa_divergencia = (justificativa_divergencia or "").strip()
    observacao = (observacao or "").strip()

    def somar(forma, natureza):
        return (
            MovimentacaoCaixa.objects.filter(
                caixa=caixa,
                forma_pagamento=forma,
                natureza=natureza,
            ).aggregate(total=Sum("valor"))["total"]
            or Decimal("0.00")
        )

    with transaction.atomic():
        try:
            caixa = Caixa.objects.select_for_update().get(pk=caixa_id)
        except Caixa.DoesNotExist:
            raise ValidationError({"caixa_id": "A sessão de caixa não existe."})

        unidade = Unidade.objects.select_for_update().get(pk=caixa.unidade_id)

        if caixa.status != Caixa.Status.ABERTO:
            raise ValidationError("Esta sessão de caixa já está fechada.")

        if not unidade.ativo:
            raise ValidationError("Não é possível fechar caixa de unidade inativa.")

        operador = _obter_usuario_operador_caixa(usuario)
        _obter_acesso_operacional_caixa(unidade=unidade, usuario=operador)

        if ConferenciaCaixa.objects.filter(caixa=caixa).exists():
            raise ValidationError("Esta sessão já possui uma conferência registrada.")

        dinheiro = MovimentacaoCaixa.FormaPagamento.DINHEIRO
        pix = MovimentacaoCaixa.FormaPagamento.PIX
        debito = MovimentacaoCaixa.FormaPagamento.DEBITO
        credito = MovimentacaoCaixa.FormaPagamento.CREDITO
        natureza = MovimentacaoCaixa.Natureza

        dinheiro_entradas = somar(dinheiro, natureza.ENTRADA)
        dinheiro_suprimentos = somar(dinheiro, natureza.SUPRIMENTO)
        dinheiro_saidas = somar(dinheiro, natureza.SAIDA)
        dinheiro_sangrias = somar(dinheiro, natureza.SANGRIA)
        dinheiro_estornos = somar(dinheiro, natureza.ESTORNO)

        saldo_esperado = _saldo_dinheiro_caixa(caixa=caixa)
        diferenca = saldo_dinheiro_contado - saldo_esperado

        pix_entradas = somar(pix, natureza.ENTRADA)
        pix_estornos = somar(pix, natureza.ESTORNO)
        debito_entradas = somar(debito, natureza.ENTRADA)
        debito_estornos = somar(debito, natureza.ESTORNO)
        credito_entradas = somar(credito, natureza.ENTRADA)
        credito_estornos = somar(credito, natureza.ESTORNO)

        conferencia = ConferenciaCaixa(
            caixa=caixa,
            dinheiro_entradas=dinheiro_entradas,
            dinheiro_suprimentos=dinheiro_suprimentos,
            dinheiro_saidas=dinheiro_saidas,
            dinheiro_sangrias=dinheiro_sangrias,
            dinheiro_estornos=dinheiro_estornos,
            saldo_dinheiro_esperado=saldo_esperado,
            saldo_dinheiro_contado=saldo_dinheiro_contado,
            diferenca_dinheiro=diferenca,
            pix_entradas=pix_entradas,
            pix_estornos=pix_estornos,
            pix_liquido=pix_entradas - pix_estornos,
            debito_entradas=debito_entradas,
            debito_estornos=debito_estornos,
            debito_liquido=debito_entradas - debito_estornos,
            credito_entradas=credito_entradas,
            credito_estornos=credito_estornos,
            credito_liquido=credito_entradas - credito_estornos,
            observacao=observacao,
            justificativa_divergencia=justificativa_divergencia,
        )
        conferencia._criada_por_servico = True
        conferencia.save()

        caixa.status = Caixa.Status.FECHADO
        caixa.fechado_por = operador
        caixa.fechado_em = timezone.now()
        caixa.observacao_fechamento = observacao
        caixa._alteracao_autorizada_por_servico = True
        caixa._fechamento_autorizado_por_servico = True
        caixa.save()

        return caixa


def resumo_caixa(*, caixa_id, usuario):
    """Retorna o resumo financeiro de uma sessão aberta, sem alterá-la."""

    try:
        caixa = Caixa.objects.select_related("unidade").get(pk=caixa_id)
    except Caixa.DoesNotExist:
        raise ValidationError({"caixa_id": "A sessão de caixa não existe."})

    unidade = caixa.unidade

    if caixa.status != Caixa.Status.ABERTO:
        raise ValidationError("O resumo operacional exige uma sessão de caixa aberta.")

    if not unidade.ativo:
        raise ValidationError("A unidade desta sessão está inativa.")

    operador = _obter_usuario_operador_caixa(usuario, bloqueado=False)
    _obter_acesso_operacional_caixa(
        unidade=unidade,
        usuario=operador,
        bloqueado=False,
    )

    def somar(forma, natureza):
        return (
            MovimentacaoCaixa.objects.filter(
                caixa=caixa,
                forma_pagamento=forma,
                natureza=natureza,
            ).aggregate(total=Sum("valor"))["total"]
            or Decimal("0.00")
        )

    natureza = MovimentacaoCaixa.Natureza
    forma = MovimentacaoCaixa.FormaPagamento

    dinheiro_entradas = somar(forma.DINHEIRO, natureza.ENTRADA)
    dinheiro_suprimentos = somar(forma.DINHEIRO, natureza.SUPRIMENTO)
    dinheiro_saidas = somar(forma.DINHEIRO, natureza.SAIDA)
    dinheiro_sangrias = somar(forma.DINHEIRO, natureza.SANGRIA)
    dinheiro_estornos = somar(forma.DINHEIRO, natureza.ESTORNO)

    pix_entradas = somar(forma.PIX, natureza.ENTRADA)
    pix_estornos = somar(forma.PIX, natureza.ESTORNO)

    debito_entradas = somar(forma.DEBITO, natureza.ENTRADA)
    debito_estornos = somar(forma.DEBITO, natureza.ESTORNO)

    credito_entradas = somar(forma.CREDITO, natureza.ENTRADA)
    credito_estornos = somar(forma.CREDITO, natureza.ESTORNO)

    return {
        "caixa_id": caixa.id,
        "status": caixa.status,
        "fundo_inicial": caixa.fundo_inicial,
        "dinheiro_entradas": dinheiro_entradas,
        "dinheiro_suprimentos": dinheiro_suprimentos,
        "dinheiro_saidas": dinheiro_saidas,
        "dinheiro_sangrias": dinheiro_sangrias,
        "dinheiro_estornos": dinheiro_estornos,
        "saldo_dinheiro_esperado": _saldo_dinheiro_caixa(caixa=caixa),
        "pix_entradas": pix_entradas,
        "pix_estornos": pix_estornos,
        "pix_liquido": pix_entradas - pix_estornos,
        "debito_entradas": debito_entradas,
        "debito_estornos": debito_estornos,
        "debito_liquido": debito_entradas - debito_estornos,
        "credito_entradas": credito_entradas,
        "credito_estornos": credito_estornos,
        "credito_liquido": credito_entradas - credito_estornos,
    }


def _validar_usuario_despesa(usuario, modelo, operacao):
    """Valida usuário ativo e permissão individual para despesas."""

    if not usuario or not getattr(usuario, "pk", None):
        raise ValidationError("Usuário inválido.")

    User = get_user_model()

    try:
        atual = User.objects.select_for_update().get(pk=usuario.pk)
    except User.DoesNotExist:
        raise ValidationError("Usuário não encontrado.")

    if not atual.is_active:
        raise ValidationError("É necessário um usuário ativo.")

    if not usuario_tem_permissao_individual(
        usuario=atual,
        app_label="financeiro",
        modelo=modelo,
        operacao=operacao,
    ):
        raise ValidationError("Você não possui permissão para esta operação.")

    return atual


def _decimal_despesa(valor, campo="valor"):
    try:
        resultado = Decimal(str(valor))
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError({campo: "Informe um valor monetário válido."})

    if not resultado.is_finite() or resultado <= 0:
        raise ValidationError({campo: "O valor deve ser maior que zero."})

    if resultado != resultado.quantize(Decimal("0.01")):
        raise ValidationError({campo: "Utilize no máximo duas casas decimais."})

    return resultado


def _normalizar_rateios_despesa(rateios, valor_total):
    if not isinstance(rateios, (list, tuple)) or not rateios:
        raise ValidationError(
            {"rateios": "Informe pelo menos uma unidade para o rateio."}
        )

    normalizados = []
    unidades = set()
    total = ZERO

    for item in rateios:
        if not isinstance(item, dict):
            raise ValidationError({"rateios": "Formato de rateio inválido."})

        try:
            unidade_id = int(item["unidade_id"])
        except (KeyError, TypeError, ValueError):
            raise ValidationError(
                {"rateios": "Cada rateio deve informar uma unidade válida."}
            )

        if unidade_id <= 0 or unidade_id in unidades:
            raise ValidationError(
                {"rateios": "Não repita unidades no rateio."}
            )

        valor = _decimal_despesa(item.get("valor"), "rateios")
        unidades.add(unidade_id)
        total += valor
        normalizados.append((unidade_id, valor))

    if total != valor_total:
        raise ValidationError(
            {"rateios": "A soma dos rateios deve ser exatamente igual ao valor total."}
        )

    return normalizados


def _obter_unidades_rateio_ativas(rateios):
    unidades = {}

    for unidade_id, valor in rateios:
        try:
            unidade = Unidade.objects.select_for_update().get(pk=unidade_id)
        except Unidade.DoesNotExist:
            raise ValidationError(
                {"rateios": f"A unidade {unidade_id} não foi encontrada."}
            )

        if not unidade.ativo:
            raise ValidationError(
                {"rateios": f"A unidade {unidade.nome} está inativa."}
            )

        unidades[unidade_id] = (unidade, valor)

    return unidades


def _dados_despesa_historico(despesa):
    rateios = despesa.rateios.select_related("unidade").order_by("unidade_id")
    return {
        "fornecedor_id": despesa.fornecedor_id,
        "categoria_id": despesa.categoria_id,
        "descricao": despesa.descricao,
        "valor_total": str(despesa.valor_total),
        "data_emissao": despesa.data_emissao.isoformat(),
        "data_vencimento": despesa.data_vencimento.isoformat(),
        "status": despesa.status,
        "observacoes": despesa.observacoes,
        "rateios": [
            {
                "unidade_id": item.unidade_id,
                "unidade": item.unidade.nome,
                "valor": str(item.valor),
            }
            for item in rateios
        ],
    }


def _registrar_historico_despesa(
    *, despesa, tipo_evento, descricao, usuario, motivo="", dados=None
):
    HistoricoDespesa.objects.create(
        despesa=despesa,
        tipo_evento=tipo_evento,
        descricao=descricao,
        usuario=usuario,
        motivo=motivo,
        dados=dados or {},
    )


def criar_despesa(
    *,
    usuario,
    fornecedor_id,
    categoria_id,
    descricao,
    valor_total,
    data_vencimento,
    rateios,
    data_emissao=None,
    observacoes="",
):
    """Cria uma despesa em preparação com rateios validados."""

    with transaction.atomic():
        usuario_atual = _validar_usuario_despesa(
            usuario, "despesa", "add"
        )
        _validar_usuario_despesa(
            usuario_atual, "rateiodespesa", "add"
        )

        try:
            fornecedor = Fornecedor.objects.select_for_update().get(
                pk=fornecedor_id, ativo=True
            )
        except (Fornecedor.DoesNotExist, TypeError, ValueError):
            raise ValidationError(
                {"fornecedor": "Selecione um fornecedor ativo."}
            )

        try:
            categoria = CategoriaDespesa.objects.select_for_update().get(
                pk=categoria_id, ativo=True
            )
        except (CategoriaDespesa.DoesNotExist, TypeError, ValueError):
            raise ValidationError(
                {"categoria": "Selecione uma categoria ativa."}
            )

        total = _decimal_despesa(valor_total, "valor_total")
        rateios_normalizados = _normalizar_rateios_despesa(
            rateios, total
        )
        unidades = _obter_unidades_rateio_ativas(rateios_normalizados)

        despesa = Despesa(
            fornecedor=fornecedor,
            categoria=categoria,
            descricao=descricao,
            valor_total=total,
            data_emissao=data_emissao or timezone.localdate(),
            data_vencimento=data_vencimento,
            observacoes=observacoes or "",
            status=Despesa.Status.RASCUNHO,
            criado_por=usuario_atual,
        )
        despesa._criada_por_servico = True
        despesa.save()

        for unidade_id, (unidade, valor) in unidades.items():
            rateio = RateioDespesa(
                despesa=despesa,
                unidade=unidade,
                valor=valor,
            )
            rateio._salvo_por_servico = True
            rateio.save()

        _registrar_historico_despesa(
            despesa=despesa,
            tipo_evento=HistoricoDespesa.TipoEvento.DESPESA_CRIADA,
            descricao="Despesa criada em preparação.",
            usuario=usuario_atual,
            dados={"depois": _dados_despesa_historico(despesa)},
        )
        return despesa


def editar_despesa(
    *,
    despesa_id,
    usuario,
    fornecedor_id=None,
    categoria_id=None,
    descricao=None,
    valor_total=None,
    data_emissao=None,
    data_vencimento=None,
    observacoes=None,
    rateios=None,
):
    """Edita uma despesa e seus rateios enquanto estiver em preparação."""

    with transaction.atomic():
        usuario_atual = _validar_usuario_despesa(
            usuario, "despesa", "change"
        )

        try:
            despesa = Despesa.objects.select_for_update().get(pk=despesa_id)
        except Despesa.DoesNotExist:
            raise ValidationError("Despesa não encontrada.")

        if despesa.status != Despesa.Status.RASCUNHO:
            raise ValidationError(
                "Somente despesas em preparação podem ser editadas."
            )

        dados_antes = _dados_despesa_historico(despesa)
        rateios_antes = dados_antes["rateios"]

        if fornecedor_id is not None:
            try:
                despesa.fornecedor = Fornecedor.objects.select_for_update().get(
                    pk=fornecedor_id, ativo=True
                )
            except (Fornecedor.DoesNotExist, TypeError, ValueError):
                raise ValidationError(
                    {"fornecedor": "Selecione um fornecedor ativo."}
                )

        if categoria_id is not None:
            try:
                despesa.categoria = (
                    CategoriaDespesa.objects.select_for_update().get(
                        pk=categoria_id, ativo=True
                    )
                )
            except (CategoriaDespesa.DoesNotExist, TypeError, ValueError):
                raise ValidationError(
                    {"categoria": "Selecione uma categoria ativa."}
                )

        if descricao is not None:
            despesa.descricao = descricao

        if valor_total is not None:
            despesa.valor_total = _decimal_despesa(
                valor_total, "valor_total"
            )

        if data_emissao is not None:
            despesa.data_emissao = data_emissao

        if data_vencimento is not None:
            despesa.data_vencimento = data_vencimento

        if observacoes is not None:
            despesa.observacoes = observacoes

        if rateios is not None:
            _validar_usuario_despesa(
                usuario_atual, "rateiodespesa", "change"
            )
            rateios_normalizados = _normalizar_rateios_despesa(
                rateios, despesa.valor_total
            )
            unidades = _obter_unidades_rateio_ativas(
                rateios_normalizados
            )

            for rateio in list(despesa.rateios.all()):
                rateio._excluido_por_servico = True
                rateio.delete()

            for unidade, valor in unidades.values():
                novo_rateio = RateioDespesa(
                    despesa=despesa,
                    unidade=unidade,
                    valor=valor,
                )
                novo_rateio._salvo_por_servico = True
                novo_rateio.save()

        despesa._editada_por_servico = True
        despesa.save()

        dados_depois = _dados_despesa_historico(despesa)
        _registrar_historico_despesa(
            despesa=despesa,
            tipo_evento=HistoricoDespesa.TipoEvento.DESPESA_EDITADA,
            descricao="Dados da despesa editados.",
            usuario=usuario_atual,
            dados={"antes": dados_antes, "depois": dados_depois},
        )

        if rateios is not None and rateios_antes != dados_depois["rateios"]:
            _registrar_historico_despesa(
                despesa=despesa,
                tipo_evento=HistoricoDespesa.TipoEvento.RATEIO_ALTERADO,
                descricao="Rateio da despesa alterado.",
                usuario=usuario_atual,
                dados={
                    "antes": rateios_antes,
                    "depois": dados_depois["rateios"],
                },
            )

        return despesa


def confirmar_despesa(*, despesa_id, usuario):
    """Confirma uma despesa após validar fornecedor, categoria e rateios."""

    with transaction.atomic():
        usuario_atual = _validar_usuario_despesa(
            usuario, "despesa", "change"
        )

        try:
            despesa = Despesa.objects.select_for_update().get(pk=despesa_id)
        except Despesa.DoesNotExist:
            raise ValidationError("Despesa não encontrada.")

        if despesa.status != Despesa.Status.RASCUNHO:
            raise ValidationError(
                "Somente despesas em preparação podem ser confirmadas."
            )

        if not despesa.fornecedor.ativo:
            raise ValidationError({"fornecedor": "O fornecedor está inativo."})

        if not despesa.categoria.ativo:
            raise ValidationError({"categoria": "A categoria está inativa."})

        rateios = list(
            despesa.rateios.select_related("unidade").order_by("unidade_id")
        )

        if not rateios:
            raise ValidationError(
                {"rateios": "A despesa precisa ter pelo menos um rateio."}
            )

        if any(not rateio.unidade.ativo for rateio in rateios):
            raise ValidationError(
                {"rateios": "Todos os rateios devem apontar para unidades ativas."}
            )

        total_rateado = sum(
            (rateio.valor for rateio in rateios), ZERO
        )

        if total_rateado != despesa.valor_total:
            raise ValidationError(
                {"rateios": "A soma dos rateios deve ser exatamente igual ao valor total."}
            )

        dados_antes = _dados_despesa_historico(despesa)
        despesa.status = Despesa.Status.CONFIRMADA
        despesa._confirmada_por_servico = True
        despesa.save()

        _registrar_historico_despesa(
            despesa=despesa,
            tipo_evento=HistoricoDespesa.TipoEvento.DESPESA_CONFIRMADA,
            descricao="Despesa confirmada.",
            usuario=usuario_atual,
            dados={"antes": dados_antes, "depois": _dados_despesa_historico(despesa)},
        )
        return despesa


def cancelar_despesa(*, despesa_id, usuario, motivo):
    """Cancela uma despesa sem excluir seu registro, exigindo justificativa."""

    motivo = (motivo or "").strip()
    if not motivo:
        raise ValidationError({"motivo": "O motivo do cancelamento é obrigatório."})

    with transaction.atomic():
        usuario_atual = _validar_usuario_despesa(
            usuario, "despesa", "change"
        )

        try:
            despesa = Despesa.objects.select_for_update().get(pk=despesa_id)
        except Despesa.DoesNotExist:
            raise ValidationError("Despesa não encontrada.")

        if despesa.status == Despesa.Status.CANCELADA:
            raise ValidationError("Esta despesa já está cancelada.")

        conta_ativa = ContaPagar.objects.filter(
            despesa_id=despesa.pk,
            status__in=[
                ContaPagar.Status.PENDENTE,
                ContaPagar.Status.PARCIAL,
                ContaPagar.Status.PAGA,
            ],
        ).exists()

        if conta_ativa:
            raise ValidationError(
                "Cancele primeiro a conta a pagar pelo procedimento "
                "próprio antes de cancelar esta despesa."
            )

        dados_antes = _dados_despesa_historico(despesa)
        despesa.status = Despesa.Status.CANCELADA
        despesa._cancelada_por_servico = True
        despesa.save()

        _registrar_historico_despesa(
            despesa=despesa,
            tipo_evento=HistoricoDespesa.TipoEvento.DESPESA_CANCELADA,
            descricao="Despesa cancelada.",
            usuario=usuario_atual,
            motivo=motivo,
            dados={"antes": dados_antes, "depois": _dados_despesa_historico(despesa)},
        )
        return despesa

def _normalizar_parcelas_pagar(parcelas, valor_total):
    """Valida parcelas e exige soma exata da obrigação."""

    if not isinstance(parcelas, (list, tuple)) or not parcelas:
        raise ValidationError({
            "parcelas": "Informe pelo menos uma parcela."
        })

    normalizadas = []
    numeros = set()

    for indice, item in enumerate(parcelas, start=1):
        if not isinstance(item, dict):
            raise ValidationError({
                "parcelas": f"Dados inválidos na parcela {indice}."
            })

        try:
            numero = int(item.get("numero"))
        except (TypeError, ValueError):
            raise ValidationError({
                "parcelas": f"Informe um número válido para a parcela {indice}."
            })

        if numero < 1 or numero in numeros:
            raise ValidationError({
                "parcelas": "Os números das parcelas devem ser positivos e únicos."
            })

        numeros.add(numero)
        valor = _decimal_despesa(
            item.get("valor"), f"parcelas[{indice}].valor"
        )

        vencimento = item.get("data_vencimento")
        if isinstance(vencimento, date):
            data_vencimento = vencimento
        elif isinstance(vencimento, str):
            data_vencimento = parse_date(vencimento)
        else:
            data_vencimento = None

        if not data_vencimento:
            raise ValidationError({
                "parcelas": (
                    f"Informe uma data de vencimento válida "
                    f"para a parcela {indice}."
                )
            })

        normalizadas.append({
            "numero": numero,
            "valor": valor,
            "data_vencimento": data_vencimento,
        })

    total = sum((item["valor"] for item in normalizadas), ZERO)
    if total != valor_total:
        raise ValidationError({
            "parcelas": (
                "A soma das parcelas deve ser exatamente igual "
                "ao valor total da despesa."
            )
        })

    return sorted(normalizadas, key=lambda item: item["numero"])


def _dados_conta_pagar(conta):
    parcelas = conta.parcelas.order_by("numero")
    return {
        "despesa_id": conta.despesa_id,
        "valor_total": str(conta.valor_total),
        "status": conta.status,
        "parcelas": [
            {
                "numero": parcela.numero,
                "valor": str(parcela.valor),
                "data_vencimento": parcela.data_vencimento.isoformat(),
                "status": parcela.status,
            }
            for parcela in parcelas
        ],
    }


def _registrar_historico_conta_pagar(
    *,
    conta,
    tipo_evento,
    descricao,
    usuario,
    motivo="",
    dados=None,
):
    historico = HistoricoContaPagar(
        conta=conta,
        tipo_evento=tipo_evento,
        descricao=descricao,
        usuario=usuario,
        motivo=motivo,
        dados=dados or {},
    )
    historico.save()
    return historico


@transaction.atomic
def gerar_conta_pagar(*, despesa_id, parcelas, usuario):
    """Gera uma única conta a pagar para uma despesa confirmada."""

    usuario_atual = _validar_usuario_despesa(
        usuario, "contapagar", "add"
    )
    _validar_usuario_despesa(
        usuario_atual, "parcelapagar", "add"
    )

    try:
        despesa = Despesa.objects.select_for_update().get(pk=despesa_id)
    except Despesa.DoesNotExist:
        raise ValidationError("Despesa não encontrada.")

    if despesa.status != Despesa.Status.CONFIRMADA:
        raise ValidationError(
            "Somente despesas confirmadas podem gerar contas a pagar."
        )

    if ContaPagar.objects.filter(despesa_id=despesa.pk).exists():
        raise ValidationError(
            "Esta despesa já possui uma conta a pagar."
        )

    valor_total = _decimal_despesa(
        despesa.valor_total, "valor_total"
    )
    parcelas_normalizadas = _normalizar_parcelas_pagar(
        parcelas, valor_total
    )

    conta = ContaPagar(
        despesa=despesa,
        valor_total=valor_total,
        status=ContaPagar.Status.PENDENTE,
        criado_por=usuario_atual,
    )
    conta._criada_por_servico = True
    conta.save()

    for item in parcelas_normalizadas:
        parcela = ParcelaPagar(
            conta=conta,
            numero=item["numero"],
            valor=item["valor"],
            data_vencimento=item["data_vencimento"],
            status=ParcelaPagar.Status.PENDENTE,
        )
        parcela._criada_por_servico = True
        parcela.save()

    # Confere novamente a soma depois de gravar todas as parcelas.
    conta.full_clean()

    _registrar_historico_conta_pagar(
        conta=conta,
        tipo_evento=HistoricoContaPagar.TipoEvento.CONTA_CRIADA,
        descricao="Conta a pagar gerada a partir de despesa confirmada.",
        usuario=usuario_atual,
        dados=_dados_conta_pagar(conta),
    )

    return conta


@transaction.atomic
def cancelar_conta_pagar(*, conta_id, motivo, usuario):
    """Cancela uma obrigação pendente com justificativa e auditoria."""

    motivo = (motivo or "").strip()
    if not motivo:
        raise ValidationError({
            "motivo": "O motivo do cancelamento é obrigatório."
        })

    usuario_atual = _validar_usuario_despesa(
        usuario, "contapagar", "change"
    )

    try:
        conta = (
            ContaPagar.objects.select_for_update()
            .select_related("despesa")
            .get(pk=conta_id)
        )
    except ContaPagar.DoesNotExist:
        raise ValidationError("Conta a pagar não encontrada.")

    if conta.status == ContaPagar.Status.CANCELADA:
        raise ValidationError("Esta conta a pagar já está cancelada.")

    if conta.status != ContaPagar.Status.PENDENTE:
        raise ValidationError(
            "Somente contas pendentes, sem pagamentos, podem ser canceladas."
        )

    dados_antes = _dados_conta_pagar(conta)

    parcelas = conta.parcelas.select_for_update().order_by("numero")

    for parcela in parcelas:
        parcela.status = ParcelaPagar.Status.CANCELADA
        parcela._alterada_por_servico = True
        parcela.save()

    conta.status = ContaPagar.Status.CANCELADA
    conta.motivo_cancelamento = motivo
    conta.cancelado_por = usuario_atual
    conta.cancelado_em = timezone.now()
    conta._alterada_por_servico = True
    conta.save()

    _registrar_historico_conta_pagar(
        conta=conta,
        tipo_evento=HistoricoContaPagar.TipoEvento.CONTA_CANCELADA,
        descricao="Conta a pagar cancelada.",
        usuario=usuario_atual,
        motivo=motivo,
        dados={
            "antes": dados_antes,
            "depois": _dados_conta_pagar(conta),
        },
    )

    return conta


@transaction.atomic
def regularizar_parcelas_conta_pagar_cancelada(
    *,
    conta_id,
    motivo,
    usuario,
):
    """
    Regulariza parcelas pendentes de conta cancelada quando o histórico
    original comprova que o cancelamento ocorreu antes da regra atual.
    """

    motivo = (motivo or "").strip()
    if not motivo:
        raise ValidationError({
            "motivo": "A justificativa da regularização é obrigatória."
        })

    usuario_atual = _validar_usuario_despesa(
        usuario, "contapagar", "change"
    )

    try:
        conta = (
            ContaPagar.objects.select_for_update()
            .select_related("despesa")
            .get(pk=conta_id)
        )
    except ContaPagar.DoesNotExist:
        raise ValidationError("Conta a pagar não encontrada.")

    if conta.status != ContaPagar.Status.CANCELADA:
        raise ValidationError(
            "A regularização só pode ser feita em uma conta cancelada."
        )

    if conta.historico.filter(
        tipo_evento=HistoricoContaPagar.TipoEvento.PARCELAS_REGULARIZADAS
    ).exists():
        raise ValidationError(
            "As parcelas desta conta já foram regularizadas."
        )

    parcelas = list(
        conta.parcelas.select_for_update().order_by("numero")
    )
    if not parcelas:
        raise ValidationError(
            "A conta cancelada não possui parcelas para regularizar."
        )

    # A evidência precisa estar no evento original, não apenas no estado atual.
    eventos_cancelamento = conta.historico.filter(
        tipo_evento=HistoricoContaPagar.TipoEvento.CONTA_CANCELADA
    ).order_by("criado_em", "id")

    evento_original = None
    parcelas_originais = None

    for evento in eventos_cancelamento:
        dados_depois = (evento.dados or {}).get("depois") or {}
        registros = dados_depois.get("parcelas") or []

        numeros = [
            item.get("numero")
            for item in registros
            if isinstance(item, dict)
        ]

        if (
            dados_depois.get("status") == ContaPagar.Status.CANCELADA
            and dados_depois.get("despesa_id") == conta.despesa_id
            and dados_depois.get("valor_total") == str(conta.valor_total)
            and len(registros) == len(parcelas)
            and len(numeros) == len(registros)
            and len(set(numeros)) == len(numeros)
            and all(
                item.get("status") == ParcelaPagar.Status.PENDENTE
                for item in registros
            )
        ):
            evento_original = evento
            parcelas_originais = {
                item["numero"]: item for item in registros
            }
            break

    if evento_original is None:
        raise ValidationError(
            "O histórico original não comprova a inconsistência "
            "necessária para esta regularização."
        )

    for parcela in parcelas:
        registro_original = parcelas_originais.get(parcela.numero)

        if (
            registro_original is None
            or parcela.status != ParcelaPagar.Status.PENDENTE
            or registro_original.get("valor") != str(parcela.valor)
            or registro_original.get("data_vencimento")
            != parcela.data_vencimento.isoformat()
        ):
            raise ValidationError(
                "O estado atual das parcelas não corresponde "
                "ao cancelamento histórico registrado."
            )

        if parcela.valor_pago > ZERO:
            raise ValidationError(
                "Não é possível regularizar uma conta com pagamentos "
                "líquidos registrados nas parcelas."
            )

    dados_antes = _dados_conta_pagar(conta)

    for parcela in parcelas:
        parcela.status = ParcelaPagar.Status.CANCELADA
        parcela._alterada_por_servico = True
        parcela._regularizada_por_servico = True
        parcela.save()

    dados_depois = _dados_conta_pagar(conta)

    _registrar_historico_conta_pagar(
        conta=conta,
        tipo_evento=HistoricoContaPagar.TipoEvento.PARCELAS_REGULARIZADAS,
        descricao=(
            "Parcelas pendentes regularizadas após revisão "
            "de cancelamento histórico."
        ),
        usuario=usuario_atual,
        motivo=motivo,
        dados={
            "referencia": "regularizacao_historica",
            "conta_id": conta.pk,
            "evento_cancelamento_original_id": evento_original.pk,
            "antes": dados_antes,
            "depois": dados_depois,
        },
    )

    return conta


def _atualizar_status_pagamento_pagar(*, conta, parcela):
    """Recalcula os status da parcela e da conta após pagamento ou estorno."""

    valor_pago_parcela = parcela.valor_pago

    if valor_pago_parcela <= ZERO:
        parcela.status = ParcelaPagar.Status.PENDENTE
    elif valor_pago_parcela >= parcela.valor:
        parcela.status = ParcelaPagar.Status.PAGA
    else:
        parcela.status = ParcelaPagar.Status.PARCIAL

    parcela._alterada_por_servico = True
    parcela.save()

    valor_pago_conta = conta.valor_pago

    if valor_pago_conta <= ZERO:
        conta.status = ContaPagar.Status.PENDENTE
    elif valor_pago_conta >= conta.valor_total:
        conta.status = ContaPagar.Status.PAGA
    else:
        conta.status = ContaPagar.Status.PARCIAL

    conta._alterada_por_servico = True
    conta.save()


@transaction.atomic
def registrar_pagamento_pagar(
    *,
    parcela_id,
    valor,
    forma_pagamento,
    origem,
    usuario,
    unidade_id=None,
    data_pagamento=None,
    referencia="",
    observacoes="",
    caixa_id=None,
):
    """Registra pagamento parcial ou integral de uma parcela a pagar."""

    usuario_atual = _validar_usuario_despesa(
        usuario, "pagamentopagar", "add"
    )
    _validar_usuario_despesa(
        usuario_atual, "parcelapagar", "change"
    )
    _validar_usuario_despesa(
        usuario_atual, "contapagar", "change"
    )

    valor = _decimal_despesa(valor, "valor")

    if data_pagamento is None:
        data = timezone.localdate()
    elif isinstance(data_pagamento, date):
        data = data_pagamento
    elif isinstance(data_pagamento, str):
        data = parse_date(data_pagamento)
    else:
        data = None

    if not data:
        raise ValidationError({
            "data_pagamento": "Informe uma data de pagamento válida."
        })

    referencia = (referencia or "").strip()
    observacoes = (observacoes or "").strip()

    try:
        parcela_consulta = ParcelaPagar.objects.only("conta_id").get(
            pk=parcela_id
        )
    except (ParcelaPagar.DoesNotExist, TypeError, ValueError):
        raise ValidationError("Parcela a pagar não encontrada.")

    try:
        conta = ContaPagar.objects.select_for_update().get(
            pk=parcela_consulta.conta_id
        )
    except ContaPagar.DoesNotExist:
        raise ValidationError("Conta a pagar não encontrada.")

    try:
        parcela = ParcelaPagar.objects.select_for_update().get(
            pk=parcela_id,
            conta=conta,
        )
    except ParcelaPagar.DoesNotExist:
        raise ValidationError("Parcela a pagar não encontrada.")

    if conta.status == ContaPagar.Status.CANCELADA:
        raise ValidationError("Não é permitido pagar uma conta cancelada.")

    if parcela.status == ParcelaPagar.Status.CANCELADA:
        raise ValidationError("Não é permitido pagar uma parcela cancelada.")

    # Serializa os pagamentos da parcela e seus estornos antes de
    # calcular o saldo disponível.
    list(
        PagamentoPagar.objects.select_for_update()
        .filter(parcela=parcela)
        .order_by("pk")
    )
    list(
        EstornoPagamentoPagar.objects.select_for_update()
        .filter(pagamento__parcela=parcela)
        .order_by("pk")
    )

    if valor > parcela.saldo_devedor:
        raise ValidationError({
            "valor": "O pagamento ultrapassa o saldo devedor da parcela."
        })

    if origem == PagamentoPagar.Origem.PRESENCIAL:
        if not unidade_id:
            raise ValidationError({
                "unidade": "Informe a unidade do pagamento presencial."
            })
        if not caixa_id:
            raise ValidationError({
                "caixa_id": "Informe o caixa aberto para o pagamento presencial."
            })
        try:
            unidade = Unidade.objects.select_for_update().get(
                pk=unidade_id,
                ativo=True,
            )
        except (Unidade.DoesNotExist, TypeError, ValueError):
            raise ValidationError({
                "unidade": "Selecione uma unidade ativa."
            })
        if forma_pagamento == PagamentoPagar.FormaPagamento.TRANSFERENCIA:
            raise ValidationError({
                "forma_pagamento": (
                    "Transferência bancária deve ser registrada como operação externa."
                )
            })
    elif origem == PagamentoPagar.Origem.EXTERNO:
        if caixa_id:
            raise ValidationError({
                "caixa_id": "Pagamentos externos não devem movimentar o caixa."
            })
        unidade = None
        if unidade_id:
            try:
                unidade = Unidade.objects.select_for_update().get(
                    pk=unidade_id,
                    ativo=True,
                )
            except (Unidade.DoesNotExist, TypeError, ValueError):
                raise ValidationError({
                    "unidade": "Selecione uma unidade ativa."
                })
    else:
        raise ValidationError({"origem": "Origem de pagamento inválida."})

    saldo_antes = {
        "parcela": {
            "status": parcela.status,
            "valor_pago": str(parcela.valor_pago),
            "saldo_devedor": str(parcela.saldo_devedor),
        },
        "conta": {
            "status": conta.status,
            "valor_pago": str(conta.valor_pago),
            "saldo_devedor": str(conta.saldo_devedor),
        },
    }

    pagamento = PagamentoPagar(
        parcela=parcela,
        valor=valor,
        forma_pagamento=forma_pagamento,
        origem=origem,
        unidade=unidade,
        data_pagamento=data,
        referencia=referencia,
        observacoes=observacoes,
        registrado_por=usuario_atual,
    )
    pagamento._criado_por_servico = True
    pagamento.save()

    if origem == PagamentoPagar.Origem.PRESENCIAL:
        registrar_movimentacao_caixa(
            caixa_id=caixa_id,
            usuario=usuario_atual,
            natureza=MovimentacaoCaixa.Natureza.SAIDA,
            origem=MovimentacaoCaixa.Origem.PAGAMENTO_FORNECEDOR,
            forma_pagamento=forma_pagamento,
            valor=valor,
            descricao=f"Pagamento de fornecedor - parcela {parcela.numero}",
            pagamento_pagar_id=pagamento.pk,
        )
    else:
        registro = RegistroFinanceiroExternoPagar(
            pagamento=pagamento,
            valor=valor,
            forma_pagamento=forma_pagamento,
            data_operacao=data,
            referencia=referencia,
            observacoes=observacoes,
            registrado_por=usuario_atual,
        )
        registro._criado_por_servico = True
        registro.save()

    _atualizar_status_pagamento_pagar(
        conta=conta,
        parcela=parcela,
    )

    saldo_depois = {
        "parcela": {
            "status": parcela.status,
            "valor_pago": str(parcela.valor_pago),
            "saldo_devedor": str(parcela.saldo_devedor),
        },
        "conta": {
            "status": conta.status,
            "valor_pago": str(conta.valor_pago),
            "saldo_devedor": str(conta.saldo_devedor),
        },
    }

    _registrar_historico_conta_pagar(
        conta=conta,
        tipo_evento=HistoricoContaPagar.TipoEvento.PAGAMENTO_REGISTRADO,
        descricao="Pagamento registrado para parcela da conta a pagar.",
        usuario=usuario_atual,
        dados={
            "pagamento_id": pagamento.pk,
            "parcela_id": parcela.pk,
            "valor": str(valor),
            "forma_pagamento": forma_pagamento,
            "origem": origem,
            "data_pagamento": data.isoformat(),
            "unidade_id": unidade.pk if unidade else None,
            "antes": saldo_antes,
            "depois": saldo_depois,
        },
    )

    return pagamento


@transaction.atomic
def estornar_pagamento_pagar(
    *,
    pagamento_id,
    valor,
    motivo,
    origem_devolucao,
    forma_devolucao,
    usuario,
    unidade_id=None,
    data_estorno=None,
    referencia="",
    observacoes="",
    caixa_id=None,
):
    """Registra estorno parcial ou integral de pagamento a fornecedor."""

    usuario_atual = _validar_usuario_despesa(
        usuario, "estornopagamentopagar", "add"
    )
    _validar_usuario_despesa(
        usuario_atual, "parcelapagar", "change"
    )
    _validar_usuario_despesa(
        usuario_atual, "contapagar", "change"
    )

    valor = _decimal_despesa(valor, "valor")
    motivo = (motivo or "").strip()
    referencia = (referencia or "").strip()
    observacoes = (observacoes or "").strip()

    if not motivo:
        raise ValidationError({"motivo": "Informe o motivo do estorno."})

    if data_estorno is None:
        data = timezone.localdate()
    elif isinstance(data_estorno, date):
        data = data_estorno
    elif isinstance(data_estorno, str):
        data = parse_date(data_estorno)
    else:
        data = None

    if not data:
        raise ValidationError({
            "data_estorno": "Informe uma data de estorno válida."
        })

    try:
        pagamento_consulta = PagamentoPagar.objects.get(pk=pagamento_id)
    except (PagamentoPagar.DoesNotExist, TypeError, ValueError):
        raise ValidationError("Pagamento não encontrado.")

    parcela_id = pagamento_consulta.parcela_id

    try:
        parcela_consulta = ParcelaPagar.objects.only("conta_id").get(
            pk=parcela_id
        )
    except ParcelaPagar.DoesNotExist:
        raise ValidationError("Parcela do pagamento não encontrada.")

    try:
        conta = ContaPagar.objects.select_for_update().get(
            pk=parcela_consulta.conta_id
        )
    except ContaPagar.DoesNotExist:
        raise ValidationError("Conta a pagar não encontrada.")

    try:
        parcela = ParcelaPagar.objects.select_for_update().get(
            pk=parcela_id,
            conta=conta,
        )
    except ParcelaPagar.DoesNotExist:
        raise ValidationError("Parcela do pagamento não encontrada.")

    try:
        pagamento = PagamentoPagar.objects.select_for_update().get(
            pk=pagamento_id,
            parcela=parcela,
        )
    except PagamentoPagar.DoesNotExist:
        raise ValidationError("Pagamento não encontrado.")

    if conta.status == ContaPagar.Status.CANCELADA:
        raise ValidationError("Não é permitido estornar pagamento de conta cancelada.")

    if parcela.status == ParcelaPagar.Status.CANCELADA:
        raise ValidationError("Não é permitido estornar pagamento de parcela cancelada.")

    list(
        EstornoPagamentoPagar.objects.select_for_update()
        .filter(pagamento=pagamento)
        .order_by("pk")
    )

    total_estornado = (
        pagamento.estornos.aggregate(total=Sum("valor"))["total"] or ZERO
    )
    saldo_estorno = pagamento.valor - total_estornado

    if valor > saldo_estorno:
        raise ValidationError({
            "valor": "O estorno ultrapassa o saldo disponível do pagamento."
        })

    if origem_devolucao == EstornoPagamentoPagar.OrigemDevolucao.PRESENCIAL:
        if not unidade_id:
            raise ValidationError({
                "unidade": "Informe a unidade da devolução presencial."
            })
        if not caixa_id:
            raise ValidationError({
                "caixa_id": "Informe o caixa aberto para a devolução presencial."
            })
        try:
            unidade = Unidade.objects.select_for_update().get(
                pk=unidade_id,
                ativo=True,
            )
        except (Unidade.DoesNotExist, TypeError, ValueError):
            raise ValidationError({
                "unidade": "Selecione uma unidade ativa."
            })
        if forma_devolucao == PagamentoPagar.FormaPagamento.TRANSFERENCIA:
            raise ValidationError({
                "forma_devolucao": (
                    "Transferência bancária deve ser registrada como devolução externa."
                )
            })
    elif origem_devolucao == EstornoPagamentoPagar.OrigemDevolucao.EXTERNO:
        if caixa_id:
            raise ValidationError({
                "caixa_id": "Devoluções externas não devem movimentar o caixa."
            })
        unidade = None
        if unidade_id:
            try:
                unidade = Unidade.objects.select_for_update().get(
                    pk=unidade_id,
                    ativo=True,
                )
            except (Unidade.DoesNotExist, TypeError, ValueError):
                raise ValidationError({
                    "unidade": "Selecione uma unidade ativa."
                })
    else:
        raise ValidationError({
            "origem_devolucao": "Origem de devolução inválida."
        })

    saldo_antes = {
        "parcela": {
            "status": parcela.status,
            "valor_pago": str(parcela.valor_pago),
            "saldo_devedor": str(parcela.saldo_devedor),
        },
        "conta": {
            "status": conta.status,
            "valor_pago": str(conta.valor_pago),
            "saldo_devedor": str(conta.saldo_devedor),
        },
    }

    estorno = EstornoPagamentoPagar(
        pagamento=pagamento,
        valor=valor,
        motivo=motivo,
        origem_devolucao=origem_devolucao,
        forma_devolucao=forma_devolucao,
        unidade=unidade,
        data_estorno=data,
        registrado_por=usuario_atual,
    )
    estorno._criado_por_servico = True
    estorno.save()

    if origem_devolucao == EstornoPagamentoPagar.OrigemDevolucao.PRESENCIAL:
        registrar_movimentacao_caixa(
            caixa_id=caixa_id,
            usuario=usuario_atual,
            natureza=MovimentacaoCaixa.Natureza.ENTRADA,
            origem=MovimentacaoCaixa.Origem.DEVOLUCAO_FORNECEDOR,
            forma_pagamento=forma_devolucao,
            valor=valor,
            descricao=f"Devolução de pagamento a fornecedor - parcela {parcela.numero}",
            estorno_pagar_id=estorno.pk,
        )
    else:
        registro = RegistroEstornoExternoPagar(
            estorno=estorno,
            valor=valor,
            forma_devolucao=forma_devolucao,
            data_operacao=data,
            referencia=referencia,
            observacoes=observacoes,
            registrado_por=usuario_atual,
        )
        registro._criado_por_servico = True
        registro.save()

    _atualizar_status_pagamento_pagar(
        conta=conta,
        parcela=parcela,
    )

    saldo_depois = {
        "parcela": {
            "status": parcela.status,
            "valor_pago": str(parcela.valor_pago),
            "saldo_devedor": str(parcela.saldo_devedor),
        },
        "conta": {
            "status": conta.status,
            "valor_pago": str(conta.valor_pago),
            "saldo_devedor": str(conta.saldo_devedor),
        },
    }

    _registrar_historico_conta_pagar(
        conta=conta,
        tipo_evento=HistoricoContaPagar.TipoEvento.PAGAMENTO_ESTORNADO,
        descricao="Estorno de pagamento de fornecedor registrado.",
        usuario=usuario_atual,
        motivo=motivo,
        dados={
            "estorno_id": estorno.pk,
            "pagamento_id": pagamento.pk,
            "parcela_id": parcela.pk,
            "valor": str(valor),
            "origem_devolucao": origem_devolucao,
            "forma_devolucao": forma_devolucao,
            "data_estorno": data.isoformat(),
            "unidade_id": unidade.pk if unidade else None,
            "antes": saldo_antes,
            "depois": saldo_depois,
        },
    )

    return estorno


def usuario_pode_alocar_pagamento(usuario):
    return usuario_tem_permissao_individual(
        usuario=usuario,
        app_label="financeiro",
        modelo="alocacaopagamento",
        operacao="add",
    )


def validar_permissao_registro_pagamento_com_parcelas(*, conta, usuario):
    """
    Impede registrar pagamento com parcelas pendentes quando o usuário
    não possui permissão individual para criar alocações.
    """
    possui_saldo_pendente = any(
        parcela.saldo_devedor > ZERO
        for parcela in Parcela.objects.filter(conta=conta).order_by(
            "data_vencimento", "numero", "id"
        )
    )

    if possui_saldo_pendente and not usuario_pode_alocar_pagamento(usuario):
        raise ValidationError({
            "pagamento": (
                "Este pagamento não pode ser registrado porque existem "
                "parcelas pendentes e seu usuário não possui permissão "
                "para alocar pagamentos."
            )
        })


@transaction.atomic
def registrar_alocacao_pagamento(*, pagamento, parcela, valor, usuario):
    """
    Registra uma alocação imutável e seu histórico financeiro.
    """
    alocacao = AlocacaoPagamento.objects.create(
        pagamento=pagamento,
        parcela=parcela,
        valor=valor,
    )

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


def _saldo_nao_alocado_pagamento(pagamento):
    total_estornado = sum(
        (estorno.valor for estorno in pagamento.estornos.all()),
        ZERO,
    )

    total_alocado_liquido = ZERO

    for alocacao in pagamento.alocacoes.all():
        total_revertido = sum(
            (reversao.valor for reversao in alocacao.reversoes.all()),
            ZERO,
        )
        total_alocado_liquido += alocacao.valor - total_revertido

    return max(
        ZERO,
        pagamento.valor - total_estornado - total_alocado_liquido,
    )


@transaction.atomic
def alocar_pagamentos_pendentes_conta(*, conta_id, usuario):
    """
    Distribui saldos não alocados nos pagamentos de uma conta,
    priorizando pagamentos e parcelas mais antigos.

    Preserva alocações e reversões anteriores. Cada nova alocação
    e seu histórico são registrados dentro da mesma transação.
    """
    conta = ContaReceber.objects.select_for_update().get(pk=conta_id)

    if conta.status == "CANCELADO":
        return []

    pagamentos = list(
        Pagamento.objects.select_for_update()
        .filter(conta=conta)
        .prefetch_related("estornos", "alocacoes__reversoes")
        .order_by("data_pagamento", "criado_em", "id")
    )

    parcelas = list(
        Parcela.objects.select_for_update()
        .filter(conta=conta)
        .order_by("data_vencimento", "numero", "id")
    )

    saldos_parcelas = {
        parcela.pk: parcela.saldo_devedor
        for parcela in parcelas
    }

    saldos_pagamentos = {
        pagamento.pk: _saldo_nao_alocado_pagamento(pagamento)
        for pagamento in pagamentos
    }

    existe_saldo_para_alocar = (
        any(saldo > ZERO for saldo in saldos_pagamentos.values())
        and any(saldo > ZERO for saldo in saldos_parcelas.values())
    )

    if not existe_saldo_para_alocar:
        return []

    if not usuario_pode_alocar_pagamento(usuario):
        raise ValidationError({
            "alocacao": (
                "Seu usuário não possui permissão para alocar "
                "os pagamentos pendentes desta conta."
            )
        })

    criadas = []

    for pagamento in pagamentos:
        saldo_pagamento = saldos_pagamentos[pagamento.pk]

        if saldo_pagamento <= ZERO:
            continue

        for parcela in parcelas:
            saldo_parcela = saldos_parcelas[parcela.pk]

            if saldo_pagamento <= ZERO:
                break

            if saldo_parcela <= ZERO:
                continue

            valor_alocacao = min(saldo_pagamento, saldo_parcela)

            alocacao = registrar_alocacao_pagamento(
                pagamento=pagamento,
                parcela=parcela,
                valor=valor_alocacao,
                usuario=usuario,
            )

            criadas.append(alocacao)
            saldo_pagamento -= valor_alocacao
            saldos_parcelas[parcela.pk] -= valor_alocacao

        saldos_pagamentos[pagamento.pk] = saldo_pagamento

    return criadas
