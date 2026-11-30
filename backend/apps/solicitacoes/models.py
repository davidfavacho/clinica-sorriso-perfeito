from django.db import models


class SolicitacaoAgendamento(models.Model):

    STATUS_CHOICES = [
        ("PENDENTE", "Pendente"),
        ("EM_CONTATO", "Em contato"),
        ("CONFIRMADA", "Confirmada"),
        ("RECUSADA", "Recusada"),
    ]

    nome_completo = models.CharField(max_length=150, verbose_name="Nome completo")
    email = models.EmailField(verbose_name="E-mail")
    telefone = models.CharField(max_length=20, verbose_name="Telefone")
    tratamento = models.CharField(max_length=100, verbose_name="Tratamento desejado")
    data_desejada = models.DateField(verbose_name="Data desejada")
    horario_desejado = models.TimeField(verbose_name="Horário desejado")
    observacoes = models.TextField(blank=True, verbose_name="Observações")
    consentimento = models.BooleanField(default=False, verbose_name="Consentimento de privacidade")
    consulta = models.OneToOneField(
        "agenda.Consulta",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="solicitacao_origem",
        verbose_name="Consulta gerada",
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="PENDENTE",
        verbose_name="Status",
    )
    criado_em = models.DateTimeField(auto_now_add=True, verbose_name="Criado em")
    atualizado_em = models.DateTimeField(auto_now=True, verbose_name="Atualizado em")

    class Meta:
        db_table = "solicitacoes_agendamento"
        verbose_name = "Solicitação de agendamento"
        verbose_name_plural = "Solicitações de agendamento"
        ordering = ["-criado_em"]
        indexes = [
            models.Index(fields=["status", "data_desejada"], name="solic_status_data_idx"),
        ]

    def __str__(self):
        return f"{self.nome_completo} - {self.data_desejada} ({self.get_status_display()})"
