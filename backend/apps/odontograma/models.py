
from django.conf import settings
from django.db import models, transaction
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.utils import timezone

from apps.prontuarios.models import Prontuario
from apps.profissionais.models import Profissional


# ============================================================
# 1. ODONTOGRAMA
# ============================================================

class Odontograma(models.Model):

    prontuario = models.OneToOneField(
        Prontuario,
        on_delete=models.PROTECT,
        related_name="odontograma",
        verbose_name="Prontuário"
    )

    observacoes = models.TextField(
        blank=True,
        verbose_name="Observações gerais"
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
        db_table = "odontogramas"
        verbose_name = "Odontograma"
        verbose_name_plural = "Odontogramas"

    def save(self, *args, **kwargs):
        if self.pk:
            observacoes_atuais = (
                type(self).objects
                .filter(pk=self.pk)
                .values_list("observacoes", flat=True)
                .first()
            )

            if observacoes_atuais is not None and (
                observacoes_atuais != self.observacoes
            ):
                raise ValidationError(
                    "As observações de um odontograma existente devem "
                    "ser alteradas pelo serviço de atualização, "
                    "que registra o histórico."
                )

        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"Odontograma - {self.prontuario.paciente.nome_completo}"


# ============================================================
# HISTÓRICO DE ALTERAÇÕES DO ODONTOGRAMA
# ============================================================

class HistoricoOdontograma(models.Model):

    odontograma = models.ForeignKey(
        Odontograma,
        on_delete=models.PROTECT,
        related_name="historico",
        verbose_name="Odontograma"
    )

    profissional = models.ForeignKey(
        Profissional,
        on_delete=models.PROTECT,
        related_name="historicos_odontogramas",
        null=True,
        blank=True,
        verbose_name="Profissional responsável"
    )

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="historicos_odontogramas",
        verbose_name="Usuário responsável"
    )

    observacoes_anteriores = models.TextField(
        blank=True,
        verbose_name="Observações anteriores"
    )

    observacoes_novas = models.TextField(
        blank=True,
        verbose_name="Novas observações"
    )

    acao = models.CharField(
        max_length=15,
        choices=[
            ("CRIACAO", "Criação"),
            ("ALTERACAO", "Alteração"),
        ],
        verbose_name="Ação"
    )

    registrado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Registrado em"
    )

    class Meta:
        db_table = "historicos_odontogramas"
        verbose_name = "Histórico do odontograma"
        verbose_name_plural = "Históricos dos odontogramas"
        ordering = ["-registrado_em"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError(
                "O histórico do odontograma não pode ser alterado."
            )

        if not self.profissional_id:
            raise ValidationError({
                "profissional": "O profissional responsável é obrigatório "
                                "nos novos históricos."
            })

        if not Profissional.objects.filter(
            pk=self.profissional_id,
            ativo=True
        ).exists():
            raise ValidationError({
                "profissional": "O profissional responsável deve estar ativo."
            })

        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "O histórico do odontograma não pode ser excluído."
        )

    def __str__(self):
        return (
            f"{self.get_acao_display()} - "
            f"Odontograma {self.odontograma_id}"
        )


# ============================================================
# 2. CATÁLOGO DE DENTES - PADRÃO FDI
# ============================================================

class Dente(models.Model):

    DENTICAO_CHOICES = [
        ("PERMANENTE", "Permanente"),
        ("DECIDUO", "Decíduo"),
    ]

    codigo_fdi = models.CharField(
        max_length=2,
        unique=True,
        verbose_name="Código FDI"
    )

    nome = models.CharField(
        max_length=100,
        verbose_name="Nome do dente"
    )

    denticao = models.CharField(
        max_length=12,
        choices=DENTICAO_CHOICES,
        verbose_name="Dentição"
    )

    posicao = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1)],
        verbose_name="Posição"
    )

    ativo = models.BooleanField(
        default=True,
        verbose_name="Ativo"
    )

    class Meta:
        db_table = "dentes"
        verbose_name = "Dente"
        verbose_name_plural = "Dentes"
        ordering = ["codigo_fdi"]

    def clean(self):
        super().clean()

        if not self.codigo_fdi:
            return

        if len(self.codigo_fdi) != 2 or not self.codigo_fdi.isdigit():
            raise ValidationError({
                "codigo_fdi": "O código FDI deve possuir dois dígitos."
            })

        quadrante = int(self.codigo_fdi[0])
        posicao = int(self.codigo_fdi[1])

        if self.denticao == "PERMANENTE":
            if quadrante not in [1, 2, 3, 4] or not 1 <= posicao <= 8:
                raise ValidationError({
                    "codigo_fdi": "Código FDI inválido para dente permanente."
                })

        elif self.denticao == "DECIDUO":
            if quadrante not in [5, 6, 7, 8] or not 1 <= posicao <= 5:
                raise ValidationError({
                    "codigo_fdi": "Código FDI inválido para dente decíduo."
                })

        else:
            raise ValidationError({
                "denticao": "Selecione uma dentição válida."
            })

        if self.posicao != posicao:
            raise ValidationError({
                "posicao": "A posição deve corresponder ao código FDI."
            })

    def save(self, *args, **kwargs):

        if self.pk:
            original = type(self).objects.get(pk=self.pk)

            campos_identificacao = [
                "codigo_fdi",
                "denticao",
                "posicao",
                "nome",
            ]

            foi_utilizado = (
                self.faces.exists()
                or self.registros.exists()
                or self.procedimentos.exists()
            )

            if foi_utilizado:
                for campo in campos_identificacao:
                    if getattr(original, campo) != getattr(self, campo):
                        raise ValidationError(
                            "A identificação de um dente utilizado "
                            "não pode ser alterada."
                        )

        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.codigo_fdi} - {self.nome}"


# ============================================================
# 3. FACES DENTÁRIAS
# ============================================================

class FaceDentaria(models.Model):

    FACE_CHOICES = [
        ("VESTIBULAR", "Vestibular"),
        ("LINGUAL", "Lingual"),
        ("PALATINA", "Palatina"),
        ("MESIAL", "Mesial"),
        ("DISTAL", "Distal"),
        ("OCLUSAL", "Oclusal"),
        ("INCISAL", "Incisal"),
        ("CERVICAL", "Cervical"),
    ]

    dente = models.ForeignKey(
        Dente,
        on_delete=models.PROTECT,
        related_name="faces",
        verbose_name="Dente"
    )

    nome = models.CharField(
        max_length=20,
        choices=FACE_CHOICES,
        verbose_name="Face dentária"
    )

    class Meta:
        db_table = "faces_dentarias"
        verbose_name = "Face dentária"
        verbose_name_plural = "Faces dentárias"
        ordering = ["dente", "nome"]

        constraints = [
            models.UniqueConstraint(
                fields=["dente", "nome"],
                name="unique_face_por_dente"
            )
        ]

    def clean(self):
        super().clean()

        if not self.dente_id or not self.nome:
            return

        quadrante = int(self.dente.codigo_fdi[0])
        posicao = int(self.dente.codigo_fdi[1])

        quadrantes_superiores = [1, 2, 5, 6]
        quadrantes_inferiores = [3, 4, 7, 8]

        if self.nome == "PALATINA" and quadrante not in quadrantes_superiores:
            raise ValidationError({
                "nome": "A face palatina é utilizada nos dentes superiores."
            })

        if self.nome == "LINGUAL" and quadrante not in quadrantes_inferiores:
            raise ValidationError({
                "nome": "A face lingual é utilizada nos dentes inferiores."
            })

        if self.nome == "OCLUSAL" and posicao < 4:
            raise ValidationError({
                "nome": "A face oclusal é utilizada em dentes posteriores."
            })

        if self.nome == "INCISAL" and posicao > 3:
            raise ValidationError({
                "nome": "A face incisal é utilizada em dentes anteriores."
            })

    def save(self, *args, **kwargs):

        if self.pk:
            original = type(self).objects.get(pk=self.pk)

            foi_utilizada = self.registros.exists()

            if foi_utilizada:
                if (
                    original.dente_id != self.dente_id
                    or original.nome != self.nome
                ):
                    raise ValidationError(
                        "Uma face dentária utilizada em registro clínico "
                        "não pode ter sua identificação alterada."
                    )

        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.dente.codigo_fdi} - {self.get_nome_display()}"


# ============================================================
# 4. REGISTROS CLÍNICOS DO ODONTOGRAMA
# ============================================================

class RegistroOdontologico(models.Model):

    TIPO_CHOICES = [
        ("CARIE", "Cárie"),
        ("RESTAURACAO", "Restauração"),
        ("FRATURA", "Fratura"),
        ("AUSENTE", "Dente ausente"),
        ("PROTESE", "Prótese"),
        ("IMPLANTE", "Implante"),
        ("CANAL", "Tratamento de canal"),
        ("INFLAMACAO", "Inflamação"),
        ("OUTRO", "Outro"),
    ]

    STATUS_CHOICES = [
        ("ATIVO", "Ativo"),
        ("RESOLVIDO", "Resolvido"),
        ("EM_ACOMPANHAMENTO", "Em acompanhamento"),
    ]

    odontograma = models.ForeignKey(
        Odontograma,
        on_delete=models.PROTECT,
        related_name="registros",
        verbose_name="Odontograma"
    )

    dente = models.ForeignKey(
        Dente,
        on_delete=models.PROTECT,
        related_name="registros",
        verbose_name="Dente"
    )

    face = models.ForeignKey(
        FaceDentaria,
        on_delete=models.PROTECT,
        related_name="registros",
        blank=True,
        null=True,
        verbose_name="Face dentária"
    )

    profissional = models.ForeignKey(
        Profissional,
        on_delete=models.PROTECT,
        related_name="registros_odontologicos",
        verbose_name="Profissional responsável"
    )

    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="registros_odontologicos_criados",
        blank=True,
        null=True,
        verbose_name="Usuário que cadastrou"
    )

    tipo = models.CharField(
        max_length=30,
        choices=TIPO_CHOICES,
        verbose_name="Condição clínica"
    )

    descricao = models.TextField(
        blank=True,
        verbose_name="Descrição"
    )

    status = models.CharField(
        max_length=25,
        choices=STATUS_CHOICES,
        default="ATIVO",
        verbose_name="Status"
    )

    registrado_em = models.DateTimeField(
        default=timezone.now,
        editable=False,
        verbose_name="Data do registro"
    )

    class Meta:
        db_table = "registros_odontologicos"
        verbose_name = "Registro odontológico"
        verbose_name_plural = "Registros odontológicos"
        ordering = ["-registrado_em", "-id"]

    def clean(self):
        super().clean()

        if self.dente_id and not self.dente.ativo:
            raise ValidationError({
                "dente": "O dente selecionado não está ativo."
            })

        if self.face_id and self.dente_id:
            if self.face.dente_id != self.dente_id:
                raise ValidationError({
                    "face": "A face selecionada não pertence ao dente informado."
                })

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError(
                "Registros clínicos não podem ser sobrescritos. "
                "Crie um novo registro para documentar uma alteração."
            )

        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Registros odontológicos não podem ser excluídos. "
            "Preserve o histórico clínico."
        )

    def __str__(self):
        return (
            f"Dente {self.dente.codigo_fdi} - "
            f"{self.get_tipo_display()}"
        )


# ============================================================
# 5. PROCEDIMENTOS ODONTOLÓGICOS
# ============================================================

class ProcedimentoOdontologico(models.Model):

    STATUS_CHOICES = [
        ("PLANEJADO", "Planejado"),
        ("EM_ANDAMENTO", "Em andamento"),
        ("CONCLUIDO", "Concluído"),
        ("CANCELADO", "Cancelado"),
    ]

    TRANSICOES_PERMITIDAS = {
        "PLANEJADO": ["EM_ANDAMENTO", "CANCELADO"],
        "EM_ANDAMENTO": ["CONCLUIDO", "CANCELADO"],
        "CONCLUIDO": [],
        "CANCELADO": [],
    }

    odontograma = models.ForeignKey(
        Odontograma,
        on_delete=models.PROTECT,
        related_name="procedimentos",
        verbose_name="Odontograma"
    )

    dente = models.ForeignKey(
        Dente,
        on_delete=models.PROTECT,
        related_name="procedimentos",
        verbose_name="Dente"
    )

    profissional = models.ForeignKey(
        Profissional,
        on_delete=models.PROTECT,
        related_name="procedimentos_odontologicos",
        verbose_name="Profissional responsável"
    )

    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="procedimentos_odontologicos_criados",
        blank=True,
        null=True,
        verbose_name="Usuário que cadastrou"
    )

    descricao = models.CharField(
        max_length=200,
        verbose_name="Procedimento"
    )

    observacoes = models.TextField(
        blank=True,
        verbose_name="Observações"
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="PLANEJADO",
        verbose_name="Status"
    )

    realizado_em = models.DateTimeField(
        blank=True,
        null=True,
        verbose_name="Data de realização"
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
        db_table = "procedimentos_odontologicos"
        verbose_name = "Procedimento odontológico"
        verbose_name_plural = "Procedimentos odontológicos"
        ordering = ["-criado_em"]
        permissions = [
            (
                "relatorio_procedimentoodontologico",
                "Pode consultar o relatório agregado de produção clínica",
            ),
        ]

 
    def clean(self):
        super().clean()

        if self.dente_id and not self.dente.ativo:
            raise ValidationError({
                "dente": "O dente selecionado não está ativo."
            })

        if self.status == "CONCLUIDO" and not self.realizado_em:
            raise ValidationError({
                "realizado_em": "Informe a data de realização do procedimento."
            })

    def save(self, *args, **kwargs):

        criando = self._state.adding

        if not criando:
            original = type(self).objects.get(pk=self.pk)

            campos_protegidos = [
                "odontograma_id",
                "dente_id",
                "profissional_id",
                "registrado_por_id",
                "descricao",
                "observacoes",
                "status",
                "realizado_em",
            ]

            for campo in campos_protegidos:
                if getattr(original, campo) != getattr(self, campo):
                    raise ValidationError(
                        "Os dados do procedimento não podem ser alterados "
                        "diretamente. Utilize a operação de mudança de status "
                        "para preservar o histórico."
                    )

        self.full_clean()

        with transaction.atomic():

            resultado = super().save(*args, **kwargs)

            if criando:
                HistoricoProcedimentoOdontologico.objects.create(
                    procedimento=self,
                    status_anterior="",
                    status_novo=self.status,
                    profissional=self.profissional,
                    registrado_por=self.registrado_por,
                    observacao="Cadastro inicial do procedimento."
                )

        return resultado


    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Procedimentos odontológicos não podem ser excluídos. "
            "Preserve o histórico clínico."
        )

    
    
    def mudar_status(
        self,
        novo_status,
        profissional,
        observacao="",
        registrado_por=None
    ):

        if not self.pk:
            raise ValidationError(
                "Salve o procedimento antes de alterar seu status."
            )

        if novo_status not in dict(self.STATUS_CHOICES):
            raise ValidationError("Status informado inválido.")

        if not profissional or not profissional.pk:
            raise ValidationError(
                "Informe o profissional responsável pela alteração."
            )

        if not profissional.ativo:
            raise ValidationError(
                "O profissional responsável precisa estar ativo."
            )

        with transaction.atomic():

            procedimento = (
                type(self).objects
                .select_for_update()
                .get(pk=self.pk)
            )

            status_anterior = procedimento.status

            transicoes = self.TRANSICOES_PERMITIDAS.get(
                status_anterior, []
            )

            if novo_status not in transicoes:
                raise ValidationError(
                    f"Não é permitida a transição de "
                    f"{status_anterior} para {novo_status}."
                )

            realizado_em = procedimento.realizado_em

            if novo_status == "CONCLUIDO":
                realizado_em = timezone.now()

            atualizado_em = timezone.now()

            type(self).objects.filter(pk=procedimento.pk).update(
                status=novo_status,
                realizado_em=realizado_em,
                atualizado_em=atualizado_em
            )

            HistoricoProcedimentoOdontologico.objects.create(
                procedimento=procedimento,
                status_anterior=status_anterior,
                status_novo=novo_status,
                profissional=profissional,
                registrado_por=registrado_por,
                observacao=observacao
            )

            self.status = novo_status
            self.realizado_em = realizado_em
            self.atualizado_em = atualizado_em

    def __str__(self):
        return f"{self.descricao} - Dente {self.dente.codigo_fdi}"


# ============================================================
# 6. HISTÓRICO DE PROCEDIMENTOS ODONTOLÓGICOS
# ============================================================

class HistoricoProcedimentoOdontologico(models.Model):

    procedimento = models.ForeignKey(
        ProcedimentoOdontologico,
        on_delete=models.PROTECT,
        related_name="historico",
        verbose_name="Procedimento"
    )

    status_anterior = models.CharField(
        max_length=20,
        choices=ProcedimentoOdontologico.STATUS_CHOICES,
        blank=True,
        verbose_name="Status anterior"
    )

    status_novo = models.CharField(
        max_length=20,
        choices=ProcedimentoOdontologico.STATUS_CHOICES,
        verbose_name="Novo status"
    )

    profissional = models.ForeignKey(
        Profissional,
        on_delete=models.PROTECT,
        related_name="historico_procedimentos_odontologicos",
        verbose_name="Profissional responsável"
    )

    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="historicos_procedimentos_odontologicos",
        blank=True,
        null=True,
        verbose_name="Usuário que realizou a operação"
    )

    observacao = models.TextField(
        blank=True,
        verbose_name="Observação da alteração"
    )

    registrado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Data da alteração"
    )

    class Meta:
        db_table = "historico_procedimentos_odontologicos"
        verbose_name = "Histórico de procedimento"
        verbose_name_plural = "Históricos de procedimentos"
        ordering = ["-registrado_em", "-id"]

    def save(self, *args, **kwargs):

        if self.pk:
            raise ValidationError(
                "O histórico de procedimentos não pode ser alterado. "
                "Preserve a rastreabilidade das alterações clínicas."
            )

        self.full_clean()
        return super().save(*args, **kwargs)
    
    def delete(self, *args, **kwargs):
        raise ValidationError(
            "O histórico de procedimentos não pode ser excluído."
        )

    def __str__(self):
        return (
            f"{self.procedimento.descricao}: "
            f"{self.status_anterior or 'Criação'} → {self.status_novo}"
        )
