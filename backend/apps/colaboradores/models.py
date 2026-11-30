from django.conf import settings
from django.db import models


class Colaborador(models.Model):

    class Cargo(models.TextChoices):
        RECEPCIONISTA = "RECEPCIONISTA", "Recepcionista"
        ASB = "ASB", "Auxiliar de Saúde Bucal (ASB)"
        TSB = "TSB", "Técnico em Saúde Bucal (TSB)"
        AUXILIAR_ADMIN = "AUXILIAR_ADMIN", "Auxiliar administrativo"
        GERENTE = "GERENTE", "Gerente"
        FINANCEIRO = "FINANCEIRO", "Financeiro"
        SERVICOS_GERAIS = "SERVICOS_GERAIS", "Serviços gerais"

    class Departamento(models.TextChoices):
        ATENDIMENTO = "ATENDIMENTO", "Atendimento"
        CLINICO = "CLINICO", "Clínico"
        ADMINISTRATIVO = "ADMINISTRATIVO", "Administrativo"
        FINANCEIRO = "FINANCEIRO", "Financeiro"
        SERVICOS_GERAIS = "SERVICOS_GERAIS", "Serviços gerais"

    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="perfil_colaborador",
        verbose_name="Usuário vinculado"
    )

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

    data_nascimento = models.DateField(
        blank=True,
        null=True,
        verbose_name="Data de nascimento"
    )

    sexo = models.CharField(
        max_length=20,
        choices=[
            ("FEMININO", "Feminino"),
            ("MASCULINO", "Masculino"),
            ("NAO_INFORMADO", "Prefiro não informar"),
        ],
        blank=True,
        default="",
        verbose_name="Sexo"
    )

    cargo = models.CharField(
        max_length=30,
        choices=Cargo.choices,
        verbose_name="Cargo"
    )

    departamento = models.CharField(
        max_length=20,
        choices=Departamento.choices,
        verbose_name="Departamento"
    )

    data_contratacao = models.DateField(
        blank=True,
        null=True,
        verbose_name="Data de contratação"
    )

    telefone = models.CharField(
        max_length=20,
        blank=True,
        default="",
        verbose_name="Telefone"
    )

    email = models.EmailField(
        blank=True,
        default="",
        verbose_name="E-mail"
    )

    cep = models.CharField(max_length=9, blank=True, default="")
    estado = models.CharField(max_length=30, blank=True, default="")
    cidade = models.CharField(max_length=100, blank=True, default="")
    bairro = models.CharField(max_length=100, blank=True, default="")
    endereco = models.CharField(max_length=150, blank=True, default="")
    numero = models.CharField(max_length=20, blank=True, default="")
    complemento = models.CharField(max_length=100, blank=True, default="")

    observacoes = models.TextField(
        blank=True,
        default="",
        verbose_name="Observações"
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
        db_table = "colaboradores"
        verbose_name = "Colaborador"
        verbose_name_plural = "Colaboradores"
        ordering = ["nome_completo"]

    def __str__(self):
        return f"{self.nome_completo} - {self.get_cargo_display()}"
