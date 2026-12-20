import io
from datetime import date, time
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.urls import reverse
from django.utils import timezone

from rest_framework.test import APITestCase, APIClient

from apps.agenda.models import Consulta
from apps.documentacao_clinica.models import (
    ArquivoClinico,
    HistoricoArquivoClinico,
)
from apps.pacientes.models import Paciente
from apps.profissionais.models import Profissional
from apps.prontuarios.models import Prontuario, EvolucaoClinica


Usuario = get_user_model()


class ArquivoClinicoConteudoTests(APITestCase):

    def setUp(self):
        self.admin = Usuario.objects.create_user(
            email="conteudo.admin@teste.com",
            password="senha123",
            tipo="ADMIN",
        )

        self.dentista = Usuario.objects.create_user(
            email="conteudo.dentista@teste.com",
            password="senha123",
            tipo="DENTISTA",
        )

        self.outro_dentista = Usuario.objects.create_user(
            email="conteudo.outro@teste.com",
            password="senha123",
            tipo="DENTISTA",
        )

        self.permissao_view = Permission.objects.get(
            content_type__app_label="documentacao_clinica",
            content_type__model="arquivoclinico",
            codename="view_arquivoclinico",
        )

        self.admin.user_permissions.add(self.permissao_view)
        self.dentista.user_permissions.add(self.permissao_view)
        self.outro_dentista.user_permissions.add(self.permissao_view)

        self.profissional = Profissional.objects.create(
            nome_completo="Dentista Conteúdo",
            cro="CRO-CON-100",
            telefone="91999990000",
            email="conteudo.dentista@teste.com",
            usuario=self.dentista,
        )

        self.outro_profissional = Profissional.objects.create(
            nome_completo="Outro Dentista Conteúdo",
            cro="CRO-CON-200",
            telefone="91999991111",
            email="conteudo.outro@teste.com",
            usuario=self.outro_dentista,
        )

        self.paciente = Paciente.objects.create(
            nome_completo="Paciente Conteúdo",
            telefone="91988887777",
        )

        Consulta.objects.create(
            paciente=self.paciente,
            profissional=self.profissional,
            data=date(2026, 11, 24),
            horario_inicio=time(9, 0),
            horario_fim=time(10, 0),
            procedimento="Avaliação odontológica",
            status="CONCLUIDA",
        )

        self.prontuario = Prontuario.objects.create(
            paciente=self.paciente,
        )

        self.evolucao = EvolucaoClinica.objects.create(
            prontuario=self.prontuario,
            consulta=Consulta.objects.get(
                paciente=self.paciente,
                profissional=self.profissional,
            ),
            profissional=self.profissional,
            queixa_principal="Dor de dente.",
            diagnostico="Cárie dentária.",
            procedimento_realizado="Avaliação clínica.",
            evolucao="Paciente avaliado e orientado.",
        )

        self.arquivo = ArquivoClinico.objects.create(
            prontuario=self.prontuario,
            profissional=self.profissional,
            enviado_por=self.dentista,
            categoria=ArquivoClinico.Categoria.FOTO_ANTES,
            data_documento=date(2026, 11, 24),
            nome_original="foto-clinica.jpg",
            storage_key="teste-conteudo/foto.jpg",
            mime_type="image/jpeg",
            tamanho_bytes=12,
            checksum_sha256="a" * 64,
            status=ArquivoClinico.Status.ATIVO,
        )

        self.client = APIClient()
        self.url = reverse(
            "arquivo-clinico-conteudo",
            kwargs={"arquivo_id": self.arquivo.pk},
        )

    def abrir_conteudo_simulado(self, storage_key):
        return io.BytesIO(b"conteudo-teste")

    def consumir_resposta(self, resposta):
        return b"".join(resposta.streaming_content)

    def test_visualizacao_entrega_conteudo_e_registra_evento(self):
        self.client.force_authenticate(user=self.admin)

        with patch(
            "apps.documentacao_clinica.conteudo_api.storage.abrir_arquivo",
            side_effect=self.abrir_conteudo_simulado,
        ):
            resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(self.consumir_resposta(resposta), b"conteudo-teste")
        self.assertEqual(resposta["Content-Type"], "image/jpeg")
        self.assertIn("inline", resposta["Content-Disposition"])
        self.assertEqual(
            resposta["Cache-Control"],
            "private, no-store, max-age=0",
        )
        self.assertEqual(resposta["X-Content-Type-Options"], "nosniff")

        self.assertTrue(
            HistoricoArquivoClinico.objects.filter(
                arquivo=self.arquivo,
                usuario=self.admin,
                tipo_evento=HistoricoArquivoClinico.TipoEvento.VISUALIZACAO,
            ).exists()
        )

    def test_download_entrega_como_anexo_e_registra_evento(self):
        self.client.force_authenticate(user=self.admin)

        with patch(
            "apps.documentacao_clinica.conteudo_api.storage.abrir_arquivo",
            side_effect=self.abrir_conteudo_simulado,
        ):
            resposta = self.client.get(self.url + "?download=1")

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(self.consumir_resposta(resposta), b"conteudo-teste")
        self.assertIn("attachment", resposta["Content-Disposition"])

        self.assertTrue(
            HistoricoArquivoClinico.objects.filter(
                arquivo=self.arquivo,
                usuario=self.admin,
                tipo_evento=HistoricoArquivoClinico.TipoEvento.DOWNLOAD,
            ).exists()
        )

    def test_usuario_nao_autenticado_nao_acessa_conteudo(self):
        resposta = self.client.get(self.url)

        # SessionAuthentication pode responder 403 quando não há
        # credenciais; o requisito é impedir o acesso ao conteúdo.
        self.assertEqual(resposta.status_code, 403)

    def test_usuario_inativado_no_banco_nao_acessa_conteudo(self):
        self.client.force_authenticate(user=self.admin)

        # Mantém a instância autenticada em memória ativa para comprovar
        # que a view reconsulta o estado atual do usuário no banco.
        Usuario.objects.filter(pk=self.admin.pk).update(is_active=False)

        with patch(
            "apps.documentacao_clinica.conteudo_api.storage.abrir_arquivo",
        ) as abrir:
            resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 403)
        abrir.assert_not_called()

    def test_arquivo_em_quarentena_nao_entrega_conteudo(self):
        self.arquivo.status = ArquivoClinico.Status.QUARENTENA
        self.arquivo.save()

        self.client.force_authenticate(user=self.admin)

        with patch(
            "apps.documentacao_clinica.conteudo_api.storage.abrir_arquivo",
        ) as abrir:
            resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 404)
        abrir.assert_not_called()

    def test_superusuario_sem_permissao_view_nao_acessa_conteudo(self):
        superusuario = Usuario.objects.create_user(
            email="conteudo.super@teste.com",
            password="senha123",
            tipo="ADMIN",
            is_superuser=True,
            is_staff=True,
        )
        self.client.force_authenticate(user=superusuario)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 403)

    def test_usuario_sem_permissao_nao_acessa_conteudo(self):
        usuario = Usuario.objects.create_user(
            email="conteudo.sempermissao@teste.com",
            password="senha123",
            tipo="ADMIN",
        )
        self.client.force_authenticate(user=usuario)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 403)

    def test_dentista_com_evolucao_valida_pode_visualizar_conteudo(self):
        self.client.force_authenticate(user=self.dentista)

        with patch(
            "apps.documentacao_clinica.conteudo_api.storage.abrir_arquivo",
            side_effect=self.abrir_conteudo_simulado,
        ) as abrir:
            resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(self.consumir_resposta(resposta), b"conteudo-teste")
        abrir.assert_called_once_with(self.arquivo.storage_key)

        self.assertTrue(
            HistoricoArquivoClinico.objects.filter(
                arquivo=self.arquivo,
                usuario=self.dentista,
                tipo_evento=HistoricoArquivoClinico.TipoEvento.VISUALIZACAO,
            ).exists()
        )

    def test_dentista_com_evolucao_valida_pode_baixar_conteudo(self):
        self.client.force_authenticate(user=self.dentista)

        with patch(
            "apps.documentacao_clinica.conteudo_api.storage.abrir_arquivo",
            side_effect=self.abrir_conteudo_simulado,
        ) as abrir:
            resposta = self.client.get(self.url + "?download=1")

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(self.consumir_resposta(resposta), b"conteudo-teste")
        self.assertIn("attachment", resposta["Content-Disposition"])
        abrir.assert_called_once_with(self.arquivo.storage_key)

        self.assertTrue(
            HistoricoArquivoClinico.objects.filter(
                arquivo=self.arquivo,
                usuario=self.dentista,
                tipo_evento=HistoricoArquivoClinico.TipoEvento.DOWNLOAD,
            ).exists()
        )

    def test_dentista_com_consulta_mas_sem_evolucao_nao_acessa_conteudo(self):
        self.evolucao.delete()
        self.client.force_authenticate(user=self.dentista)

        with patch(
            "apps.documentacao_clinica.conteudo_api.storage.abrir_arquivo",
        ) as abrir:
            resposta_visualizacao = self.client.get(self.url)
            resposta_download = self.client.get(self.url + "?download=1")

        self.assertEqual(resposta_visualizacao.status_code, 403)
        self.assertEqual(resposta_download.status_code, 403)
        abrir.assert_not_called()

        self.assertFalse(
            HistoricoArquivoClinico.objects.filter(
                arquivo=self.arquivo,
                usuario=self.dentista,
            ).exists()
        )

    def test_dentista_sem_vinculo_nao_acessa_conteudo(self):
        self.client.force_authenticate(user=self.outro_dentista)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 403)

    def test_consulta_cancelada_bloqueia_visualizacao_e_download(self):
        consulta = self.evolucao.consulta
        consulta.status = "CANCELADA"
        consulta.save(update_fields=["status"])

        self.client.force_authenticate(user=self.dentista)

        with patch(
            "apps.documentacao_clinica.conteudo_api.storage.abrir_arquivo",
        ) as abrir:
            resposta_visualizacao = self.client.get(self.url)
            resposta_download = self.client.get(self.url + "?download=1")

        self.assertEqual(resposta_visualizacao.status_code, 403)
        self.assertEqual(resposta_download.status_code, 403)
        abrir.assert_not_called()

        self.assertFalse(
            HistoricoArquivoClinico.objects.filter(
                arquivo=self.arquivo,
                usuario=self.dentista,
            ).exists()
        )

    def test_consulta_faltou_bloqueia_visualizacao_e_download(self):
        consulta = self.evolucao.consulta
        consulta.status = "FALTOU"
        consulta.save(update_fields=["status"])

        self.client.force_authenticate(user=self.dentista)

        with patch(
            "apps.documentacao_clinica.conteudo_api.storage.abrir_arquivo",
        ) as abrir:
            resposta_visualizacao = self.client.get(self.url)
            resposta_download = self.client.get(self.url + "?download=1")

        self.assertEqual(resposta_visualizacao.status_code, 403)
        self.assertEqual(resposta_download.status_code, 403)
        abrir.assert_not_called()

        self.assertFalse(
            HistoricoArquivoClinico.objects.filter(
                arquivo=self.arquivo,
                usuario=self.dentista,
            ).exists()
        )

    def test_arquivo_excluido_nao_entrega_conteudo(self):
        self.arquivo.status = ArquivoClinico.Status.EXCLUIDO
        self.arquivo.excluido_em = timezone.now()
        self.arquivo.save()

        self.client.force_authenticate(user=self.admin)

        with patch(
            "apps.documentacao_clinica.conteudo_api.storage.abrir_arquivo",
        ) as abrir:
            resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 404)
        abrir.assert_not_called()

    def test_parametro_download_invalido_e_rejeitado(self):
        self.client.force_authenticate(user=self.admin)

        resposta = self.client.get(self.url + "?download=sim")

        self.assertEqual(resposta.status_code, 400)

    def test_falha_no_historico_nao_entrega_conteudo(self):
        self.client.force_authenticate(user=self.admin)

        with patch(
            "apps.documentacao_clinica.conteudo_api.storage.abrir_arquivo",
            side_effect=self.abrir_conteudo_simulado,
        ), patch(
            "apps.documentacao_clinica.conteudo_api.registrar_historico",
            side_effect=RuntimeError("Falha simulada no histórico"),
        ):
            with self.assertRaises(RuntimeError):
                self.client.get(self.url)
