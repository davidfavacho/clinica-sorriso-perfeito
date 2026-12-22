from django.conf import settings
from django.db import models
from django.db.models import Q


class Notificacao(models.Model):

    class Tipo(models.TextChoices):
        AGENDAMENTO = "AGENDAMENTO", "Novo agendamento"
        CANCELAMENTO = "CANCELAMENTO", "Consulta cancelada"
        PAGAMENTO = "PAGAMENTO", "Pagamento registrado"
        DESPESA = "DESPESA", "Despesa próxima do vencimento"

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notificacoes",
        verbose_name="Destinatário",
    )

    tipo = models.CharField(
        max_length=20,
        choices=Tipo.choices,
        verbose_name="Tipo de notificação",
    )

    titulo = models.CharField(
        max_length=160,
        verbose_name="Título",
    )

    mensagem = models.CharField(
        max_length=500,
        verbose_name="Mensagem",
    )

    referencia_tipo = models.CharField(
        max_length=50,
        blank=True,
        default="",
        verbose_name="Tipo do registro relacionado",
    )

    referencia_id = models.PositiveBigIntegerField(
        null=True,
        blank=True,
        verbose_name="Identificador do registro relacionado",
    )

    chave_unica = models.CharField(
        max_length=180,
        blank=True,
        default="",
        verbose_name="Chave de idempotência",
    )

    lida = models.BooleanField(
        default=False,
        verbose_name="Lida",
    )

    lida_em = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Data da leitura",
    )

    criada_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Data de criação",
    )

    class Meta:
        db_table = "notificacoes"
        verbose_name = "Notificação"
        verbose_name_plural = "Notificações"
        ordering = ["-criada_em", "-id"]
        indexes = [
            models.Index(
                fields=["usuario", "lida", "-criada_em"],
                name="notificacao_usuario_lida_idx",
            ),
            models.Index(
                fields=["usuario", "-criada_em"],
                name="notificacao_usuario_data_idx",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["usuario", "chave_unica"],
                condition=~Q(chave_unica=""),
                name="notificacao_usuario_chave_uniq",
            ),
        ]

    def __str__(self):
        return f"{self.get_tipo_display()} - {self.usuario}"
