from contextlib import contextmanager
from contextvars import ContextVar

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


_gravacao_configuracao_permitida = ContextVar(
    "gravacao_configuracao_permitida",
    default=False,
)

_gravacao_historico_permitida = ContextVar(
    "gravacao_historico_permitida",
    default=False,
)


@contextmanager
def _permitir_gravacao_configuracao():
    token = _gravacao_configuracao_permitida.set(True)
    try:
        yield
    finally:
        _gravacao_configuracao_permitida.reset(token)


@contextmanager
def _permitir_gravacao_historico():
    token = _gravacao_historico_permitida.set(True)
    try:
        yield
    finally:
        _gravacao_historico_permitida.reset(token)


class ConfiguracaoQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError(
            "Configurações devem ser alteradas pelos serviços autorizados."
        )

    def bulk_update(self, objs, fields, *args, **kwargs):
        raise ValidationError(
            "Configurações não podem ser alteradas em lote."
        )

    def bulk_create(self, objs, *args, **kwargs):
        raise ValidationError(
            "Configurações devem ser criadas pelos serviços autorizados."
        )

    def delete(self):
        raise ValidationError(
            "A configuração principal não pode ser excluída."
        )


class ConfiguracaoClinica(models.Model):
    """
    Registro único das configurações oficiais da clínica.

    Os dados são organizados por seção em JSON.
    Toda alteração deve passar pelos serviços autorizados.
    """

    chave = models.CharField(
        max_length=30,
        unique=True,
        default="principal",
        editable=False,
        verbose_name="Identificador da configuração",
    )

    dados = models.JSONField(
        default=dict,
        verbose_name="Configurações da clínica",
    )

    revisao = models.PositiveIntegerField(
        default=1,
        verbose_name="Número da revisão",
    )

    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="configuracoes_clinica_criadas",
        verbose_name="Criado por",
    )

    atualizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="configuracoes_clinica_atualizadas",
        verbose_name="Atualizado por",
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Criado em",
    )

    atualizado_em = models.DateTimeField(
        auto_now=True,
        verbose_name="Atualizado em",
    )

    objects = ConfiguracaoQuerySet.as_manager()

    class Meta:
        db_table = "configuracoes_clinica"
        verbose_name = "Configuração da clínica"
        verbose_name_plural = "Configurações da clínica"
        permissions = [
            (
                "visualizar_configuracoes_clinica",
                "Pode visualizar as configurações da clínica",
            ),
            (
                "alterar_configuracoes_clinica",
                "Pode alterar as configurações da clínica",
            ),
            (
                "restaurar_configuracoes_clinica",
                "Pode restaurar configurações anteriores",
            ),
        ]

    def clean(self):
        super().clean()

        if self.chave != "principal":
            raise ValidationError({
                "chave": "O identificador da configuração deve ser principal."
            })

        if not isinstance(self.dados, dict):
            raise ValidationError({
                "dados": "As configurações devem ser um objeto JSON."
            })

        if self.revisao < 1:
            raise ValidationError({
                "revisao": "A revisão deve ser maior que zero."
            })

    def save(self, *args, **kwargs):
        if not _gravacao_configuracao_permitida.get():
            raise ValidationError(
                "A configuração deve ser gravada pelos serviços autorizados."
            )

        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "A configuração principal não pode ser excluída."
        )

    def __str__(self):
        return "Configurações da Clínica Sorriso Perfeito"


class HistoricoConfiguracaoQuerySet(models.QuerySet):
    """Histórico append-only: bloqueia alterações e exclusões em lote."""

    def update(self, **kwargs):
        raise ValidationError(
            "Registros do histórico não podem ser alterados."
        )

    def delete(self):
        raise ValidationError(
            "Registros do histórico não podem ser excluídos."
        )

    def bulk_update(self, objs, fields, *args, **kwargs):
        raise ValidationError(
            "Registros do histórico não podem ser alterados em lote."
        )

    def bulk_create(self, objs, *args, **kwargs):
        raise ValidationError(
            "O histórico deve ser registrado individualmente pelos serviços."
        )


class HistoricoConfiguracaoClinica(models.Model):
    """Auditoria imutável das alterações nas configurações da clínica."""

    class TipoEvento(models.TextChoices):
        CRIACAO = "CRIACAO", "Criação"
        ALTERACAO = "ALTERACAO", "Alteração"
        RESTAURACAO = "RESTAURACAO", "Restauração de versão anterior"

    configuracao = models.ForeignKey(
        ConfiguracaoClinica,
        on_delete=models.PROTECT,
        related_name="historico",
        verbose_name="Configuração",
    )

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="historico_configuracoes_clinica",
        verbose_name="Responsável pela operação",
    )

    tipo_evento = models.CharField(
        max_length=20,
        choices=TipoEvento.choices,
        verbose_name="Tipo de evento",
    )

    motivo = models.CharField(
        max_length=500,
        blank=True,
        default="",
        verbose_name="Motivo da operação",
    )

    revisao_anterior = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name="Revisão anterior",
    )

    revisao_nova = models.PositiveIntegerField(
        verbose_name="Nova revisão",
    )

    campos_alterados = models.JSONField(
        default=list,
        verbose_name="Campos alterados",
    )

    dados_anteriores = models.JSONField(
        null=True,
        blank=True,
        verbose_name="Configuração anterior",
    )

    dados_novos = models.JSONField(
        default=dict,
        verbose_name="Configuração resultante",
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Data do evento",
    )

    objects = HistoricoConfiguracaoQuerySet.as_manager()

    class Meta:
        db_table = "historico_configuracoes_clinica"
        verbose_name = "Histórico de configuração da clínica"
        verbose_name_plural = "Históricos de configurações da clínica"
        ordering = ["-criado_em", "-id"]
        permissions = [
            (
                "visualizar_historico_configuracoes_clinica",
                "Pode visualizar o histórico das configurações da clínica",
            ),
        ]

    def clean(self):
        super().clean()

        if not isinstance(self.campos_alterados, list):
            raise ValidationError({
                "campos_alterados": "Informe uma lista de campos alterados."
            })

        if self.dados_anteriores is not None:
            if not isinstance(self.dados_anteriores, dict):
                raise ValidationError({
                    "dados_anteriores": "Os dados anteriores devem ser um objeto JSON."
                })

        if not isinstance(self.dados_novos, dict):
            raise ValidationError({
                "dados_novos": "Os dados novos devem ser um objeto JSON."
            })

        if self.revisao_nova < 1:
            raise ValidationError({
                "revisao_nova": "A nova revisão deve ser maior que zero."
            })

        if self.tipo_evento == self.TipoEvento.CRIACAO:
            if self.revisao_anterior is not None:
                raise ValidationError(
                    "A criação não deve possuir revisão anterior."
                )
        elif self.revisao_anterior is None:
            raise ValidationError(
                "Informe a revisão anterior para esta operação."
            )

        if self.revisao_anterior is not None:
            if self.revisao_nova <= self.revisao_anterior:
                raise ValidationError(
                    "A nova revisão deve ser maior que a anterior."
                )

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError(
                "Registros do histórico não podem ser alterados."
            )

        if not _gravacao_historico_permitida.get():
            raise ValidationError(
                "O histórico deve ser registrado pelos serviços autorizados."
            )

        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Registros do histórico não podem ser excluídos."
        )

    def __str__(self):
        return (
            f"Configuração clínica - "
            f"{self.get_tipo_evento_display()} - {self.criado_em}"
        )
