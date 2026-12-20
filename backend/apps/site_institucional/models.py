from contextlib import contextmanager
from contextvars import ContextVar
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


_gravacao_conteudo_permitida = ContextVar(
    "gravacao_conteudo_permitida", default=False
)


@contextmanager
def _permitir_gravacao_conteudo():
    token = _gravacao_conteudo_permitida.set(True)
    try:
        yield
    finally:
        _gravacao_conteudo_permitida.reset(token)


class ConteudoQuerySet(models.QuerySet):
    """
    Impede operações em lote que contornem as regras dos conteúdos.

    Alterações devem passar pelos serviços e pelo save() individual.
    """

    def update(self, **kwargs):
        raise ValidationError(
            "Conteúdos institucionais não podem ser alterados em lote. "
            "Utilize os serviços de gerenciamento."
        )

    def bulk_update(self, objs, fields, *args, **kwargs):
        raise ValidationError(
            "Conteúdos institucionais não podem ser alterados em lote. "
            "Utilize os serviços de gerenciamento."
        )

    def bulk_create(self, objs, *args, **kwargs):
        raise ValidationError(
            "Conteúdos institucionais devem ser criados pelos serviços "
            "de gerenciamento."
        )

    def delete(self):
        raise ValidationError(
            "Conteúdos institucionais não podem ser excluídos. "
            "Utilize despublicação ou arquivamento."
        )


class ConteudoInstitucional(models.Model):
    """
    Identidade e estado atual de um conteúdo administrável do site.

    O conteúdo publicado aponta para uma versão específica.
    Alterações posteriores devem gerar novas versões em rascunho.
    """

    class Tipo(models.TextChoices):
        HOME = "HOME", "Página inicial"
        SOBRE = "SOBRE", "Sobre"
        CONTATO = "CONTATO", "Contato"
        FAQ = "FAQ", "Perguntas frequentes"
        DEPOIMENTO = "DEPOIMENTO", "Depoimento"
        TRATAMENTO = "TRATAMENTO", "Tratamento"
        EQUIPE = "EQUIPE", "Equipe"
        CABECALHO = "CABECALHO", "Cabeçalho"
        RODAPE = "RODAPE", "Rodapé"

    class Status(models.TextChoices):
        RASCUNHO = "RASCUNHO", "Rascunho"
        PUBLICADO = "PUBLICADO", "Publicado"
        DESPUBLICADO = "DESPUBLICADO", "Despublicado"
        ARQUIVADO = "ARQUIVADO", "Arquivado"

    tipo = models.CharField(
        max_length=20,
        choices=Tipo.choices,
        verbose_name="Tipo de conteúdo",
    )

    chave = models.SlugField(
        max_length=120,
        unique=True,
        verbose_name="Identificador",
    )

    titulo = models.CharField(
        max_length=180,
        verbose_name="Título administrativo",
    )

    status = models.CharField(
        max_length=15,
        choices=Status.choices,
        default=Status.RASCUNHO,
        verbose_name="Situação",
    )

    versao_publicada = models.ForeignKey(
        "VersaoConteudoInstitucional",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        verbose_name="Versão atualmente publicada",
    )

    controle_versao = models.PositiveIntegerField(
        default=0,
        verbose_name="Controle de versão",
    )

    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="conteudos_institucionais_criados",
        verbose_name="Criado por",
    )

    atualizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="conteudos_institucionais_atualizados",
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

    publicado_em = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Publicado em",
    )

    arquivado_em = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Arquivado em",
    )

    objects = ConteudoQuerySet.as_manager()

    class Meta:
        db_table = "site_conteudos_institucionais"
        verbose_name = "Conteúdo institucional"
        verbose_name_plural = "Conteúdos institucionais"
        ordering = ["tipo", "titulo"]
        permissions = [
            (
                "publicar_conteudo",
                "Pode publicar e despublicar conteúdos institucionais",
            ),
            (
                "arquivar_conteudo",
                "Pode arquivar e restaurar conteúdos institucionais",
            ),
        ]

    def clean(self):
        super().clean()

        if self.status == self.Status.PUBLICADO and not self.versao_publicada_id:
            raise ValidationError({
                "versao_publicada": (
                    "Um conteúdo publicado precisa apontar para sua versão publicada."
                )
            })

        if self.versao_publicada_id:
            if not self.pk:
                raise ValidationError({
                    "versao_publicada": (
                        "Um novo conteúdo não pode apontar para uma versão de outro registro."
                    )
                })

            versao = self.versao_publicada

            if versao.conteudo_id != self.pk:
                raise ValidationError({
                    "versao_publicada": (
                        "A versão publicada deve pertencer a este conteúdo."
                    )
                })

            if versao.status != VersaoConteudoInstitucional.Status.PUBLICADA:
                raise ValidationError({
                    "versao_publicada": (
                        "A versão vinculada precisa estar publicada."
                    )
                })

    def save(self, *args, **kwargs):
        if not _gravacao_conteudo_permitida.get():
            raise ValidationError(
                "A gravação de conteúdos deve passar pelos serviços "
                "de gerenciamento."
            )
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Conteúdos institucionais não podem ser excluídos. "
            "Utilize despublicação ou arquivamento."
        )

    def __str__(self):
        return f"{self.get_tipo_display()} - {self.titulo}"


class VersaoQuerySet(models.QuerySet):
    """
    Impede alterações e exclusões em lote de versões pelo ORM.
    Alterações de situação passam pelo save() do modelo.
    """

    def update(self, **kwargs):
        raise ValidationError(
            "Versões não podem ser alteradas por atualização em lote."
        )

    def delete(self):
        raise ValidationError(
            "Versões históricas não podem ser excluídas."
        )

    def bulk_update(self, objs, fields, batch_size=None):
        raise ValidationError(
            "Versões não podem ser alteradas por atualização em lote."
        )

    def bulk_create(self, objs, **kwargs):
        raise ValidationError(
            "Versões devem ser criadas individualmente e como rascunho."
        )


class VersaoConteudoInstitucional(models.Model):
    """
    Uma versão completa e independente dos dados de um conteúdo.

    Os dados e a identidade de uma versão são imutáveis.
    Somente a situação e a data de publicação podem evoluir,
    conforme as transições permitidas.
    """

    class Status(models.TextChoices):
        RASCUNHO = "RASCUNHO", "Rascunho"
        PUBLICADA = "PUBLICADA", "Publicada"
        SUBSTITUIDA = "SUBSTITUIDA", "Substituída"

    conteudo = models.ForeignKey(
        ConteudoInstitucional,
        on_delete=models.PROTECT,
        related_name="versoes",
        verbose_name="Conteúdo",
    )

    numero = models.PositiveIntegerField(
        verbose_name="Número da versão",
    )

    dados = models.JSONField(
        default=dict,
        verbose_name="Dados completos da versão",
    )

    status = models.CharField(
        max_length=15,
        choices=Status.choices,
        default=Status.RASCUNHO,
        verbose_name="Situação da versão",
    )

    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="versoes_site_criadas",
        verbose_name="Criado por",
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Criado em",
    )

    publicado_em = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Publicado em",
    )

    objects = VersaoQuerySet.as_manager()

    class Meta:
        db_table = "site_versoes_conteudo"
        verbose_name = "Versão de conteúdo"
        verbose_name_plural = "Versões de conteúdo"
        ordering = ["-numero"]
        constraints = [
            models.UniqueConstraint(
                fields=["conteudo", "numero"],
                name="uq_site_versao_conteudo_numero",
            ),
        ]

    def clean(self):
        super().clean()

        if self.numero < 1:
            raise ValidationError({
                "numero": "O número da versão deve ser maior que zero."
            })

        if not isinstance(self.dados, dict):
            raise ValidationError({
                "dados": "Os dados da versão devem ser um objeto JSON."
            })

        if self.status == self.Status.RASCUNHO and self.publicado_em:
            raise ValidationError({
                "publicado_em": (
                    "Uma versão em rascunho não pode ter data de publicação."
                )
            })

        if self.status in (self.Status.PUBLICADA, self.Status.SUBSTITUIDA):
            if not self.publicado_em:
                raise ValidationError({
                    "publicado_em": (
                        "Uma versão publicada precisa ter data de publicação."
                    )
                })

    def save(self, *args, **kwargs):
        registro_existente = bool(
            self.pk and type(self).objects.filter(pk=self.pk).exists()
        )

        if (
            not registro_existente
            and self.status != self.Status.RASCUNHO
        ):
            raise ValidationError(
                "Uma versão deve ser criada como rascunho."
            )

        if registro_existente:
            anterior = (
                type(self).objects
                .filter(pk=self.pk)
                .values(
                    "conteudo_id",
                    "numero",
                    "dados",
                    "criado_por_id",
                    "criado_em",
                    "status",
                    "publicado_em",
                )
                .first()
            )

            if anterior:
                campos_imutaveis = (
                    "conteudo_id",
                    "numero",
                    "dados",
                    "criado_por_id",
                    "criado_em",
                )

                alterados = [
                    campo
                    for campo in campos_imutaveis
                    if anterior[campo] != getattr(self, campo)
                ]

                if alterados:
                    raise ValidationError(
                        "Os dados de uma versão existente são imutáveis. "
                        f"Campos protegidos: {', '.join(alterados)}."
                    )

                status_anterior = anterior["status"]
                transicao_valida = (
                    status_anterior == self.Status.RASCUNHO
                    and self.status == self.Status.PUBLICADA
                ) or (
                    status_anterior == self.Status.PUBLICADA
                    and self.status == self.Status.SUBSTITUIDA
                )

                if (
                    self.status != status_anterior
                    and not transicao_valida
                ):
                    raise ValidationError(
                        "Transição de situação da versão não permitida."
                    )

                data_anterior = anterior["publicado_em"]

                if status_anterior == self.Status.RASCUNHO:
                    if self.status == self.Status.PUBLICADA:
                        if not self.publicado_em:
                            raise ValidationError(
                                "Informe a data de publicação da versão."
                            )
                    elif self.publicado_em != data_anterior:
                        raise ValidationError(
                            "A data de publicação não pode ser alterada."
                        )
                elif self.publicado_em != data_anterior:
                    raise ValidationError(
                        "A data de publicação de uma versão existente é imutável."
                    )

        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Versões históricas não podem ser excluídas."
        )

    def __str__(self):
        return f"{self.conteudo.chave} - v{self.numero}"


class HistoricoQuerySet(models.QuerySet):
    """
    Histórico append-only: não permite alterações ou exclusões em lote.
    """

    def update(self, **kwargs):
        raise ValidationError(
            "Registros de histórico não podem ser alterados."
        )

    def delete(self):
        raise ValidationError(
            "Registros de histórico não podem ser excluídos."
        )

    def bulk_update(self, objs, fields, batch_size=None):
        raise ValidationError(
            "Registros de histórico não podem ser alterados."
        )

    def bulk_create(self, objs, **kwargs):
        raise ValidationError(
            "O histórico deve ser registrado individualmente."
        )


class HistoricoConteudoInstitucional(models.Model):
    """
    Auditoria append-only das operações realizadas sobre conteúdos.
    """

    class TipoEvento(models.TextChoices):
        CRIACAO = "CRIACAO", "Criação"
        RASCUNHO = "RASCUNHO", "Criação de rascunho"
        EDICAO = "EDICAO", "Edição"
        PUBLICACAO = "PUBLICACAO", "Publicação"
        DESPUBLICACAO = "DESPUBLICACAO", "Despublicação"
        ARQUIVAMENTO = "ARQUIVAMENTO", "Arquivamento"
        RESTAURACAO = "RESTAURACAO", "Restauração"
        RESTAURACAO_VERSAO = (
            "RESTAURACAO_VERSAO",
            "Restauração de versão anterior",
        )

    conteudo = models.ForeignKey(
        ConteudoInstitucional,
        on_delete=models.PROTECT,
        related_name="historico",
        verbose_name="Conteúdo",
    )

    versao = models.ForeignKey(
        VersaoConteudoInstitucional,
        on_delete=models.PROTECT,
        related_name="eventos_historico",
        null=True,
        blank=True,
        verbose_name="Versão relacionada",
    )

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="historico_site_institucional",
        verbose_name="Responsável pela operação",
    )

    tipo_evento = models.CharField(
        max_length=25,
        choices=TipoEvento.choices,
        verbose_name="Tipo de evento",
    )

    descricao = models.TextField(
        blank=True,
        default="",
        verbose_name="Descrição",
    )

    campos_alterados = models.JSONField(
        default=list,
        verbose_name="Campos alterados",
    )

    dados_anteriores = models.JSONField(
        null=True,
        blank=True,
        verbose_name="Dados anteriores",
    )

    dados_novos = models.JSONField(
        default=dict,
        verbose_name="Dados resultantes",
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Data do evento",
    )

    objects = HistoricoQuerySet.as_manager()

    class Meta:
        db_table = "site_historico_conteudos"
        verbose_name = "Histórico de conteúdo"
        verbose_name_plural = "Históricos de conteúdo"
        ordering = ["-criado_em", "-id"]

    def clean(self):
        super().clean()

        if self.versao_id:
            if self.versao.conteudo_id != self.conteudo_id:
                raise ValidationError({
                    "versao": (
                        "A versão relacionada deve pertencer ao conteúdo informado."
                    )
                })

        if not isinstance(self.campos_alterados, list):
            raise ValidationError({
                "campos_alterados": (
                    "Os campos alterados devem ser informados em uma lista."
                )
            })

        if self.dados_anteriores is not None:
            if not isinstance(self.dados_anteriores, dict):
                raise ValidationError({
                    "dados_anteriores": (
                        "Os dados anteriores devem ser um objeto JSON ou nulos."
                    )
                })

        if not isinstance(self.dados_novos, dict):
            raise ValidationError({
                "dados_novos": (
                    "Os dados resultantes devem ser um objeto JSON."
                )
            })

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError(
                "Registros de histórico não podem ser alterados."
            )

        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Registros de histórico não podem ser excluídos."
        )

    def __str__(self):
        return (
            f"{self.conteudo.chave} - "
            f"{self.get_tipo_evento_display()} - "
            f"{self.criado_em}"
        )


# ---------------------------------------------------------------------
# Biblioteca de imagens institucionais
# ---------------------------------------------------------------------


_gravacao_imagem_permitida = ContextVar(
    "gravacao_imagem_permitida", default=False
)


@contextmanager
def _permitir_gravacao_imagem():
    token = _gravacao_imagem_permitida.set(True)
    try:
        yield
    finally:
        _gravacao_imagem_permitida.reset(token)


class BibliotecaImagemQuerySet(models.QuerySet):
    """Bloqueia operações em lote que contornem os serviços da biblioteca."""

    def update(self, **kwargs):
        raise ValidationError(
            "Imagens institucionais devem ser alteradas pelos serviços."
        )

    def bulk_update(self, objs, fields, *args, **kwargs):
        raise ValidationError(
            "Imagens institucionais não podem ser alteradas em lote."
        )

    def bulk_create(self, objs, *args, **kwargs):
        raise ValidationError(
            "Imagens institucionais devem ser criadas pelos serviços."
        )

    def delete(self):
        raise ValidationError(
            "Imagens institucionais não podem ser excluídas definitivamente."
        )


class ImagemInstitucional(models.Model):
    """
    Identidade estável de uma imagem da biblioteca.

    A substituição do arquivo cria uma nova VersaoImagemInstitucional.
    A versão atualmente utilizada é indicada por versao_atual.
    """

    class Status(models.TextChoices):
        ATIVA = "ATIVA", "Ativa"
        ARQUIVADA = "ARQUIVADA", "Arquivada"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    titulo = models.CharField(
        max_length=180,
        verbose_name="Título",
    )

    descricao = models.TextField(
        blank=True,
        default="",
        verbose_name="Descrição",
    )

    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.ATIVA,
        verbose_name="Situação",
    )

    versao_atual = models.ForeignKey(
        "VersaoImagemInstitucional",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="Versão atual",
    )

    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="imagens_institucionais_criadas",
        verbose_name="Criado por",
    )

    atualizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="imagens_institucionais_atualizadas",
        verbose_name="Atualizado por",
    )

    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    objects = BibliotecaImagemQuerySet.as_manager()

    class Meta:
        db_table = "site_imagens_institucionais"
        verbose_name = "Imagem institucional"
        verbose_name_plural = "Imagens institucionais"
        ordering = ["titulo", "criado_em"]
        permissions = [
            (
                "arquivar_imageminstitucional",
                "Pode arquivar e restaurar imagens institucionais",
            ),
        ]

    def clean(self):
        super().clean()

        if self.versao_atual_id:
            try:
                versao = self.versao_atual
            except VersaoImagemInstitucional.DoesNotExist:
                raise ValidationError({
                    "versao_atual": "A versão atual informada não existe."
                })

            if versao.imagem_id != self.pk:
                raise ValidationError({
                    "versao_atual": (
                        "A versão atual deve pertencer a esta imagem."
                    )
                })

    def save(self, *args, **kwargs):
        if not _gravacao_imagem_permitida.get():
            raise ValidationError(
                "Imagens institucionais devem ser alteradas pelos serviços."
            )
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Imagens institucionais não podem ser excluídas definitivamente."
        )

    def __str__(self):
        return self.titulo


class VersaoImagemInstitucional(models.Model):
    """
    Registro imutável de um arquivo físico da biblioteca.

    Substituições criam novos registros; arquivos antigos permanecem
    identificáveis para preservar o histórico dos conteúdos.
    """

    imagem = models.ForeignKey(
        ImagemInstitucional,
        on_delete=models.PROTECT,
        related_name="versoes",
        verbose_name="Imagem",
    )

    numero = models.PositiveIntegerField(
        verbose_name="Número da versão",
    )

    storage_key = models.CharField(
        max_length=180,
        unique=True,
        verbose_name="Identificador no armazenamento",
    )

    nome_arquivo = models.CharField(
        max_length=255,
        verbose_name="Nome original do arquivo",
    )

    mime_type = models.CharField(
        max_length=30,
        verbose_name="Tipo MIME validado",
    )

    tamanho_bytes = models.PositiveBigIntegerField(
        verbose_name="Tamanho em bytes",
    )

    largura = models.PositiveIntegerField(
        verbose_name="Largura em pixels",
    )

    altura = models.PositiveIntegerField(
        verbose_name="Altura em pixels",
    )

    checksum_sha256 = models.CharField(
        max_length=64,
        verbose_name="Checksum SHA-256",
    )

    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="versoes_imagens_institucionais_criadas",
        verbose_name="Enviado por",
    )

    criado_em = models.DateTimeField(auto_now_add=True)

    objects = BibliotecaImagemQuerySet.as_manager()

    class Meta:
        db_table = "site_versoes_imagens_institucionais"
        verbose_name = "Versão de imagem institucional"
        verbose_name_plural = "Versões de imagens institucionais"
        ordering = ["-numero"]
        constraints = [
            models.UniqueConstraint(
                fields=["imagem", "numero"],
                name="uq_site_imagem_versao_numero",
            ),
        ]
    def clean(self):
        super().clean()

        if self.numero < 1:
            raise ValidationError({
                "numero": "O número da versão deve ser maior que zero."
            })

        if not self.storage_key or len(self.storage_key) > 180:
            raise ValidationError({
                "storage_key": "Identificador de armazenamento inválido."
            })

        if self.tamanho_bytes <= 0:
            raise ValidationError({
                "tamanho_bytes": "O arquivo deve possuir tamanho válido."
            })

        if self.largura <= 0 or self.altura <= 0:
            raise ValidationError({
                "dimensoes": "As dimensões da imagem devem ser positivas."
            })

        if len(self.checksum_sha256) != 64:
            raise ValidationError({
                "checksum_sha256": "Checksum SHA-256 inválido."
            })

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError(
                "Versões de imagens são imutáveis."
            )

        if not _gravacao_imagem_permitida.get():
            raise ValidationError(
                "Versões de imagens devem ser criadas pelos serviços."
            )

        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "O histórico de versões de imagens não pode ser excluído."
        )

    def __str__(self):
        return f"{self.imagem_id} - v{self.numero}"


class VinculoImagemConteudo(models.Model):
    """
    Associação imutável entre uma versão de conteúdo e uma versão de imagem.

    Cada versão de conteúdo preserva exatamente as imagens utilizadas.
    """

    versao_conteudo = models.ForeignKey(
        VersaoConteudoInstitucional,
        on_delete=models.PROTECT,
        related_name="vinculos_imagens",
        verbose_name="Versão do conteúdo",
    )

    versao_imagem = models.ForeignKey(
        VersaoImagemInstitucional,
        on_delete=models.PROTECT,
        related_name="vinculos_conteudos",
        verbose_name="Versão da imagem",
    )

    campo = models.CharField(
        max_length=100,
        verbose_name="Campo do conteúdo",
    )

    posicao = models.PositiveIntegerField(
        default=0,
        verbose_name="Posição",
    )

    criado_em = models.DateTimeField(auto_now_add=True)

    objects = BibliotecaImagemQuerySet.as_manager()

    class Meta:
        db_table = "site_vinculos_imagens_conteudos"
        verbose_name = "Vínculo de imagem e conteúdo"
        verbose_name_plural = "Vínculos de imagens e conteúdos"
        ordering = ["campo", "posicao", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["versao_conteudo", "campo", "posicao"],
                name="uq_site_conteudo_campo_posicao_imagem",
            ),
        ]

    def clean(self):
        super().clean()

        if not isinstance(self.campo, str) or not self.campo.strip():
            raise ValidationError({
                "campo": "Informe o campo do conteúdo associado."
            })

        if self.versao_conteudo_id:
            try:
                versao_conteudo = self.versao_conteudo
            except VersaoConteudoInstitucional.DoesNotExist:
                raise ValidationError({
                    "versao_conteudo": "A versão de conteúdo não existe."
                })

            if versao_conteudo.status != VersaoConteudoInstitucional.Status.RASCUNHO:
                raise ValidationError({
                    "versao_conteudo": (
                        "Imagens só podem ser vinculadas a versões em rascunho."
                    )
                })

        if self.versao_imagem_id:
            try:
                versao_imagem = self.versao_imagem
                imagem = versao_imagem.imagem
            except (
                VersaoImagemInstitucional.DoesNotExist,
                ImagemInstitucional.DoesNotExist,
            ):
                raise ValidationError({
                    "versao_imagem": "A versão de imagem informada não existe."
                })

            if imagem.status != ImagemInstitucional.Status.ATIVA:
                raise ValidationError({
                    "versao_imagem": (
                        "Só é permitido vincular imagens que estejam ativas."
                    )
                })

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError(
                "Vínculos históricos de imagens são imutáveis."
            )

        if not _gravacao_imagem_permitida.get():
            raise ValidationError(
                "Vínculos de imagens devem ser criados pelos serviços."
            )

        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Vínculos históricos de imagens não podem ser excluídos."
        )

    def __str__(self):
        return (
            f"{self.versao_conteudo_id} - "
            f"{self.campo} - {self.versao_imagem_id}"
        )



class HistoricoImagemInstitucional(models.Model):
    """Auditoria append-only das operações da biblioteca de imagens."""

    class TipoEvento(models.TextChoices):
        ENVIO = "ENVIO", "Envio"
        SUBSTITUICAO = "SUBSTITUICAO", "Substituição"
        ARQUIVAMENTO = "ARQUIVAMENTO", "Arquivamento"
        RESTAURACAO = "RESTAURACAO", "Restauração"

    imagem = models.ForeignKey(
        ImagemInstitucional,
        on_delete=models.PROTECT,
        related_name="historico",
        verbose_name="Imagem",
    )

    versao = models.ForeignKey(
        VersaoImagemInstitucional,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="eventos_historico",
        verbose_name="Versão relacionada",
    )

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="historico_imagens_institucionais",
        verbose_name="Responsável",
    )

    tipo_evento = models.CharField(
        max_length=16,
        choices=TipoEvento.choices,
    )

    descricao = models.CharField(max_length=255)

    dados_anteriores = models.JSONField(
        null=True,
        blank=True,
    )

    dados_novos = models.JSONField(
        default=dict,
        blank=True,
    )

    criado_em = models.DateTimeField(auto_now_add=True)

    objects = BibliotecaImagemQuerySet.as_manager()

    class Meta:
        db_table = "site_historico_imagens_institucionais"
        verbose_name = "Histórico de imagem institucional"
        verbose_name_plural = "Históricos de imagens institucionais"
        ordering = ["-criado_em", "-pk"]

    def clean(self):
        super().clean()

        if self.versao_id and self.versao.imagem_id != self.imagem_id:
            raise ValidationError({
                "versao": "A versão informada não pertence a esta imagem."
            })

        if not isinstance(self.dados_novos, dict):
            raise ValidationError({
                "dados_novos": "Os dados novos devem ser um objeto."
            })

        if (
            self.dados_anteriores is not None
            and not isinstance(self.dados_anteriores, dict)
        ):
            raise ValidationError({
                "dados_anteriores": "Os dados anteriores devem ser um objeto."
            })

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError(
                "O histórico de imagens é imutável."
            )

        if not _gravacao_imagem_permitida.get():
            raise ValidationError(
                "O histórico deve ser registrado pelos serviços."
            )

        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "O histórico de imagens não pode ser excluído."
        )

    def __str__(self):
        return f"{self.imagem_id} - {self.tipo_evento}"
