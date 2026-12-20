from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.test import override_settings

from rest_framework.test import APITestCase, APIClient

from apps.site_institucional.models import (
    ConteudoInstitucional,
    VersaoConteudoInstitucional,
)
from apps.site_institucional.services import (
    criar_conteudo,
    publicar_versao,
)


@override_settings(ROOT_URLCONF="apps.site_institucional.urls")
class SiteInstitucionalAPITests(APITestCase):

    def setUp(self):
        User = get_user_model()

        self.admin = User.objects.create_superuser(
            email="site.api.admin@teste.com",
            password="SenhaTeste123!",
        )

        self.usuario_comum = User.objects.create_user(
            email="site.api.comum@teste.com",
            password="SenhaTeste123!",
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)

    def criar_conteudo(self, chave="pagina-teste"):
        return criar_conteudo(
            usuario=self.admin,
            tipo=ConteudoInstitucional.Tipo.SOBRE,
            chave=chave,
            titulo="Página de teste",
            dados={"texto": "Conteúdo de teste"},
        )

    def test_usuario_superuser_pode_listar_conteudos(self):
        self.criar_conteudo()

        resposta = self.client.get(
            "/site-institucional/conteudos/"
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(len(resposta.data), 1)

    def test_usuario_sem_permissao_nao_pode_listar_conteudos(self):
        self.client.force_authenticate(user=self.usuario_comum)

        resposta = self.client.get(
            "/site-institucional/conteudos/"
        )

        self.assertEqual(resposta.status_code, 403)

    def test_usuario_com_permissao_view_pode_listar_mas_nao_ver_preview(self):
        permissao = Permission.objects.get(
            content_type__app_label="site_institucional",
            content_type__model="conteudoinstitucional",
            codename="view_conteudoinstitucional",
        )
        self.usuario_comum.user_permissions.add(permissao)

        conteudo = self.criar_conteudo()
        self.client.force_authenticate(user=self.usuario_comum)

        resposta_lista = self.client.get(
            "/site-institucional/conteudos/"
        )
        resposta_preview = self.client.get(
            f"/site-institucional/conteudos/{conteudo.pk}/preview/"
        )

        self.assertEqual(resposta_lista.status_code, 200)
        self.assertEqual(resposta_preview.status_code, 403)

    def test_superuser_pode_criar_conteudo_por_api(self):
        resposta = self.client.post(
            "/site-institucional/conteudos/",
            {
                "tipo": ConteudoInstitucional.Tipo.SOBRE,
                "chave": "pagina-criada-api",
                "titulo": "Página criada pela API",
                "dados": {"texto": "Conteúdo inicial"},
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 201)
        self.assertEqual(
            resposta.data["status"],
            ConteudoInstitucional.Status.RASCUNHO,
        )
        self.assertTrue(
            ConteudoInstitucional.objects.filter(
                chave="pagina-criada-api"
            ).exists()
        )

    def test_api_cria_nova_versao_de_rascunho(self):
        conteudo = self.criar_conteudo()

        resposta = self.client.post(
            f"/site-institucional/conteudos/{conteudo.pk}/rascunhos/",
            {
                "dados": {"texto": "Novo texto"},
                "titulo": "Novo título",
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 201)
        self.assertEqual(resposta.data["versao"]["numero"], 2)
        self.assertEqual(
            resposta.data["versao"]["dados"]["titulo"],
            "Novo título",
        )

    def test_preview_retorna_rascunho_mais_recente(self):
        conteudo = self.criar_conteudo()

        self.client.post(
            f"/site-institucional/conteudos/{conteudo.pk}/rascunhos/",
            {"dados": {"texto": "Rascunho mais recente"}},
            format="json",
        )

        resposta = self.client.get(
            f"/site-institucional/conteudos/{conteudo.pk}/preview/"
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertTrue(resposta.data["preview"])
        self.assertEqual(resposta.data["numero_versao"], 2)
        self.assertEqual(
            resposta.data["dados"]["texto"],
            "Rascunho mais recente",
        )

    def test_endpoint_publico_nao_exibe_rascunhos(self):
        self.criar_conteudo()

        resposta = self.client.get(
            "/site-institucional/publico/conteudos/"
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.data, [])

    def test_endpoint_publico_exibe_somente_versao_publicada(self):
        conteudo = self.criar_conteudo()
        versao = conteudo.versoes.get(numero=1)

        publicar_versao(
            conteudo_id=conteudo.pk,
            versao_id=versao.pk,
            usuario=self.admin,
        )

        resposta = self.client.get(
            "/site-institucional/publico/conteudos/"
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(len(resposta.data), 1)
        self.assertEqual(
            resposta.data[0]["dados"]["texto"],
            "Conteúdo de teste",
        )

    def test_endpoint_publico_nao_exige_autenticacao(self):
        self.client.force_authenticate(user=None)

        resposta = self.client.get(
            "/site-institucional/publico/conteudos/"
        )

        self.assertEqual(resposta.status_code, 200)

    def test_publicacao_por_api_atualiza_conteudo_publico(self):
        conteudo = self.criar_conteudo()
        versao = conteudo.versoes.get(numero=1)

        resposta = self.client.post(
            f"/site-institucional/conteudos/{conteudo.pk}/publicar/",
            {"versao_id": versao.pk},
            format="json",
        )

        self.assertEqual(resposta.status_code, 200)

        conteudo.refresh_from_db()
        self.assertEqual(
            conteudo.status,
            ConteudoInstitucional.Status.PUBLICADO,
        )

    def test_conteudo_inexistente_retorna_404(self):
        resposta = self.client.get(
            "/site-institucional/conteudos/999999/"
        )

        self.assertEqual(resposta.status_code, 404)

    def test_dados_invalidos_na_criacao_retorna_400(self):
        resposta = self.client.post(
            "/site-institucional/conteudos/",
            {
                "tipo": ConteudoInstitucional.Tipo.SOBRE,
                "chave": "dados-invalidos",
                "titulo": "Dados inválidos",
                "dados": ["não", "é", "objeto"],
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertFalse(
            ConteudoInstitucional.objects.filter(
                chave="dados-invalidos"
            ).exists()
        )

    def obter_permissao(self, modelo, codename):
        return Permission.objects.get(
            content_type__app_label="site_institucional",
            content_type__model=modelo,
            codename=codename,
        )

    def test_usuario_com_grupo_nao_recebe_permissao_individual(self):
        grupo = Group.objects.create(name="Gestores do site")
        grupo.permissions.add(
            self.obter_permissao(
                "conteudoinstitucional",
                "view_conteudoinstitucional",
            )
        )
        self.usuario_comum.groups.add(grupo)
        self.client.force_authenticate(user=self.usuario_comum)

        resposta = self.client.get(
            "/site-institucional/conteudos/"
        )

        self.assertEqual(resposta.status_code, 403)

    def test_usuario_inativo_com_permissao_nao_acessa_api(self):
        usuario = get_user_model().objects.create_user(
            email="site.api.inativo@teste.com",
            password="SenhaTeste123!",
            is_active=False,
        )
        usuario.user_permissions.add(
            self.obter_permissao(
                "conteudoinstitucional",
                "view_conteudoinstitucional",
            )
        )
        self.client.force_authenticate(user=usuario)

        resposta = self.client.get(
            "/site-institucional/conteudos/"
        )

        self.assertEqual(resposta.status_code, 403)

    def test_permissao_de_publicacao_e_independente_de_edicao(self):
        conteudo = self.criar_conteudo()
        versao = conteudo.versoes.get(numero=1)

        usuario = self.usuario_comum
        usuario.user_permissions.add(
            self.obter_permissao(
                "conteudoinstitucional",
                "publicar_conteudo",
            )
        )
        self.client.force_authenticate(user=usuario)

        resposta = self.client.post(
            f"/site-institucional/conteudos/{conteudo.pk}/publicar/",
            {"versao_id": versao.pk},
            format="json",
        )

        self.assertEqual(resposta.status_code, 200)

    def test_usuario_sem_permissao_de_publicacao_nao_publica(self):
        conteudo = self.criar_conteudo()
        versao = conteudo.versoes.get(numero=1)

        self.usuario_comum.user_permissions.add(
            self.obter_permissao(
                "conteudoinstitucional",
                "change_conteudoinstitucional",
            )
        )
        self.client.force_authenticate(user=self.usuario_comum)

        resposta = self.client.post(
            f"/site-institucional/conteudos/{conteudo.pk}/publicar/",
            {"versao_id": versao.pk},
            format="json",
        )

        self.assertEqual(resposta.status_code, 403)
        conteudo.refresh_from_db()
        self.assertEqual(
            conteudo.status,
            ConteudoInstitucional.Status.RASCUNHO,
        )

    def test_permissao_de_historico_e_independente(self):
        conteudo = self.criar_conteudo()

        self.usuario_comum.user_permissions.add(
            self.obter_permissao(
                "historicoconteudoinstitucional",
                "view_historicoconteudoinstitucional",
            )
        )
        self.client.force_authenticate(user=self.usuario_comum)

        resposta = self.client.get(
            f"/site-institucional/conteudos/{conteudo.pk}/historico/"
        )

        self.assertEqual(resposta.status_code, 200)

    def test_permissao_de_arquivamento_e_independente(self):
        conteudo = self.criar_conteudo()

        self.usuario_comum.user_permissions.add(
            self.obter_permissao(
                "conteudoinstitucional",
                "arquivar_conteudo",
            )
        )
        self.client.force_authenticate(user=self.usuario_comum)

        resposta = self.client.post(
            f"/site-institucional/conteudos/{conteudo.pk}/arquivar/"
        )

        self.assertEqual(resposta.status_code, 200)
        conteudo.refresh_from_db()
        self.assertEqual(
            conteudo.status,
            ConteudoInstitucional.Status.ARQUIVADO,
        )

    def test_novo_rascunho_nao_substitui_versao_publicada_na_api(self):
        conteudo = self.criar_conteudo()
        versao = conteudo.versoes.get(numero=1)

        publicar_versao(
            conteudo_id=conteudo.pk,
            versao_id=versao.pk,
            usuario=self.admin,
        )

        resposta_rascunho = self.client.post(
            f"/site-institucional/conteudos/{conteudo.pk}/rascunhos/",
            {"dados": {"texto": "Texto ainda não publicado"}},
            format="json",
        )
        resposta_publica = self.client.get(
            "/site-institucional/publico/conteudos/"
        )

        self.assertEqual(resposta_rascunho.status_code, 201)
        self.assertEqual(resposta_publica.status_code, 200)
        self.assertEqual(len(resposta_publica.data), 1)
        self.assertEqual(
            resposta_publica.data[0]["dados"]["texto"],
            "Conteúdo de teste",
        )
