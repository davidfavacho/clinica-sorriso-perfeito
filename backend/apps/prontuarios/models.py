
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.pacientes.models import Paciente
from apps.profissionais.models import Profissional
from apps.agenda.models import Consulta


class Prontuario(models.Model):

    paciente = models.OneToOneField(
        Paciente,
        on_delete=models.PROTECT,
        related_name="prontuario",
        verbose_name="Paciente"
    )

    anamnese = models.TextField(
        blank=True,
        verbose_name="Anamnese"
    )

    historico_medico = models.TextField(
        blank=True,
        verbose_name="Histórico médico"
    )

    alergias = models.TextField(
        blank=True,
        verbose_name="Alergias"
    )

    medicamentos_em_uso = models.TextField(
        blank=True,
        verbose_name="Medicamentos em uso"
    )

    observacoes_clinicas = models.TextField(
        blank=True,
        verbose_name="Observações clínicas"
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
        db_table = "prontuarios"
        verbose_name = "Prontuário"
        verbose_name_plural = "Prontuários"

    def __str__(self):
        return f"Prontuário - {self.paciente.nome_completo}"


class EvolucaoClinica(models.Model):

    prontuario = models.ForeignKey(
        Prontuario,
        on_delete=models.PROTECT,
        related_name="evolucoes",
        verbose_name="Prontuário"
    )

    consulta = models.ForeignKey(
        Consulta,
        on_delete=models.PROTECT,
        related_name="evolucoes_clinicas",
        blank=True,
        null=True,
        verbose_name="Consulta relacionada"
    )

    profissional = models.ForeignKey(
        Profissional,
        on_delete=models.PROTECT,
        related_name="evolucoes_clinicas",
        verbose_name="Profissional responsável"
    )

    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="evolucoes_clinicas_registradas",
        blank=True,
        null=True,
        verbose_name="Registrado por"
    )

    data_registro = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Data do registro"
    )

    queixa_principal = models.TextField(
        blank=True,
        verbose_name="Queixa principal"
    )

    diagnostico = models.TextField(
        blank=True,
        verbose_name="Diagnóstico"
    )

    procedimento_realizado = models.TextField(
        blank=True,
        verbose_name="Procedimento realizado"
    )

    evolucao = models.TextField(
        verbose_name="Evolução clínica"
    )

    prescricao_orientacoes = models.TextField(
        blank=True,
        verbose_name="Prescrição e orientações"
    )

    observacoes = models.TextField(
        blank=True,
        verbose_name="Observações"
    )

    class Meta:
        db_table = "evolucoes_clinicas"
        verbose_name = "Evolução clínica"
        verbose_name_plural = "Evoluções clínicas"
        ordering = ["-data_registro"]

    def clean(self):
        super().clean()

        erros = {}

        if self.consulta_id and self.prontuario_id:
            if self.consulta.paciente_id != self.prontuario.paciente_id:
                erros["consulta"] = (
                    "A consulta deve pertencer ao mesmo paciente "
                    "do prontuário."
                )

        if self.consulta_id and self.profissional_id:
            if self.consulta.profissional_id != self.profissional_id:
                erros["profissional"] = (
                    "O profissional deve ser o mesmo vinculado "
                    "à consulta."
                )

        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"Evolução de {self.prontuario.paciente.nome_completo} "
            f"- {self.data_registro:%d/%m/%Y}"
        )
