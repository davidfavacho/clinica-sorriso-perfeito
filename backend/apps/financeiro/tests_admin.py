from django.contrib import admin
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.test import RequestFactory, TestCase

from apps.usuarios.models import Usuario
from apps.financeiro.models import ContaReceber, Parcela


class FinanceiroAdminPermissionsTests(TestCase):

    def setUp(self):
        self.usuario = Usuario.objects.create_user(
            email="admin_financeiro@teste.com",
            password="teste123",
            tipo="ADMIN",
            is_staff=True,
        )

        self.factory = RequestFactory()
        self.request = self.factory.get("/admin/")
        self.request.user = self.usuario

    def conceder_permissao_visualizacao(self, modelo):
        content_type = ContentType.objects.get_for_model(modelo)

        permissao = Permission.objects.get(
            content_type=content_type,
            codename=f"view_{modelo._meta.model_name}",
        )

        self.usuario.user_permissions.add(permissao)

    def verificar_somente_consulta(self, modelo):
        self.conceder_permissao_visualizacao(modelo)

        model_admin = admin.site._registry[modelo]

        self.assertTrue(
            model_admin.has_view_permission(self.request)
        )

        self.assertFalse(
            model_admin.has_add_permission(self.request)
        )

        self.assertFalse(
            model_admin.has_change_permission(self.request)
        )

        self.assertFalse(
            model_admin.has_delete_permission(self.request)
        )

    def test_conta_receber_somente_consulta(self):
        self.verificar_somente_consulta(ContaReceber)

    def test_parcela_somente_consulta(self):
        self.verificar_somente_consulta(Parcela)
