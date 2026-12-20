from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase, override_settings

from storage3.exceptions import StorageApiError

from apps.documentacao_clinica import storage


@override_settings(
    CLINICAL_FILE_STORAGE_BACKEND="supabase",
    SUPABASE_URL="https://exemplo.supabase.co",
    SUPABASE_SECRET_KEY="chave-ficticia-de-teste",
    SUPABASE_STORAGE_BUCKET="arquivos-clinicos",
)
class ArmazenamentoSupabaseTests(SimpleTestCase):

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
        bucket = storage._obter_bucket_supabase()

        self.assertIs(bucket, self.bucket)
        self.criar_cliente.assert_called_once()

        args, kwargs = self.criar_cliente.call_args
        self.assertEqual(args[0], "https://exemplo.supabase.co")
        self.assertEqual(args[1], "chave-ficticia-de-teste")

        opcoes = kwargs["options"]
        self.assertFalse(opcoes.auto_refresh_token)
        self.assertFalse(opcoes.persist_session)
        self.assertEqual(opcoes.headers["Authorization"], "")

        # O Storage recebe apiKey e não recebe Authorization.
        self.assertIn("apiKey", self.cliente.options.headers)
        self.assertNotIn("Authorization", self.cliente.options.headers)

    def test_upload_envia_bytes_mime_e_sem_upsert(self):
        arquivo = BytesIO(b"CONTEUDO FICTICIO")

        resultado = storage.salvar_arquivo(
            "teste.pdf",
            arquivo,
            content_type="application/pdf",
        )

        self.assertEqual(resultado, "teste.pdf")
        self.bucket.upload.assert_called_once_with(
            "teste.pdf",
            b"CONTEUDO FICTICIO",
            file_options={
                "content-type": "application/pdf",
                "upsert": "false",
            },
        )
        self.cliente.storage.from_.assert_called_once_with(
            "arquivos-clinicos"
        )

    def test_falha_ambigua_de_rede_indica_que_objeto_pode_existir(self):
        self.bucket.upload.side_effect = RuntimeError(
            "Conexão interrompida após envio"
        )

        with self.assertRaises(
            storage.ErroUploadArmazenamentoClinico
        ) as contexto:
            storage.salvar_arquivo(
                "teste.pdf",
                BytesIO(b"CONTEUDO FICTICIO"),
                content_type="application/pdf",
            )

        self.assertTrue(contexto.exception.objeto_pode_existir)

    def test_colisao_de_chave_nao_indica_objeto_criado_por_esta_tentativa(self):
        self.bucket.upload.side_effect = StorageApiError(
            "Duplicate",
            "Duplicate",
            409,
        )

        with self.assertRaises(
            storage.ErroUploadArmazenamentoClinico
        ) as contexto:
            storage.salvar_arquivo(
                "teste.pdf",
                BytesIO(b"CONTEUDO FICTICIO"),
                content_type="application/pdf",
            )

        self.assertFalse(contexto.exception.objeto_pode_existir)

    def test_falha_antes_do_upload_nao_indica_objeto_remoto(self):
        with patch(
            "apps.documentacao_clinica.storage._obter_bucket_supabase",
            side_effect=storage.ErroArmazenamentoClinico(
                "Falha de configuração"
            ),
        ):
            with self.assertRaises(storage.ErroArmazenamentoClinico) as contexto:
                storage.salvar_arquivo(
                    "teste.pdf",
                    BytesIO(b"CONTEUDO FICTICIO"),
                    content_type="application/pdf",
                )

        self.assertFalse(
            getattr(contexto.exception, "objeto_pode_existir", False)
        )
        self.bucket.upload.assert_not_called()

    def test_download_retorna_stream_binario(self):
        self.bucket.download.return_value = b"PDF FICTICIO"

        with storage.abrir_arquivo("teste.pdf") as arquivo:
            self.assertEqual(arquivo.read(), b"PDF FICTICIO")

    def test_download_404_gera_file_not_found(self):
        self.bucket.download.side_effect = StorageApiError(
            "Object not found",
            "not_found",
            404,
        )

        with self.assertRaises(FileNotFoundError):
            storage.abrir_arquivo("ausente.pdf")

    def test_info_404_retorna_false(self):
        self.bucket.info.side_effect = StorageApiError(
            "Object not found",
            "not_found",
            404,
        )

        self.assertFalse(storage.arquivo_existe("ausente.pdf"))

    def test_info_sucesso_retorna_true(self):
        self.bucket.info.return_value = {"name": "teste.pdf"}

        self.assertTrue(storage.arquivo_existe("teste.pdf"))

    def test_falha_de_autenticacao_nao_e_tratada_como_ausencia(self):
        self.bucket.info.side_effect = StorageApiError(
            "Unauthorized",
            "Unauthorized",
            401,
        )

        with self.assertRaises(storage.ErroArmazenamentoClinico):
            storage.arquivo_existe("teste.pdf")

    def test_exclusao_remove_somente_a_chave_informada(self):
        storage.excluir_arquivo_fisico("teste.pdf")
        self.bucket.remove.assert_called_once_with(["teste.pdf"])

    def test_chave_com_traversal_e_rejeitada_antes_do_supabase(self):
        with self.assertRaises(storage.ErroArmazenamentoClinico):
            storage.abrir_arquivo("../fora.pdf")

        self.criar_cliente.assert_not_called()

    def test_supabase_sem_credenciais_falha_fechado(self):
        with override_settings(SUPABASE_SECRET_KEY=""):
            with self.assertRaises(storage.ErroArmazenamentoClinico):
                storage.abrir_arquivo("teste.pdf")

        self.criar_cliente.assert_not_called()
