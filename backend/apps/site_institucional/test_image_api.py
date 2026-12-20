import hashlib
import io
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError as DjangoValidationError
from django.test import override_settings
from PIL import Image

from rest_framework.test import APITestCase, APIClient

from apps.site_institucional.models import (
    HistoricoImagemInstitucional,
    ImagemInstitucional,
    VersaoImagemInstitucional,
)


User = get_user_model()


@override_settings(ROOT_URLCONF="apps.site_institucional.urls")
class ImagemInstitucionalUploadAPITests(APITestCase):

    URL = "/site-institucional/imagens/upload/"

    def setUp(self):
        self.admin = User.objects.create_superuser(
            email="imagem.upload.admin@teste.com",
            password="SenhaTeste123!",
        )

        self.usuario_comum = User.objects.create_user(
            email="imagem.upload.comum@teste.com",
            password="SenhaTeste123!",
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)

        self.arquivos_salvos = {}
        self.chaves_excluidas = []

        self.patch_gerar_chave = patch(
            "apps.site_institucional.image_api_views."
            "image_storage_backend.gerar_storage_key",
            side_effect=lambda extensao: f"teste-{extensao.lstrip('.')}",
        )
        self.patch_salvar = patch(
            "apps.site_institucional.image_api_views."
            "image_storage_backend.salvar_arquivo",
            side_effect=self.salvar_arquivo,
        )
        self.patch_excluir = patch(
            "apps.site_institucional.image_api_views."
            "image_storage_backend.excluir_arquivo_fisico",
            side_effect=self.excluir_arquivo,
        )

        self.patch_gerar_chave.start()
        self.patch_salvar.start()
        self.patch_excluir.start()

        self.addCleanup(self.patch_gerar_chave.stop)
        self.addCleanup(self.patch_salvar.stop)
        self.addCleanup(self.patch_excluir.stop)

    def salvar_arquivo(self, storage_key, conteudo, content_type=None):
        self.arquivos_salvos[storage_key] = {
            "conteudo": bytes(conteudo),
            "content_type": content_type,
        }

    def excluir_arquivo(self, storage_key):
        self.chaves_excluidas.append(storage_key)
        self.arquivos_salvos.pop(storage_key, None)

    def imagem_png(self, tamanho=(32, 24)):
        buffer = io.BytesIO()
        imagem = Image.new("RGB", tamanho, "white")
        imagem.save(buffer, format="PNG")
        imagem.close()
        return buffer.getvalue()

    def enviar(self, conteudo=None, nome="foto.png", titulo="Foto institucional"):
        from django.core.files.uploadedfile import SimpleUploadedFile

        if conteudo is None:
            conteudo = self.imagem_png()

        arquivo = SimpleUploadedFile(
            nome,
            conteudo,
            content_type="image/png",
        )

        return self.client.post(
            self.URL,
            {
                "titulo": titulo,
                "descricao": "Imagem de teste",
                "arquivo": arquivo,
            },
            format="multipart",
        )

    def permissao(self, codename):
        return Permission.objects.get(
            content_type__app_label="site_institucional",
            content_type__model="imageminstitucional",
            codename=codename,
        )

    def test_upload_valido_cria_imagem_versao_e_historico(self):
        resposta = self.enviar()

        self.assertEqual(resposta.status_code, 201)
        self.assertEqual(ImagemInstitucional.objects.count(), 1)
        self.assertEqual(VersaoImagemInstitucional.objects.count(), 1)
        self.assertEqual(HistoricoImagemInstitucional.objects.count(), 1)

        imagem = ImagemInstitucional.objects.get()
        versao = imagem.versao_atual

        self.assertEqual(imagem.titulo, "Foto institucional")
        self.assertEqual(imagem.criado_por_id, self.admin.pk)
        self.assertEqual(versao.numero, 1)
        self.assertEqual(versao.mime_type, "image/png")
        self.assertEqual(versao.nome_arquivo, "foto.png")

        self.assertEqual(resposta.data["id"], str(imagem.pk))
        self.assertNotIn("storage_key", resposta.data)
        self.assertNotIn("checksum_sha256", resposta.data)
        self.assertNotIn("storage_key", resposta.data["versao_atual"])
        self.assertNotIn("checksum_sha256", resposta.data["versao_atual"])

        self.assertIn(versao.storage_key, self.arquivos_salvos)
        self.assertEqual(self.chaves_excluidas, [])

    def test_usuario_sem_permissao_individual_recebe_403(self):
        self.client.force_authenticate(user=self.usuario_comum)

        resposta = self.enviar()

        self.assertEqual(resposta.status_code, 403)
        self.assertEqual(ImagemInstitucional.objects.count(), 0)
        self.assertEqual(self.arquivos_salvos, {})

    def test_permissao_concedida_por_grupo_nao_autoriza_upload(self):
        from django.contrib.auth.models import Group

        grupo = Group.objects.create(name="Grupo de imagens")
        grupo.permissions.add(self.permissao("add_imageminstitucional"))
        self.usuario_comum.groups.add(grupo)
        self.client.force_authenticate(user=self.usuario_comum)

        resposta = self.enviar()

        self.assertEqual(resposta.status_code, 403)
        self.assertEqual(ImagemInstitucional.objects.count(), 0)
        self.assertEqual(self.arquivos_salvos, {})

    def test_usuario_inativo_nao_pode_enviar_imagem(self):
        self.usuario_comum.user_permissions.add(
            self.permissao("add_imageminstitucional")
        )
        self.usuario_comum.is_active = False
        self.usuario_comum.save(update_fields=["is_active"])
        self.client.force_authenticate(user=self.usuario_comum)

        resposta = self.enviar()

        self.assertEqual(resposta.status_code, 403)
        self.assertEqual(ImagemInstitucional.objects.count(), 0)
        self.assertEqual(self.arquivos_salvos, {})

    def test_arquivo_que_nao_e_imagem_retorna_400(self):
        resposta = self.enviar(
            conteudo=b"isto nao e uma imagem",
            nome="arquivo.png",
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(ImagemInstitucional.objects.count(), 0)
        self.assertEqual(self.arquivos_salvos, {})

    @override_settings(INSTITUTIONAL_IMAGE_MAX_BYTES=100)
    def test_arquivo_acima_do_limite_configurado_retorna_400(self):
        resposta = self.enviar(
            conteudo=b"x" * 101,
            nome="grande.png",
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(ImagemInstitucional.objects.count(), 0)
        self.assertEqual(self.arquivos_salvos, {})

    def test_falha_ao_criar_registro_limpa_upload_confirmado(self):
        with patch(
            "apps.site_institucional.image_api_views.image_services.criar_imagem",
            side_effect=DjangoValidationError("Falha simulada no banco."),
        ):
            resposta = self.enviar()

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(ImagemInstitucional.objects.count(), 0)
        self.assertEqual(VersaoImagemInstitucional.objects.count(), 0)
        self.assertEqual(len(self.chaves_excluidas), 1)
        self.assertEqual(self.arquivos_salvos, {})

    def test_falha_ambigua_no_upload_nao_tenta_excluir_objeto(self):
        from apps.site_institucional.image_storage_supabase import (
            ErroUploadImagemInstitucional,
        )

        with patch(
            "apps.site_institucional.image_api_views."
            "image_storage_backend.salvar_arquivo",
            side_effect=ErroUploadImagemInstitucional(
                "Falha ambígua.",
                objeto_pode_existir=True,
            ),
        ):
            resposta = self.enviar()

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(ImagemInstitucional.objects.count(), 0)
        self.assertEqual(self.chaves_excluidas, [])


    def test_listagem_retorna_imagens_ativas(self):
        self.enviar()

        resposta = self.client.get("/site-institucional/imagens/")

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(len(resposta.data), 1)
        self.assertEqual(
            resposta.data[0]["status"],
            ImagemInstitucional.Status.ATIVA,
        )

    def test_listagem_rejeita_status_invalido(self):
        resposta = self.client.get(
            "/site-institucional/imagens/?status=INVALIDO"
        )

        self.assertEqual(resposta.status_code, 400)

    def test_detalhe_retorna_imagem_existente(self):
        envio = self.enviar()
        imagem_id = envio.data["id"]

        resposta = self.client.get(
            f"/site-institucional/imagens/{imagem_id}/"
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.data["id"], imagem_id)
        self.assertNotIn("storage_key", resposta.data["versao_atual"])

    def test_detalhe_inexistente_retorna_404(self):
        import uuid

        resposta = self.client.get(
            f"/site-institucional/imagens/{uuid.uuid4()}/"
        )

        self.assertEqual(resposta.status_code, 404)

    def test_arquivo_privado_retorna_imagem_sem_cache_publico(self):
        from io import BytesIO

        envio = self.enviar()
        imagem_id = envio.data["id"]

        with patch(
            "apps.site_institucional.image_api_views."
            "image_storage_backend.arquivo_existe",
            return_value=True,
        ), patch(
            "apps.site_institucional.image_api_views."
            "image_storage_backend.abrir_arquivo",
            return_value=BytesIO(self.imagem_png()),
        ):
            resposta = self.client.get(
                f"/site-institucional/imagens/{imagem_id}/arquivo/"
            )

            self.assertEqual(resposta.status_code, 200)
            self.assertEqual(resposta["Content-Type"], "image/png")
            self.assertIn("private", resposta["Cache-Control"])
            self.assertIn("no-store", resposta["Cache-Control"])
            self.assertEqual(
                resposta["X-Content-Type-Options"],
                "nosniff",
            )
            self.assertNotIn("storage_key", resposta.headers)

            conteudo = b"".join(resposta.streaming_content)
            self.assertTrue(conteudo.startswith(bytes([137]) + b"PNG"))

    def test_arquivo_privado_inexistente_retorna_404(self):
        envio = self.enviar()
        imagem_id = envio.data["id"]

        with patch(
            "apps.site_institucional.image_api_views."
            "image_storage_backend.arquivo_existe",
            return_value=False,
        ):
            resposta = self.client.get(
                f"/site-institucional/imagens/{imagem_id}/arquivo/"
            )

        self.assertEqual(resposta.status_code, 404)

    def test_usuario_sem_permissao_nao_lista_imagens(self):
        self.client.force_authenticate(user=self.usuario_comum)

        resposta = self.client.get("/site-institucional/imagens/")

        self.assertEqual(resposta.status_code, 403)

    def test_usuario_sem_permissao_nao_visualiza_arquivo(self):
        envio = self.enviar()
        imagem_id = envio.data["id"]
        self.client.force_authenticate(user=self.usuario_comum)

        resposta = self.client.get(
            f"/site-institucional/imagens/{imagem_id}/arquivo/"
        )

        self.assertEqual(resposta.status_code, 403)


    def test_substituicao_cria_nova_versao_e_preserva_arquivo_anterior(self):
        envio = self.enviar()
        imagem_id = envio.data["id"]
        imagem = ImagemInstitucional.objects.get(pk=imagem_id)
        chave_anterior = imagem.versao_atual.storage_key

        from django.core.files.uploadedfile import SimpleUploadedFile

        with patch(
            "apps.site_institucional.image_api_views."
            "image_storage_backend.gerar_storage_key",
            return_value="teste-substituicao-nova",
        ):
            resposta = self.client.post(
                f"/site-institucional/imagens/{imagem_id}/substituir/",
                {
                    "arquivo": SimpleUploadedFile(
                        "nova.png",
                        self.imagem_png((40, 30)),
                        content_type="image/png",
                    )
                },
                format="multipart",
            )

        self.assertEqual(resposta.status_code, 200)
        imagem.refresh_from_db()

        self.assertEqual(imagem.versao_atual.numero, 2)
        self.assertEqual(
            VersaoImagemInstitucional.objects.filter(imagem=imagem).count(),
            2,
        )
        self.assertIn(chave_anterior, self.arquivos_salvos)
        self.assertIn("teste-substituicao-nova", self.arquivos_salvos)
        self.assertNotIn(chave_anterior, self.chaves_excluidas)
        self.assertEqual(
            HistoricoImagemInstitucional.objects.filter(
                imagem=imagem,
                tipo_evento="SUBSTITUICAO",
            ).count(),
            1,
        )
        self.assertNotIn("storage_key", resposta.data["versao_atual"])
        self.assertNotIn("checksum_sha256", resposta.data["versao_atual"])

    def test_falha_na_substituicao_limpa_somente_arquivo_novo(self):
        envio = self.enviar()
        imagem_id = envio.data["id"]
        imagem = ImagemInstitucional.objects.get(pk=imagem_id)
        chave_anterior = imagem.versao_atual.storage_key

        from django.core.files.uploadedfile import SimpleUploadedFile

        with patch(
            "apps.site_institucional.image_api_views."
            "image_storage_backend.gerar_storage_key",
            return_value="teste-substituicao-falha",
        ), patch(
            "apps.site_institucional.image_api_views."
            "image_services.substituir_imagem",
            side_effect=DjangoValidationError("Falha simulada."),
        ):
            resposta = self.client.post(
                f"/site-institucional/imagens/{imagem_id}/substituir/",
                {
                    "arquivo": SimpleUploadedFile(
                        "nova.png",
                        self.imagem_png(),
                        content_type="image/png",
                    )
                },
                format="multipart",
            )

        self.assertEqual(resposta.status_code, 400)
        self.assertIn(chave_anterior, self.arquivos_salvos)
        self.assertNotIn("teste-substituicao-falha", self.arquivos_salvos)
        self.assertIn("teste-substituicao-falha", self.chaves_excluidas)
        imagem.refresh_from_db()
        self.assertEqual(imagem.versao_atual.numero, 1)

    def test_substituicao_de_imagem_arquivada_e_rejeitada(self):
        envio = self.enviar()
        imagem_id = envio.data["id"]

        self.client.post(
            f"/site-institucional/imagens/{imagem_id}/arquivar/"
        )

        from django.core.files.uploadedfile import SimpleUploadedFile

        with patch(
            "apps.site_institucional.image_api_views."
            "image_storage_backend.gerar_storage_key",
            return_value="teste-substituicao-arquivada",
        ):
            resposta = self.client.post(
                f"/site-institucional/imagens/{imagem_id}/substituir/",
                {
                    "arquivo": SimpleUploadedFile(
                        "nova.png",
                        self.imagem_png(),
                        content_type="image/png",
                    )
                },
                format="multipart",
            )

        self.assertEqual(resposta.status_code, 400)
        self.assertIn(
            "teste-substituicao-arquivada",
            self.chaves_excluidas,
        )
        self.assertEqual(
            VersaoImagemInstitucional.objects.filter(
                imagem_id=imagem_id
            ).count(),
            1,
        )

    def test_usuario_sem_permissao_change_nao_substitui_imagem(self):
        envio = self.enviar()
        imagem_id = envio.data["id"]
        self.client.force_authenticate(user=self.usuario_comum)

        from django.core.files.uploadedfile import SimpleUploadedFile

        resposta = self.client.post(
            f"/site-institucional/imagens/{imagem_id}/substituir/",
            {
                "arquivo": SimpleUploadedFile(
                    "nova.png",
                    self.imagem_png(),
                    content_type="image/png",
                )
            },
            format="multipart",
        )

        self.assertEqual(resposta.status_code, 403)

    def test_arquivamento_e_restauracao_pela_api(self):
        envio = self.enviar()
        imagem_id = envio.data["id"]

        resposta_arquivar = self.client.post(
            f"/site-institucional/imagens/{imagem_id}/arquivar/"
        )
        self.assertEqual(resposta_arquivar.status_code, 200)
        self.assertEqual(
            resposta_arquivar.data["status"],
            ImagemInstitucional.Status.ARQUIVADA,
        )

        resposta_restaurar = self.client.post(
            f"/site-institucional/imagens/{imagem_id}/restaurar/"
        )
        self.assertEqual(resposta_restaurar.status_code, 200)
        self.assertEqual(
            resposta_restaurar.data["status"],
            ImagemInstitucional.Status.ATIVA,
        )

        self.assertEqual(
            HistoricoImagemInstitucional.objects.filter(
                imagem_id=imagem_id,
            ).count(),
            3,
        )

    def test_permissao_especial_arquiva_e_restaurar_sem_permissao_view(self):
        envio = self.enviar()
        imagem_id = envio.data["id"]

        usuario = User.objects.create_user(
            email="imagem.arquivamento@teste.com",
            password="SenhaTeste123!",
        )
        usuario.user_permissions.add(
            self.permissao("arquivar_imageminstitucional")
        )
        self.client.force_authenticate(user=usuario)

        resposta_arquivar = self.client.post(
            f"/site-institucional/imagens/{imagem_id}/arquivar/"
        )
        self.assertEqual(resposta_arquivar.status_code, 200)
        self.assertEqual(
            resposta_arquivar.data["status"],
            ImagemInstitucional.Status.ARQUIVADA,
        )

        resposta_restaurar = self.client.post(
            f"/site-institucional/imagens/{imagem_id}/restaurar/"
        )
        self.assertEqual(resposta_restaurar.status_code, 200)
        self.assertEqual(
            resposta_restaurar.data["status"],
            ImagemInstitucional.Status.ATIVA,
        )

    def test_usuario_sem_permissao_especial_nao_arquiva_imagem(self):
        envio = self.enviar()
        imagem_id = envio.data["id"]
        self.client.force_authenticate(user=self.usuario_comum)

        resposta = self.client.post(
            f"/site-institucional/imagens/{imagem_id}/arquivar/"
        )

        self.assertEqual(resposta.status_code, 403)

    def test_historico_retorna_eventos_sem_dados_internos(self):
        envio = self.enviar()
        imagem_id = envio.data["id"]

        resposta = self.client.get(
            f"/site-institucional/imagens/{imagem_id}/historico/"
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(len(resposta.data), 1)

        evento = resposta.data[0]
        self.assertEqual(evento["tipo_evento"], "ENVIO")
        self.assertIn("dados_novos", evento)
        self.assertNotIn("storage_key", str(evento))
        self.assertNotIn("checksum_sha256", str(evento))

    def test_usuario_sem_permissao_de_historico_recebe_403(self):
        envio = self.enviar()
        imagem_id = envio.data["id"]
        self.client.force_authenticate(user=self.usuario_comum)

        resposta = self.client.get(
            f"/site-institucional/imagens/{imagem_id}/historico/"
        )

        self.assertEqual(resposta.status_code, 403)

    def test_historico_de_imagem_inexistente_retorna_404(self):
        import uuid

        resposta = self.client.get(
            f"/site-institucional/imagens/{uuid.uuid4()}/historico/"
        )

        self.assertEqual(resposta.status_code, 404)


@override_settings(ROOT_URLCONF="apps.site_institucional.urls")
class VinculoImagemConteudoAPITests(APITestCase):

    def setUp(self):
        from apps.site_institucional.models import ConteudoInstitucional
        from apps.site_institucional.services import criar_conteudo
        from apps.site_institucional.image_services import criar_imagem

        self.admin = User.objects.create_superuser(
            email="vinculo.imagem.admin@teste.com",
            password="SenhaTeste123!",
        )
        self.usuario_comum = User.objects.create_user(
            email="vinculo.imagem.comum@teste.com",
            password="SenhaTeste123!",
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)

        self.conteudo = criar_conteudo(
            usuario=self.admin,
            tipo=ConteudoInstitucional.Tipo.SOBRE,
            chave="vinculo-imagem-teste",
            titulo="Conteúdo para vínculo",
            dados={"texto": "Teste"},
        )
        self.versao_conteudo = self.conteudo.versoes.get()

        self.imagem = criar_imagem(
            usuario=self.admin,
            titulo="Imagem para vínculo",
            descricao="Imagem de teste",
            storage_key="vinculo-imagem-teste.png",
            nome_arquivo="teste.png",
            mime_type="image/png",
            tamanho_bytes=100,
            largura=32,
            altura=24,
            checksum_sha256=hashlib.sha256(
                b"imagem-teste"
            ).hexdigest(),
        )
        self.versao_imagem = self.imagem.versao_atual

        self.url = (
            f"/site-institucional/conteudos/{self.conteudo.pk}"
            f"/versoes/{self.versao_conteudo.pk}/imagens/"
        )

    def test_superuser_vincula_e_lista_imagem(self):
        resposta_post = self.client.post(
            self.url,
            {
                "versao_imagem_id": self.versao_imagem.pk,
                "campo": "banner",
                "posicao": 0,
            },
            format="json",
        )

        self.assertEqual(resposta_post.status_code, 201)
        self.assertEqual(resposta_post.data["campo"], "banner")
        self.assertEqual(
            resposta_post.data["imagem_id"],
            str(self.imagem.pk),
        )
        self.assertNotIn("storage_key", str(resposta_post.data))
        self.assertNotIn("checksum_sha256", str(resposta_post.data))

        resposta_get = self.client.get(self.url)

        self.assertEqual(resposta_get.status_code, 200)
        self.assertEqual(len(resposta_get.data), 1)
        self.assertEqual(resposta_get.data[0]["campo"], "banner")
        self.assertEqual(
            resposta_get.data[0]["versao_imagem"]["id"],
            self.versao_imagem.pk,
        )

    def test_usuario_sem_permissao_nao_vincula_nem_lista(self):
        self.client.force_authenticate(user=self.usuario_comum)

        resposta_post = self.client.post(
            self.url,
            {
                "versao_imagem_id": self.versao_imagem.pk,
                "campo": "banner",
            },
            format="json",
        )
        resposta_get = self.client.get(self.url)

        self.assertEqual(resposta_post.status_code, 403)
        self.assertEqual(resposta_get.status_code, 403)

    def test_permissao_concedida_por_grupo_nao_autoriza(self):
        from django.contrib.auth.models import Group

        permissoes = Permission.objects.filter(
            content_type__app_label="site_institucional",
            content_type__model="conteudoinstitucional",
            codename__in=[
                "change_conteudoinstitucional",
                "view_conteudoinstitucional",
            ],
        )

        grupo = Group.objects.create(
            name="Grupo de vínculo de imagens"
        )
        grupo.permissions.add(*permissoes)
        self.usuario_comum.groups.add(grupo)

        self.client.force_authenticate(user=self.usuario_comum)

        resposta = self.client.post(
            self.url,
            {
                "versao_imagem_id": self.versao_imagem.pk,
                "campo": "banner",
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 403)

    def test_versao_de_outro_conteudo_retorna_404(self):
        from apps.site_institucional.models import ConteudoInstitucional
        from apps.site_institucional.services import criar_conteudo

        outro = criar_conteudo(
            usuario=self.admin,
            tipo=ConteudoInstitucional.Tipo.SOBRE,
            chave="outro-conteudo-vinculo",
            titulo="Outro conteúdo",
            dados={"texto": "Outro"},
        )
        outra_versao = outro.versoes.get()

        url = (
            f"/site-institucional/conteudos/{self.conteudo.pk}"
            f"/versoes/{outra_versao.pk}/imagens/"
        )

        resposta_post = self.client.post(
            url,
            {
                "versao_imagem_id": self.versao_imagem.pk,
                "campo": "banner",
            },
            format="json",
        )
        resposta_get = self.client.get(url)

        self.assertEqual(resposta_post.status_code, 404)
        self.assertEqual(resposta_get.status_code, 404)

    def test_versao_inexistente_retorna_404(self):
        url = (
            f"/site-institucional/conteudos/{self.conteudo.pk}"
            "/versoes/999999/imagens/"
        )

        resposta = self.client.get(url)

        self.assertEqual(resposta.status_code, 404)

    def test_posicao_duplicada_retorna_400(self):
        from apps.site_institucional.image_services import criar_imagem

        outra = criar_imagem(
            usuario=self.admin,
            titulo="Segunda imagem",
            descricao="Outra imagem",
            storage_key="segunda-imagem-vinculo.png",
            nome_arquivo="segunda.png",
            mime_type="image/png",
            tamanho_bytes=100,
            largura=32,
            altura=24,
            checksum_sha256=hashlib.sha256(
                b"segunda-imagem"
            ).hexdigest(),
        )

        primeira = self.client.post(
            self.url,
            {
                "versao_imagem_id": self.versao_imagem.pk,
                "campo": "galeria",
                "posicao": 0,
            },
            format="json",
        )

        segunda = self.client.post(
            self.url,
            {
                "versao_imagem_id": outra.versao_atual.pk,
                "campo": "galeria",
                "posicao": 0,
            },
            format="json",
        )

        self.assertEqual(primeira.status_code, 201)
        self.assertEqual(segunda.status_code, 400)


@override_settings(ROOT_URLCONF="apps.site_institucional.urls")
class EntregaImagemConteudoAPITests(APITestCase):
    """
    Testa a entrega pública e o preview usando storage simulado.
    Não acessa Supabase nem grava arquivos reais.
    """

    def setUp(self):
        from apps.site_institucional.models import ConteudoInstitucional
        from apps.site_institucional.services import criar_conteudo
        from apps.site_institucional.image_services import (
            criar_imagem,
            vincular_imagem_a_versao_conteudo,
        )

        self.admin = User.objects.create_superuser(
            email="entrega.imagem.admin@teste.com",
            password="SenhaTeste123!",
        )
        self.usuario_comum = User.objects.create_user(
            email="entrega.imagem.comum@teste.com",
            password="SenhaTeste123!",
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)

        self.arquivos = {
            "entrega-imagem-original.png": b"arquivo-original",
        }

        self.patch_existe = patch(
            "apps.site_institucional.image_api_views."
            "image_storage_backend.arquivo_existe",
            side_effect=lambda chave: chave in self.arquivos,
        )
        self.patch_abrir = patch(
            "apps.site_institucional.image_api_views."
            "image_storage_backend.abrir_arquivo",
            side_effect=lambda chave: io.BytesIO(self.arquivos[chave]),
        )
        self.patch_existe.start()
        self.patch_abrir.start()
        self.addCleanup(self.patch_existe.stop)
        self.addCleanup(self.patch_abrir.stop)

        self.conteudo = criar_conteudo(
            usuario=self.admin,
            tipo=ConteudoInstitucional.Tipo.SOBRE,
            chave="entrega-imagem-teste",
            titulo="Conteúdo com imagem",
            dados={"texto": "Texto público"},
        )
        self.versao_conteudo = self.conteudo.versoes.get()

        self.imagem = criar_imagem(
            usuario=self.admin,
            titulo="Imagem de entrega",
            descricao="Imagem usada nos testes de entrega",
            storage_key="entrega-imagem-original.png",
            nome_arquivo="original.png",
            mime_type="image/png",
            tamanho_bytes=len(self.arquivos["entrega-imagem-original.png"]),
            largura=32,
            altura=24,
            checksum_sha256=hashlib.sha256(
                self.arquivos["entrega-imagem-original.png"]
            ).hexdigest(),
        )
        self.versao_imagem_original = self.imagem.versao_atual

        self.vinculo = vincular_imagem_a_versao_conteudo(
            versao_conteudo_id=self.versao_conteudo.pk,
            versao_imagem_id=self.versao_imagem_original.pk,
            usuario=self.admin,
            campo="banner",
            posicao=0,
        )

        self.url_publica = (
            "/site-institucional/publico/imagens/vinculos/"
            f"{self.vinculo.pk}/arquivo/"
        )
        self.url_preview = (
            f"/site-institucional/conteudos/{self.conteudo.pk}"
            f"/versoes/{self.versao_conteudo.pk}"
            f"/imagens/vinculos/{self.vinculo.pk}/arquivo/"
        )

    def publicar(self):
        from apps.site_institucional.services import publicar_versao

        return publicar_versao(
            conteudo_id=self.conteudo.pk,
            versao_id=self.versao_conteudo.pk,
            usuario=self.admin,
        )

    @staticmethod
    def corpo_streaming(resposta):
        return b"".join(resposta.streaming_content)

    def test_conteudo_publico_inclui_imagem_vinculada(self):
        self.publicar()
        self.client.force_authenticate(user=None)

        resposta = self.client.get(
            "/site-institucional/publico/conteudos/"
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(len(resposta.data), 1)
        imagens = resposta.data[0]["imagens"]
        self.assertEqual(len(imagens), 1)
        self.assertEqual(imagens[0]["vinculo_id"], self.vinculo.pk)
        self.assertEqual(
            imagens[0]["versao_imagem_id"],
            self.versao_imagem_original.pk,
        )
        self.assertIn(
            f"/vinculos/{self.vinculo.pk}/arquivo/",
            imagens[0]["url"],
        )
        self.assertNotIn("storage_key", str(resposta.data))
        self.assertNotIn("checksum_sha256", str(resposta.data))

    def test_visitante_anonimo_acessa_imagem_publicada(self):
        self.publicar()
        self.client.force_authenticate(user=None)

        resposta = self.client.get(self.url_publica)

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            self.corpo_streaming(resposta),
            b"arquivo-original",
        )
        self.assertEqual(resposta["Cache-Control"], "no-store")
        self.assertEqual(
            resposta["X-Content-Type-Options"],
            "nosniff",
        )
        self.assertNotIn("storage_key", str(resposta.headers))
        self.assertNotIn("checksum_sha256", str(resposta.headers))

    def test_imagem_de_rascunho_nao_e_publicamente_acessivel(self):
        self.client.force_authenticate(user=None)

        resposta = self.client.get(self.url_publica)

        self.assertEqual(resposta.status_code, 404)

    def test_despublicacao_bloqueia_imagem_publica(self):
        from apps.site_institucional.services import despublicar_conteudo

        self.publicar()
        despublicar_conteudo(
            conteudo_id=self.conteudo.pk,
            usuario=self.admin,
        )
        self.client.force_authenticate(user=None)

        resposta = self.client.get(self.url_publica)

        self.assertEqual(resposta.status_code, 404)

    def test_arquivamento_do_conteudo_bloqueia_imagem_publica(self):
        from apps.site_institucional.services import arquivar_conteudo

        self.publicar()
        arquivar_conteudo(
            conteudo_id=self.conteudo.pk,
            usuario=self.admin,
        )
        self.client.force_authenticate(user=None)

        resposta = self.client.get(self.url_publica)

        self.assertEqual(resposta.status_code, 404)

    def test_imagem_arquivada_preserva_arquivo_da_publicacao_existente(self):
        from apps.site_institucional.image_services import arquivar_imagem

        self.publicar()
        arquivar_imagem(
            imagem_id=self.imagem.pk,
            usuario=self.admin,
        )
        self.client.force_authenticate(user=None)

        resposta = self.client.get(self.url_publica)

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            self.corpo_streaming(resposta),
            b"arquivo-original",
        )

    def test_substituicao_preserva_versao_fisica_vinculada(self):
        from apps.site_institucional.image_services import substituir_imagem

        self.publicar()

        novo_conteudo = b"arquivo-substituto"
        self.arquivos["entrega-imagem-substituta.png"] = novo_conteudo

        imagem_atualizada = substituir_imagem(
            imagem_id=self.imagem.pk,
            usuario=self.admin,
            storage_key="entrega-imagem-substituta.png",
            nome_arquivo="substituta.png",
            mime_type="image/png",
            tamanho_bytes=len(novo_conteudo),
            largura=64,
            altura=48,
            checksum_sha256=hashlib.sha256(novo_conteudo).hexdigest(),
        )

        self.assertNotEqual(
            imagem_atualizada.versao_atual_id,
            self.versao_imagem_original.pk,
        )
        self.vinculo.refresh_from_db()
        self.assertEqual(
            self.vinculo.versao_imagem_id,
            self.versao_imagem_original.pk,
        )

        self.client.force_authenticate(user=None)
        resposta = self.client.get(self.url_publica)

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            self.corpo_streaming(resposta),
            b"arquivo-original",
        )

    def test_preview_exige_autenticacao_e_permissao_direta(self):
        from django.contrib.auth.models import Permission

        self.client.force_authenticate(user=None)
        resposta_anonima = self.client.get(self.url_preview)
        self.assertIn(resposta_anonima.status_code, (401, 403))

        self.client.force_authenticate(user=self.usuario_comum)
        resposta_sem_permissao = self.client.get(self.url_preview)
        self.assertEqual(resposta_sem_permissao.status_code, 403)

        permissao = Permission.objects.get(
            content_type__app_label="site_institucional",
            content_type__model="conteudoinstitucional",
            codename="change_conteudoinstitucional",
        )
        self.usuario_comum.user_permissions.add(permissao)

        resposta_com_permissao = self.client.get(self.url_preview)

        self.assertEqual(resposta_com_permissao.status_code, 200)
        self.assertEqual(
            self.corpo_streaming(resposta_com_permissao),
            b"arquivo-original",
        )

    def test_preview_rejeita_usuario_autorizado_apenas_por_grupo(self):
        from django.contrib.auth.models import Group, Permission

        permissao = Permission.objects.get(
            content_type__app_label="site_institucional",
            content_type__model="conteudoinstitucional",
            codename="change_conteudoinstitucional",
        )
        grupo = Group.objects.create(name="Grupo preview imagem")
        grupo.permissions.add(permissao)
        self.usuario_comum.groups.add(grupo)

        self.client.force_authenticate(user=self.usuario_comum)
        resposta = self.client.get(self.url_preview)

        self.assertEqual(resposta.status_code, 403)

    def test_arquivo_fisico_ausente_retorna_404(self):
        self.publicar()
        self.arquivos.clear()
        self.client.force_authenticate(user=None)

        resposta = self.client.get(self.url_publica)

        self.assertEqual(resposta.status_code, 404)
