
from django.conf import settings
from django.db import models
from django.core.exceptions import ValidationError

from apps.pacientes.models import Paciente
from apps.profissionais.models import Profissional


class Consulta(models.Model):

    STATUS_CHOICES = [
        ("AGENDADA", "Agendada"),
        ("CONFIRMADA", "Confirmada"),
        ("EM_ANDAMENTO", "Em andamento"),
        ("CONCLUIDA", "Concluída"),
        ("CANCELADA", "Cancelada"),
        ("FALTOU", "Paciente faltou"),
    ]

    paciente = models.ForeignKey(
        Paciente,
        on_delete=models.PROTECT,
        related_name="consultas",
        verbose_name="Paciente",
    )

    profissional = models.ForeignKey(
        Profissional,
        on_delete=models.PROTECT,
        related_name="consultas",
        verbose_name="Profissional",
    )

    data = models.DateField(
        verbose_name="Data da consulta",
    )

    horario_inicio = models.TimeField(
        verbose_name="Horário de início",
    )

    horario_fim = models.TimeField(
        verbose_name="Horário de término",
    )

    procedimento = models.CharField(
        max_length=150,
        verbose_name="Procedimento",
    )

    observacoes = models.TextField(
        blank=True,
        null=True,
        verbose_name="Observações",
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="AGENDADA",
        verbose_name="Status",
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Criado em",
    )

    atualizado_em = models.DateTimeField(
        auto_now=True,
        verbose_name="Atualizado em",
    )

    class Meta:
        db_table = "consultas"
        verbose_name = "Consulta"
        verbose_name_plural = "Consultas"
        ordering = ["data", "horario_inicio"]

    def clean(self):
        super().clean()

        if self.horario_fim <= self.horario_inicio:
            raise ValidationError({
                "horario_fim": (
                    "O horário de término deve ser posterior ao início."
                )
            })

    def __str__(self):
        return (
            f"{self.paciente.nome_completo} - "
            f"{self.data} às {self.horario_inicio}"
        )



class CancelamentoConsulta(models.Model):

    consulta = models.OneToOneField(
        Consulta,
        on_delete=models.PROTECT,
        related_name="cancelamento",
        verbose_name="Consulta",
    )

    responsavel = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="cancelamentos_consultas",
        verbose_name="Responsável pelo cancelamento",
    )

    motivo = models.TextField(
        verbose_name="Motivo do cancelamento",
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Data do cancelamento",
    )

    class Meta:
        db_table = "cancelamentos_consultas"
        verbose_name = "Cancelamento de consulta"
        verbose_name_plural = "Cancelamentos de consultas"
        ordering = ["-criado_em"]

    def __str__(self):
        return f"Cancelamento da consulta #{self.consulta_id}"


class HistoricoConsulta(models.Model):

    ACOES = [
        ("CRIACAO", "Criação"),
        ("ALTERACAO", "Alteração"),
    ]

    consulta = models.ForeignKey(
        Consulta,
        on_delete=models.PROTECT,
        related_name="historico",
        verbose_name="Consulta",
    )

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="historico_consultas",
        verbose_name="Usuário responsável",
    )

    acao = models.CharField(
        max_length=20,
        choices=ACOES,
        verbose_name="Ação realizada",
    )

    campos_alterados = models.JSONField(
        default=list,
        verbose_name="Campos alterados",
    )

    valores_anteriores = models.JSONField(
        default=dict,
        verbose_name="Valores anteriores",
    )

    valores_novos = models.JSONField(
        default=dict,
        verbose_name="Novos valores",
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Data do registro",
    )

    class Meta:
        db_table = "historico_consultas"
        verbose_name = "Histórico de consulta"
        verbose_name_plural = "Históricos de consultas"
        ordering = ["-criado_em"]

    def __str__(self):
        return f"{self.acao} - Consulta #{self.consulta_id}"
