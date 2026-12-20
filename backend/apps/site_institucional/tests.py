from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase

from apps.site_institucional.models import (
    ConteudoInstitucional,
    VersaoConteudoInstitucional,
    HistoricoConteudoInstitucional,
)
from apps.site_institucional.services import (
    criar_conteudo,
    salvar_rascunho,
    publicar_versao,
    despublicar_conteudo,
    arquivar_conteudo,
    restaurar_conteudo,
    restaurar_versao_anterior,
)


class ProtecaoConteudoInstitucionalTests(TestCase):

    def setUp(self):
        User = get_user_model()
        self.usuario = User.objects.create_superuser(
            email="site.superuser@teste.com",
            password="SenhaTeste123!",
            first_name="Superusuário",
        )

    def criar_conteudo(self):
        return criar_conteudo(
            usuario=self.usuario,
            tipo=ConteudoInstitucional.Tipo.SOBRE,
            chave="pagina-sobre",
            titulo="Sobre a clínica",
            dados={"texto": "Conteúdo inicial"},
        )

    def test_save_direto_de_conteudo_existente_e_bloqueado(self):
        conteudo = self.criar_conteudo()
        conteudo.titulo = "Alteração direta"

        with self.assertRaises(ValidationError):
            conteudo.save()

        conteudo.refresh_from_db()
        self.assertEqual(conteudo.titulo, "Sobre a clínica")

    def test_save_direto_de_conteudo_novo_e_bloqueado(self):
        conteudo = ConteudoInstitucional(
            tipo=ConteudoInstitucional.Tipo.SOBRE,
            chave="conteudo-direto",
            titulo="Conteúdo direto",
        )

        with self.assertRaises(ValidationError):
            conteudo.save()

        self.assertFalse(
            ConteudoInstitucional.objects.filter(
                chave="conteudo-direto"
            ).exists()
        )

    def test_criacao_pelo_servico_gera_rascunho_e_historico(self):
        conteudo = self.criar_conteudo()

        versao = VersaoConteudoInstitucional.objects.get(
            conteudo=conteudo
        )

        self.assertEqual(
            conteudo.status,
            ConteudoInstitucional.Status.RASCUNHO,
        )
        self.assertEqual(versao.numero, 1)
        self.assertEqual(
            versao.status,
            VersaoConteudoInstitucional.Status.RASCUNHO,
        )
        self.assertTrue(
            HistoricoConteudoInstitucional.objects.filter(
                conteudo=conteudo,
                tipo_evento=HistoricoConteudoInstitucional.TipoEvento.CRIACAO,
            ).exists()
        )

    def test_salvar_rascunho_cria_nova_versao(self):
        conteudo = self.criar_conteudo()

        versao = salvar_rascunho(
            conteudo_id=conteudo.pk,
            usuario=self.usuario,
            dados={"texto": "Conteúdo atualizado"},
        )

        self.assertEqual(versao.numero, 2)
        self.assertEqual(
            versao.status,
            VersaoConteudoInstitucional.Status.RASCUNHO,
        )
        self.assertEqual(
            VersaoConteudoInstitucional.objects.filter(
                conteudo=conteudo
            ).count(),
            2,
        )

    def test_publicar_despublicar_arquivar_e_restaurar(self):
        conteudo = self.criar_conteudo()
        versao = conteudo.versoes.get(numero=1)

        publicar_versao(
            conteudo_id=conteudo.pk,
            versao_id=versao.pk,
            usuario=self.usuario,
        )

        conteudo.refresh_from_db()
        self.assertEqual(
            conteudo.status,
            ConteudoInstitucional.Status.PUBLICADO,
        )

        despublicar_conteudo(
            conteudo_id=conteudo.pk,
            usuario=self.usuario,
        )

        conteudo.refresh_from_db()
        self.assertEqual(
            conteudo.status,
            ConteudoInstitucional.Status.DESPUBLICADO,
        )

        arquivar_conteudo(
            conteudo_id=conteudo.pk,
            usuario=self.usuario,
        )

        conteudo.refresh_from_db()
        self.assertEqual(
            conteudo.status,
            ConteudoInstitucional.Status.ARQUIVADO,
        )

        restaurar_conteudo(
            conteudo_id=conteudo.pk,
            usuario=self.usuario,
        )

        conteudo.refresh_from_db()
        self.assertEqual(
            conteudo.status,
            ConteudoInstitucional.Status.DESPUBLICADO,
        )
        self.assertIsNone(conteudo.arquivado_em)

        self.assertGreaterEqual(
            HistoricoConteudoInstitucional.objects.filter(
                conteudo=conteudo
            ).count(),
            5,
        )

    def test_restaurar_versao_anterior_cria_nova_versao(self):
        conteudo = self.criar_conteudo()

        versao_original = conteudo.versoes.get(numero=1)

        nova_versao = salvar_rascunho(
            conteudo_id=conteudo.pk,
            usuario=self.usuario,
            dados={"texto": "Segunda versão"},
        )

        restaurada = restaurar_versao_anterior(
            conteudo_id=conteudo.pk,
            versao_id=versao_original.pk,
            usuario=self.usuario,
        )

        self.assertEqual(restaurada.numero, 3)
        self.assertEqual(
            restaurada.dados,
            versao_original.dados,
        )
        self.assertEqual(nova_versao.numero, 2)

        self.assertTrue(
            HistoricoConteudoInstitucional.objects.filter(
                conteudo=conteudo,
                tipo_evento=(
                    HistoricoConteudoInstitucional.TipoEvento.RESTAURACAO_VERSAO
                ),
            ).exists()
        )

    def test_novo_rascunho_preserva_publicacao_anterior(self):
        conteudo = self.criar_conteudo()
        versao_original = conteudo.versoes.get(numero=1)

        publicar_versao(
            conteudo_id=conteudo.pk,
            versao_id=versao_original.pk,
            usuario=self.usuario,
        )

        conteudo.refresh_from_db()
        titulo_publicado = conteudo.titulo
        versao_publicada_id = conteudo.versao_publicada_id

        novo_rascunho = salvar_rascunho(
            conteudo_id=conteudo.pk,
            usuario=self.usuario,
            titulo="Novo título em revisão",
            dados={"texto": "Texto ainda não publicado"},
        )

        conteudo.refresh_from_db()
        versao_original.refresh_from_db()

        self.assertEqual(conteudo.titulo, titulo_publicado)
        self.assertEqual(conteudo.versao_publicada_id, versao_publicada_id)
        self.assertEqual(
            conteudo.status,
            ConteudoInstitucional.Status.PUBLICADO,
        )
        self.assertEqual(
            versao_original.status,
            VersaoConteudoInstitucional.Status.PUBLICADA,
        )
        self.assertEqual(
            novo_rascunho.status,
            VersaoConteudoInstitucional.Status.RASCUNHO,
        )
        self.assertEqual(
            novo_rascunho.dados["titulo"],
            "Novo título em revisão",
        )

    def test_usuario_sem_permissao_nao_pode_criar_conteudo(self):
        User = get_user_model()
        usuario = User.objects.create_user(
            email="sem.permissao@teste.com",
            password="SenhaTeste123!",
        )

        with self.assertRaises(PermissionDenied):
            criar_conteudo(
                usuario=usuario,
                tipo=ConteudoInstitucional.Tipo.SOBRE,
                chave="conteudo-sem-permissao",
                titulo="Sem autorização",
                dados={"texto": "Teste"},
            )

    def test_versao_nao_permite_alterar_dados_ou_identidade(self):
        conteudo = self.criar_conteudo()
        versao = conteudo.versoes.get(numero=1)

        versao.dados = {"texto": "Alteração indevida"}
        with self.assertRaises(ValidationError):
            versao.save()

        versao.refresh_from_db()
        self.assertEqual(
            versao.dados,
            {
                "texto": "Conteúdo inicial",
                "titulo": "Sobre a clínica",
            },
        )

    def test_versao_nao_permite_transicao_invalida(self):
        conteudo = self.criar_conteudo()
        versao = conteudo.versoes.get(numero=1)

        versao.status = VersaoConteudoInstitucional.Status.SUBSTITUIDA

        with self.assertRaises(ValidationError):
            versao.save()

    def test_versao_nao_pode_ser_excluida(self):
        conteudo = self.criar_conteudo()
        versao = conteudo.versoes.get(numero=1)

        with self.assertRaises(ValidationError):
            versao.delete()

        self.assertTrue(
            VersaoConteudoInstitucional.objects.filter(pk=versao.pk).exists()
        )

    def test_queryset_de_versoes_bloqueia_operacoes_em_lote(self):
        conteudo = self.criar_conteudo()
        versao = conteudo.versoes.get(numero=1)

        with self.assertRaises(ValidationError):
            VersaoConteudoInstitucional.objects.filter(pk=versao.pk).update(
                dados={"texto": "Alteração em lote"}
            )

        with self.assertRaises(ValidationError):
            VersaoConteudoInstitucional.objects.bulk_update(
                [versao], ["dados"]
            )

        with self.assertRaises(ValidationError):
            VersaoConteudoInstitucional.objects.bulk_create([
                VersaoConteudoInstitucional(
                    conteudo=conteudo,
                    numero=2,
                    dados={"texto": "Criação em lote"},
                )
            ])

        with self.assertRaises(ValidationError):
            VersaoConteudoInstitucional.objects.filter(pk=versao.pk).delete()

    def test_historico_nao_permite_alteracao_individual(self):
        conteudo = self.criar_conteudo()
        historico = conteudo.historico.first()
        descricao_original = historico.descricao

        historico.descricao = "Alteração indevida"

        with self.assertRaises(ValidationError):
            historico.save()

        historico.refresh_from_db()
        self.assertEqual(historico.descricao, descricao_original)

    def test_historico_nao_pode_ser_excluido(self):
        conteudo = self.criar_conteudo()
        historico = conteudo.historico.first()

        with self.assertRaises(ValidationError):
            historico.delete()

        self.assertTrue(
            HistoricoConteudoInstitucional.objects.filter(
                pk=historico.pk
            ).exists()
        )

    def test_queryset_de_historico_bloqueia_operacoes_em_lote(self):
        conteudo = self.criar_conteudo()
        historico = conteudo.historico.first()

        with self.assertRaises(ValidationError):
            HistoricoConteudoInstitucional.objects.filter(
                pk=historico.pk
            ).update(descricao="Alteração em lote")

        with self.assertRaises(ValidationError):
            HistoricoConteudoInstitucional.objects.bulk_update(
                [historico], ["descricao"]
            )

        with self.assertRaises(ValidationError):
            HistoricoConteudoInstitucional.objects.bulk_create([
                HistoricoConteudoInstitucional(
                    conteudo=conteudo,
                    tipo_evento=HistoricoConteudoInstitucional.TipoEvento.EDICAO,
                    descricao="Evento em lote",
                    dados_novos={},
                )
            ])

        with self.assertRaises(ValidationError):
            HistoricoConteudoInstitucional.objects.filter(
                pk=historico.pk
            ).delete()


    def criar_usuario_com_permissoes(self, email, *codenames, ativo=True):
        User = get_user_model()
        usuario = User.objects.create_user(
            email=email,
            password="SenhaTeste123!",
        )
        usuario.is_active = ativo
        usuario.save(update_fields=["is_active"])

        permissoes = Permission.objects.filter(
            content_type__app_label="site_institucional",
            codename__in=codenames,
        )

        encontrados = set(permissoes.values_list("codename", flat=True))
        esperados = set(codenames)

        self.assertEqual(encontrados, esperados)

        usuario.user_permissions.add(*permissoes)
        return usuario

    def test_edicao_nao_concede_permissao_de_publicacao(self):
        conteudo = self.criar_conteudo()
        usuario = self.criar_usuario_com_permissoes(
            "editor@teste.com",
            "change_conteudoinstitucional",
        )

        salvar_rascunho(
            conteudo_id=conteudo.pk,
            usuario=usuario,
            dados={"texto": "Edição autorizada"},
        )

        versao = conteudo.versoes.get(numero=1)

        with self.assertRaises(PermissionDenied):
            publicar_versao(
                conteudo_id=conteudo.pk,
                versao_id=versao.pk,
                usuario=usuario,
            )

    def test_publicacao_nao_concede_permissao_de_edicao(self):
        conteudo = self.criar_conteudo()
        usuario = self.criar_usuario_com_permissoes(
            "publicador@teste.com",
            "publicar_conteudo",
        )

        versao = conteudo.versoes.get(numero=1)

        publicar_versao(
            conteudo_id=conteudo.pk,
            versao_id=versao.pk,
            usuario=self.usuario,
        )

        with self.assertRaises(PermissionDenied):
            salvar_rascunho(
                conteudo_id=conteudo.pk,
                usuario=usuario,
                dados={"texto": "Edição não autorizada"},
            )

    def test_publicacao_nao_concede_permissao_de_arquivamento(self):
        conteudo = self.criar_conteudo()
        usuario = self.criar_usuario_com_permissoes(
            "publicador.arquivo@teste.com",
            "publicar_conteudo",
        )

        with self.assertRaises(PermissionDenied):
            arquivar_conteudo(
                conteudo_id=conteudo.pk,
                usuario=usuario,
            )

        conteudo.refresh_from_db()
        self.assertNotEqual(
            conteudo.status,
            ConteudoInstitucional.Status.ARQUIVADO,
        )

    def test_arquivamento_nao_concede_permissao_de_despublicacao(self):
        conteudo = self.criar_conteudo()
        versao = conteudo.versoes.get(numero=1)

        publicar_versao(
            conteudo_id=conteudo.pk,
            versao_id=versao.pk,
            usuario=self.usuario,
        )

        usuario = self.criar_usuario_com_permissoes(
            "arquivador@teste.com",
            "arquivar_conteudo",
        )

        with self.assertRaises(PermissionDenied):
            despublicar_conteudo(
                conteudo_id=conteudo.pk,
                usuario=usuario,
            )

        conteudo.refresh_from_db()
        self.assertEqual(
            conteudo.status,
            ConteudoInstitucional.Status.PUBLICADO,
        )

    def test_usuario_inativo_nao_pode_operar(self):
        conteudo = self.criar_conteudo()
        usuario = self.criar_usuario_com_permissoes(
            "inativo@teste.com",
            "change_conteudoinstitucional",
            "publicar_conteudo",
            ativo=False,
        )

        with self.assertRaises(PermissionDenied):
            salvar_rascunho(
                conteudo_id=conteudo.pk,
                usuario=usuario,
                dados={"texto": "Não autorizado"},
            )

        versao = conteudo.versoes.get(numero=1)

        with self.assertRaises(PermissionDenied):
            publicar_versao(
                conteudo_id=conteudo.pk,
                versao_id=versao.pk,
                usuario=usuario,
            )

    def test_permissao_de_historico_nao_concede_edicao_ou_publicacao(self):
        conteudo = self.criar_conteudo()
        usuario = self.criar_usuario_com_permissoes(
            "historico@teste.com",
            "view_historicoconteudoinstitucional",
        )

        historico = list(
            __import__(
                "apps.site_institucional.services",
                fromlist=["obter_historico_conteudo"],
            ).obter_historico_conteudo(
                conteudo_id=conteudo.pk,
                usuario=usuario,
            )
        )
        self.assertTrue(historico)

        with self.assertRaises(PermissionDenied):
            salvar_rascunho(
                conteudo_id=conteudo.pk,
                usuario=usuario,
                dados={"texto": "Não autorizado"},
            )

        versao = conteudo.versoes.get(numero=1)

        with self.assertRaises(PermissionDenied):
            publicar_versao(
                conteudo_id=conteudo.pk,
                versao_id=versao.pk,
                usuario=usuario,
            )
