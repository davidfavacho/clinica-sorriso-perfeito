
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class Profissional(models.Model):

    ESPECIALIDADES = [
        ("CLINICO_GERAL", "Clínico Geral"),
        ("ORTODONTIA", "Ortodontia"),
        ("ENDODONTIA", "Endodontia"),
        ("PERIODONTIA", "Periodontia"),
        ("IMPLANTODONTIA", "Implantodontia"),
        ("ODONTOPEDIATRIA", "Odontopediatria"),
        ("CIRURGIA", "Cirurgia"),
        ("PROTESE", "Prótese"),
        ("RADIOLOGIA", "Radiologia"),
        ("OUTRA", "Outra"),
    ]

    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="perfil_profissional",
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

    cro = models.CharField(
        max_length=30,
        unique=True,
        verbose_name="Registro CRO"
    )

    especialidade = models.CharField(
        max_length=30,
        choices=ESPECIALIDADES,
        default="CLINICO_GERAL",
        verbose_name="Especialidade"
    )

    telefone = models.CharField(
        max_length=20,
        verbose_name="Telefone"
    )

    email = models.EmailField(
        unique=True,
        verbose_name="E-mail"
    )

    data_nascimento = models.DateField(
        blank=True,
        null=True,
        verbose_name="Data de nascimento"
    )
    sexo = models.CharField(
        max_length=20,
        blank=True,
        default="",
        choices=[
            ("FEMININO", "Feminino"),
            ("MASCULINO", "Masculino"),
            ("NAO_INFORMADO", "Prefiro não informar"),
        ],
        verbose_name="Sexo"
    )
    cro_uf = models.CharField(
        max_length=2,
        blank=True,
        default="",
        verbose_name="UF do CRO"
    )
    cep = models.CharField(max_length=9, blank=True, default="")
    cidade = models.CharField(max_length=100, blank=True, default="")
    estado = models.CharField(max_length=30, blank=True, default="")
    bairro = models.CharField(max_length=100, blank=True, default="")
    endereco = models.CharField(max_length=150, blank=True, default="")
    numero = models.CharField(max_length=20, blank=True, default="")
    complemento = models.CharField(max_length=100, blank=True, default="")
    observacoes = models.TextField(
        blank=True,
        null=True,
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
        db_table = "profissionais"
        verbose_name = "Profissional"
        verbose_name_plural = "Profissionais"
        ordering = ["nome_completo"]

    def clean(self):
        super().clean()

        if self.usuario and self.usuario.tipo != "DENTISTA":
            raise ValidationError({
                "usuario": "Somente usuários do tipo DENTISTA podem ser vinculados a um profissional."
            })

    def __str__(self):
        return f"{self.nome_completo} - {self.get_especialidade_display()}"

class DisponibilidadeProfissional(models.Model):

    DIAS_SEMANA = [
        ("SEGUNDA", "Segunda-feira"),
        ("TERCA", "Terça-feira"),
        ("QUARTA", "Quarta-feira"),
        ("QUINTA", "Quinta-feira"),
        ("SEXTA", "Sexta-feira"),
        ("SABADO", "Sábado"),
        ("DOMINGO", "Domingo"),
    ]

    profissional = models.ForeignKey(
        Profissional,
        on_delete=models.CASCADE,
        related_name="disponibilidades",
        verbose_name="Profissional"
    )
    dia_semana = models.CharField(
        max_length=10,
        choices=DIAS_SEMANA,
        verbose_name="Dia da semana"
    )
    horario_inicio = models.TimeField(verbose_name="Horário de início")
    horario_fim = models.TimeField(verbose_name="Horário de término")
    ativo = models.BooleanField(default=True, verbose_name="Ativo")

    class Meta:
        db_table = "disponibilidades_profissionais"
        verbose_name = "Disponibilidade profissional"
        verbose_name_plural = "Disponibilidades profissionais"
        ordering = ["dia_semana", "horario_inicio"]
        constraints = [
            models.UniqueConstraint(
                fields=["profissional", "dia_semana"],
                name="uniq_disponibilidade_profissional_dia"
            )
        ]

    def clean(self):
        super().clean()
        if self.horario_fim <= self.horario_inicio:
            raise ValidationError({
                "horario_fim": "O horário de término deve ser posterior ao início."
            })

    def __str__(self):
        return f"{self.profissional.nome_completo} - {self.get_dia_semana_display()}"

