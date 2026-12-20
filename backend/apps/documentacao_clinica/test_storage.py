import os
import stat
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings

from apps.documentacao_clinica import storage


class ArmazenamentoClinicoTests(SimpleTestCase):

    def setUp(self):
        super().setUp()

        self.override_storage = override_settings(
            CLINICAL_FILE_STORAGE_BACKEND="local"
        )
        self.override_storage.enable()
        self.addCleanup(self.override_storage.disable)

        self.diretorio = tempfile.TemporaryDirectory(
            prefix="teste-storage-clinica-"
        )
        self.patch_env = patch.dict(
            os.environ,
            {
                "CLINICAL_FILE_STORAGE_ROOT": self.diretorio.name,
            },
        )
        self.patch_env.start()
        self.addCleanup(self.patch_env.stop)
        self.addCleanup(self.diretorio.cleanup)

        self.chave = "arquivo-ficticio-123.bin"
        self.conteudo = b"CONTEUDO FICTICIO PARA TESTE"

    def criar_upload(self, conteudo=None):
        if conteudo is None:
            conteudo = self.conteudo

        return SimpleUploadedFile(
            "documento-teste.bin",
            conteudo,
            content_type="application/octet-stream",
        )

    def test_salva_e_le_conteudo_integral(self):
        storage.salvar_arquivo(
            self.chave,
            self.criar_upload(),
        )

        self.assertTrue(storage.arquivo_existe(self.chave))

        with storage.abrir_arquivo(self.chave) as arquivo:
            self.assertEqual(arquivo.read(), self.conteudo)

    def test_arquivo_e_criado_com_permissao_restrita(self):
        storage.salvar_arquivo(
            self.chave,
            self.criar_upload(),
        )

        caminho = Path(self.diretorio.name) / self.chave
        modo = stat.S_IMODE(caminho.stat().st_mode)

        self.assertEqual(modo, 0o600)

    def test_diretorio_privado_tem_permissao_restrita(self):
        storage.salvar_arquivo(
            self.chave,
            self.criar_upload(),
        )

        modo = stat.S_IMODE(
            Path(self.diretorio.name).stat().st_mode
        )

        self.assertEqual(modo, 0o700)

    def test_nao_permite_sobrescrever_chave_existente(self):
        storage.salvar_arquivo(
            self.chave,
            self.criar_upload(),
        )

        with self.assertRaises(
            storage.ErroArmazenamentoClinico
        ):
            storage.salvar_arquivo(
                self.chave,
                self.criar_upload(b"OUTRO CONTEUDO"),
            )

        with storage.abrir_arquivo(self.chave) as arquivo:
            self.assertEqual(arquivo.read(), self.conteudo)

    def test_rejeita_chaves_com_caminhos(self):
        chaves_invalidas = [
            "../fora.bin",
            "/tmp/fora.bin",
            "pasta/arquivo.bin",
            r"pasta\\arquivo.bin",
            ".",
            "..",
            "",
        ]

        for chave in chaves_invalidas:
            with self.subTest(chave=chave):
                with self.assertRaises(
                    storage.ErroArmazenamentoClinico
                ):
                    storage.abrir_arquivo(chave)

    def test_rejeita_link_simbolico(self):
        alvo = Path(self.diretorio.name) / "alvo.bin"
        alvo.write_bytes(b"CONTEUDO EXTERNO")

        link = Path(self.diretorio.name) / "atalho.bin"
        link.symlink_to(alvo)

        with self.assertRaises(
            storage.ErroArmazenamentoClinico
        ):
            storage.abrir_arquivo("atalho.bin")

    def test_informa_arquivo_inexistente(self):
        self.assertFalse(
            storage.arquivo_existe("nao-existe.bin")
        )

        with self.assertRaises(FileNotFoundError):
            storage.abrir_arquivo("nao-existe.bin")

    def test_exclusao_fisica_remove_somente_chave_informada(self):
        storage.salvar_arquivo(
            self.chave,
            self.criar_upload(),
        )

        outra_chave = "outro-arquivo.bin"
        storage.salvar_arquivo(
            outra_chave,
            self.criar_upload(b"OUTRO"),
        )

        storage.excluir_arquivo_fisico(self.chave)

        self.assertFalse(storage.arquivo_existe(self.chave))
        self.assertTrue(storage.arquivo_existe(outra_chave))
