import json
from urllib.parse import urlsplit, parse_qs

from django.core import mail
from django.test import TestCase, Client, override_settings

from .models import Usuario, ControleSolicitacaoRecuperacao


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    PASSWORD_RESET_FRONTEND_URL=(
        "http://127.0.0.1:5502/admin/redefinir-senha.html"
    ),
)
class RecuperacaoSenhaTests(TestCase):

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

        self.usuario = Usuario.objects.create_user(
            email="teste.recuperacao@clinica.com",
            password="SenhaAntiga123!",
            first_name="Usuario",
            last_name="Teste",
            tipo="ADMIN",
        )

    def obter_csrf(self):
        resposta = self.client.get("/api/auth/csrf/")
        self.assertEqual(resposta.status_code, 200)
        return self.client.cookies["csrftoken"].value

    def solicitar_recuperacao(self, email, ip="192.0.2.10"):
        csrf = self.obter_csrf()

        return self.client.post(
            "/api/auth/password-reset/request/",
            data=json.dumps({"email": email}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
            REMOTE_ADDR=ip,
        )

    def confirmar_recuperacao(
        self,
        uid,
        token,
        senha="NovaSenhaSegura#2026",
        confirmacao=None,
    ):
        csrf = self.obter_csrf()

        return self.client.post(
            "/api/auth/password-reset/confirm/",
            data=json.dumps({
                "uid": uid,
                "token": token,
                "new_password": senha,
                "confirm_password": confirmacao or senha,
            }),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        )

    def obter_link_enviado(self):
        self.assertEqual(len(mail.outbox), 1)

        mensagem = mail.outbox[0].body
        link = next(
            linha.strip()
            for linha in mensagem.splitlines()
            if "uid=" in linha and "token=" in linha
        )

        parametros = parse_qs(urlsplit(link).query)

        return (
            parametros["uid"][0],
            parametros["token"][0],
        )

    def test_solicitacao_para_usuario_ativo_envia_email(self):
        resposta = self.solicitar_recuperacao(self.usuario.email)

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(self.usuario.email, mail.outbox[0].to)

    def test_email_inexistente_retorna_mesma_resposta_generica(self):
        resposta_existente = self.solicitar_recuperacao(
            self.usuario.email,
            ip="192.0.2.11",
        )

        resposta_inexistente = self.solicitar_recuperacao(
            "nao.existe@clinica.com",
            ip="192.0.2.12",
        )

        self.assertEqual(resposta_existente.status_code, 200)
        self.assertEqual(resposta_inexistente.status_code, 200)
        self.assertEqual(
            resposta_existente.json(),
            resposta_inexistente.json(),
        )
        self.assertEqual(len(mail.outbox), 1)

    def test_usuario_inativo_nao_recebe_email(self):
        self.usuario.is_active = False
        self.usuario.save(update_fields=["is_active"])

        resposta = self.solicitar_recuperacao(self.usuario.email)

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)

    def test_limite_de_solicitacao_por_ip(self):
        primeira = self.solicitar_recuperacao(
            self.usuario.email,
            ip="192.0.2.20",
        )

        segunda = self.solicitar_recuperacao(
            "outro.email@clinica.com",
            ip="192.0.2.20",
        )

        self.assertEqual(primeira.status_code, 200)
        self.assertEqual(segunda.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)

    def test_identificadores_sao_armazenados_como_hash(self):
        self.solicitar_recuperacao(self.usuario.email)

        registros = ControleSolicitacaoRecuperacao.objects.all()

        self.assertGreaterEqual(registros.count(), 2)

        for registro in registros:
            self.assertNotIn(self.usuario.email, registro.chave_hash)
            self.assertEqual(len(registro.chave_hash), 64)

    def test_solicitacao_sem_csrf_e_bloqueada(self):
        resposta = self.client.post(
            "/api/auth/password-reset/request/",
            data=json.dumps({"email": self.usuario.email}),
            content_type="application/json",
        )

        self.assertEqual(resposta.status_code, 403)
        self.assertEqual(len(mail.outbox), 0)

    def test_confirmacao_sem_csrf_e_bloqueada(self):
        resposta = self.client.post(
            "/api/auth/password-reset/confirm/",
            data=json.dumps({
                "uid": "1",
                "token": "token-invalido",
                "new_password": "NovaSenhaSegura#2026",
                "confirm_password": "NovaSenhaSegura#2026",
            }),
            content_type="application/json",
        )

        self.assertEqual(resposta.status_code, 403)

    def test_token_valido_redefine_senha(self):
        self.solicitar_recuperacao(self.usuario.email)
        uid, token = self.obter_link_enviado()

        resposta = self.confirmar_recuperacao(uid, token)

        self.assertEqual(resposta.status_code, 200)

        self.usuario.refresh_from_db()
        self.assertTrue(
            self.usuario.check_password("NovaSenhaSegura#2026")
        )

    def test_token_reutilizado_e_rejeitado(self):
        self.solicitar_recuperacao(self.usuario.email)
        uid, token = self.obter_link_enviado()

        primeira = self.confirmar_recuperacao(uid, token)
        segunda = self.confirmar_recuperacao(
            uid,
            token,
            senha="OutraSenhaSegura#2026",
        )

        self.assertEqual(primeira.status_code, 200)
        self.assertEqual(segunda.status_code, 400)

        self.usuario.refresh_from_db()
        self.assertTrue(
            self.usuario.check_password("NovaSenhaSegura#2026")
        )

    def test_token_invalido_e_rejeitado(self):
        self.solicitar_recuperacao(self.usuario.email)
        uid, token = self.obter_link_enviado()

        resposta = self.confirmar_recuperacao(
            uid,
            token + "invalido",
        )

        self.assertEqual(resposta.status_code, 400)

    @override_settings(PASSWORD_RESET_TIMEOUT=-1)
    def test_token_expirado_e_rejeitado(self):
        self.solicitar_recuperacao(self.usuario.email)
        uid, token = self.obter_link_enviado()

        resposta = self.confirmar_recuperacao(uid, token)

        self.assertEqual(resposta.status_code, 400)

        self.usuario.refresh_from_db()
        self.assertTrue(
            self.usuario.check_password("SenhaAntiga123!")
        )

    def test_senhas_diferentes_sao_rejeitadas(self):
        self.solicitar_recuperacao(self.usuario.email)
        uid, token = self.obter_link_enviado()

        resposta = self.confirmar_recuperacao(
            uid,
            token,
            senha="NovaSenhaSegura#2026",
            confirmacao="SenhaDiferente#2026",
        )

        self.assertEqual(resposta.status_code, 400)

    def test_senha_fraca_e_rejeitada(self):
        self.solicitar_recuperacao(self.usuario.email)
        uid, token = self.obter_link_enviado()

        resposta = self.confirmar_recuperacao(
            uid,
            token,
            senha="123",
        )

        self.assertEqual(resposta.status_code, 400)

        self.usuario.refresh_from_db()
        self.assertTrue(
            self.usuario.check_password("SenhaAntiga123!")
        )
