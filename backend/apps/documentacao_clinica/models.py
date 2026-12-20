from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class ArquivoClinico(models.Model):

    class Categoria(models.TextChoices):
        FOTO_ANTES = "FOTO_ANTES", "Foto - Antes"
        FOTO_DURANTE = "FOTO_DURANTE", "Foto - Durante"
        FOTO_DEPOIS = "FOTO_DEPOIS", "Foto - Depois"
        RADIOGRAFIA = "RADIOGRAFIA", "Radiografia"
        PANORAMICA = "PANORAMICA", "Radiografia panorâmica"
        TOMOGRAFIA = "TOMOGRAFIA", "Tomografia"
        DOCUMENTO = "DOCUMENTO", "Documento / Laudo"
        OUTRO = "OUTRO", "Outro"

    class Status(models.TextChoices):
        PENDENTE = "PENDENTE", "Pendente"
        ATIVO = "ATIVO", "Ativo"
        QUARENTENA = "QUARENTENA", "Em quarentena"
        EXCLUIDO = "EXCLUIDO", "Excluído"

    prontuario = models.ForeignKey(
        "prontuarios.Prontuario",
        on_delete=models.PROTECT,
        related_name="arquivos_clinicos",
        verbose_name="Prontuário",
    )

    evolucao = models.ForeignKey(
        "prontuarios.EvolucaoClinica",
        on_delete=models.PROTECT,
        related_name="arquivos_clinicos",
        blank=True,
        null=True,
        verbose_name="Evolução clínica relacionada",
    )

    consulta = models.ForeignKey(
        "agenda.Consulta",
        on_delete=models.PROTECT,
        related_name="arquivos_clinicos",
        blank=True,
        null=True,
        verbose_name="Consulta relacionada",
    )

    profissional = models.ForeignKey(
        "profissionais.Profissional",
        on_delete=models.PROTECT,
        related_name="arquivos_clinicos",
        verbose_name="Profissional responsável",
    )

    enviado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="arquivos_clinicos_enviados",
        verbose_name="Usuário responsável pelo envio",
    )

    categoria = models.CharField(
        max_length=20,
        choices=Categoria.choices,
        verbose_name="Categoria",
    )

    data_documento = models.DateField(
        default=timezone.localdate,
        verbose_name="Data do documento",
    )

    dente_regiao = models.CharField(
        max_length=30,
        blank=True,
        default="",
        verbose_name="Dente ou região",
    )

    descricao = models.TextField(
        blank=True,
        default="",
        verbose_name="Descrição clínica",
    )

    nome_original = models.CharField(
        max_length=255,
        verbose_name="Nome original do arquivo",
    )

    storage_key = models.CharField(
        max_length=500,
        blank=True,
        default="",
        verbose_name="Chave do armazenamento externo",
    )

    mime_type = models.CharField(
        max_length=100,
        blank=True,
        default="",
        verbose_name="Tipo MIME",
    )

    tamanho_bytes = models.PositiveBigIntegerField(
        default=0,
        verbose_name="Tamanho em bytes",
    )

    checksum_sha256 = models.CharField(
        max_length=64,
        blank=True,
        default="",
        verbose_name="Checksum SHA-256",
    )

    status = models.CharField(
        max_length=15,
        choices=Status.choices,
        default=Status.PENDENTE,
        verbose_name="Situação",
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Enviado em",
    )

    atualizado_em = models.DateTimeField(
        auto_now=True,
        verbose_name="Atualizado em",
    )

    excluido_em = models.DateTimeField(
        blank=True,
        null=True,
        verbose_name="Excluído em",
    )

    excluido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="arquivos_clinicos_excluidos",
        blank=True,
        null=True,
        verbose_name="Usuário responsável pela exclusão",
    )

    class Meta:
        db_table = "arquivos_clinicos"
        verbose_name = "Arquivo clínico"
        verbose_name_plural = "Arquivos clínicos"
        ordering = ["-data_documento", "-criado_em"]
        permissions = [
            (
                "visualizar_historico_arquivoclinico",
                "Pode visualizar o histórico de arquivos clínicos",
            ),
            (
                "excluir_arquivoclinico",
                "Pode excluir logicamente arquivos clínicos",
            ),
            (
                "restaurar_arquivoclinico",
                "Pode restaurar arquivos clínicos excluídos",
            ),
        ]

    def clean(self):
        super().clean()

        erros = {}

        if self.evolucao_id and self.prontuario_id:
            if self.evolucao.prontuario_id != self.prontuario_id:
                erros["evolucao"] = (
                    "A evolução deve pertencer ao mesmo prontuário."
                )

        if self.consulta_id and self.prontuario_id:
            if self.consulta.paciente_id != self.prontuario.paciente_id:
                erros["consulta"] = (
                    "A consulta deve pertencer ao mesmo paciente."
                )

        if self.consulta_id and self.profissional_id:
            if self.consulta.profissional_id != self.profissional_id:
                erros["profissional"] = (
                    "O profissional deve ser o responsável pela consulta."
                )

        if self.evolucao_id and self.profissional_id:
            if self.evolucao.profissional_id != self.profissional_id:
                erros["profissional"] = (
                    "O profissional deve ser o responsável pela evolução."
                )

        if (
            self.evolucao_id
            and self.consulta_id
            and self.evolucao.consulta_id
            and self.evolucao.consulta_id != self.consulta_id
        ):
            erros["consulta"] = (
                "A consulta deve corresponder à evolução relacionada."
            )

        if self.tamanho_bytes < 0:
            erros["tamanho_bytes"] = "O tamanho do arquivo é inválido."

        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.get_categoria_display()} - "
            f"{self.prontuario.paciente.nome_completo}"
        )

class HistoricoArquivoClinico(models.Model):

    class TipoEvento(models.TextChoices):
        CADASTRO = "CADASTRO", "Cadastro"
        ATIVACAO = "ATIVACAO", "Ativação"
        ALTERACAO = "ALTERACAO", "Alteração"
        QUARENTENA = "QUARENTENA", "Entrada em quarentena"
        EXCLUSAO = "EXCLUSAO", "Exclusão lógica"
        RESTAURACAO = "RESTAURACAO", "Restauração"
        VISUALIZACAO = "VISUALIZACAO", "Visualização"
        DOWNLOAD = "DOWNLOAD", "Download"

    arquivo = models.ForeignKey(
        ArquivoClinico,
        on_delete=models.PROTECT,
        related_name="historico",
        verbose_name="Arquivo clínico",
    )

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="historicos_arquivos_clinicos",
        verbose_name="Usuário responsável",
    )

    tipo_evento = models.CharField(
        max_length=20,
        choices=TipoEvento.choices,
        verbose_name="Tipo de evento",
    )

    descricao = models.TextField(
        verbose_name="Descrição do evento",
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
        db_table = "historico_arquivos_clinicos"
        verbose_name = "Histórico de arquivo clínico"
        verbose_name_plural = "Históricos de arquivos clínicos"
        ordering = ["-criado_em", "-id"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError(
                "Eventos do histórico clínico não podem ser alterados."
            )

        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Eventos do histórico clínico não podem ser excluídos."
        )

    def __str__(self):
        return (
            f"{self.get_tipo_evento_display()} "
            f"- Arquivo {self.arquivo_id}"
        )
