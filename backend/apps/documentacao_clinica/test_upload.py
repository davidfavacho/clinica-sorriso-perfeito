import hashlib
import io
import os
import tempfile
from datetime import date, time

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse

from PIL import Image
from pypdf import PdfWriter

from rest_framework.test import APITestCase, APIClient

from apps.agenda.models import Consulta
from apps.documentacao_clinica import storage
from apps.documentacao_clinica.models import (
    ArquivoClinico,
    HistoricoArquivoClinico,
)
from apps.pacientes.models import Paciente
from apps.profissionais.models import Profissional
from apps.prontuarios.models import Prontuario, EvolucaoClinica


Usuario = get_user_model()


@override_settings(CLINICAL_FILE_STORAGE_BACKEND="local")
class ArquivoClinicoUploadTests(APITestCase):

    def setUp(self):
        self.diretorio_temporario = tempfile.TemporaryDirectory()
        self.addCleanup(self.diretorio_temporario.cleanup)

        patcher = patch.dict(
            os.environ,
            {
                "CLINICAL_FILE_STORAGE_ROOT":
                    self.diretorio_temporario.name
            },
        )
        patcher.start()
        self.addCleanup(patcher.stop)

        self.usuario = Usuario.objects.create_user(
            email="upload.dentista@teste.com",
            password="senha123",
            tipo="DENTISTA",
        )

        self.permissao_add = Permission.objects.get(
            content_type__app_label="documentacao_clinica",
            content_type__model="arquivoclinico",
            codename="add_arquivoclinico",
        )
        self.usuario.user_permissions.add(self.permissao_add)

        self.profissional = Profissional.objects.create(
            nome_completo="Dentista Upload",
            cro="CRO-UP-100",
            telefone="91999990000",
            email="upload.dentista@teste.com",
            usuario=self.usuario,
        )

        self.paciente = Paciente.objects.create(
            nome_completo="Paciente Teste Upload",
            telefone="91988887777",
        )

        self.consulta = Consulta.objects.create(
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
            consulta=self.consulta,
            profissional=self.profissional,
            queixa_principal="Avaliação odontológica.",
            diagnostico="Avaliação clínica.",
            procedimento_realizado="Exame clínico.",
            evolucao="Paciente avaliado pelo profissional.",
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.usuario)
        self.url = reverse("arquivo-clinico-upload")

    def imagem_jpeg(self):
        buffer = io.BytesIO()
        Image.new("RGB", (32, 32), "white").save(
            buffer,
            format="JPEG",
        )
        return buffer.getvalue()

    def pdf_valido(self):
        escritor = PdfWriter()
        escritor.add_blank_page(width=72, height=72)

        buffer = io.BytesIO()
        escritor.write(buffer)
        return buffer.getvalue()

    def enviar(self, conteudo=None, nome="foto.jpg", mime="image/jpeg",
               **campos):
        if conteudo is None:
            conteudo = self.imagem_jpeg()

        arquivo = SimpleUploadedFile(
            nome,
            conteudo,
            content_type=mime,
        )

        dados = {
            "arquivo": arquivo,
            "prontuario": str(self.prontuario.pk),
            "categoria": ArquivoClinico.Categoria.FOTO_ANTES,
            "evolucao": str(self.evolucao.pk),
            "consulta": str(self.consulta.pk),
        }
        dados.update(campos)

        return self.client.post(
            self.url,
            dados,
            format="multipart",
        )

    def test_upload_jpeg_cria_arquivo_privado_e_historico(self):
        conteudo = self.imagem_jpeg()

        response = self.enviar(conteudo=conteudo)

        self.assertEqual(response.status_code, 201)

        objeto = ArquivoClinico.objects.get()
        self.assertEqual(objeto.status, ArquivoClinico.Status.ATIVO)
        self.assertEqual(objeto.mime_type, "image/jpeg")
        self.assertEqual(objeto.tamanho_bytes, len(conteudo))
        self.assertEqual(
            objeto.checksum_sha256,
            hashlib.sha256(conteudo).hexdigest(),
        )
        self.assertTrue(storage.arquivo_existe(objeto.storage_key))

        with storage.abrir_arquivo(objeto.storage_key) as salvo:
            self.assertEqual(salvo.read(), conteudo)

        self.assertEqual(
            set(
                HistoricoArquivoClinico.objects.filter(
                    arquivo=objeto
                ).values_list("tipo_evento", flat=True)
            ),
            {
                HistoricoArquivoClinico.TipoEvento.CADASTRO,
                HistoricoArquivoClinico.TipoEvento.ATIVACAO,
            },
        )

        self.assertNotIn("storage_key", response.data)
        self.assertNotIn("checksum_sha256", response.data)

    def test_upload_pdf_valido(self):
        response = self.enviar(
            conteudo=self.pdf_valido(),
            nome="laudo.pdf",
            mime="application/pdf",
            categoria=ArquivoClinico.Categoria.DOCUMENTO,
        )

        self.assertEqual(response.status_code, 201)

        objeto = ArquivoClinico.objects.get()
        self.assertEqual(objeto.mime_type, "application/pdf")
        self.assertTrue(storage.arquivo_existe(objeto.storage_key))

    def test_dentista_nao_pode_enviar_arquivo_sem_evolucao(self):
        response = self.enviar(evolucao="")

        self.assertEqual(response.status_code, 400)
        self.assertIn("evolucao", response.data)
        self.assertEqual(ArquivoClinico.objects.count(), 0)

    def test_upload_com_evolucao_sem_consulta(self):
        evolucao = EvolucaoClinica.objects.create(
            prontuario=self.prontuario,
            profissional=self.profissional,
            queixa_principal="Atendimento sem agendamento.",
            diagnostico="Avaliação clínica.",
            procedimento_realizado="Exame clínico.",
            evolucao="Atendimento efetivamente registrado.",
        )

        response = self.enviar(
            evolucao=str(evolucao.pk),
            consulta="",
        )

        self.assertEqual(response.status_code, 201)

        objeto = ArquivoClinico.objects.get()
        self.assertEqual(objeto.evolucao_id, evolucao.pk)
        self.assertIsNone(objeto.consulta_id)

    def test_rejeita_pdf_corrompido(self):
        response = self.enviar(
            conteudo=b"%PDF-1.7\nconteudo que nao e um PDF valido",
            nome="falso.pdf",
            mime="application/pdf",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(ArquivoClinico.objects.count(), 0)

    def test_rejeita_arquivo_que_nao_e_imagem_nem_pdf(self):
        response = self.enviar(
            conteudo=b"texto comum sem formato de imagem",
            nome="documento.txt",
            mime="text/plain",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(ArquivoClinico.objects.count(), 0)

    def test_rejeita_arquivo_acima_do_limite(self):
        with patch(
            "apps.documentacao_clinica.upload_api.LIMITE_ARQUIVO",
            100,
        ):
            response = self.enviar()

        self.assertEqual(response.status_code, 400)
        self.assertEqual(ArquivoClinico.objects.count(), 0)

    def test_dentista_sem_permissao_add_recebe_403(self):
        outro = Usuario.objects.create_user(
            email="sem.add@teste.com",
            password="senha123",
            tipo="DENTISTA",
        )
        Profissional.objects.create(
            nome_completo="Dentista Sem Add",
            cro="CRO-UP-200",
            telefone="91999991111",
            email="sem.add@teste.com",
            usuario=outro,
        )

        self.client.force_authenticate(user=outro)
        response = self.enviar()

        self.assertEqual(response.status_code, 403)
        self.assertEqual(ArquivoClinico.objects.count(), 0)

    def test_superusuario_sem_permissao_add_recebe_403(self):
        admin = Usuario.objects.create_user(
            email="superadmin.upload@teste.com",
            password="senha123",
            tipo="ADMIN",
        )
        admin.is_superuser = True
        admin.is_staff = True
        admin.save(update_fields=["is_superuser", "is_staff"])

        self.client.force_authenticate(user=admin)
        response = self.enviar()

        self.assertEqual(response.status_code, 403)
        self.assertEqual(ArquivoClinico.objects.count(), 0)

    def test_dentista_sem_vinculo_com_paciente_recebe_404(self):
        outro_paciente = Paciente.objects.create(
            nome_completo="Paciente Sem Vínculo",
            telefone="91988886666",
        )
        outro_prontuario = Prontuario.objects.create(
            paciente=outro_paciente,
        )

        arquivo = SimpleUploadedFile(
            "foto.jpg",
            self.imagem_jpeg(),
            content_type="image/jpeg",
        )

        response = self.client.post(
            self.url,
            {
                "arquivo": arquivo,
                "prontuario": str(outro_prontuario.pk),
                "categoria": ArquivoClinico.Categoria.FOTO_ANTES,
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(ArquivoClinico.objects.count(), 0)

    def test_falha_ambigua_no_upload_tenta_compensacao(self):
        self.client.raise_request_exception = False

        erro = storage.ErroUploadArmazenamentoClinico(
            "Falha de comunicação simulada",
            objeto_pode_existir=True,
        )

        with patch(
            "apps.documentacao_clinica.upload_api.storage.salvar_arquivo",
            side_effect=erro,
        ), patch(
            "apps.documentacao_clinica.upload_api.storage.excluir_arquivo_fisico"
        ) as excluir:
            response = self.enviar()

        self.assertEqual(response.status_code, 500)
        self.assertEqual(ArquivoClinico.objects.count(), 0)
        excluir.assert_called_once()

    def test_colisao_de_chave_nao_tenta_excluir_objeto_existente(self):
        self.client.raise_request_exception = False

        erro = storage.ErroUploadArmazenamentoClinico(
            "Chave já existente",
            objeto_pode_existir=False,
        )

        with patch(
            "apps.documentacao_clinica.upload_api.storage.salvar_arquivo",
            side_effect=erro,
        ), patch(
            "apps.documentacao_clinica.upload_api.storage.excluir_arquivo_fisico"
        ) as excluir:
            response = self.enviar()

        self.assertEqual(response.status_code, 500)
        self.assertEqual(ArquivoClinico.objects.count(), 0)
        excluir.assert_not_called()

    def test_falha_na_compensacao_preserva_erro_original(self):
        self.client.raise_request_exception = False

        erro_original = storage.ErroUploadArmazenamentoClinico(
            "Falha original de comunicação",
            objeto_pode_existir=True,
        )

        with patch(
            "apps.documentacao_clinica.upload_api.storage.salvar_arquivo",
            side_effect=erro_original,
        ), patch(
            "apps.documentacao_clinica.upload_api.storage.excluir_arquivo_fisico",
            side_effect=RuntimeError("Falha simulada na exclusão"),
        ) as excluir:
            response = self.enviar()

        self.assertEqual(response.status_code, 500)
        self.assertEqual(ArquivoClinico.objects.count(), 0)
        excluir.assert_called_once()

    def test_falha_no_upload_nao_tenta_excluir_chave(self):
        self.client.raise_request_exception = False

        with patch(
            "apps.documentacao_clinica.upload_api.storage.salvar_arquivo",
            side_effect=storage.ErroArmazenamentoClinico(
                "Falha simulada durante envio"
            ),
        ), patch(
            "apps.documentacao_clinica.upload_api.storage.excluir_arquivo_fisico"
        ) as excluir:
            response = self.enviar()

        self.assertEqual(response.status_code, 500)
        self.assertEqual(ArquivoClinico.objects.count(), 0)
        excluir.assert_not_called()

    def test_falha_no_historico_compensa_upload_confirmado(self):
        self.client.raise_request_exception = False

        with patch(
            "apps.documentacao_clinica.upload_api.storage.salvar_arquivo",
            return_value="arquivo-remoto-confirmado.pdf",
        ), patch(
            "apps.documentacao_clinica.upload_api.registrar_historico",
            side_effect=RuntimeError("Falha simulada no histórico"),
        ), patch(
            "apps.documentacao_clinica.upload_api.storage.excluir_arquivo_fisico"
        ) as excluir:
            response = self.enviar()

        self.assertEqual(response.status_code, 500)
        self.assertEqual(ArquivoClinico.objects.count(), 0)
        excluir.assert_called_once()

    def test_falha_no_historico_remove_binario(self):
        self.client.raise_request_exception = False

        with patch(
            "apps.documentacao_clinica.upload_api.registrar_historico",
            side_effect=RuntimeError("Falha simulada no histórico"),
        ):
            response = self.enviar()

        self.assertEqual(response.status_code, 500)
        self.assertEqual(ArquivoClinico.objects.count(), 0)
        self.assertEqual(os.listdir(self.diretorio_temporario.name), [])
