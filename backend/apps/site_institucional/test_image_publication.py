import hashlib
import uuid
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.site_institucional.models import (
    ConteudoInstitucional,
    ImagemInstitucional,
    VersaoConteudoInstitucional,
    VinculoImagemConteudo,
)
from apps.site_institucional.image_services import (
    arquivar_imagem,
    criar_imagem,
    vincular_imagem_a_versao_conteudo,
)
from apps.site_institucional.services import (
    criar_conteudo,
    publicar_versao,
    restaurar_versao_anterior,
    salvar_rascunho,
)


User = get_user_model()


class IntegracaoImagemPublicacaoTests(TestCase):

    def setUp(self):
        self.usuario = User.objects.create_superuser(
            email="imagem.publicacao@teste.com",
            password="SenhaTeste123!",
            first_name="Publicação",
        )

    def criar_conteudo_com_rascunho(self):
        conteudo = criar_conteudo(
            usuario=self.usuario,
            tipo=ConteudoInstitucional.Tipo.SOBRE,
            chave=f"pagina-{uuid.uuid4().hex[:12]}",
            titulo="Página de teste",
            dados={"texto": "Conteúdo inicial"},
        )
        versao = conteudo.versoes.get(numero=1)
        return conteudo, versao

    def criar_imagem(self):
        return criar_imagem(
            usuario=self.usuario,
            titulo="Imagem de teste",
            descricao="Imagem para integração",
            storage_key=uuid.uuid4().hex,
            nome_arquivo="imagem.png",
            mime_type="image/png",
            tamanho_bytes=2048,
            largura=800,
            altura=600,
            checksum_sha256=hashlib.sha256(
                uuid.uuid4().bytes
            ).hexdigest(),
        )

    def vincular(self, imagem, versao):
        return vincular_imagem_a_versao_conteudo(
            versao_conteudo_id=versao.pk,
            versao_imagem_id=imagem.versao_atual_id,
            usuario=self.usuario,
            campo="imagem_destaque",
            posicao=0,
        )

    @patch(
        "apps.site_institucional.image_storage_backend.arquivo_existe",
        return_value=True,
    )
    def test_publicacao_com_imagem_existente(self, arquivo_existe):
        conteudo, versao = self.criar_conteudo_com_rascunho()
        imagem = self.criar_imagem()
        self.vincular(imagem, versao)

        publicada = publicar_versao(
            conteudo_id=conteudo.pk,
            versao_id=versao.pk,
            usuario=self.usuario,
        )

        conteudo.refresh_from_db()

        self.assertEqual(publicada.pk, conteudo.pk)
        self.assertEqual(publicada.status, ConteudoInstitucional.Status.PUBLICADO)
        self.assertEqual(conteudo.status, ConteudoInstitucional.Status.PUBLICADO)
        self.assertEqual(conteudo.versao_publicada_id, versao.pk)
        arquivo_existe.assert_called_once_with(imagem.versao_atual.storage_key)

    def test_publicacao_bloqueia_imagem_arquivada(self):
        conteudo, versao = self.criar_conteudo_com_rascunho()
        imagem = self.criar_imagem()
        self.vincular(imagem, versao)
        arquivar_imagem(imagem_id=imagem.pk, usuario=self.usuario)

        with self.assertRaises(ValidationError):
            publicar_versao(
                conteudo_id=conteudo.pk,
                versao_id=versao.pk,
                usuario=self.usuario,
            )

        conteudo.refresh_from_db()
        versao.refresh_from_db()

        self.assertEqual(conteudo.status, ConteudoInstitucional.Status.RASCUNHO)
        self.assertIsNone(conteudo.versao_publicada_id)
        self.assertEqual(versao.status, VersaoConteudoInstitucional.Status.RASCUNHO)

    @patch(
        "apps.site_institucional.image_storage_backend.arquivo_existe",
        return_value=False,
    )
    def test_publicacao_bloqueia_arquivo_fisico_ausente(self, arquivo_existe):
        conteudo, versao = self.criar_conteudo_com_rascunho()
        imagem = self.criar_imagem()
        self.vincular(imagem, versao)

        with self.assertRaises(ValidationError):
            publicar_versao(
                conteudo_id=conteudo.pk,
                versao_id=versao.pk,
                usuario=self.usuario,
            )

        conteudo.refresh_from_db()
        versao.refresh_from_db()

        self.assertEqual(conteudo.status, ConteudoInstitucional.Status.RASCUNHO)
        self.assertEqual(versao.status, VersaoConteudoInstitucional.Status.RASCUNHO)
        arquivo_existe.assert_called_once()

    @patch(
        "apps.site_institucional.image_storage_backend.arquivo_existe",
        side_effect=ValidationError("Armazenamento indisponível."),
    )
    def test_falha_do_armazenamento_interrompe_publicacao(self, arquivo_existe):
        conteudo, versao = self.criar_conteudo_com_rascunho()
        imagem = self.criar_imagem()
        self.vincular(imagem, versao)

        with self.assertRaises(ValidationError):
            publicar_versao(
                conteudo_id=conteudo.pk,
                versao_id=versao.pk,
                usuario=self.usuario,
            )

        conteudo.refresh_from_db()
        versao.refresh_from_db()

        self.assertEqual(conteudo.status, ConteudoInstitucional.Status.RASCUNHO)
        self.assertEqual(versao.status, VersaoConteudoInstitucional.Status.RASCUNHO)
        arquivo_existe.assert_called_once()

    @patch(
        "apps.site_institucional.image_storage_backend.arquivo_existe",
        return_value=True,
    )
    def test_restauracao_copia_vinculos_da_versao_origem(self, arquivo_existe):
        conteudo, versao_original = self.criar_conteudo_com_rascunho()
        imagem = self.criar_imagem()
        vinculo_original = self.vincular(imagem, versao_original)

        salvar_rascunho(
            conteudo_id=conteudo.pk,
            usuario=self.usuario,
            dados={"texto": "Segunda versão"},
        )

        restaurada = restaurar_versao_anterior(
            conteudo_id=conteudo.pk,
            versao_id=versao_original.pk,
            usuario=self.usuario,
        )

        vinculos_restaurados = VinculoImagemConteudo.objects.filter(
            versao_conteudo=restaurada,
        )

        self.assertEqual(vinculos_restaurados.count(), 1)

        vinculo_restaurado = vinculos_restaurados.get()
        self.assertEqual(
            vinculo_restaurado.versao_imagem_id,
            vinculo_original.versao_imagem_id,
        )
        self.assertEqual(vinculo_restaurado.campo, "imagem_destaque")
        arquivo_existe.assert_called_once_with(imagem.versao_atual.storage_key)

    def test_restauracao_com_imagem_arquivada_faz_rollback(self):
        conteudo, versao_original = self.criar_conteudo_com_rascunho()
        imagem = self.criar_imagem()
        self.vincular(imagem, versao_original)

        salvar_rascunho(
            conteudo_id=conteudo.pk,
            usuario=self.usuario,
            dados={"texto": "Segunda versão"},
        )

        total_antes = VersaoConteudoInstitucional.objects.filter(
            conteudo=conteudo,
        ).count()
        vinculos_antes = VinculoImagemConteudo.objects.filter(
            versao_conteudo__conteudo=conteudo,
        ).count()

        arquivar_imagem(imagem_id=imagem.pk, usuario=self.usuario)

        with self.assertRaises(ValidationError):
            restaurar_versao_anterior(
                conteudo_id=conteudo.pk,
                versao_id=versao_original.pk,
                usuario=self.usuario,
            )

        total_depois = VersaoConteudoInstitucional.objects.filter(
            conteudo=conteudo,
        ).count()

        self.assertEqual(total_depois, total_antes)
        self.assertEqual(
            VinculoImagemConteudo.objects.filter(
                versao_conteudo__conteudo=conteudo,
            ).count(),
            vinculos_antes,
        )

    @patch(
        "apps.site_institucional.image_storage_backend.arquivo_existe",
        return_value=False,
    )
    def test_restauracao_com_arquivo_ausente_faz_rollback(self, arquivo_existe):
        conteudo, versao_original = self.criar_conteudo_com_rascunho()
        imagem = self.criar_imagem()
        self.vincular(imagem, versao_original)

        salvar_rascunho(
            conteudo_id=conteudo.pk,
            usuario=self.usuario,
            dados={"texto": "Segunda versão"},
        )

        total_antes = VersaoConteudoInstitucional.objects.filter(
            conteudo=conteudo,
        ).count()
        vinculos_antes = VinculoImagemConteudo.objects.filter(
            versao_conteudo__conteudo=conteudo,
        ).count()

        with self.assertRaises(ValidationError):
            restaurar_versao_anterior(
                conteudo_id=conteudo.pk,
                versao_id=versao_original.pk,
                usuario=self.usuario,
            )

        total_depois = VersaoConteudoInstitucional.objects.filter(
            conteudo=conteudo,
        ).count()

        self.assertEqual(total_depois, total_antes)
        self.assertEqual(
            VinculoImagemConteudo.objects.filter(
                versao_conteudo__conteudo=conteudo,
            ).count(),
            vinculos_antes,
        )
        arquivo_existe.assert_called_once()
