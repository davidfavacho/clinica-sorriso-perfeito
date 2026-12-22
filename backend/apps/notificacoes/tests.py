from unittest.mock import patch

from django.contrib.auth.models import Group, Permission
from django.test import TestCase
from rest_framework.test import APIClient

from apps.usuarios.models import Usuario
from apps.notificacoes.models import Notificacao
from apps.notificacoes.services import (
    criar_notificacoes,
    obter_destinatarios,
)


class NotificacoesTests(TestCase):

    def setUp(self):
        self.usuario_a = Usuario.objects.create_user(
            email="notificacao.a@teste.com",
            password="SenhaTeste123!",
        )
        self.usuario_b = Usuario.objects.create_user(
            email="notificacao.b@teste.com",
            password="SenhaTeste123!",
        )
        self.client = APIClient()

    def conceder_permissao(self, usuario, app, modelo, codename):
        permissao = Permission.objects.get(
            content_type__app_label=app,
            content_type__model=modelo,
            codename=codename,
        )
        usuario.user_permissions.add(permissao)
        return permissao

    @patch(
        "apps.notificacoes.services.notificacao_habilitada",
        return_value=True,
    )
    def test_cria_notificacao_para_usuario_com_permissao_direta(self, _):
        self.conceder_permissao(
            self.usuario_a, "agenda", "consulta", "view_consulta"
        )

        quantidade = criar_notificacoes(
            tipo=Notificacao.Tipo.AGENDAMENTO,
            titulo="Novo agendamento",
            mensagem="Uma nova consulta foi agendada.",
            chave_unica="AGENDAMENTO:CONSULTA:100",
            referencia_tipo="CONSULTA",
            referencia_id=100,
        )

        self.assertEqual(quantidade, 1)
        notificacao = Notificacao.objects.get()
        self.assertEqual(notificacao.usuario, self.usuario_a)
        self.assertFalse(notificacao.lida)
        self.assertEqual(notificacao.referencia_id, 100)

    def test_nao_inclui_usuario_inativo(self):
        self.usuario_a.is_active = False
        self.usuario_a.save(update_fields=["is_active"])
        self.conceder_permissao(
            self.usuario_a, "agenda", "consulta", "view_consulta"
        )

        destinatarios = obter_destinatarios(Notificacao.Tipo.AGENDAMENTO)

        self.assertNotIn(self.usuario_a, destinatarios)

    def test_nao_usa_permissao_recebida_apenas_por_grupo(self):
        permissao = Permission.objects.get(
            content_type__app_label="agenda",
            content_type__model="consulta",
            codename="view_consulta",
        )
        grupo = Group.objects.create(name="Grupo de agenda")
        grupo.permissions.add(permissao)
        self.usuario_a.groups.add(grupo)

        destinatarios = obter_destinatarios(Notificacao.Tipo.AGENDAMENTO)

        self.assertNotIn(self.usuario_a, destinatarios)

    def test_superusuario_sem_permissao_direta_nao_e_destinatario(self):
        superusuario = Usuario.objects.create_superuser(
            email="notificacao.super@teste.com",
            password="SenhaTeste123!",
        )

        destinatarios = obter_destinatarios(Notificacao.Tipo.AGENDAMENTO)

        self.assertNotIn(superusuario, destinatarios)

    @patch(
        "apps.notificacoes.services.notificacao_habilitada",
        return_value=True,
    )
    def test_chave_unica_impede_notificacoes_duplicadas(self, _):
        self.conceder_permissao(
            self.usuario_a, "agenda", "consulta", "view_consulta"
        )

        argumentos = {
            "tipo": Notificacao.Tipo.AGENDAMENTO,
            "titulo": "Novo agendamento",
            "mensagem": "Uma nova consulta foi agendada.",
            "chave_unica": "AGENDAMENTO:CONSULTA:200",
            "referencia_tipo": "CONSULTA",
            "referencia_id": 200,
        }

        primeira = criar_notificacoes(**argumentos)
        segunda = criar_notificacoes(**argumentos)

        self.assertEqual(primeira, 1)
        self.assertEqual(segunda, 0)
        self.assertEqual(Notificacao.objects.count(), 1)

    @patch(
        "apps.notificacoes.services.notificacao_habilitada",
        return_value=False,
    )
    def test_preferencia_desabilitada_impede_criacao(self, _):
        self.conceder_permissao(
            self.usuario_a, "agenda", "consulta", "view_consulta"
        )

        quantidade = criar_notificacoes(
            tipo=Notificacao.Tipo.AGENDAMENTO,
            titulo="Novo agendamento",
            mensagem="Uma nova consulta foi agendada.",
            chave_unica="AGENDAMENTO:CONSULTA:300",
        )

        self.assertEqual(quantidade, 0)
        self.assertFalse(Notificacao.objects.exists())

    def criar_notificacao(self, usuario, chave):
        return Notificacao.objects.create(
            usuario=usuario,
            tipo=Notificacao.Tipo.AGENDAMENTO,
            titulo="Novo agendamento",
            mensagem="Uma nova consulta foi agendada.",
            chave_unica=chave,
        )

    def test_listagem_retorna_apenas_notificacoes_do_usuario(self):
        propria = self.criar_notificacao(self.usuario_a, "PROPRIA:1")
        alheia = self.criar_notificacao(self.usuario_b, "ALHEIA:1")

        self.client.force_authenticate(user=self.usuario_a)
        resposta = self.client.get("/api/notificacoes/")

        self.assertEqual(resposta.status_code, 200)
        ids = [item["id"] for item in resposta.data["resultados"]]
        self.assertEqual(ids, [propria.id])
        self.assertNotIn(alheia.id, ids)

    def test_contagem_considera_apenas_nao_lidas_do_usuario(self):
        propria = self.criar_notificacao(self.usuario_a, "PROPRIA:2")
        propria.lida = True
        propria.save(update_fields=["lida"])

        self.criar_notificacao(self.usuario_a, "PROPRIA:3")
        self.criar_notificacao(self.usuario_b, "ALHEIA:2")

        self.client.force_authenticate(user=self.usuario_a)
        resposta = self.client.get("/api/notificacoes/nao-lidas/")

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.data["nao_lidas"], 1)

    def test_usuario_nao_pode_marcar_notificacao_de_terceiro(self):
        alheia = self.criar_notificacao(self.usuario_b, "ALHEIA:3")

        self.client.force_authenticate(user=self.usuario_a)
        resposta = self.client.patch(
            f"/api/notificacoes/{alheia.id}/marcar-lida/"
        )

        self.assertEqual(resposta.status_code, 404)
        alheia.refresh_from_db()
        self.assertFalse(alheia.lida)
        self.assertIsNone(alheia.lida_em)

    def test_usuario_pode_marcar_propria_notificacao_como_lida(self):
        propria = self.criar_notificacao(self.usuario_a, "PROPRIA:4")

        self.client.force_authenticate(user=self.usuario_a)
        resposta = self.client.patch(
            f"/api/notificacoes/{propria.id}/marcar-lida/"
        )

        self.assertEqual(resposta.status_code, 200)
        propria.refresh_from_db()
        self.assertTrue(propria.lida)
        self.assertIsNotNone(propria.lida_em)

    def test_marcar_todas_lidas_afeta_somente_o_usuario(self):
        propria = self.criar_notificacao(self.usuario_a, "PROPRIA:5")
        alheia = self.criar_notificacao(self.usuario_b, "ALHEIA:4")

        self.client.force_authenticate(user=self.usuario_a)
        resposta = self.client.post(
            "/api/notificacoes/marcar-todas-lidas/"
        )

        self.assertEqual(resposta.status_code, 200)
        propria.refresh_from_db()
        alheia.refresh_from_db()

        self.assertTrue(propria.lida)
        self.assertIsNotNone(propria.lida_em)
        self.assertFalse(alheia.lida)
        self.assertIsNone(alheia.lida_em)
