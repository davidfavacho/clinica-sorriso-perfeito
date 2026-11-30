from django.db import models


class Paciente(models.Model):

    SEXO_CHOICES = [
        ("feminino", "Feminino"),
        ("masculino", "Masculino"),
        ("nao-informado", "Prefiro não informar"),
    ]

    ESTADO_CIVIL_CHOICES = [
        ("solteiro", "Solteiro(a)"),
        ("casado", "Casado(a)"),
        ("divorciado", "Divorciado(a)"),
        ("viuvo", "Viúvo(a)"),
        ("uniao-estavel", "União estável"),
        ("outro", "Outro"),
    ]

    PREFERENCIA_CONTATO_CHOICES = [
        ("telefone", "Telefone"),
        ("whatsapp", "WhatsApp"),
        ("email", "E-mail"),
    ]

    RESPONSAVEL_PARENTESCO_CHOICES = [
        ("pai", "Pai"),
        ("mae", "Mãe"),
        ("tutor", "Tutor(a)"),
        ("conjuge", "Cônjuge"),
        ("outro", "Outro"),
    ]

    nome_completo = models.CharField(
        max_length=150,
        verbose_name="Nome completo"
    )

    cpf = models.CharField(
        max_length=14,
        unique=True,
        blank=True,
        null=True,
        verbose_name="CPF"
    )

    rg = models.CharField(
        max_length=30,
        blank=True,
        default="",
        verbose_name="RG"
    )

    data_nascimento = models.DateField(
        blank=True,
        null=True,
        verbose_name="Data de nascimento"
    )

    sexo = models.CharField(
        max_length=20,
        choices=SEXO_CHOICES,
        blank=True,
        default="",
        verbose_name="Sexo cadastral"
    )

    estado_civil = models.CharField(
        max_length=20,
        choices=ESTADO_CIVIL_CHOICES,
        blank=True,
        default="",
        verbose_name="Estado civil"
    )

    telefone = models.CharField(
        max_length=20,
        verbose_name="Telefone"
    )

    whatsapp = models.CharField(
        max_length=20,
        blank=True,
        default="",
        verbose_name="WhatsApp"
    )

    email = models.EmailField(
        blank=True,
        null=True,
        verbose_name="E-mail"
    )

    preferencia_contato = models.CharField(
        max_length=20,
        choices=PREFERENCIA_CONTATO_CHOICES,
        blank=True,
        default="",
        verbose_name="Preferência de contato"
    )

    cep = models.CharField(
        max_length=9,
        blank=True,
        default="",
        verbose_name="CEP"
    )

    endereco = models.CharField(
        max_length=200,
        blank=True,
        default="",
        verbose_name="Endereço"
    )

    numero = models.CharField(
        max_length=20,
        blank=True,
        default="",
        verbose_name="Número"
    )

    complemento = models.CharField(
        max_length=100,
        blank=True,
        default="",
        verbose_name="Complemento"
    )

    bairro = models.CharField(
        max_length=100,
        blank=True,
        default="",
        verbose_name="Bairro"
    )

    cidade = models.CharField(
        max_length=100,
        blank=True,
        default="",
        verbose_name="Cidade"
    )

    estado = models.CharField(
        max_length=2,
        blank=True,
        default="",
        verbose_name="Estado"
    )

    pais = models.CharField(
        max_length=100,
        blank=True,
        default="Brasil",
        verbose_name="País"
    )

    possui_responsavel = models.BooleanField(
        default=False,
        verbose_name="Possui responsável legal"
    )

    responsavel_nome = models.CharField(
        max_length=150,
        blank=True,
        default="",
        verbose_name="Nome do responsável"
    )

    responsavel_cpf = models.CharField(
        max_length=14,
        blank=True,
        default="",
        verbose_name="CPF do responsável"
    )

    responsavel_telefone = models.CharField(
        max_length=20,
        blank=True,
        default="",
        verbose_name="Telefone do responsável"
    )

    responsavel_parentesco = models.CharField(
        max_length=20,
        choices=RESPONSAVEL_PARENTESCO_CHOICES,
        blank=True,
        default="",
        verbose_name="Parentesco do responsável"
    )

    observacoes = models.TextField(
        blank=True,
        default="",
        verbose_name="Observações administrativas"
    )

    ativo = models.BooleanField(
        default=True,
        verbose_name="Paciente ativo"
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Data de cadastro"
    )

    atualizado_em = models.DateTimeField(
        auto_now=True,
        verbose_name="Última atualização"
    )

    class Meta:
        db_table = "pacientes"
        verbose_name = "Paciente"
        verbose_name_plural = "Pacientes"
        ordering = ["nome_completo"]

    def __str__(self):
        return self.nome_completo
