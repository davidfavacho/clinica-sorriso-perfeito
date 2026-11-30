
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import Sum
from django.utils import timezone

from apps.pacientes.models import Paciente
from apps.agenda.models import Consulta


ZERO = Decimal("0.00")


def somar_valores(queryset, campo="valor"):
    return (
        queryset.aggregate(total=Sum(campo))["total"]
        or ZERO
    )


class Procedimento(models.Model):

    nome = models.CharField(
        max_length=150,
        unique=True,
        verbose_name="Nome do procedimento"
    )

    descricao = models.TextField(
        blank=True,
        verbose_name="Descrição"
    )

    valor = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(ZERO)],
        verbose_name="Valor"
    )

    duracao_minutos = models.PositiveIntegerField(
        default=30,
        validators=[MinValueValidator(1)],
        verbose_name="Duração em minutos"
    )

    ativo = models.BooleanField(
        default=True,
        verbose_name="Ativo"
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Criado em"
    )

    atualizado_em = models.DateTimeField(
        auto_now=True,
        verbose_name="Atualizado em"
    )

    class Meta:
        db_table = "procedimentos"
        verbose_name = "Procedimento"
        verbose_name_plural = "Procedimentos"
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class ContaReceber(models.Model):

    STATUS_CHOICES = [
        ("PENDENTE", "Pendente"),
        ("PARCIAL", "Pagamento parcial"),
        ("PAGO", "Pago"),
        ("CANCELADO", "Cancelado"),
    ]

    paciente = models.ForeignKey(
        Paciente,
        on_delete=models.PROTECT,
        related_name="contas_receber",
        verbose_name="Paciente"
    )

    consulta = models.ForeignKey(
        Consulta,
        on_delete=models.PROTECT,
        related_name="contas_receber",
        blank=True,
        null=True,
        verbose_name="Consulta relacionada"
    )

    procedimento = models.ForeignKey(
        Procedimento,
        on_delete=models.PROTECT,
        related_name="contas_receber",
        blank=True,
        null=True,
        verbose_name="Procedimento"
    )

    descricao = models.CharField(
        max_length=200,
        verbose_name="Descrição da cobrança"
    )

    valor_original = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
        verbose_name="Valor original"
    )

    desconto = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=ZERO,
        validators=[MinValueValidator(ZERO)],
        verbose_name="Desconto"
    )

    data_emissao = models.DateField(
        auto_now_add=True,
        verbose_name="Data de emissão"
    )

    data_vencimento = models.DateField(
        verbose_name="Data de vencimento"
    )

    status = models.CharField(
        max_length=15,
        choices=STATUS_CHOICES,
        default="PENDENTE",
        verbose_name="Status"
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Criado em"
    )

    atualizado_em = models.DateTimeField(
        auto_now=True,
        verbose_name="Atualizado em"
    )

    class Meta:
        db_table = "contas_receber"
        verbose_name = "Conta a receber"
        verbose_name_plural = "Contas a receber"
        ordering = ["data_vencimento", "id"]

    @property
    def valor_liquido(self):
        return self.valor_original - self.desconto

    @property
    def total_pago(self):
        total_bruto = somar_valores(self.pagamentos.all())

        total_estornado = somar_valores(
            EstornoPagamento.objects.filter(
                pagamento__conta=self
            )
        )

        return total_bruto - total_estornado

    @property
    def saldo_devedor(self):
        return max(
            self.valor_liquido - self.total_pago,
            ZERO
        )

    def __str__(self):
        return (
            f"{self.paciente.nome_completo} - "
            f"{self.descricao}"
        )

    def clean(self):
        super().clean()

        erros = {}

        if (
            self.desconto is not None
            and self.valor_original is not None
            and self.desconto > self.valor_original
        ):
            erros["desconto"] = (
                "O desconto não pode ser maior que "
                "o valor original."
            )

        if self.consulta_id and self.paciente_id:
            if self.consulta.paciente_id != self.paciente_id:
                erros["consulta"] = (
                    "A consulta não pertence ao paciente informado."
                )

        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):

        with transaction.atomic():

            if self.pk:

                conta_original = ContaReceber.objects.get(
                    pk=self.pk
                )

                possui_pagamentos = self.pagamentos.exists()
                possui_parcelas = self.parcelas.exists()

                if possui_pagamentos or possui_parcelas:

                    campos_protegidos = [
                        "paciente_id",
                        "consulta_id",
                        "procedimento_id",
                        "descricao",
                        "valor_original",
                        "desconto",
                        "data_vencimento",
                    ]

                    for campo in campos_protegidos:

                        if (
                            getattr(conta_original, campo)
                            != getattr(self, campo)
                        ):
                            raise ValidationError(
                                "Não é possível alterar os dados "
                                "financeiros de uma conta que já "
                                "possui pagamentos ou parcelas."
                            )

            return super().save(*args, **kwargs)


class Pagamento(models.Model):

    class FormaPagamento(models.TextChoices):
        DINHEIRO = "DINHEIRO", "Dinheiro"
        PIX = "PIX", "Pix"
        CARTAO_DEBITO = "DEBITO", "Cartão de débito"
        CARTAO_CREDITO = "CREDITO", "Cartão de crédito"
        TRANSFERENCIA = "TRANSFERENCIA", "Transferência bancária"

    conta = models.ForeignKey(
        ContaReceber,
        on_delete=models.PROTECT,
        related_name="pagamentos",
        verbose_name="Conta a receber"
    )

    valor = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
        verbose_name="Valor pago"
    )

    forma_pagamento = models.CharField(
        max_length=20,
        choices=FormaPagamento.choices,
        verbose_name="Forma de pagamento"
    )

    data_pagamento = models.DateField(
        default=timezone.localdate,
        verbose_name="Data do pagamento"
    )

    referencia = models.CharField(
        max_length=150,
        blank=True,
        verbose_name="Referência da transação"
    )

    observacoes = models.TextField(
        blank=True,
        verbose_name="Observações"
    )

    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="pagamentos_registrados",
        verbose_name="Registrado por"
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Criado em"
    )

    class Meta:
        db_table = "pagamentos"
        verbose_name = "Pagamento"
        verbose_name_plural = "Pagamentos"
        ordering = ["-data_pagamento", "-id"]

    def clean(self):
        super().clean()

        if not self.conta_id or self.valor is None:
            return

        erros = {}
        conta = self.conta

        if conta.status == "CANCELADO":
            erros["conta"] = (
                "Não é permitido registrar pagamentos "
                "em contas canceladas."
            )

        pagamentos_existentes = conta.pagamentos.all()

        if self.pk:
            pagamentos_existentes = pagamentos_existentes.exclude(
                pk=self.pk
            )

        total_bruto = somar_valores(pagamentos_existentes)

        total_estornado = somar_valores(
            EstornoPagamento.objects.filter(
                pagamento__in=pagamentos_existentes
            )
        )

        saldo_devedor = (
            conta.valor_liquido
            - (total_bruto - total_estornado)
        )

        if self.valor > saldo_devedor:
            erros["valor"] = (
                "O pagamento ultrapassa o saldo devedor "
                "considerando os estornos."
            )

        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):

        with transaction.atomic():

            conta = ContaReceber.objects.select_for_update().get(
                pk=self.conta_id
            )

            self.conta = conta

            if self.pk:

                pagamento_original = Pagamento.objects.get(
                    pk=self.pk
                )

                campos_protegidos = [
                    "conta_id",
                    "valor",
                    "forma_pagamento",
                    "data_pagamento",
                    "referencia",
                    "observacoes",
                    "registrado_por_id",
                ]

                for campo in campos_protegidos:

                    if (
                        getattr(pagamento_original, campo)
                        != getattr(self, campo)
                    ):
                        raise ValidationError(
                            "Pagamentos registrados não podem "
                            "ser alterados. Utilize o procedimento "
                            "de estorno."
                        )

                return super().save(*args, **kwargs)

            self.full_clean()
            super().save(*args, **kwargs)

            recalcular_status_conta(conta)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Pagamentos não podem ser excluídos. "
            "Utilize o procedimento de estorno."
        )

    def __str__(self):
        return (
            f"{self.conta.descricao} - "
            f"R$ {self.valor} - "
            f"{self.get_forma_pagamento_display()}"
        )


class Parcela(models.Model):

    STATUS_CHOICES = [
        ("PENDENTE", "Pendente"),
        ("PARCIAL", "Pagamento parcial"),
        ("PAGA", "Paga"),
    ]

    conta = models.ForeignKey(
        ContaReceber,
        on_delete=models.PROTECT,
        related_name="parcelas",
        verbose_name="Conta a receber"
    )

    numero = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
        verbose_name="Número da parcela"
    )

    valor = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
        verbose_name="Valor da parcela"
    )

    data_vencimento = models.DateField(
        verbose_name="Data de vencimento"
    )

    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default="PENDENTE",
        verbose_name="Status"
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Criado em"
    )

    atualizado_em = models.DateTimeField(
        auto_now=True,
        verbose_name="Atualizado em"
    )

    class Meta:
        db_table = "parcelas"
        verbose_name = "Parcela"
        verbose_name_plural = "Parcelas"
        ordering = ["conta", "numero"]

        constraints = [
            models.UniqueConstraint(
                fields=["conta", "numero"],
                name="unique_numero_parcela_conta"
            )
        ]

    @property
    def valor_pago(self):

        total = ZERO

        alocacoes = self.alocacoes.prefetch_related(
            "reversoes"
        )

        for alocacao in alocacoes:

            total_revertido = sum(
                (
                    reversao.valor
                    for reversao in alocacao.reversoes.all()
                ),
                ZERO
            )

            total += alocacao.valor - total_revertido

        return total

    @property
    def saldo_devedor(self):
        return max(self.valor - self.valor_pago, ZERO)

    def clean(self):
        super().clean()

        if not self.conta_id or self.valor is None:
            return

        erros = {}
        conta = self.conta

        if conta.status == "CANCELADO":
            erros["conta"] = (
                "Não é permitido criar ou alterar parcelas "
                "de uma conta cancelada."
            )

        parcelas_existentes = conta.parcelas.all()

        if self.pk:
            parcelas_existentes = parcelas_existentes.exclude(
                pk=self.pk
            )

        total_parcelas = somar_valores(parcelas_existentes)

        if total_parcelas + self.valor > conta.valor_liquido:
            erros["valor"] = (
                "A soma das parcelas não pode ultrapassar "
                "o valor líquido da conta."
            )

        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):

        with transaction.atomic():

            if self.pk:

                parcela_original = Parcela.objects.get(
                    pk=self.pk
                )

                possui_alocacoes = self.alocacoes.exists()

                if possui_alocacoes:

                    campos_protegidos = [
                        "conta_id",
                        "numero",
                        "valor",
                        "data_vencimento",
                    ]

                    for campo in campos_protegidos:

                        if (
                            getattr(parcela_original, campo)
                            != getattr(self, campo)
                        ):
                            raise ValidationError(
                                "Não é possível alterar os dados "
                                "de uma parcela que já recebeu "
                                "pagamentos."
                            )

            self.full_clean()

            return super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"Parcela {self.numero} - "
            f"{self.conta.descricao}"
        )


class AlocacaoPagamento(models.Model):

    pagamento = models.ForeignKey(
        Pagamento,
        on_delete=models.PROTECT,
        related_name="alocacoes",
        verbose_name="Pagamento"
    )

    parcela = models.ForeignKey(
        Parcela,
        on_delete=models.PROTECT,
        related_name="alocacoes",
        verbose_name="Parcela"
    )

    valor = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
        verbose_name="Valor alocado"
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Criado em"
    )

    class Meta:
        db_table = "alocacoes_pagamento"
        verbose_name = "Alocação de pagamento"
        verbose_name_plural = "Alocações de pagamentos"
        ordering = ["criado_em", "id"]

        constraints = [
            models.UniqueConstraint(
                fields=["pagamento", "parcela"],
                name="unique_alocacao_pagamento_parcela"
            )
        ]

    def clean(self):
        super().clean()

        if not self.pagamento_id or not self.parcela_id:
            return

        erros = {}

        pagamento = self.pagamento
        parcela = self.parcela

        if pagamento.conta_id != parcela.conta_id:
            erros["parcela"] = (
                "O pagamento e a parcela devem pertencer "
                "à mesma conta."
            )

        if pagamento.conta.status == "CANCELADO":
            erros["pagamento"] = (
                "Não é possível alocar pagamento "
                "de uma conta cancelada."
            )

        alocacoes_pagamento = pagamento.alocacoes.all()
        alocacoes_parcela = parcela.alocacoes.all()

        if self.pk:
            alocacoes_pagamento = alocacoes_pagamento.exclude(
                pk=self.pk
            )

            alocacoes_parcela = alocacoes_parcela.exclude(
                pk=self.pk
            )

        total_alocado_pagamento = ZERO

        for alocacao in alocacoes_pagamento.prefetch_related(
            "reversoes"
        ):

            total_revertido = sum(
                (
                    reversao.valor
                    for reversao in alocacao.reversoes.all()
                ),
                ZERO
            )

            total_alocado_pagamento += (
                alocacao.valor - total_revertido
            )

        total_estornado_pagamento = somar_valores(
            pagamento.estornos.all()
        )

        saldo_disponivel_pagamento = (
            pagamento.valor
            - total_estornado_pagamento
            - total_alocado_pagamento
        )

        total_alocado_parcela = ZERO

        for alocacao in alocacoes_parcela.prefetch_related(
            "reversoes"
        ):

            total_revertido = sum(
                (
                    reversao.valor
                    for reversao in alocacao.reversoes.all()
                ),
                ZERO
            )

            total_alocado_parcela += (
                alocacao.valor - total_revertido
            )

        saldo_devedor_parcela = (
            parcela.valor - total_alocado_parcela
        )

        if self.valor is not None:

            if self.valor > saldo_disponivel_pagamento:
                erros["valor"] = (
                    "A alocação ultrapassa o saldo disponível "
                    "do pagamento após os estornos."
                )

            if self.valor > saldo_devedor_parcela:
                erros["valor"] = (
                    "A alocação ultrapassa o saldo devedor "
                    "da parcela após as reversões."
                )

        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):

        with transaction.atomic():

            if self.pk:
                raise ValidationError(
                    "Alocações não podem ser alteradas. "
                    "Utilize um procedimento de estorno."
                )

            pagamento = Pagamento.objects.select_for_update().get(
                pk=self.pagamento_id
            )

            parcela = Parcela.objects.select_for_update().get(
                pk=self.parcela_id
            )

            ContaReceber.objects.select_for_update().get(
                pk=pagamento.conta_id
            )

            self.pagamento = pagamento
            self.parcela = parcela

            self.full_clean()
            super().save(*args, **kwargs)

            recalcular_status_parcela(parcela)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Alocações não podem ser excluídas. "
            "Utilize um procedimento de estorno."
        )

    def __str__(self):
        return (
            f"Pagamento {self.pagamento_id} - "
            f"Parcela {self.parcela.numero} - "
            f"R$ {self.valor}"
        )


class CancelamentoConta(models.Model):

    conta = models.OneToOneField(
        ContaReceber,
        on_delete=models.PROTECT,
        related_name="cancelamento",
        verbose_name="Conta cancelada"
    )

    motivo = models.TextField(
        verbose_name="Motivo do cancelamento"
    )

    cancelado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="cancelamentos_contas",
        verbose_name="Cancelado por"
    )

    cancelado_em = models.DateTimeField(
        default=timezone.now,
        verbose_name="Data do cancelamento"
    )

    class Meta:
        db_table = "cancelamentos_contas"
        verbose_name = "Cancelamento de conta"
        verbose_name_plural = "Cancelamentos de contas"
        ordering = ["-cancelado_em"]

    def clean(self):
        super().clean()

        if not self.conta_id:
            return

        conta = self.conta

        if conta.status == "CANCELADO" and not self.pk:
            raise ValidationError(
                "Esta conta já está cancelada."
            )

        total_bruto = somar_valores(
            conta.pagamentos.all()
        )

        total_estornado = somar_valores(
            EstornoPagamento.objects.filter(
                pagamento__conta=conta
            )
        )

        total_pago_liquido = total_bruto - total_estornado

        if total_pago_liquido > ZERO:
            raise ValidationError({
                "conta": (
                    "Não é possível cancelar uma conta com "
                    "pagamentos líquidos registrados. "
                    "Realize os estornos necessários primeiro."
                )
            })

    def save(self, *args, **kwargs):

        with transaction.atomic():

            if self.pk:
                raise ValidationError(
                    "Registros de cancelamento não podem ser alterados."
                )

            conta = ContaReceber.objects.select_for_update().get(
                pk=self.conta_id
            )

            self.conta = conta
            self.full_clean()

            super().save(*args, **kwargs)

            conta.status = "CANCELADO"

            conta.save(
                update_fields=["status", "atualizado_em"]
            )

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Registros de cancelamento não podem ser excluídos."
        )

    def __str__(self):
        return f"Cancelamento da conta {self.conta_id}"


class EstornoPagamento(models.Model):

    pagamento = models.ForeignKey(
        Pagamento,
        on_delete=models.PROTECT,
        related_name="estornos",
        verbose_name="Pagamento original"
    )

    valor = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[
            MinValueValidator(Decimal("0.01"))
        ],
        verbose_name="Valor do estorno"
    )

    valor_nao_alocado = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=ZERO,
        validators=[
            MinValueValidator(ZERO)
        ],
        editable=False,
        verbose_name="Valor não alocado"
    )

    motivo = models.TextField(
        verbose_name="Motivo do estorno"
    )

    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="estornos_pagamentos_registrados",
        verbose_name="Registrado por"
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Data do estorno"
    )

    class Meta:
        db_table = "estornos_pagamentos"
        verbose_name = "Estorno de pagamento"
        verbose_name_plural = "Estornos de pagamentos"
        ordering = ["-criado_em", "-id"]

    def clean(self):
        super().clean()

        if not self.pagamento_id or self.valor is None:
            return

        erros = {}

        pagamento = self.pagamento

        if pagamento.conta.status == "CANCELADO":
            erros["pagamento"] = (
                "Não é permitido estornar pagamentos "
                "de contas canceladas."
            )

        if self.valor_nao_alocado > self.valor:
            erros["valor_nao_alocado"] = (
                "O valor não alocado não pode ultrapassar "
                "o valor total do estorno."
            )

        estornos_existentes = pagamento.estornos.all()

        if self.pk:
            estornos_existentes = estornos_existentes.exclude(
                pk=self.pk
            )

        total_estornado = somar_valores(estornos_existentes)

        if total_estornado + self.valor > pagamento.valor:
            erros["valor"] = (
                "O valor total dos estornos não pode "
                "ultrapassar o pagamento original."
            )

        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):

        with transaction.atomic():

            if self.pk:
                raise ValidationError(
                    "Estornos registrados não podem ser alterados."
                )

            pagamento = Pagamento.objects.select_for_update().get(
                pk=self.pagamento_id
            )

            ContaReceber.objects.select_for_update().get(
                pk=pagamento.conta_id
            )

            self.pagamento = pagamento
            self.full_clean()

            return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Estornos registrados não podem ser excluídos."
        )

    def __str__(self):
        return (
            f"Estorno do pagamento {self.pagamento_id} "
            f"- R$ {self.valor}"
        )


class EstornoAlocacao(models.Model):

    estorno = models.ForeignKey(
        EstornoPagamento,
        on_delete=models.PROTECT,
        related_name="alocacoes_estornadas",
        verbose_name="Estorno"
    )

    alocacao = models.ForeignKey(
        AlocacaoPagamento,
        on_delete=models.PROTECT,
        related_name="reversoes",
        verbose_name="Alocação original"
    )

    valor = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[
            MinValueValidator(Decimal("0.01"))
        ],
        verbose_name="Valor revertido"
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Data da reversão"
    )

    class Meta:
        db_table = "estornos_alocacoes"
        verbose_name = "Estorno de alocação"
        verbose_name_plural = "Estornos de alocações"
        ordering = ["criado_em", "id"]

    def clean(self):
        super().clean()

        if (
            not self.estorno_id
            or not self.alocacao_id
            or self.valor is None
        ):
            return

        erros = {}

        if (
            self.estorno.pagamento_id
            != self.alocacao.pagamento_id
        ):
            erros["alocacao"] = (
                "A alocação deve pertencer ao pagamento "
                "que está sendo estornado."
            )

        reversoes_existentes = self.alocacao.reversoes.all()

        if self.pk:
            reversoes_existentes = reversoes_existentes.exclude(
                pk=self.pk
            )

        total_revertido = somar_valores(reversoes_existentes)

        if total_revertido + self.valor > self.alocacao.valor:
            erros["valor"] = (
                "A reversão não pode ultrapassar o valor "
                "da alocação original."
            )

        outras_reversoes = self.estorno.alocacoes_estornadas.all()

        if self.pk:
            outras_reversoes = outras_reversoes.exclude(
                pk=self.pk
            )

        total_do_estorno = somar_valores(outras_reversoes)

        if total_do_estorno + self.valor > self.estorno.valor:
            erros["valor"] = (
                "As reversões não podem ultrapassar "
                "o valor total do estorno."
            )

        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):

        with transaction.atomic():

            if self.pk:
                raise ValidationError(
                    "Reversões de alocações não podem ser alteradas."
                )

            pagamento_id = self.alocacao.pagamento_id

            Pagamento.objects.select_for_update().get(
                pk=pagamento_id
            )

            self.full_clean()

            return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Reversões de alocações não podem ser excluídas."
        )

    def __str__(self):
        return (
            f"Reversão da alocação {self.alocacao_id} "
            f"- R$ {self.valor}"
        )


class HistoricoFinanceiro(models.Model):

    class TipoEvento(models.TextChoices):
        CONTA_CRIADA = "CONTA_CRIADA", "Conta criada"
        CONTA_CANCELADA = "CONTA_CANCELADA", "Conta cancelada"
        PAGAMENTO_REGISTRADO = (
            "PAGAMENTO_REGISTRADO",
            "Pagamento registrado"
        )
        PAGAMENTO_ESTORNADO = (
            "PAGAMENTO_ESTORNADO",
            "Pagamento estornado"
        )
        PARCELA_CRIADA = "PARCELA_CRIADA", "Parcela criada"
        ALOCACAO_REALIZADA = (
            "ALOCACAO_REALIZADA",
            "Alocação realizada"
        )
        ESTORNO_ALOCACAO = (
            "ESTORNO_ALOCACAO",
            "Alocação estornada"
        )

    conta = models.ForeignKey(
        ContaReceber,
        on_delete=models.PROTECT,
        related_name="historico_financeiro",
        verbose_name="Conta relacionada"
    )

    tipo_evento = models.CharField(
        max_length=30,
        choices=TipoEvento.choices,
        verbose_name="Tipo de evento"
    )

    descricao = models.TextField(
        verbose_name="Descrição do evento"
    )

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="eventos_financeiros",
        verbose_name="Usuário responsável"
    )

    dados = models.JSONField(
        default=dict,
        blank=True,
        verbose_name="Dados adicionais"
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Data do evento"
    )

    class Meta:
        db_table = "historico_financeiro"
        verbose_name = "Histórico financeiro"
        verbose_name_plural = "Históricos financeiros"
        ordering = ["-criado_em", "-id"]

    def save(self, *args, **kwargs):

        if self.pk:
            raise ValidationError(
                "Eventos do histórico financeiro "
                "não podem ser alterados."
            )

        self.full_clean()

        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Eventos do histórico financeiro "
            "não podem ser excluídos."
        )

    def __str__(self):
        return (
            f"{self.get_tipo_evento_display()} "
            f"- Conta {self.conta_id}"
        )


def recalcular_status_conta(conta):

    conta = ContaReceber.objects.select_for_update().get(
        pk=conta.pk
    )

    if conta.status == "CANCELADO":
        return conta

    total_bruto = somar_valores(
        conta.pagamentos.all()
    )

    total_estornado = somar_valores(
        EstornoPagamento.objects.filter(
            pagamento__conta=conta
        )
    )

    total_pago_liquido = total_bruto - total_estornado

    if total_pago_liquido >= conta.valor_liquido:
        conta.status = "PAGO"

    elif total_pago_liquido > ZERO:
        conta.status = "PARCIAL"

    else:
        conta.status = "PENDENTE"

    ContaReceber.objects.filter(
        pk=conta.pk
    ).update(
        status=conta.status,
        atualizado_em=timezone.now()
    )

    return conta


def recalcular_status_parcela(parcela):

    parcela = Parcela.objects.select_for_update().get(
        pk=parcela.pk
    )

    total_pago = parcela.valor_pago

    if total_pago >= parcela.valor:
        parcela.status = "PAGA"

    elif total_pago > ZERO:
        parcela.status = "PARCIAL"

    else:
        parcela.status = "PENDENTE"

    Parcela.objects.filter(
        pk=parcela.pk
    ).update(
        status=parcela.status,
        atualizado_em=timezone.now()
    )

    return parcela
