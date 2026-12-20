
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


class EscritaControladaQuerySet(models.QuerySet):

    def update(self, **kwargs):
        raise ValidationError(
            "Alterações em lote não são permitidas neste modelo. "
            "Utilize o serviço autorizado."
        )

    def bulk_update(self, objs, fields, *args, **kwargs):
        raise ValidationError(
            "Alterações em lote não são permitidas neste modelo. "
            "Utilize o serviço autorizado."
        )

    def bulk_create(self, objs, *args, **kwargs):
        raise ValidationError(
            "Criações em lote não são permitidas neste modelo. "
            "Utilize o serviço autorizado."
        )

    def delete(self):
        raise ValidationError(
            "Exclusões em lote não são permitidas neste modelo."
        )


GerenciadorEscritaControlada = models.Manager.from_queryset(
    EscritaControladaQuerySet
)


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

            pagamento_referencia = Pagamento.objects.only(
                "conta_id"
            ).get(pk=self.pagamento_id)

            conta = ContaReceber.objects.select_for_update().get(
                pk=pagamento_referencia.conta_id
            )

            pagamento = Pagamento.objects.select_for_update().get(
                pk=self.pagamento_id,
                conta_id=conta.pk,
            )

            parcela = Parcela.objects.select_for_update().get(
                pk=self.parcela_id,
                conta_id=conta.pk,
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

            pagamento_referencia = Pagamento.objects.only(
                "conta_id"
            ).get(pk=self.pagamento_id)

            conta = ContaReceber.objects.select_for_update().get(
                pk=pagamento_referencia.conta_id
            )

            pagamento = Pagamento.objects.select_for_update().get(
                pk=self.pagamento_id,
                conta_id=conta.pk,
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

            alocacao_referencia = AlocacaoPagamento.objects.only(
                "pagamento_id"
            ).get(pk=self.alocacao_id)

            pagamento_referencia = Pagamento.objects.only(
                "conta_id"
            ).get(pk=alocacao_referencia.pagamento_id)

            conta = ContaReceber.objects.select_for_update().get(
                pk=pagamento_referencia.conta_id
            )

            pagamento = Pagamento.objects.select_for_update().get(
                pk=alocacao_referencia.pagamento_id,
                conta_id=conta.pk,
            )

            alocacao = AlocacaoPagamento.objects.select_for_update().get(
                pk=self.alocacao_id,
                pagamento_id=pagamento.pk,
            )

            self.alocacao = alocacao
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


# ============================================================
# CONTROLE DE CAIXA — UNIDADES, ACESSOS E SESSÕES
# ============================================================

class Unidade(models.Model):

    objects = GerenciadorEscritaControlada()

    nome = models.CharField(
        max_length=150,
        unique=True,
        verbose_name="Nome da unidade",
    )

    codigo = models.CharField(
        max_length=30,
        unique=True,
        blank=True,
        verbose_name="Código",
    )

    endereco = models.CharField(
        max_length=255,
        blank=True,
        verbose_name="Endereço",
    )

    telefone = models.CharField(
        max_length=20,
        blank=True,
        verbose_name="Telefone",
    )

    limite_dinheiro_fisico = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(ZERO)],
        verbose_name="Limite de dinheiro físico",
    )

    limite_comprovante_despesa = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(ZERO)],
        verbose_name="Limite para exigência de comprovante",
    )

    prazo_prestacao_adiantamento_dias = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1)],
        verbose_name="Prazo padrão de prestação de contas (dias)",
    )

    ativo = models.BooleanField(
        default=True,
        verbose_name="Ativa",
    )

    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="unidades_caixa_criadas",
        verbose_name="Criada por",
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Data de criação",
    )

    atualizado_em = models.DateTimeField(
        auto_now=True,
        verbose_name="Última atualização",
    )

    class Meta:
        db_table = "unidades_financeiras"
        verbose_name = "Unidade"
        verbose_name_plural = "Unidades"
        ordering = ["nome"]

    def clean(self):
        super().clean()

        if self.pk and not self.ativo:
            existe_caixa_aberto = self.caixas.filter(
                status=Caixa.Status.ABERTO
            ).exists()

            if existe_caixa_aberto:
                raise ValidationError(
                    "Não é possível desativar uma unidade "
                    "com caixa aberto."
                )

    def save(self, *args, **kwargs):
        campos_configuracao = (
            "limite_dinheiro_fisico",
            "limite_comprovante_despesa",
            "prazo_prestacao_adiantamento_dias",
        )

        if self.pk:
            valores_anteriores = (
                type(self).objects
                .filter(pk=self.pk)
                .values(*campos_configuracao)
                .first()
            )

            if valores_anteriores:
                alterou_configuracao = any(
                    valores_anteriores[campo] != getattr(self, campo)
                    for campo in campos_configuracao
                )

                if (
                    alterou_configuracao
                    and not getattr(
                        self,
                        "_configuracao_autorizada_por_servico",
                        False,
                    )
                ):
                    raise ValidationError(
                        "As configurações financeiras da unidade "
                        "só podem ser alteradas pelo serviço autorizado."
                    )

        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.caixas.exists() or self.historicos_acesso_caixa.exists():
            raise ValidationError(
                "Unidades com histórico de caixa ou acessos "
                "não podem ser excluídas. Desative a unidade."
            )

        return super().delete(*args, **kwargs)

    def __str__(self):
        return self.nome


class HistoricoConfiguracaoUnidade(models.Model):

    objects = GerenciadorEscritaControlada()

    class Configuracao(models.TextChoices):
        LIMITE_DINHEIRO = (
            "LIMITE_DINHEIRO",
            "Limite de dinheiro físico",
        )
        LIMITE_COMPROVANTE = (
            "LIMITE_COMPROVANTE",
            "Limite para exigência de comprovante",
        )
        PRAZO_ADIANTAMENTO = (
            "PRAZO_ADIANTAMENTO",
            "Prazo de prestação de contas",
        )

    unidade = models.ForeignKey(
        Unidade,
        on_delete=models.PROTECT,
        related_name="historico_configuracoes",
        verbose_name="Unidade",
    )

    configuracao = models.CharField(
        max_length=30,
        choices=Configuracao.choices,
        verbose_name="Configuração alterada",
    )

    valor_anterior = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Valor anterior",
    )

    valor_novo = models.CharField(
        max_length=100,
        verbose_name="Novo valor",
    )

    motivo = models.TextField(
        verbose_name="Motivo da alteração",
    )

    alterado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="historico_configuracoes_unidade",
        verbose_name="Administrador responsável",
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Data da alteração",
    )

    class Meta:
        db_table = "historico_configuracoes_unidade"
        verbose_name = "Histórico de configuração da unidade"
        verbose_name_plural = "Históricos de configuração das unidades"
        ordering = ["-criado_em", "-id"]

    def clean(self):
        super().clean()

        if not self.motivo or not self.motivo.strip():
            raise ValidationError(
                "O motivo da alteração é obrigatório."
            )

        if not self.valor_novo or not self.valor_novo.strip():
            raise ValidationError(
                "O novo valor da configuração é obrigatório."
            )

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError(
                "O histórico de configuração não pode ser alterado."
            )

        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "O histórico de configuração não pode ser excluído."
        )

    def __str__(self):
        return f"{self.unidade} - {self.get_configuracao_display()}"


class AcessoCaixa(models.Model):

    objects = GerenciadorEscritaControlada()

    unidade = models.ForeignKey(
        Unidade,
        on_delete=models.PROTECT,
        related_name="acessos_caixa",
        verbose_name="Unidade",
    )

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="acessos_caixa",
        verbose_name="Usuário autorizado",
    )

    ativo = models.BooleanField(
        default=True,
        verbose_name="Acesso ativo",
    )

    concedido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="acessos_caixa_concedidos",
        verbose_name="Concedido por",
    )

    concedido_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Data da concessão",
    )

    revogado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="acessos_caixa_revogados",
        verbose_name="Revogado por",
    )

    revogado_em = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Data da revogação",
    )

    class Meta:
        db_table = "acessos_caixa"
        verbose_name = "Acesso ao caixa"
        verbose_name_plural = "Acessos ao caixa"
        ordering = ["unidade__nome", "usuario__first_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["unidade", "usuario"],
                name="unique_acesso_caixa_unidade_usuario",
            ),
        ]

    def clean(self):
        super().clean()

        if self.ativo and not self.unidade.ativo:
            raise ValidationError(
                "Não é possível conceder acesso a uma unidade inativa."
            )

        if self.ativo and self.usuario_id and not self.usuario.is_active:
            raise ValidationError(
                "Não é possível conceder acesso a um usuário inativo."
            )

        if self.ativo and self.revogado_em:
            raise ValidationError(
                "Um acesso ativo não pode possuir data de revogação."
            )

        if not self.ativo and not self.revogado_em:
            raise ValidationError(
                "A revogação precisa registrar a data e hora."
            )

    def save(self, *args, **kwargs):
        if not getattr(self, "_alteracao_autorizada_por_servico", False):
            raise ValidationError(
                "A criação e a alteração de acessos ao caixa "
                "devem ser realizadas pelos serviços autorizados."
            )

        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Acessos ao caixa não podem ser excluídos. "
            "Utilize a revogação."
        )

    def __str__(self):
        return f"{self.usuario} - {self.unidade}"


class HistoricoAcessoCaixa(models.Model):

    objects = GerenciadorEscritaControlada()

    class Acao(models.TextChoices):
        CONCEDIDO = "CONCEDIDO", "Acesso concedido"
        REVOGADO = "REVOGADO", "Acesso revogado"

    acesso = models.ForeignKey(
        AcessoCaixa,
        on_delete=models.PROTECT,
        related_name="historico",
        verbose_name="Acesso",
    )

    unidade = models.ForeignKey(
        Unidade,
        on_delete=models.PROTECT,
        related_name="historicos_acesso_caixa",
        verbose_name="Unidade",
    )

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="historicos_acesso_caixa_recebidos",
        verbose_name="Usuário afetado",
    )

    alterado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="historicos_acesso_caixa_realizados",
        verbose_name="Alterado por",
    )

    acao = models.CharField(
        max_length=12,
        choices=Acao.choices,
        verbose_name="Ação",
    )

    motivo = models.TextField(
        blank=True,
        verbose_name="Motivo",
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Data do evento",
    )

    class Meta:
        db_table = "historico_acessos_caixa"
        verbose_name = "Histórico de acesso ao caixa"
        verbose_name_plural = "Históricos de acesso ao caixa"
        ordering = ["-criado_em", "-id"]

    def clean(self):
        super().clean()

        if self.acesso_id:
            if self.unidade_id != self.acesso.unidade_id:
                raise ValidationError(
                    "A unidade do histórico deve corresponder à unidade do acesso."
                )

            if self.usuario_id != self.acesso.usuario_id:
                raise ValidationError(
                    "O usuário do histórico deve corresponder ao usuário do acesso."
                )

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError(
                "O histórico de acesso ao caixa não pode ser alterado."
            )

        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "O histórico de acesso ao caixa não pode ser excluído."
        )

    def __str__(self):
        return f"{self.get_acao_display()} - {self.usuario}"


class Caixa(models.Model):

    objects = GerenciadorEscritaControlada()

    class Status(models.TextChoices):
        ABERTO = "ABERTO", "Aberto"
        FECHADO = "FECHADO", "Fechado"

    unidade = models.ForeignKey(
        Unidade,
        on_delete=models.PROTECT,
        related_name="caixas",
        verbose_name="Unidade",
    )

    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.ABERTO,
        verbose_name="Status",
    )

    aberto_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="caixas_abertos",
        verbose_name="Aberto por",
    )

    responsavel_atual = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="caixas_sob_responsabilidade",
        verbose_name="Responsável atual",
    )

    fundo_inicial = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=ZERO,
        validators=[MinValueValidator(ZERO)],
        verbose_name="Fundo inicial em dinheiro",
    )

    observacao_abertura = models.TextField(
        blank=True,
        verbose_name="Observação da abertura",
    )

    aberto_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Data e hora da abertura",
    )

    fechado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="caixas_fechados",
        null=True,
        blank=True,
        verbose_name="Fechado por",
    )

    fechado_em = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Data e hora do fechamento",
    )

    observacao_fechamento = models.TextField(
        blank=True,
        verbose_name="Observação do fechamento",
    )

    class Meta:
        db_table = "caixas"
        verbose_name = "Sessão de caixa"
        verbose_name_plural = "Sessões de caixa"
        ordering = ["-aberto_em", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["unidade"],
                condition=models.Q(status="ABERTO"),
                name="unique_caixa_aberto_por_unidade",
            ),
        ]

    def clean(self):
        super().clean()

        if self.unidade_id and self.status == self.Status.ABERTO:
            if not self.unidade.ativo:
                raise ValidationError(
                    "Não é possível abrir caixa em unidade inativa."
                )

    def save(self, *args, **kwargs):
        if not getattr(self, "_alteracao_autorizada_por_servico", False):
            raise ValidationError(
                "A abertura, a alteração e o fechamento do caixa "
                "devem ser realizados pelos serviços autorizados."
            )

        if self.status == self.Status.FECHADO:
            if not getattr(self, "_fechamento_autorizado_por_servico", False):
                raise ValidationError(
                    "O fechamento exige o serviço específico de fechamento "
                    "e o respectivo registro de conferência."
                )

            if not self.fechado_por_id or not self.fechado_em:
                raise ValidationError(
                    "O fechamento exige responsável e data registrados."
                )

            if not self.pk or not ConferenciaCaixa.objects.filter(
                caixa_id=self.pk
            ).exists():
                raise ValidationError(
                    "O fechamento exige uma conferência registrada."
                )

        if self.pk:
            anterior = Caixa.objects.get(pk=self.pk)

            if anterior.status == self.Status.FECHADO:
                raise ValidationError(
                    "Uma sessão de caixa fechada não pode ser alterada."
                )

            if anterior.unidade_id != self.unidade_id:
                raise ValidationError(
                    "A unidade de uma sessão de caixa não pode ser alterada."
                )

            if anterior.aberto_por_id != self.aberto_por_id:
                raise ValidationError(
                    "O responsável pela abertura não pode ser alterado."
                )

            if anterior.fundo_inicial != self.fundo_inicial:
                raise ValidationError(
                    "O fundo inicial não pode ser alterado após a abertura."
                )

            if anterior.aberto_em != self.aberto_em:
                raise ValidationError(
                    "A data e hora da abertura não podem ser alteradas."
                )

        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Sessões de caixa não podem ser excluídas."
        )

    def __str__(self):
        return f"Caixa {self.pk} - {self.unidade} - {self.get_status_display()}"


class ConferenciaCaixa(models.Model):

    objects = GerenciadorEscritaControlada()

    caixa = models.OneToOneField(
        Caixa,
        on_delete=models.PROTECT,
        related_name="conferencia",
        verbose_name="Sessão de caixa",
    )

    dinheiro_entradas = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    dinheiro_suprimentos = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    dinheiro_saidas = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    dinheiro_sangrias = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    dinheiro_estornos = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)

    saldo_dinheiro_esperado = models.DecimalField(max_digits=12, decimal_places=2)
    saldo_dinheiro_contado = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(ZERO)],
    )
    diferenca_dinheiro = models.DecimalField(max_digits=12, decimal_places=2)

    pix_entradas = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    pix_estornos = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    pix_liquido = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)

    debito_entradas = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    debito_estornos = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    debito_liquido = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)

    credito_entradas = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    credito_estornos = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    credito_liquido = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)

    observacao = models.TextField(blank=True)
    justificativa_divergencia = models.TextField(blank=True)

    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "conferencias_caixa"
        verbose_name = "Conferência de caixa"
        verbose_name_plural = "Conferências de caixa"

    def clean(self):
        super().clean()
        erros = {}

        if (
            self.saldo_dinheiro_esperado is not None
            and self.saldo_dinheiro_contado is not None
        ):
            diferenca = (
                self.saldo_dinheiro_contado - self.saldo_dinheiro_esperado
            )
            if self.diferenca_dinheiro != diferenca:
                erros["diferenca_dinheiro"] = (
                    "A diferença deve corresponder ao valor contado "
                    "menos o saldo esperado."
                )

        if (
            self.diferenca_dinheiro is not None
            and self.diferenca_dinheiro != ZERO
            and not (self.justificativa_divergencia or "").strip()
        ):
            erros["justificativa_divergencia"] = (
                "Informe a justificativa da divergência de caixa."
            )

        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError(
                "Conferências de caixa não podem ser alteradas."
            )

        if not getattr(self, "_criada_por_servico", False):
            raise ValidationError(
                "A conferência deve ser registrada pelo serviço autorizado."
            )

        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Conferências de caixa não podem ser excluídas."
        )

    def __str__(self):
        return f"Conferência do caixa {self.caixa_id}"


class HistoricoTurnoCaixa(models.Model):

    objects = GerenciadorEscritaControlada()

    caixa = models.ForeignKey(
        Caixa,
        on_delete=models.PROTECT,
        related_name="historico_turnos",
        verbose_name="Sessão de caixa",
    )

    responsavel_anterior = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="turnos_caixa_transferidos",
        verbose_name="Responsável anterior",
    )

    novo_responsavel = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="turnos_caixa_recebidos",
        verbose_name="Novo responsável",
    )

    transferido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="transferencias_caixa_realizadas",
        verbose_name="Transferido por",
    )

    observacao = models.TextField(
        blank=True,
        verbose_name="Observação",
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Data e hora da transferência",
    )

    class Meta:
        db_table = "historico_turnos_caixa"
        verbose_name = "Histórico de turno do caixa"
        verbose_name_plural = "Históricos de turno do caixa"
        ordering = ["-criado_em", "-id"]

    def clean(self):
        super().clean()

        if self.responsavel_anterior_id == self.novo_responsavel_id:
            raise ValidationError(
                "O novo responsável precisa ser diferente do anterior."
            )

        if self.caixa_id:
            if self.caixa.status != Caixa.Status.ABERTO:
                raise ValidationError(
                    "Só é possível transferir a responsabilidade de um caixa aberto."
                )

            if self.caixa.responsavel_atual_id != self.responsavel_anterior_id:
                raise ValidationError(
                    "O responsável anterior deve ser o responsável atual do caixa."
                )

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError(
                "O histórico de transferência não pode ser alterado."
            )

        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "O histórico de transferência não pode ser excluído."
        )

    def __str__(self):
        return f"Transferência do caixa {self.caixa_id}"


class MovimentacaoCaixa(models.Model):

    objects = GerenciadorEscritaControlada()

    class Natureza(models.TextChoices):
        ENTRADA = "ENTRADA", "Entrada"
        SAIDA = "SAIDA", "Saída"
        SUPRIMENTO = "SUPRIMENTO", "Suprimento"
        SANGRIA = "SANGRIA", "Sangria"
        ESTORNO = "ESTORNO", "Estorno"

    class Origem(models.TextChoices):
        PAGAMENTO_PACIENTE = "PAGAMENTO_PACIENTE", "Pagamento de paciente"
        PAGAMENTO_FORNECEDOR = "PAGAMENTO_FORNECEDOR", "Pagamento de fornecedor"
        DEVOLUCAO_FORNECEDOR = "DEVOLUCAO_FORNECEDOR", "Devolução de fornecedor"
        MOVIMENTACAO_AVULSA = "MOVIMENTACAO_AVULSA", "Movimentação avulsa"
        ESTORNO = "ESTORNO", "Estorno de pagamento"

    class FormaPagamento(models.TextChoices):
        DINHEIRO = "DINHEIRO", "Dinheiro"
        PIX = "PIX", "Pix"
        DEBITO = "DEBITO", "Cartão de débito"
        CREDITO = "CREDITO", "Cartão de crédito"
        TRANSFERENCIA = "TRANSFERENCIA", "Transferência bancária"

    unidade = models.ForeignKey(
        Unidade,
        on_delete=models.PROTECT,
        related_name="movimentacoes_caixa",
        verbose_name="Unidade",
    )

    caixa = models.ForeignKey(
        Caixa,
        on_delete=models.PROTECT,
        related_name="movimentacoes",
        verbose_name="Sessão de caixa",
    )

    natureza = models.CharField(
        max_length=12,
        choices=Natureza.choices,
        verbose_name="Natureza da movimentação",
    )

    origem = models.CharField(
        max_length=24,
        choices=Origem.choices,
        verbose_name="Origem da movimentação",
    )

    forma_pagamento = models.CharField(
        max_length=13,
        choices=FormaPagamento.choices,
        verbose_name="Forma de pagamento",
    )

    valor = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
        verbose_name="Valor da movimentação",
    )

    saldo_dinheiro_apos = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.00"))],
        verbose_name="Saldo físico após a movimentação",
    )

    alerta_limite_dinheiro = models.BooleanField(
        null=True,
        blank=True,
        verbose_name="Limite de dinheiro físico ultrapassado",
    )

    descricao = models.TextField(
        verbose_name="Descrição ou justificativa",
    )

    responsavel = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="movimentacoes_caixa_registradas",
        verbose_name="Responsável pelo registro",
    )

    pagamento = models.OneToOneField(
        Pagamento,
        on_delete=models.PROTECT,
        related_name="movimentacao_caixa",
        blank=True,
        null=True,
        verbose_name="Pagamento relacionado",
    )

    estorno = models.OneToOneField(
        EstornoPagamento,
        on_delete=models.PROTECT,
        related_name="movimentacao_caixa",
        blank=True,
        null=True,
        verbose_name="Estorno relacionado",
    )

    pagamento_pagar = models.OneToOneField(
        "PagamentoPagar",
        on_delete=models.PROTECT,
        related_name="movimentacao_caixa",
        blank=True,
        null=True,
        verbose_name="Pagamento de fornecedor relacionado",
    )

    estorno_pagar = models.OneToOneField(
        "EstornoPagamentoPagar",
        on_delete=models.PROTECT,
        related_name="movimentacao_caixa",
        blank=True,
        null=True,
        verbose_name="Devolução de fornecedor relacionada",
    )

    destino_sangria = models.CharField(
        max_length=200,
        blank=True,
        verbose_name="Destino da sangria",
    )

    recebedor_sangria = models.CharField(
        max_length=150,
        blank=True,
        verbose_name="Pessoa que recebeu a sangria",
    )

    entregue_a_terceiro = models.BooleanField(
        default=False,
        verbose_name="Sangria entregue a terceiro",
    )

    origem_suprimento = models.CharField(
        max_length=200,
        blank=True,
        verbose_name="Origem do suprimento",
    )

    entregador_suprimento = models.CharField(
        max_length=150,
        blank=True,
        verbose_name="Pessoa que entregou o suprimento",
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Data e hora do registro",
    )

    class Meta:
        db_table = "movimentacoes_caixa"
        verbose_name = "Movimentação de caixa"
        verbose_name_plural = "Movimentações de caixa"
        ordering = ["-criado_em", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(valor__gt=0),
                name="mov_caixa_valor_maior_zero",
            ),
        ]

    def clean(self):
        super().clean()
        erros = {}

        if self.caixa_id and self.unidade_id:
            if self.caixa.unidade_id != self.unidade_id:
                erros["unidade"] = (
                    "A unidade da movimentação deve ser a mesma da sessão de caixa."
                )
            if self.caixa.status != Caixa.Status.ABERTO:
                erros["caixa"] = (
                    "Não é possível registrar movimentação em caixa fechado."
                )

        if self.origem == self.Origem.PAGAMENTO_PACIENTE:
            if (
                not self.pagamento_id
                or self.estorno_id
                or self.pagamento_pagar_id
                or self.estorno_pagar_id
            ):
                erros["origem"] = (
                    "Pagamento de paciente exige somente o vínculo com um pagamento."
                )
            elif self.natureza != self.Natureza.ENTRADA:
                erros["natureza"] = (
                    "Pagamento de paciente deve gerar uma entrada."
                )
            else:
                if self.pagamento.forma_pagamento == Pagamento.FormaPagamento.TRANSFERENCIA:
                    erros["forma_pagamento"] = (
                        "Transferência bancária deve ser registrada fora do caixa."
                    )
                if self.valor != self.pagamento.valor:
                    erros["valor"] = (
                        "O valor da movimentação deve corresponder ao pagamento."
                    )
                if self.forma_pagamento != self.pagamento.forma_pagamento:
                    erros["forma_pagamento"] = (
                        "A forma deve corresponder à forma do pagamento."
                    )

        elif self.origem == self.Origem.ESTORNO:
            if (
                not self.estorno_id
                or self.pagamento_id
                or self.pagamento_pagar_id
                or self.estorno_pagar_id
            ):
                erros["origem"] = (
                    "Estorno exige somente o vínculo com um registro de estorno."
                )
            elif self.natureza != self.Natureza.ESTORNO:
                erros["natureza"] = (
                    "A movimentação vinculada a estorno deve ter natureza ESTORNO."
                )
            else:
                if self.valor != self.estorno.valor:
                    erros["valor"] = (
                        "O valor da movimentação deve corresponder ao estorno."
                    )
                if (
                    self.forma_pagamento
                    != self.estorno.pagamento.forma_pagamento
                ):
                    erros["forma_pagamento"] = (
                        "A forma deve corresponder à forma do pagamento original."
                    )

        elif self.origem == self.Origem.PAGAMENTO_FORNECEDOR:
            if (
                not self.pagamento_pagar_id
                or self.pagamento_id
                or self.estorno_id
                or self.estorno_pagar_id
            ):
                erros["origem"] = (
                    "Pagamento de fornecedor exige somente o vínculo com um pagamento de conta a pagar."
                )
            elif self.natureza != self.Natureza.SAIDA:
                erros["natureza"] = (
                    "Pagamento de fornecedor deve gerar uma saída."
                )
            else:
                if self.pagamento_pagar.origem != "PRESENCIAL":
                    erros["origem"] = (
                        "Somente pagamentos presenciais podem movimentar o caixa."
                    )
                if self.pagamento_pagar.unidade_id != self.unidade_id:
                    erros["unidade"] = (
                        "A unidade da movimentação deve corresponder à unidade do pagamento."
                    )
                if self.pagamento_pagar.forma_pagamento == "TRANSFERENCIA":
                    erros["forma_pagamento"] = (
                        "Transferência bancária deve ser registrada fora do caixa."
                    )
                if self.valor != self.pagamento_pagar.valor:
                    erros["valor"] = (
                        "O valor da saída deve corresponder ao pagamento."
                    )
                if self.forma_pagamento != self.pagamento_pagar.forma_pagamento:
                    erros["forma_pagamento"] = (
                        "A forma deve corresponder à forma do pagamento."
                    )

        elif self.origem == self.Origem.DEVOLUCAO_FORNECEDOR:
            if (
                not self.estorno_pagar_id
                or self.pagamento_id
                or self.estorno_id
                or self.pagamento_pagar_id
            ):
                erros["origem"] = (
                    "Devolução de fornecedor exige somente o vínculo com um estorno de conta a pagar."
                )
            elif self.natureza != self.Natureza.ENTRADA:
                erros["natureza"] = (
                    "Devolução de fornecedor deve gerar uma entrada no caixa."
                )
            else:
                if self.estorno_pagar.origem_devolucao != "PRESENCIAL":
                    erros["origem"] = (
                        "Somente devoluções presenciais podem movimentar o caixa."
                    )
                if self.valor != self.estorno_pagar.valor:
                    erros["valor"] = (
                        "O valor da entrada deve corresponder à devolução."
                    )
                if self.forma_pagamento != self.estorno_pagar.forma_devolucao:
                    erros["forma_pagamento"] = (
                        "A forma deve corresponder à forma da devolução."
                    )
                if self.estorno_pagar.unidade_id != self.unidade_id:
                    erros["unidade"] = (
                        "A unidade da movimentação deve corresponder à unidade da devolução."
                    )

        elif self.origem == self.Origem.MOVIMENTACAO_AVULSA:
            if (
                self.pagamento_id
                or self.estorno_id
                or self.pagamento_pagar_id
                or self.estorno_pagar_id
            ):
                erros["origem"] = (
                    "Movimentação avulsa não pode estar vinculada a pagamento ou estorno."
                )
            if self.forma_pagamento != self.FormaPagamento.DINHEIRO:
                erros["forma_pagamento"] = (
                    "Movimentações avulsas deste caixa devem ser em dinheiro."
                )
            if self.natureza not in (
                self.Natureza.ENTRADA,
                self.Natureza.SAIDA,
                self.Natureza.SUPRIMENTO,
                self.Natureza.SANGRIA,
            ):
                erros["natureza"] = (
                    "Natureza inválida para movimentação avulsa."
                )

        if self.natureza == self.Natureza.SANGRIA:
            if not self.destino_sangria.strip():
                erros["destino_sangria"] = "Informe o destino da sangria."
            if (
                self.entregue_a_terceiro
                and not self.recebedor_sangria.strip()
            ):
                erros["recebedor_sangria"] = (
                    "Informe quem recebeu a sangria entregue a terceiro."
                )
            if self.forma_pagamento != self.FormaPagamento.DINHEIRO:
                erros["forma_pagamento"] = "Sangria deve ser registrada em dinheiro."

        if self.natureza == self.Natureza.SUPRIMENTO:
            if not self.origem_suprimento.strip():
                erros["origem_suprimento"] = "Informe a origem do suprimento."
            if not self.entregador_suprimento.strip():
                erros["entregador_suprimento"] = "Informe quem entregou o suprimento."
            if self.forma_pagamento != self.FormaPagamento.DINHEIRO:
                erros["forma_pagamento"] = "Suprimento deve ser registrado em dinheiro."

        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError(
                "Movimentações de caixa registradas não podem ser alteradas."
            )

        if not getattr(self, "_criada_por_servico", False):
            raise ValidationError(
                "Movimentações de caixa devem ser registradas pelo serviço autorizado."
            )

        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Movimentações de caixa não podem ser excluídas."
        )

    def __str__(self):
        return (
            f"{self.get_natureza_display()} - Caixa {self.caixa_id} "
            f"- R$ {self.valor}"
        )


class OcorrenciaFinanceiraExterna(models.Model):

    objects = GerenciadorEscritaControlada()

    unidade = models.ForeignKey(
        Unidade,
        on_delete=models.PROTECT,
        related_name="ocorrencias_financeiras_externas",
        null=True,
        blank=True,
        verbose_name="Unidade (quando identificada)",
    )

    estorno = models.OneToOneField(
        EstornoPagamento,
        on_delete=models.PROTECT,
        related_name="ocorrencia_financeira_externa",
        verbose_name="Estorno relacionado",
    )

    valor = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
        verbose_name="Valor da ocorrência",
    )

    forma_pagamento = models.CharField(
        max_length=13,
        choices=Pagamento.FormaPagamento.choices,
        verbose_name="Forma de pagamento original",
    )

    motivo = models.TextField(
        verbose_name="Motivo do estorno",
    )

    responsavel = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="ocorrencias_financeiras_externas",
        verbose_name="Responsável pelo registro",
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Data e hora do registro",
    )

    class Meta:
        db_table = "ocorrencias_financeiras_externas"
        verbose_name = "Ocorrência financeira externa"
        verbose_name_plural = "Ocorrências financeiras externas"
        ordering = ["-criado_em", "-id"]

    def clean(self):
        super().clean()
        erros = {}

        if not self.motivo or not self.motivo.strip():
            erros["motivo"] = "O motivo do estorno é obrigatório."

        if self.estorno_id:
            if self.valor != self.estorno.valor:
                erros["valor"] = (
                    "O valor deve corresponder ao estorno relacionado."
                )

            if (
                self.forma_pagamento
                != self.estorno.pagamento.forma_pagamento
            ):
                erros["forma_pagamento"] = (
                    "A forma de pagamento deve corresponder ao pagamento original."
                )

        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError(
                "Ocorrências financeiras externas não podem ser alteradas."
            )

        if not getattr(self, "_criada_por_servico", False):
            raise ValidationError(
                "Ocorrências financeiras externas devem ser criadas "
                "pelo serviço autorizado."
            )

        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Ocorrências financeiras externas não podem ser excluídas."
        )

    def __str__(self):
        return (
            f"Ocorrência externa do estorno {self.estorno_id} "
            f"- R$ {self.valor}"
        )


class Fornecedor(models.Model):

    class TipoPessoa(models.TextChoices):
        FISICA = "FISICA", "Pessoa física"
        JURIDICA = "JURIDICA", "Pessoa jurídica"

    objects = GerenciadorEscritaControlada()

    tipo_pessoa = models.CharField(
        max_length=10,
        choices=TipoPessoa.choices,
        verbose_name="Tipo de pessoa",
    )

    documento = models.CharField(
        max_length=18,
        unique=True,
        verbose_name="CPF/CNPJ",
    )

    nome = models.CharField(
        max_length=180,
        verbose_name="Nome ou razão social",
    )

    nome_fantasia = models.CharField(
        max_length=180,
        blank=True,
        default="",
        verbose_name="Nome fantasia",
    )

    telefone = models.CharField(max_length=20, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    cep = models.CharField(max_length=9, blank=True, default="")
    estado = models.CharField(max_length=30, blank=True, default="")
    cidade = models.CharField(max_length=100, blank=True, default="")
    bairro = models.CharField(max_length=100, blank=True, default="")
    endereco = models.CharField(max_length=150, blank=True, default="")
    numero = models.CharField(max_length=20, blank=True, default="")
    complemento = models.CharField(max_length=100, blank=True, default="")

    observacoes = models.TextField(blank=True, default="")
    ativo = models.BooleanField(default=True)

    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="fornecedores_criados",
    )

    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "fornecedores"
        verbose_name = "Fornecedor"
        verbose_name_plural = "Fornecedores"
        ordering = ["nome"]

    def clean(self):
        super().clean()
        erros = {}

        documento = "".join(
            caractere
            for caractere in (self.documento or "").upper()
            if caractere.isalnum()
        )

        self.documento = documento

        if self.tipo_pessoa == self.TipoPessoa.FISICA:
            if not documento.isdigit() or len(documento) != 11:
                erros["documento"] = "CPF deve conter 11 dígitos."

        elif self.tipo_pessoa == self.TipoPessoa.JURIDICA:
            if len(documento) != 14 or not documento[:12].isalnum():
                erros["documento"] = "CNPJ deve conter 14 caracteres."

            elif not documento[-2:].isdigit():
                erros["documento"] = "Os dígitos verificadores do CNPJ devem ser numéricos."

        if not self.nome or not self.nome.strip():
            erros["nome"] = "O nome ou razão social é obrigatório."

        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):
        self.documento = "".join(
            caractere
            for caractere in (self.documento or "").upper()
            if caractere.isalnum()
        )
        self.nome = (self.nome or "").strip()
        self.nome_fantasia = (self.nome_fantasia or "").strip()
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.despesas.exists():
            raise ValidationError(
                "Fornecedores com despesas vinculadas não podem ser excluídos. "
                "Desative o cadastro."
            )
        return super().delete(*args, **kwargs)

    def __str__(self):
        return self.nome


class CategoriaDespesa(models.Model):

    objects = GerenciadorEscritaControlada()

    nome = models.CharField(
        max_length=100,
        unique=True,
        verbose_name="Nome da categoria",
    )

    descricao = models.TextField(blank=True, default="")
    ativo = models.BooleanField(default=True)

    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "categorias_despesa"
        verbose_name = "Categoria de despesa"
        verbose_name_plural = "Categorias de despesa"
        ordering = ["nome"]

    def clean(self):
        super().clean()
        self.nome = (self.nome or "").strip()

        if not self.nome:
            raise ValidationError({
                "nome": "O nome da categoria é obrigatório."
            })

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.despesas.exists():
            raise ValidationError(
                "Categorias com despesas vinculadas não podem ser excluídas. "
                "Desative a categoria."
            )
        return super().delete(*args, **kwargs)

    def __str__(self):
        return self.nome


class OperadoraCartao(models.Model):

    objects = GerenciadorEscritaControlada()

    nome = models.CharField(max_length=120, unique=True)
    ativo = models.BooleanField(default=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "operadoras_cartao"
        verbose_name = "Operadora de cartão"
        verbose_name_plural = "Operadoras de cartão"
        ordering = ["nome"]

    def clean(self):
        super().clean()
        self.nome = (self.nome or "").strip()
        if not self.nome:
            raise ValidationError({"nome": "Informe o nome da operadora."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.maquininhas.exists():
            raise ValidationError(
                "Operadoras com maquininhas vinculadas não podem ser excluídas. "
                "Desative o cadastro."
            )
        return super().delete(*args, **kwargs)

    def __str__(self):
        return self.nome


class Maquininha(models.Model):

    objects = GerenciadorEscritaControlada()

    unidade = models.ForeignKey(
        Unidade,
        on_delete=models.PROTECT,
        related_name="maquininhas_cartao",
    )
    operadora = models.ForeignKey(
        OperadoraCartao,
        on_delete=models.PROTECT,
        related_name="maquininhas",
    )
    identificacao = models.CharField(max_length=80)
    apelido = models.CharField(max_length=100, blank=True, default="")
    ativo = models.BooleanField(default=True)
    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="maquininhas_cartao_criadas",
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "maquininhas_cartao"
        verbose_name = "Maquininha"
        verbose_name_plural = "Maquininhas"
        ordering = ["unidade__nome", "identificacao"]
        constraints = [
            models.UniqueConstraint(
                fields=["operadora", "identificacao"],
                name="uq_maquininha_operadora_identificacao",
            ),
        ]

    def clean(self):
        super().clean()
        self.identificacao = (self.identificacao or "").strip()
        self.apelido = (self.apelido or "").strip()
        erros = {}

        if not self.identificacao:
            erros["identificacao"] = "Informe a identificação da maquininha."

        if self.unidade_id and not self.unidade.ativo:
            erros["unidade"] = "A unidade selecionada está inativa."

        if self.operadora_id and not self.operadora.ativo:
            erros["operadora"] = "A operadora selecionada está inativa."

        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.taxas.exists():
            raise ValidationError(
                "Maquininhas com taxas cadastradas não podem ser excluídas. "
                "Desative o cadastro."
            )
        return super().delete(*args, **kwargs)

    def __str__(self):
        return self.apelido or self.identificacao


class TaxaCartao(models.Model):

    class Modalidade(models.TextChoices):
        DEBITO = "DEBITO", "Débito"
        CREDITO = "CREDITO", "Crédito"

    objects = GerenciadorEscritaControlada()

    maquininha = models.ForeignKey(
        Maquininha,
        on_delete=models.PROTECT,
        related_name="taxas",
    )
    modalidade = models.CharField(
        max_length=10,
        choices=Modalidade.choices,
    )
    numero_parcelas = models.PositiveSmallIntegerField(default=1)
    percentual = models.DecimalField(
        max_digits=7,
        decimal_places=4,
        validators=[MinValueValidator(ZERO)],
    )
    tarifa_fixa = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=ZERO,
        validators=[MinValueValidator(ZERO)],
    )
    prazo_recebimento_dias = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1)],
    )
    percentual_antecipacao = models.DecimalField(
        max_digits=7,
        decimal_places=4,
        null=True,
        blank=True,
        validators=[MinValueValidator(ZERO)],
    )
    prazo_antecipacao_dias = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1)],
    )
    vigencia_inicio = models.DateField(default=timezone.localdate)
    vigencia_fim = models.DateField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "taxas_cartao"
        verbose_name = "Taxa de cartão"
        verbose_name_plural = "Taxas de cartão"
        ordering = [
            "maquininha",
            "modalidade",
            "numero_parcelas",
            "-vigencia_inicio",
        ]
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "maquininha",
                    "modalidade",
                    "numero_parcelas",
                    "vigencia_inicio",
                ],
                name="uq_taxa_cartao_vigencia_inicio",
            ),
        ]

    def clean(self):
        super().clean()
        erros = {}

        if self.numero_parcelas < 1:
            erros["numero_parcelas"] = "A quantidade de parcelas deve ser positiva."

        if self.percentual is not None and self.percentual > Decimal("100"):
            erros["percentual"] = "O percentual não pode ultrapassar 100%."

        if (
            self.percentual_antecipacao is not None
            and self.percentual_antecipacao > Decimal("100")
        ):
            erros["percentual_antecipacao"] = (
                "O percentual de antecipação não pode ultrapassar 100%."
            )

        if self.modalidade == self.Modalidade.DEBITO and self.numero_parcelas != 1:
            erros["numero_parcelas"] = "Débito deve possuir apenas uma parcela."

        if self.vigencia_fim and self.vigencia_fim < self.vigencia_inicio:
            erros["vigencia_fim"] = "O fim da vigência não pode anteceder o início."

        if self.percentual_antecipacao is None and self.prazo_antecipacao_dias is not None:
            erros["prazo_antecipacao_dias"] = (
                "Informe a taxa de antecipação para configurar esse prazo."
            )

        if self.percentual_antecipacao is not None and self.prazo_antecipacao_dias is None:
            erros["prazo_antecipacao_dias"] = (
                "Informe o prazo de recebimento antecipado."
            )

        if self.maquininha_id and self.maquininha.ativo is False:
            erros["maquininha"] = "A maquininha selecionada está inativa."

        if self.maquininha_id and self.vigencia_inicio:
            taxas = TaxaCartao.objects.filter(
                maquininha_id=self.maquininha_id,
                modalidade=self.modalidade,
                numero_parcelas=self.numero_parcelas,
            ).exclude(pk=self.pk)

            for taxa in taxas:
                fim_existente = taxa.vigencia_fim
                fim_nova = self.vigencia_fim

                sobrepoe = (
                    (fim_existente is None or fim_existente >= self.vigencia_inicio)
                    and (fim_nova is None or taxa.vigencia_inicio <= fim_nova)
                )

                if sobrepoe:
                    erros["vigencia_inicio"] = (
                        "Já existe uma taxa com vigência conflitante "
                        "para essa maquininha, modalidade e quantidade de parcelas."
                    )
                    break

        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):
        if self.pk:
            original = TaxaCartao.objects.get(pk=self.pk)

            campos_imutaveis = (
                "maquininha_id",
                "modalidade",
                "numero_parcelas",
                "percentual",
                "tarifa_fixa",
                "prazo_recebimento_dias",
                "percentual_antecipacao",
                "prazo_antecipacao_dias",
                "vigencia_inicio",
            )

            alterados = [
                campo for campo in campos_imutaveis
                if getattr(self, campo) != getattr(original, campo)
            ]

            if alterados:
                raise ValidationError(
                    "As condições de uma taxa cadastrada são imutáveis. "
                    "Cadastre uma nova taxa para condições diferentes."
                )

            if (
                original.vigencia_fim is not None
                and self.vigencia_fim != original.vigencia_fim
            ):
                raise ValidationError(
                    "Uma vigência encerrada não pode ser alterada ou reaberta."
                )

        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Taxas cadastradas não podem ser excluídas. "
            "Encerre a vigência quando necessário."
        )

    def __str__(self):
        return (
            f"{self.maquininha} - {self.get_modalidade_display()} "
            f"- {self.numero_parcelas}x"
        )


class RecebivelCartao(models.Model):

    class Status(models.TextChoices):
        PREVISTO = "PREVISTO", "Previsto"
        LIQUIDADO = "LIQUIDADO", "Liquidado"
        CANCELADO = "CANCELADO", "Cancelado"

    objects = GerenciadorEscritaControlada()

    pagamento = models.ForeignKey(
        Pagamento,
        on_delete=models.PROTECT,
        related_name="recebiveis_cartao",
    )
    maquininha = models.ForeignKey(
        Maquininha,
        on_delete=models.PROTECT,
        related_name="recebiveis",
    )
    taxa_cartao = models.ForeignKey(
        TaxaCartao,
        on_delete=models.PROTECT,
        related_name="recebiveis",
    )
    numero_parcela = models.PositiveSmallIntegerField()
    total_parcelas = models.PositiveSmallIntegerField()
    valor_bruto = models.DecimalField(max_digits=12, decimal_places=2)
    percentual_taxa = models.DecimalField(max_digits=7, decimal_places=4)
    tarifa_fixa_rateada = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=ZERO,
    )
    valor_taxa = models.DecimalField(max_digits=12, decimal_places=2)
    valor_liquido_previsto = models.DecimalField(max_digits=12, decimal_places=2)
    prazo_recebimento_dias = models.PositiveSmallIntegerField()
    data_prevista_recebimento = models.DateField()
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.PREVISTO,
    )
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "recebiveis_cartao"
        verbose_name = "Recebível de cartão"
        verbose_name_plural = "Recebíveis de cartão"
        ordering = ["data_prevista_recebimento", "pagamento_id", "numero_parcela"]
        constraints = [
            models.UniqueConstraint(
                fields=["pagamento", "numero_parcela"],
                name="uq_recebivel_cartao_pagamento_parcela",
            ),
        ]

    def clean(self):
        super().clean()
        erros = {}

        if self.pagamento_id:
            if self.pagamento.forma_pagamento not in (
                Pagamento.FormaPagamento.CARTAO_DEBITO,
                Pagamento.FormaPagamento.CARTAO_CREDITO,
            ):
                erros["pagamento"] = (
                    "O recebível deve estar vinculado a um pagamento com cartão."
                )

        if self.maquininha_id and not self.maquininha.ativo:
            erros["maquininha"] = "A maquininha selecionada está inativa."

        if self.taxa_cartao_id and self.maquininha_id:
            if self.taxa_cartao.maquininha_id != self.maquininha_id:
                erros["taxa_cartao"] = (
                    "A taxa selecionada não pertence à maquininha informada."
                )

        if self.numero_parcela < 1 or self.total_parcelas < 1:
            erros["numero_parcela"] = "A numeração das parcelas deve ser positiva."

        if self.numero_parcela > self.total_parcelas:
            erros["numero_parcela"] = (
                "O número da parcela não pode ultrapassar o total de parcelas."
            )

        if self.valor_bruto is not None and self.valor_bruto <= ZERO:
            erros["valor_bruto"] = "O valor bruto deve ser maior que zero."

        if self.valor_taxa is not None and self.valor_taxa < ZERO:
            erros["valor_taxa"] = "A taxa não pode ser negativa."

        if self.valor_liquido_previsto is not None and (
            self.valor_liquido_previsto < ZERO
        ):
            erros["valor_liquido_previsto"] = (
                "O valor líquido previsto não pode ser negativo."
            )

        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if self.pk:
                if not getattr(self, "_alteracao_autorizada_por_servico", False):
                    raise ValidationError(
                        "Recebíveis registrados não podem ser alterados diretamente."
                    )

                original = RecebivelCartao.objects.select_for_update().get(
                    pk=self.pk
                )

                campos_imutaveis = (
                    "pagamento_id",
                    "maquininha_id",
                    "taxa_cartao_id",
                    "numero_parcela",
                    "total_parcelas",
                    "valor_bruto",
                    "percentual_taxa",
                    "tarifa_fixa_rateada",
                    "valor_taxa",
                    "valor_liquido_previsto",
                    "prazo_recebimento_dias",
                    "data_prevista_recebimento",
                )

                alterados = [
                    campo for campo in campos_imutaveis
                    if getattr(self, campo) != getattr(original, campo)
                ]

                if alterados:
                    raise ValidationError(
                        "Os dados financeiros do recebível são imutáveis."
                    )
            else:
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
            "Recebíveis de cartão não podem ser excluídos. "
            "Utilize o fluxo autorizado para preservar o histórico."
        )

    def __str__(self):
        return (
            f"Pagamento {self.pagamento_id} - "
            f"Parcela {self.numero_parcela}/{self.total_parcelas}"
        )


class EstornoRecebivelCartao(models.Model):

    objects = GerenciadorEscritaControlada()

    estorno = models.ForeignKey(
        EstornoPagamento,
        on_delete=models.PROTECT,
        related_name="distribuicoes_recebiveis_cartao",
    )

    recebivel = models.ForeignKey(
        RecebivelCartao,
        on_delete=models.PROTECT,
        related_name="estornos_cartao",
    )

    valor_bruto = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )

    status_recebivel_no_estorno = models.CharField(
        max_length=12,
        choices=[
            ("PREVISTO", "Previsto"),
            ("LIQUIDADO", "Liquidado"),
        ],
    )

    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "estornos_recebiveis_cartao"
        verbose_name = "Estorno de recebível de cartão"
        verbose_name_plural = "Estornos de recebíveis de cartão"
        ordering = ["-criado_em", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["estorno", "recebivel"],
                name="uq_estorno_recebivel_cartao",
            ),
        ]

    def clean(self):
        super().clean()
        erros = {}

        if self.estorno_id and self.recebivel_id:
            if self.estorno.pagamento_id != self.recebivel.pagamento_id:
                erros["recebivel"] = (
                    "O recebível deve pertencer ao pagamento estornado."
                )

        if self.status_recebivel_no_estorno not in (
            "PREVISTO",
            "LIQUIDADO",
        ):
            erros["status_recebivel_no_estorno"] = (
                "O recebível precisa estar previsto ou liquidado."
            )

        if self.valor_bruto is not None and self.valor_bruto <= ZERO:
            erros["valor_bruto"] = "O valor deve ser maior que zero."

        if self.estorno_id and self.recebivel_id and self.valor_bruto:
            distribuicoes_estorno = (
                EstornoRecebivelCartao.objects.filter(
                    estorno_id=self.estorno_id
                )
            )
            distribuicoes_recebivel = (
                EstornoRecebivelCartao.objects.filter(
                    recebivel_id=self.recebivel_id
                )
            )

            if self.pk:
                distribuicoes_estorno = distribuicoes_estorno.exclude(
                    pk=self.pk
                )
                distribuicoes_recebivel = distribuicoes_recebivel.exclude(
                    pk=self.pk
                )

            total_estorno = somar_valores(
                distribuicoes_estorno,
                "valor_bruto",
            )
            total_recebivel = somar_valores(
                distribuicoes_recebivel,
                "valor_bruto",
            )

            if total_estorno + self.valor_bruto > self.estorno.valor:
                erros["valor_bruto"] = (
                    "A distribuição ultrapassa o valor do estorno."
                )

            if total_recebivel + self.valor_bruto > self.recebivel.valor_bruto:
                erros["valor_bruto"] = (
                    "A soma dos estornos ultrapassa o valor bruto "
                    "do recebível."
                )

        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if self.pk:
                raise ValidationError(
                    "Registros de estorno de recebíveis não podem ser alterados."
                )

            estorno = EstornoPagamento.objects.select_for_update().get(
                pk=self.estorno_id
            )
            recebivel = RecebivelCartao.objects.select_for_update().get(
                pk=self.recebivel_id
            )

            self.estorno = estorno
            self.recebivel = recebivel
            self.full_clean()

            return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Registros de estorno de recebíveis não podem ser excluídos."
        )

    def __str__(self):
        return (
            f"Estorno {self.estorno_id} - "
            f"Recebível {self.recebivel_id} - R$ {self.valor_bruto}"
        )


class Despesa(models.Model):

    class Status(models.TextChoices):
        RASCUNHO = "RASCUNHO", "Em preparação"
        CONFIRMADA = "CONFIRMADA", "Confirmada"
        CANCELADA = "CANCELADA", "Cancelada"

    objects = GerenciadorEscritaControlada()

    fornecedor = models.ForeignKey(
        Fornecedor,
        on_delete=models.PROTECT,
        related_name="despesas",
        verbose_name="Fornecedor",
    )

    categoria = models.ForeignKey(
        CategoriaDespesa,
        on_delete=models.PROTECT,
        related_name="despesas",
        verbose_name="Categoria",
    )

    descricao = models.CharField(max_length=200, verbose_name="Descrição")

    valor_total = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
        verbose_name="Valor total",
    )

    data_emissao = models.DateField(
        default=timezone.localdate,
        verbose_name="Data de emissão",
    )

    data_vencimento = models.DateField(verbose_name="Data de vencimento")

    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.RASCUNHO,
    )

    observacoes = models.TextField(blank=True, default="")

    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="despesas_registradas",
        verbose_name="Responsável pelo registro",
    )

    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "despesas"
        verbose_name = "Despesa"
        verbose_name_plural = "Despesas"
        ordering = ["-data_emissao", "-id"]

    def clean(self):
        super().clean()
        erros = {}

        if self.status != self.Status.CANCELADA:
            if self.fornecedor_id and not self.fornecedor.ativo:
                erros["fornecedor"] = "O fornecedor está inativo."

            if self.categoria_id and not self.categoria.ativo:
                erros["categoria"] = "A categoria está inativa."

        if self.status == self.Status.CONFIRMADA and self.pk:
            total_rateado = (
                self.rateios.aggregate(total=Sum("valor"))["total"] or ZERO
            )

            quantidade_rateios = self.rateios.count()

            if quantidade_rateios == 0:
                erros["status"] = (
                    "A despesa precisa ter ao menos uma unidade no rateio."
                )
            elif total_rateado != self.valor_total:
                erros["valor_total"] = (
                    "A soma do rateio deve ser exatamente igual "
                    "ao valor total da despesa."
                )

        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if not self.pk:
                if self.status != self.Status.RASCUNHO:
                    raise ValidationError(
                        "A despesa deve ser criada como rascunho."
                    )
                if not getattr(self, "_criada_por_servico", False):
                    raise ValidationError(
                        "A criação da despesa deve ser realizada "
                        "pelo serviço autorizado."
                    )
            else:
                original = Despesa.objects.select_for_update().get(pk=self.pk)

                if original.status == self.Status.CANCELADA:
                    raise ValidationError(
                        "Despesas canceladas não podem ser alteradas."
                    )

                if original.status == self.Status.RASCUNHO:
                    if self.status == self.Status.CONFIRMADA:
                        if not getattr(self, "_confirmada_por_servico", False):
                            raise ValidationError(
                                "A confirmação deve ser realizada "
                                "pelo serviço autorizado."
                            )
                    elif self.status == self.Status.CANCELADA:
                        if not getattr(self, "_cancelada_por_servico", False):
                            raise ValidationError(
                                "O cancelamento deve ser realizado "
                                "pelo serviço autorizado."
                            )
                    elif not getattr(self, "_editada_por_servico", False):
                        raise ValidationError(
                            "A edição da despesa deve ser realizada "
                            "pelo serviço autorizado."
                        )

                if original.status == self.Status.CONFIRMADA:
                    if self.status not in (
                        self.Status.CONFIRMADA,
                        self.Status.CANCELADA,
                    ):
                        raise ValidationError(
                            "Uma despesa confirmada não pode voltar "
                            "para uma etapa anterior."
                        )

                    if self.status != self.Status.CANCELADA:
                        campos_protegidos = (
                            "fornecedor_id",
                            "categoria_id",
                            "descricao",
                            "valor_total",
                            "data_emissao",
                            "data_vencimento",
                            "observacoes",
                            "criado_por_id",
                        )

                        if any(
                            getattr(original, campo) != getattr(self, campo)
                            for campo in campos_protegidos
                        ):
                            raise ValidationError(
                                "Dados de despesas confirmadas não podem "
                                "ser alterados."
                            )
                    elif not getattr(self, "_cancelada_por_servico", False):
                        raise ValidationError(
                            "O cancelamento deve ser realizado "
                            "pelo serviço autorizado."
                        )

            self.full_clean()
            return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Despesas não podem ser excluídas. Utilize o cancelamento."
        )

    def __str__(self):
        return f"{self.descricao} - R$ {self.valor_total}"


class RateioDespesa(models.Model):

    objects = GerenciadorEscritaControlada()

    despesa = models.ForeignKey(
        Despesa,
        on_delete=models.PROTECT,
        related_name="rateios",
        verbose_name="Despesa",
    )

    unidade = models.ForeignKey(
        Unidade,
        on_delete=models.PROTECT,
        related_name="rateios_despesas",
        verbose_name="Unidade responsável",
    )

    valor = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
        verbose_name="Valor rateado",
    )

    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "rateios_despesa"
        verbose_name = "Rateio de despesa"
        verbose_name_plural = "Rateios de despesas"
        ordering = ["despesa_id", "unidade_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["despesa", "unidade"],
                name="unique_rateio_despesa_unidade",
            )
        ]

    def clean(self):
        super().clean()
        erros = {}

        if self.despesa_id:
            if self.despesa.status != Despesa.Status.RASCUNHO:
                erros["despesa"] = (
                    "Só é possível alterar rateios de despesas em preparação."
                )

        if self.unidade_id and not self.unidade.ativo:
            erros["unidade"] = "A unidade selecionada está inativa."

        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):
        with transaction.atomic():
            despesa = Despesa.objects.select_for_update().get(
                pk=self.despesa_id
            )

            if despesa.status != Despesa.Status.RASCUNHO:
                raise ValidationError(
                    "Rateios de despesas confirmadas não podem ser alterados."
                )

            if not getattr(self, "_salvo_por_servico", False):
                raise ValidationError(
                    "A gravação do rateio deve ser realizada "
                    "pelo serviço autorizado."
                )

            self.despesa = despesa
            self.full_clean()
            return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        with transaction.atomic():
            despesa = Despesa.objects.select_for_update().get(
                pk=self.despesa_id
            )

            if despesa.status != Despesa.Status.RASCUNHO:
                raise ValidationError(
                    "Rateios de despesas confirmadas não podem ser excluídos."
                )

            if not getattr(self, "_excluido_por_servico", False):
                raise ValidationError(
                    "A exclusão do rateio deve ser realizada "
                    "pelo serviço autorizado."
                )

            return super().delete(*args, **kwargs)

    def __str__(self):
        return (
            f"Despesa {self.despesa_id} - "
            f"{self.unidade.nome} - R$ {self.valor}"
        )


class HistoricoDespesa(models.Model):

    class TipoEvento(models.TextChoices):
        DESPESA_CRIADA = "DESPESA_CRIADA", "Despesa criada"
        DESPESA_EDITADA = "DESPESA_EDITADA", "Despesa editada"
        DESPESA_CONFIRMADA = "DESPESA_CONFIRMADA", "Despesa confirmada"
        DESPESA_CANCELADA = "DESPESA_CANCELADA", "Despesa cancelada"
        RATEIO_ALTERADO = "RATEIO_ALTERADO", "Rateio alterado"

    objects = GerenciadorEscritaControlada()

    despesa = models.ForeignKey(
        Despesa,
        on_delete=models.PROTECT,
        related_name="historico",
        verbose_name="Despesa relacionada",
    )

    tipo_evento = models.CharField(
        max_length=24,
        choices=TipoEvento.choices,
        verbose_name="Tipo de evento",
    )

    descricao = models.TextField(verbose_name="Descrição do evento")

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="historico_despesas",
        verbose_name="Usuário responsável",
    )

    motivo = models.TextField(
        blank=True,
        default="",
        verbose_name="Motivo",
    )

    dados = models.JSONField(
        default=dict,
        blank=True,
        verbose_name="Dados adicionais",
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Data do evento",
    )

    class Meta:
        db_table = "historico_despesas"
        verbose_name = "Histórico de despesa"
        verbose_name_plural = "Históricos de despesas"
        ordering = ["-criado_em", "-id"]

    def clean(self):
        super().clean()

        if (
            self.tipo_evento == self.TipoEvento.DESPESA_CANCELADA
            and not (self.motivo or "").strip()
        ):
            raise ValidationError(
                {"motivo": "O motivo do cancelamento é obrigatório."}
            )

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError(
                "Eventos do histórico de despesas não podem ser alterados."
            )

        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Eventos do histórico de despesas não podem ser excluídos."
        )

    def __str__(self):
        return f"Despesa {self.despesa_id} - {self.get_tipo_evento_display()}"


class ContaPagar(models.Model):

    class Status(models.TextChoices):
        PENDENTE = "PENDENTE", "Pendente"
        PARCIAL = "PARCIAL", "Pagamento parcial"
        PAGA = "PAGA", "Paga"
        CANCELADA = "CANCELADA", "Cancelada"

    objects = GerenciadorEscritaControlada()

    despesa = models.OneToOneField(
        Despesa,
        on_delete=models.PROTECT,
        related_name="conta_pagar",
        verbose_name="Despesa de origem",
    )

    valor_total = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
        verbose_name="Valor total da obrigação",
    )

    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.PENDENTE,
        verbose_name="Situação",
    )

    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="contas_pagar_registradas",
        verbose_name="Responsável pela geração",
    )

    motivo_cancelamento = models.TextField(blank=True, default="")

    cancelado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="contas_pagar_canceladas",
        blank=True,
        null=True,
    )

    cancelado_em = models.DateTimeField(blank=True, null=True)

    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "contas_pagar"
        verbose_name = "Conta a pagar"
        verbose_name_plural = "Contas a pagar"
        ordering = ["-criado_em", "-id"]

    def clean(self):
        super().clean()
        erros = {}

        if self.despesa_id:
            if self.despesa.status != Despesa.Status.CONFIRMADA:
                erros["despesa"] = (
                    "Somente despesas confirmadas podem gerar "
                    "contas a pagar."
                )

            if (
                self.valor_total is not None
                and self.valor_total != self.despesa.valor_total
            ):
                erros["valor_total"] = (
                    "O valor da obrigação deve ser igual "
                    "ao valor da despesa."
                )

        if self.status == self.Status.CANCELADA:
            if not self.motivo_cancelamento.strip():
                erros["motivo_cancelamento"] = (
                    "O motivo do cancelamento é obrigatório."
                )
            if not self.cancelado_por_id:
                erros["cancelado_por"] = (
                    "O responsável pelo cancelamento é obrigatório."
                )
            if not self.cancelado_em:
                erros["cancelado_em"] = (
                    "A data do cancelamento é obrigatória."
                )
        elif (
            self.motivo_cancelamento
            or self.cancelado_por_id
            or self.cancelado_em
        ):
            erros["status"] = (
                "Os dados de cancelamento só podem existir "
                "em uma conta cancelada."
            )

        if self.pk:
            total_parcelas = (
                self.parcelas.aggregate(total=Sum("valor"))["total"]
                or ZERO
            )

            if self.parcelas.exists() and total_parcelas != self.valor_total:
                erros["valor_total"] = (
                    "A soma das parcelas deve ser exatamente "
                    "igual ao valor da obrigação."
                )

        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if not self.pk:
                if not getattr(self, "_criada_por_servico", False):
                    raise ValidationError(
                        "A conta a pagar deve ser criada "
                        "pelo serviço autorizado."
                    )
            else:
                original = ContaPagar.objects.select_for_update().get(
                    pk=self.pk
                )

                if original.status == self.Status.CANCELADA:
                    raise ValidationError(
                        "Contas a pagar canceladas não podem ser alteradas."
                    )

                campos_protegidos = (
                    "despesa_id",
                    "valor_total",
                    "criado_por_id",
                )

                if any(
                    getattr(original, campo) != getattr(self, campo)
                    for campo in campos_protegidos
                ):
                    raise ValidationError(
                        "Os dados de origem e o valor da obrigação "
                        "não podem ser alterados."
                    )

                if not getattr(self, "_alterada_por_servico", False):
                    raise ValidationError(
                        "A alteração deve ser realizada "
                        "pelo serviço autorizado."
                    )

            self.full_clean()
            return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Contas a pagar não podem ser excluídas."
        )

    @property
    def valor_pago(self):
        return sum(
            (parcela.valor_pago for parcela in self.parcelas.all()),
            ZERO,
        )

    @property
    def saldo_devedor(self):
        return max(self.valor_total - self.valor_pago, ZERO)

    def __str__(self):
        return f"Conta a pagar #{self.pk} - R$ {self.valor_total}"


class ParcelaPagar(models.Model):

    class Status(models.TextChoices):
        PENDENTE = "PENDENTE", "Pendente"
        PARCIAL = "PARCIAL", "Pagamento parcial"
        PAGA = "PAGA", "Paga"
        CANCELADA = "CANCELADA", "Cancelada"

    objects = GerenciadorEscritaControlada()

    conta = models.ForeignKey(
        ContaPagar,
        on_delete=models.PROTECT,
        related_name="parcelas",
        verbose_name="Conta a pagar",
    )

    numero = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
        verbose_name="Número da parcela",
    )

    valor = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
        verbose_name="Valor da parcela",
    )

    data_vencimento = models.DateField(
        verbose_name="Data de vencimento",
    )

    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDENTE,
        verbose_name="Situação",
    )

    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "parcelas_pagar"
        verbose_name = "Parcela a pagar"
        verbose_name_plural = "Parcelas a pagar"
        ordering = ["conta", "numero"]

        constraints = [
            models.UniqueConstraint(
                fields=["conta", "numero"],
                name="unique_numero_parcela_conta_pagar",
            )
        ]

    def clean(self):
        super().clean()

        if not self.conta_id or self.valor is None:
            return

        if (
            self.conta.status == ContaPagar.Status.CANCELADA
            and not getattr(self, "_regularizada_por_servico", False)
        ):
            raise ValidationError(
                "Não é permitido criar ou alterar parcelas "
                "de uma conta cancelada."
            )

        parcelas_existentes = self.conta.parcelas.all()

        if self.pk:
            parcelas_existentes = parcelas_existentes.exclude(pk=self.pk)

        total_existente = (
            parcelas_existentes.aggregate(total=Sum("valor"))["total"]
            or ZERO
        )

        if total_existente + self.valor > self.conta.valor_total:
            raise ValidationError({
                "valor": (
                    "A soma das parcelas não pode ultrapassar "
                    "o valor total da obrigação."
                )
            })

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if not self.pk:
                if not getattr(self, "_criada_por_servico", False):
                    raise ValidationError(
                        "A parcela deve ser criada "
                        "pelo serviço autorizado."
                    )
            else:
                if not getattr(self, "_alterada_por_servico", False):
                    raise ValidationError(
                        "A alteração deve ser realizada "
                        "pelo serviço autorizado."
                    )

            self.full_clean()
            return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Parcelas a pagar não podem ser excluídas."
        )

    @property
    def valor_pago(self):
        total = self.pagamentos.aggregate(total=Sum("valor"))["total"] or ZERO
        estornado = EstornoPagamentoPagar.objects.filter(
            pagamento__parcela=self
        ).aggregate(total=Sum("valor"))["total"] or ZERO
        return max(total - estornado, ZERO)

    @property
    def saldo_devedor(self):
        return max(self.valor - self.valor_pago, ZERO)

    def __str__(self):
        return (
            f"Parcela {self.numero} - "
            f"Conta a pagar #{self.conta_id}"
        )


class PagamentoPagar(models.Model):

    class FormaPagamento(models.TextChoices):
        DINHEIRO = "DINHEIRO", "Dinheiro"
        PIX = "PIX", "Pix"
        DEBITO = "DEBITO", "Cartão de débito"
        CREDITO = "CREDITO", "Cartão de crédito"
        TRANSFERENCIA = "TRANSFERENCIA", "Transferência bancária"

    class Origem(models.TextChoices):
        PRESENCIAL = "PRESENCIAL", "Presencial"
        EXTERNO = "EXTERNO", "Externo"

    objects = GerenciadorEscritaControlada()

    parcela = models.ForeignKey(
        ParcelaPagar,
        on_delete=models.PROTECT,
        related_name="pagamentos",
        verbose_name="Parcela",
    )

    valor = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
        verbose_name="Valor pago",
    )

    forma_pagamento = models.CharField(
        max_length=16,
        choices=FormaPagamento.choices,
        verbose_name="Forma de pagamento",
    )

    origem = models.CharField(
        max_length=12,
        choices=Origem.choices,
        verbose_name="Origem do pagamento",
    )

    unidade = models.ForeignKey(
        Unidade,
        on_delete=models.PROTECT,
        related_name="pagamentos_contas_pagar",
        null=True,
        blank=True,
        verbose_name="Unidade da operação",
    )

    data_pagamento = models.DateField(
        default=timezone.localdate,
        verbose_name="Data do pagamento",
    )

    referencia = models.CharField(
        max_length=150,
        blank=True,
        default="",
        verbose_name="Referência da operação",
    )

    observacoes = models.TextField(
        blank=True,
        default="",
        verbose_name="Observações",
    )

    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="pagamentos_contas_pagar_registrados",
        verbose_name="Responsável pelo registro",
    )

    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "pagamentos_pagar"
        verbose_name = "Pagamento de conta a pagar"
        verbose_name_plural = "Pagamentos de contas a pagar"
        ordering = ["-data_pagamento", "-id"]

    def clean(self):
        super().clean()
        erros = {}

        if self.parcela_id:
            if (
                self.parcela.status == ParcelaPagar.Status.CANCELADA
                or self.parcela.conta.status == ContaPagar.Status.CANCELADA
            ):
                erros["parcela"] = (
                    "Não é permitido pagar uma parcela ou conta cancelada."
                )

            if self.valor is not None:
                pagos = (
                    self.parcela.pagamentos.aggregate(total=Sum("valor"))["total"]
                    or ZERO
                )
                estornados = EstornoPagamentoPagar.objects.filter(
                    pagamento__parcela=self.parcela
                ).aggregate(total=Sum("valor"))["total"] or ZERO

                if pagos - estornados + self.valor > self.parcela.valor:
                    erros["valor"] = (
                        "O pagamento ultrapassa o saldo devedor da parcela."
                    )

        if (
            self.origem == self.Origem.PRESENCIAL
            and not self.unidade_id
        ):
            erros["unidade"] = (
                "Informe a unidade da operação presencial."
            )

        if (
            self.origem == self.Origem.PRESENCIAL
            and self.forma_pagamento == self.FormaPagamento.TRANSFERENCIA
        ):
            erros["forma_pagamento"] = (
                "Transferência bancária deve ser registrada como operação externa."
            )

        if self.unidade_id and not self.unidade.ativo:
            erros["unidade"] = "A unidade informada está inativa."

        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError(
                "Pagamentos registrados não podem ser alterados."
            )
        if not getattr(self, "_criado_por_servico", False):
            raise ValidationError(
                "O pagamento deve ser registrado pelo serviço autorizado."
            )
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Pagamentos registrados não podem ser excluídos.")

    def __str__(self):
        return f"Pagamento #{self.pk} - Parcela #{self.parcela_id}"


class EstornoPagamentoPagar(models.Model):

    class OrigemDevolucao(models.TextChoices):
        PRESENCIAL = "PRESENCIAL", "Presencial"
        EXTERNO = "EXTERNO", "Externo"

    objects = GerenciadorEscritaControlada()

    pagamento = models.ForeignKey(
        PagamentoPagar,
        on_delete=models.PROTECT,
        related_name="estornos",
        verbose_name="Pagamento original",
    )

    valor = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
        verbose_name="Valor estornado",
    )

    motivo = models.TextField(verbose_name="Motivo do estorno")

    origem_devolucao = models.CharField(
        max_length=12,
        choices=OrigemDevolucao.choices,
        verbose_name="Canal da devolução",
    )

    forma_devolucao = models.CharField(
        max_length=16,
        choices=PagamentoPagar.FormaPagamento.choices,
        verbose_name="Forma da devolução",
    )

    unidade = models.ForeignKey(
        Unidade,
        on_delete=models.PROTECT,
        related_name="estornos_contas_pagar",
        null=True,
        blank=True,
        verbose_name="Unidade da devolução",
    )

    data_estorno = models.DateField(
        default=timezone.localdate,
        verbose_name="Data da devolução",
    )

    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="estornos_contas_pagar_registrados",
        verbose_name="Responsável pelo estorno",
    )

    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "estornos_pagamentos_pagar"
        verbose_name = "Estorno de pagamento a fornecedor"
        verbose_name_plural = "Estornos de pagamentos a fornecedores"
        ordering = ["-data_estorno", "-id"]

    def clean(self):
        super().clean()
        erros = {}

        if not (self.motivo or "").strip():
            erros["motivo"] = "O motivo do estorno é obrigatório."

        if self.pagamento_id and self.valor is not None:
            total_estornado = (
                self.pagamento.estornos.aggregate(total=Sum("valor"))["total"]
                or ZERO
            )
            if total_estornado + self.valor > self.pagamento.valor:
                erros["valor"] = (
                    "O estorno ultrapassa o saldo disponível do pagamento."
                )

        if (
            self.origem_devolucao == self.OrigemDevolucao.PRESENCIAL
            and not self.unidade_id
        ):
            erros["unidade"] = (
                "Informe a unidade da devolução presencial."
            )

        if (
            self.origem_devolucao == self.OrigemDevolucao.PRESENCIAL
            and self.forma_devolucao == PagamentoPagar.FormaPagamento.TRANSFERENCIA
        ):
            erros["forma_devolucao"] = (
                "Transferência bancária deve ser registrada como devolução externa."
            )

        if self.unidade_id and not self.unidade.ativo:
            erros["unidade"] = "A unidade informada está inativa."

        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError(
                "Estornos registrados não podem ser alterados."
            )
        if not getattr(self, "_criado_por_servico", False):
            raise ValidationError(
                "O estorno deve ser registrado pelo serviço autorizado."
            )
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Estornos registrados não podem ser excluídos.")

    def __str__(self):
        return f"Estorno #{self.pk} - Pagamento #{self.pagamento_id}"



class RegistroFinanceiroExternoPagar(models.Model):

    objects = GerenciadorEscritaControlada()

    pagamento = models.OneToOneField(
        PagamentoPagar,
        on_delete=models.PROTECT,
        related_name="registro_externo",
        verbose_name="Pagamento relacionado",
    )

    valor = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
        verbose_name="Valor da operação",
    )

    forma_pagamento = models.CharField(
        max_length=16,
        choices=PagamentoPagar.FormaPagamento.choices,
        verbose_name="Forma de pagamento",
    )

    data_operacao = models.DateField(
        default=timezone.localdate,
        verbose_name="Data da operação",
    )

    referencia = models.CharField(
        max_length=150,
        blank=True,
        default="",
        verbose_name="Referência externa",
    )

    observacoes = models.TextField(
        blank=True,
        default="",
        verbose_name="Observações",
    )

    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="registros_externos_contas_pagar",
        verbose_name="Responsável pelo registro",
    )

    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "registros_externos_contas_pagar"
        verbose_name = "Registro financeiro externo de conta a pagar"
        verbose_name_plural = "Registros financeiros externos de contas a pagar"
        ordering = ["-data_operacao", "-id"]

    def clean(self):
        super().clean()
        erros = {}

        if self.pagamento_id:
            if self.pagamento.origem != PagamentoPagar.Origem.EXTERNO:
                erros["pagamento"] = (
                    "O registro externo exige um pagamento de origem externa."
                )
            if self.valor is not None and self.valor != self.pagamento.valor:
                erros["valor"] = (
                    "O valor deve corresponder ao pagamento registrado."
                )
            if (
                self.forma_pagamento
                and self.forma_pagamento != self.pagamento.forma_pagamento
            ):
                erros["forma_pagamento"] = (
                    "A forma deve corresponder ao pagamento registrado."
                )

        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError(
                "Registros financeiros externos não podem ser alterados."
            )
        if not getattr(self, "_criado_por_servico", False):
            raise ValidationError(
                "O registro externo deve ser criado pelo serviço autorizado."
            )
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Registros financeiros externos não podem ser excluídos."
        )

    def __str__(self):
        return f"Registro externo do pagamento #{self.pagamento_id}"


class RegistroEstornoExternoPagar(models.Model):

    objects = GerenciadorEscritaControlada()

    estorno = models.OneToOneField(
        EstornoPagamentoPagar,
        on_delete=models.PROTECT,
        related_name="registro_externo",
        verbose_name="Estorno relacionado",
    )

    valor = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
        verbose_name="Valor da devolução",
    )

    forma_devolucao = models.CharField(
        max_length=16,
        choices=PagamentoPagar.FormaPagamento.choices,
        verbose_name="Forma da devolução",
    )

    data_operacao = models.DateField(
        default=timezone.localdate,
        verbose_name="Data da operação",
    )

    referencia = models.CharField(
        max_length=150,
        blank=True,
        default="",
        verbose_name="Referência externa",
    )

    observacoes = models.TextField(
        blank=True,
        default="",
        verbose_name="Observações",
    )

    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="registros_externos_estornos_contas_pagar",
        verbose_name="Responsável pelo registro",
    )

    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "registros_externos_estornos_contas_pagar"
        verbose_name = "Registro externo de devolução de conta a pagar"
        verbose_name_plural = "Registros externos de devoluções de contas a pagar"
        ordering = ["-data_operacao", "-id"]

    def clean(self):
        super().clean()
        erros = {}

        if self.estorno_id:
            if (
                self.estorno.origem_devolucao
                != EstornoPagamentoPagar.OrigemDevolucao.EXTERNO
            ):
                erros["estorno"] = (
                    "O registro externo exige uma devolução de origem externa."
                )
            if self.valor is not None and self.valor != self.estorno.valor:
                erros["valor"] = (
                    "O valor deve corresponder ao estorno registrado."
                )
            if (
                self.forma_devolucao
                and self.forma_devolucao != self.estorno.forma_devolucao
            ):
                erros["forma_devolucao"] = (
                    "A forma deve corresponder à devolução registrada."
                )

        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError(
                "Registros externos de estorno não podem ser alterados."
            )
        if not getattr(self, "_criado_por_servico", False):
            raise ValidationError(
                "O registro externo deve ser criado pelo serviço autorizado."
            )
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Registros externos de estorno não podem ser excluídos."
        )

    def __str__(self):
        return f"Registro externo do estorno #{self.estorno_id}"


class HistoricoContaPagar(models.Model):

    class TipoEvento(models.TextChoices):
        CONTA_CRIADA = "CONTA_CRIADA", "Conta a pagar criada"
        CONTA_CANCELADA = "CONTA_CANCELADA", "Conta a pagar cancelada"
        PAGAMENTO_REGISTRADO = "PAGAMENTO_REGISTRADO", "Pagamento registrado"
        PAGAMENTO_ESTORNADO = "PAGAMENTO_ESTORNADO", "Pagamento estornado"
        PARCELAS_REGULARIZADAS = (
            "PARCELAS_REGULARIZADAS",
            "Parcelas regularizadas historicamente",
        )

    objects = GerenciadorEscritaControlada()

    conta = models.ForeignKey(
        ContaPagar,
        on_delete=models.PROTECT,
        related_name="historico",
        verbose_name="Conta a pagar relacionada",
    )

    tipo_evento = models.CharField(
        max_length=24,
        choices=TipoEvento.choices,
        verbose_name="Tipo de evento",
    )

    descricao = models.TextField(verbose_name="Descrição do evento")

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="historico_contas_pagar",
        verbose_name="Usuário responsável",
    )

    motivo = models.TextField(
        blank=True,
        default="",
        verbose_name="Motivo",
    )

    dados = models.JSONField(
        default=dict,
        blank=True,
        verbose_name="Dados adicionais",
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Data do evento",
    )

    class Meta:
        db_table = "historico_contas_pagar"
        verbose_name = "Histórico de conta a pagar"
        verbose_name_plural = "Históricos de contas a pagar"
        ordering = ["-criado_em", "-id"]

    def clean(self):
        super().clean()

        if (
            self.tipo_evento in (
                self.TipoEvento.CONTA_CANCELADA,
                self.TipoEvento.PARCELAS_REGULARIZADAS,
            )
            and not (self.motivo or "").strip()
        ):
            raise ValidationError({
                "motivo": "A justificativa deste evento é obrigatória."
            })

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError(
                "Eventos do histórico de contas a pagar "
                "não podem ser alterados."
            )

        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Eventos do histórico de contas a pagar "
            "não podem ser excluídos."
        )

    def __str__(self):
        return (
            f"Conta a pagar {self.conta_id} - "
            f"{self.get_tipo_evento_display()}"
        )
