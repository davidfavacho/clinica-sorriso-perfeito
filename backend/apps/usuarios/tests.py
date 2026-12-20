import json

from django.test import TestCase, Client
from django.contrib.auth.models import Group, Permission

from .models import Usuario


class AutenticacaoUsuarioTests(TestCase):

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

        self.usuario = Usuario.objects.create_user(
            email="teste@clinica.com",
            password="SenhaSegura123!",
            first_name="Usuário",
            last_name="Teste",
            tipo="ADMIN",
        )

    def obter_csrf(self):
        resposta = self.client.get("/api/auth/csrf/")
        self.assertEqual(resposta.status_code, 200)
        return self.client.cookies["csrftoken"].value

    def fazer_login(self, email=None, password="SenhaSegura123!"):
        csrf_token = self.obter_csrf()

        return self.client.post(
            "/api/auth/login/",
            data=json.dumps({
                "email": email or self.usuario.email,
                "password": password,
                "remember": False,
            }),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )

    def test_login_com_credenciais_validas(self):
        resposta = self.fazer_login()

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json()["usuario"]["tipo"],
            "ADMIN"
        )

    def test_login_com_senha_incorreta(self):
        resposta = self.fazer_login(password="senha-errada")

        self.assertEqual(resposta.status_code, 401)

    def test_usuario_inativo_nao_consegue_entrar(self):
        self.usuario.is_active = False
        self.usuario.save()

        resposta = self.fazer_login()

        self.assertEqual(resposta.status_code, 401)

    def test_login_sem_csrf_e_bloqueado(self):
        resposta = self.client.post(
            "/api/auth/login/",
            data=json.dumps({
                "email": self.usuario.email,
                "password": "SenhaSegura123!",
            }),
            content_type="application/json",
        )

        self.assertEqual(resposta.status_code, 403)

    def test_consultar_usuario_sem_login(self):
        resposta = self.client.get("/api/auth/me/")

        self.assertEqual(resposta.status_code, 401)

    def test_consultar_usuario_autenticado(self):
        self.fazer_login()

        resposta = self.client.get("/api/auth/me/")

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json()["usuario"]["email"],
            self.usuario.email
        )

    def test_logout_encerrar_sessao(self):
        self.fazer_login()
        csrf_token = self.client.cookies["csrftoken"].value

        resposta = self.client.post(
            "/api/auth/logout/",
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        self.assertEqual(resposta.status_code, 200)

        resposta_me = self.client.get("/api/auth/me/")
        self.assertEqual(resposta_me.status_code, 401)

    def test_logout_sem_csrf_e_bloqueado(self):
        self.fazer_login()

        resposta = self.client.post("/api/auth/logout/")

        self.assertEqual(resposta.status_code, 403)

    def test_sessao_de_longo_prazo(self):
        csrf_token = self.obter_csrf()

        self.client.post(
            "/api/auth/login/",
            data=json.dumps({
                "email": self.usuario.email,
                "password": "SenhaSegura123!",
                "remember": True,
            }),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        self.assertEqual(
            self.client.session.get_expiry_age(),
            60 * 60 * 24 * 14,
        )


    def test_me_sem_permissoes_retorna_lista_vazia(self):
        self.fazer_login()

        resposta = self.client.get("/api/auth/me/")

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json()["usuario"]["permissoes"],
            []
        )

    def test_me_retorna_somente_permissoes_individuais(self):
        permissao = Permission.objects.get(
            content_type__app_label="pacientes",
            content_type__model="paciente",
            codename="view_paciente",
        )

        self.usuario.user_permissions.add(permissao)
        self.fazer_login()

        resposta = self.client.get("/api/auth/me/")

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json()["usuario"]["permissoes"],
            ["pacientes.view_paciente"]
        )

    def test_me_nao_retorna_permissoes_herdadas_de_grupos(self):
        permissao = Permission.objects.get(
            content_type__app_label="pacientes",
            content_type__model="paciente",
            codename="view_paciente",
        )

        grupo = Group.objects.create(name="Grupo de teste")
        grupo.permissions.add(permissao)
        self.usuario.groups.add(grupo)

        self.fazer_login()

        resposta = self.client.get("/api/auth/me/")

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json()["usuario"]["permissoes"],
            []
        )

    def test_me_retorna_gerenciar_usuarios_quando_individual(self):
        permissao = Permission.objects.get(
            content_type__app_label="usuarios",
            content_type__model="usuario",
            codename="gerenciar_usuarios",
        )

        self.usuario.user_permissions.add(permissao)
        self.fazer_login()

        resposta = self.client.get("/api/auth/me/")

        self.assertEqual(resposta.status_code, 200)
        self.assertIn(
            "usuarios.gerenciar_usuarios",
            resposta.json()["usuario"]["permissoes"]
        )

    def test_me_retorna_permissoes_especiais_individuais(self):
        codenames = [
            "visualizar_historico_arquivoclinico",
            "excluir_arquivoclinico",
            "restaurar_arquivoclinico",
        ]

        for codename in codenames:
            permissao = Permission.objects.get(
                content_type__app_label="documentacao_clinica",
                content_type__model="arquivoclinico",
                codename=codename,
            )
            self.usuario.user_permissions.add(permissao)

        self.fazer_login()
        resposta = self.client.get("/api/auth/me/")

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json()["usuario"]["permissoes"],
            [
                "documentacao_clinica.excluir_arquivoclinico",
                "documentacao_clinica.restaurar_arquivoclinico",
                "documentacao_clinica.visualizar_historico_arquivoclinico",
            ],
        )

    def test_me_retorna_permissoes_individuais_do_site_institucional(self):
        codenames = (
            "view_conteudoinstitucional",
            "add_conteudoinstitucional",
            "change_conteudoinstitucional",
            "view_historicoconteudoinstitucional",
            "publicar_conteudo",
            "arquivar_conteudo",
        )

        esperadas = set()

        for codename in codenames:
            permissao = Permission.objects.get(
                content_type__app_label="site_institucional",
                codename=codename,
            )
            self.usuario.user_permissions.add(permissao)
            esperadas.add(f"site_institucional.{codename}")

        self.fazer_login()
        resposta = self.client.get("/api/auth/me/")

        self.assertEqual(resposta.status_code, 200)
        self.assertSetEqual(
            set(resposta.json()["usuario"]["permissoes"]),
            esperadas,
        )

    def test_me_identifica_superusuario(self):
        superusuario = Usuario.objects.create_superuser(
            email="superusuario@clinica.com",
            password="SenhaSegura123!",
            first_name="Super",
            last_name="Usuário",
            tipo="ADMIN",
        )

        self.client.force_login(superusuario)

        resposta = self.client.get("/api/auth/me/")

        self.assertEqual(resposta.status_code, 200)
        self.assertTrue(
            resposta.json()["usuario"]["is_superuser"]
        )
        self.assertEqual(
            resposta.json()["usuario"]["permissoes"],
            []
        )
