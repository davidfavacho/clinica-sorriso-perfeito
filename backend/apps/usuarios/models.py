from django.conf import settings

from django.contrib.auth.models import AbstractUser, Permission
from django.contrib.auth.base_user import BaseUserManager
from django.db import models


class UsuarioManager(BaseUserManager):

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("O usuário precisa informar um e-mail.")

        email = self.normalize_email(email)

        usuario = self.model(
            email=email,
            **extra_fields
        )

        usuario.set_password(password)
        usuario.save(using=self._db)

        return usuario

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superusuário precisa ter is_staff=True.")

        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superusuário precisa ter is_superuser=True.")

        return self.create_user(
            email=email,
            password=password,
            **extra_fields
        )


class Usuario(AbstractUser):

    class TipoUsuario(models.TextChoices):
        ADMINISTRADOR = "ADMIN", "Administrador"
        DENTISTA = "DENTISTA", "Dentista"
        RECEPCIONISTA = "RECEP", "Recepcionista"
        AUXILIAR = "AUXILIAR", "Auxiliar"

    username = None

    email = models.EmailField(
        unique=True,
        verbose_name="E-mail"
    )

    tipo = models.CharField(
        max_length=20,
        choices=TipoUsuario.choices,
        default=TipoUsuario.RECEPCIONISTA,
        verbose_name="Tipo de usuário"
    )

    telefone = models.CharField(
        max_length=20,
        blank=True,
        verbose_name="Telefone"
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Data de criação"
    )

    atualizado_em = models.DateTimeField(
        auto_now=True,
        verbose_name="Última atualização"
    )

    objects = UsuarioManager()

    USERNAME_FIELD = "email"

    REQUIRED_FIELDS = [
        "first_name",
        "last_name"
    ]

    class Meta:
        db_table = "usuarios"
        verbose_name = "Usuário"
        verbose_name_plural = "Usuários"
        ordering = ["first_name", "last_name"]
        permissions = [
            ("gerenciar_usuarios", "Pode gerenciar usuários e suas permissões"),
        ]

    def __str__(self):
        return self.email



class HistoricoPermissaoUsuario(models.Model):
    """
    Registro de auditoria das alterações de permissões individuais.
    """

    usuario_afetado = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="historico_permissoes_recebidas",
        verbose_name="Usuário afetado",
    )

    permissao = models.ForeignKey(
        Permission,
        on_delete=models.PROTECT,
        related_name="historico_alteracoes_usuarios",
        verbose_name="Permissão",
    )

    alterado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="historico_permissoes_realizadas",
        verbose_name="Alterado por",
    )

    permissao_anterior = models.BooleanField(
        verbose_name="Possuía a permissão anteriormente",
    )

    permissao_nova = models.BooleanField(
        verbose_name="Possui a permissão após a alteração",
    )

    criado_em = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Data da alteração",
    )

    class Meta:
        db_table = "historico_permissoes_usuarios"
        verbose_name = "Histórico de permissão"
        verbose_name_plural = "Históricos de permissões"
        ordering = ["-criado_em", "-id"]

    def __str__(self):
        return (
            f"{self.usuario_afetado} - "
            f"{self.permissao.codename} - "
            f"{self.criado_em}"
        )


class ControleSolicitacaoRecuperacao(models.Model):
    """
    Controla a frequência de solicitações de recuperação.
    Armazena somente hashes dos identificadores, nunca e-mails
    ou tokens de recuperação em texto puro.
    """

    chave_hash = models.CharField(
        max_length=64,
        primary_key=True,
        verbose_name="Identificador protegido",
    )

    solicitado_em = models.DateTimeField(
        auto_now=True,
        verbose_name="Última solicitação",
    )

    class Meta:
        db_table = "usuarios_controle_recuperacao"
        verbose_name = "Controle de recuperação de senha"
        verbose_name_plural = "Controles de recuperação de senha"

    def __str__(self):
        return "Controle de solicitação de recuperação"
