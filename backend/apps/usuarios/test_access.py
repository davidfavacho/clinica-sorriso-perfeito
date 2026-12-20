from django.contrib.auth.models import AnonymousUser, Group, Permission
from django.test import TestCase

from .access import (
    usuario_tem_permissao_clinica,
    usuario_tem_permissao_individual,
)
from .models import Usuario


class UsuarioTemPermissaoIndividualTests(TestCase):

    def setUp(self):
        self.admin = Usuario.objects.create_user(
            email="admin.access@clinica.com",
            password="SenhaSegura123!",
            first_name="Administrador",
            tipo="ADMIN",
        )

        self.superusuario = Usuario.objects.create_superuser(
            email="super.access@clinica.com",
            password="SenhaSegura123!",
            first_name="Superusuário",
        )

        self.permissao = Permission.objects.get(
            content_type__app_label="pacientes",
            content_type__model="paciente",
            codename="view_paciente",
        )

    def verificar(self, usuario):
        return usuario_tem_permissao_individual(
            usuario=usuario,
            app_label="pacientes",
            modelo="paciente",
            operacao="view",
        )

    def test_admin_sem_permissao_individual_e_bloqueado(self):
        self.assertFalse(self.verificar(self.admin))

    def test_permissao_individual_autoriza_acesso(self):
        self.admin.user_permissions.add(self.permissao)

        self.assertTrue(self.verificar(self.admin))

    def test_permissao_de_grupo_nao_autoriza_acesso(self):
        grupo = Group.objects.create(name="Grupo de acesso")
        grupo.permissions.add(self.permissao)
        self.admin.groups.add(grupo)

        self.assertFalse(self.verificar(self.admin))

    def test_usuario_inativo_e_bloqueado(self):
        self.admin.user_permissions.add(self.permissao)
        self.admin.is_active = False
        self.admin.save(update_fields=["is_active"])

        self.assertFalse(self.verificar(self.admin))

    def test_usuario_anonimo_e_bloqueado(self):
        self.assertFalse(self.verificar(AnonymousUser()))

    def test_superusuario_ativo_tem_acesso(self):
        self.assertTrue(self.verificar(self.superusuario))

    def test_superusuario_inativo_e_bloqueado(self):
        self.superusuario.is_active = False
        self.superusuario.save(update_fields=["is_active"])

        self.assertFalse(self.verificar(self.superusuario))


class UsuarioTemPermissaoClinicaTests(TestCase):

    def setUp(self):
        self.admin = Usuario.objects.create_user(
            email="admin.clinica.access@clinica.com",
            password="SenhaSegura123!",
            first_name="Administrador",
            tipo="ADMIN",
        )

        self.superusuario = Usuario.objects.create_superuser(
            email="super.clinica.access@clinica.com",
            password="SenhaSegura123!",
            first_name="Superusuário",
        )

        self.permissao = Permission.objects.get(
            content_type__app_label="documentacao_clinica",
            content_type__model="arquivoclinico",
            codename="view_arquivoclinico",
        )

    def verificar(self, usuario):
        return usuario_tem_permissao_clinica(
            usuario=usuario,
            app_label="documentacao_clinica",
            modelo="arquivoclinico",
            operacao="view",
        )

    def test_permissao_individual_autoriza_acesso(self):
        self.admin.user_permissions.add(self.permissao)
        self.assertTrue(self.verificar(self.admin))

    def test_usuario_sem_permissao_e_bloqueado(self):
        self.assertFalse(self.verificar(self.admin))

    def test_permissao_de_grupo_nao_autoriza_acesso(self):
        grupo = Group.objects.create(name="Grupo clínico")
        grupo.permissions.add(self.permissao)
        self.admin.groups.add(grupo)

        self.assertFalse(self.verificar(self.admin))

    def test_superusuario_sem_permissao_individual_e_bloqueado(self):
        self.assertFalse(self.verificar(self.superusuario))

    def test_usuario_inativo_e_bloqueado(self):
        self.admin.user_permissions.add(self.permissao)
        self.admin.is_active = False
        self.admin.save(update_fields=["is_active"])

        self.assertFalse(self.verificar(self.admin))

    def test_usuario_anonimo_e_bloqueado(self):
        self.assertFalse(self.verificar(AnonymousUser()))

    def test_aplicativo_fora_da_lista_clinica_e_bloqueado(self):
        self.assertFalse(
            usuario_tem_permissao_clinica(
                usuario=self.admin,
                app_label="pacientes",
                modelo="paciente",
                operacao="view",
            )
        )
