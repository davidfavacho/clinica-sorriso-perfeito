from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import uuid

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, override_settings

from storage3.exceptions import StorageApiError

from apps.site_institucional import (
    image_storage_backend,
    image_storage_supabase,
)


CHAVE = f"{uuid.uuid4().hex}.png"


@override_settings(
    INSTITUTIONAL_IMAGE_STORAGE_BACKEND="supabase",
    INSTITUTIONAL_IMAGE_STORAGE_BUCKET="imagens-institucionais",
    INSTITUTIONAL_IMAGE_MAX_BYTES=10 * 1024 * 1024,
    SUPABASE_URL="https://exemplo.supabase.co",
    SUPABASE_SECRET_KEY="chave-ficticia-de-teste",
)
class ArmazenamentoSupabaseInstitucionalTests(SimpleTestCase):

    def setUp(self):
        self.bucket = MagicMock()
        self.cliente = MagicMock()
        self.cliente.storage.from_.return_value = self.bucket

        def criar_cliente_simulado(url, chave, options):
            self.cliente.options = SimpleNamespace(
                headers={**options.headers, "apiKey": chave}
            )
            return self.cliente

        self.patch_cliente = patch(
            "supabase.create_client",
            side_effect=criar_cliente_simulado,
        )
        self.criar_cliente = self.patch_cliente.start()
        self.addCleanup(self.patch_cliente.stop)

    def test_cliente_usa_api_key_sem_authorization_bearer(self):
        bucket = image_storage_supabase._obter_bucket()

        self.assertIs(bucket, self.bucket)
        self.criar_cliente.assert_called_once()

        args, kwargs = self.criar_cliente.call_args
        self.assertEqual(args[0], "https://exemplo.supabase.co")
        self.assertEqual(args[1], "chave-ficticia-de-teste")

        opcoes = kwargs["options"]
        self.assertFalse(opcoes.auto_refresh_token)
        self.assertFalse(opcoes.persist_session)
        self.assertEqual(opcoes.headers["Authorization"], "")

        self.assertIn("apiKey", self.cliente.options.headers)
        self.assertNotIn("Authorization", self.cliente.options.headers)

        self.cliente.storage.from_.assert_called_once_with(
            "imagens-institucionais"
        )

    def test_upload_envia_bytes_mime_e_sem_upsert(self):
        resultado = image_storage_supabase.salvar_arquivo(
            CHAVE,
            b"PNG FICTICIO",
            "image/png",
        )

        self.assertEqual(resultado, CHAVE)
        self.bucket.upload.assert_called_once_with(
            CHAVE,
            b"PNG FICTICIO",
            file_options={
                "content-type": "image/png",
                "upsert": "false",
            },
        )

    def test_falha_ambigua_de_rede_indica_que_objeto_pode_existir(self):
        self.bucket.upload.side_effect = RuntimeError(
            "Conexão interrompida após envio"
        )

        with self.assertRaises(
            image_storage_supabase.ErroUploadImagemInstitucional
        ) as contexto:
            image_storage_supabase.salvar_arquivo(
                CHAVE,
                b"PNG FICTICIO",
                "image/png",
            )

        self.assertTrue(contexto.exception.objeto_pode_existir)

    def test_colisao_409_nao_indica_objeto_criado_por_esta_tentativa(self):
        self.bucket.upload.side_effect = StorageApiError(
            "Duplicate",
            "Duplicate",
            409,
        )

        with self.assertRaises(
            image_storage_supabase.ErroUploadImagemInstitucional
        ) as contexto:
            image_storage_supabase.salvar_arquivo(
                CHAVE,
                b"PNG FICTICIO",
                "image/png",
            )

        self.assertFalse(contexto.exception.objeto_pode_existir)

    def test_falha_antes_do_upload_nao_indica_objeto_remoto(self):
        with patch(
            "apps.site_institucional.image_storage_supabase._obter_bucket",
            side_effect=ValidationError("Falha de configuração."),
        ):
            with self.assertRaises(ValidationError):
                image_storage_supabase.salvar_arquivo(
                    CHAVE,
                    b"PNG FICTICIO",
                    "image/png",
                )

        self.bucket.upload.assert_not_called()

    def test_download_retorna_stream_binario(self):
        self.bucket.download.return_value = b"PNG FICTICIO"

        with image_storage_supabase.abrir_arquivo(CHAVE) as arquivo:
            self.assertIsInstance(arquivo, BytesIO)
            self.assertEqual(arquivo.read(), b"PNG FICTICIO")

    def test_download_404_gera_file_not_found(self):
        self.bucket.download.side_effect = StorageApiError(
            "Object not found",
            "not_found",
            404,
        )

        with self.assertRaises(FileNotFoundError):
            image_storage_supabase.abrir_arquivo(CHAVE)

    def test_info_404_retorna_false(self):
        self.bucket.info.side_effect = StorageApiError(
            "Object not found",
            "not_found",
            404,
        )

        self.assertFalse(image_storage_supabase.arquivo_existe(CHAVE))

    def test_info_sucesso_retorna_true(self):
        self.bucket.info.return_value = {"name": CHAVE}

        self.assertTrue(image_storage_supabase.arquivo_existe(CHAVE))

    def test_falha_de_autenticacao_nao_e_tratada_como_ausencia(self):
        self.bucket.info.side_effect = StorageApiError(
            "Unauthorized",
            "Unauthorized",
            401,
        )

        with self.assertRaises(ValidationError):
            image_storage_supabase.arquivo_existe(CHAVE)

    def test_exclusao_remove_somente_a_chave_informada(self):
        resultado = image_storage_supabase.excluir_arquivo_fisico(CHAVE)

        self.assertTrue(resultado)
        self.bucket.remove.assert_called_once_with([CHAVE])

    def test_chave_com_traversal_e_rejeitada_antes_do_supabase(self):
        with self.assertRaises(ValidationError):
            image_storage_supabase.abrir_arquivo("../fora.png")

        self.criar_cliente.assert_not_called()

    def test_extensao_nao_permitida_e_rejeitada(self):
        with self.assertRaises(ValidationError):
            image_storage_supabase.salvar_arquivo(
                f"{uuid.uuid4().hex}.svg",
                b"SVG",
                "image/svg+xml",
            )

        self.criar_cliente.assert_not_called()

    def test_conteudo_vazio_e_rejeitado(self):
        with self.assertRaises(ValidationError):
            image_storage_supabase.salvar_arquivo(
                CHAVE,
                b"",
                "image/png",
            )

        self.criar_cliente.assert_not_called()

    def test_tipo_mime_nao_permitido_e_rejeitado(self):
        with self.assertRaises(ValidationError):
            image_storage_supabase.salvar_arquivo(
                CHAVE,
                b"CONTEUDO",
                "application/pdf",
            )

        self.criar_cliente.assert_not_called()

    def test_supabase_sem_credenciais_falha_fechado(self):
        with override_settings(SUPABASE_SECRET_KEY=""):
            with self.assertRaises(ValidationError):
                image_storage_supabase.abrir_arquivo(CHAVE)

        self.criar_cliente.assert_not_called()


class SeletorArmazenamentoInstitucionalTests(SimpleTestCase):

    @override_settings(INSTITUTIONAL_IMAGE_STORAGE_BACKEND="local")
    def test_modo_local_encaminha_para_armazenamento_local(self):
        with patch(
            "apps.site_institucional.image_storage_backend.image_storage.salvar_arquivo",
            return_value=CHAVE,
        ) as salvar:
            resultado = image_storage_backend.salvar_arquivo(
                CHAVE,
                b"PNG FICTICIO",
                "image/png",
            )

        self.assertEqual(resultado, CHAVE)
        salvar.assert_called_once_with(CHAVE, b"PNG FICTICIO")

    @override_settings(INSTITUTIONAL_IMAGE_STORAGE_BACKEND="supabase")
    def test_modo_supabase_encaminha_para_adaptador_remoto(self):
        with patch(
            "apps.site_institucional.image_storage_supabase.salvar_arquivo",
            return_value=CHAVE,
        ) as salvar:
            resultado = image_storage_backend.salvar_arquivo(
                CHAVE,
                b"PNG FICTICIO",
                "image/png",
            )

        self.assertEqual(resultado, CHAVE)
        salvar.assert_called_once_with(
            CHAVE,
            b"PNG FICTICIO",
            "image/png",
        )

    @override_settings(INSTITUTIONAL_IMAGE_STORAGE_BACKEND="desconhecido")
    def test_backend_desconhecido_falha_fechado(self):
        with self.assertRaises(ValidationError):
            image_storage_backend.abrir_arquivo(CHAVE)
