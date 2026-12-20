import hashlib
import uuid
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import PermissionDenied, ValidationError
from django.contrib.contenttypes.models import ContentType
from django.test import TestCase

from apps.site_institucional.models import (
    ConteudoInstitucional,
    HistoricoImagemInstitucional,
    ImagemInstitucional,
    VersaoConteudoInstitucional,
    VersaoImagemInstitucional,
    VinculoImagemConteudo,
)
from apps.site_institucional.image_services import (
    criar_imagem,
    substituir_imagem,
    arquivar_imagem,
    restaurar_imagem,
    obter_imagem,
    listar_imagens,
    obter_historico_imagem,
    vincular_imagem_a_versao_conteudo,
    listar_imagens_da_versao_conteudo,
)
from apps.site_institucional.services import criar_conteudo, salvar_rascunho


User = get_user_model()


class BibliotecaImagemServicesTests(TestCase):

    def setUp(self):
        self.usuario = User.objects.create_superuser(
            email="biblioteca.superuser@teste.com",
            password="SenhaTeste123!",
            first_name="Biblioteca",
        )

    def metadados(self, **alteracoes):
        dados = {
            "storage_key": uuid.uuid4().hex,
            "nome_arquivo": "imagem-teste.png",
            "mime_type": "image/png",
            "tamanho_bytes": 2048,
            "largura": 800,
            "altura": 600,
            "checksum_sha256": hashlib.sha256(
                uuid.uuid4().bytes
            ).hexdigest(),
        }
        dados.update(alteracoes)
        return dados

    def criar_imagem(self, **alteracoes):
        return criar_imagem(
            usuario=self.usuario,
            titulo="Imagem de teste",
            descricao="Descrição de teste",
            **self.metadados(**alteracoes),
        )

    def criar_conteudo_rascunho(self):
        conteudo = criar_conteudo(
            usuario=self.usuario,
            tipo=ConteudoInstitucional.Tipo.SOBRE,
            chave=f"pagina-{uuid.uuid4().hex[:12]}",
            titulo="Página de teste",
            dados={"texto": "Conteúdo de teste"},
        )
        versao = VersaoConteudoInstitucional.objects.get(
            conteudo=conteudo,
            numero=1,
        )
        return conteudo, versao

    def permissao(self, modelo, codename):
        content_type = ContentType.objects.get(
            app_label="site_institucional",
            model=modelo,
        )
        return Permission.objects.get(
            content_type=content_type,
            codename=codename,
        )

    def criar_usuario(self, email):
        return User.objects.create_user(
            email=email,
            password="SenhaTeste123!",
        )

    def test_criacao_gera_identidade_versao_e_historico(self):
        imagem = self.criar_imagem()

        self.assertEqual(imagem.status, ImagemInstitucional.Status.ATIVA)
        self.assertIsNotNone(imagem.versao_atual_id)

        versao = VersaoImagemInstitucional.objects.get(
            imagem=imagem,
            numero=1,
        )
        self.assertEqual(imagem.versao_atual_id, versao.pk)
        self.assertEqual(versao.mime_type, "image/png")

        evento = HistoricoImagemInstitucional.objects.get(
            imagem=imagem,
            tipo_evento=HistoricoImagemInstitucional.TipoEvento.ENVIO,
        )
        self.assertEqual(evento.versao_id, versao.pk)
        self.assertEqual(evento.usuario_id, self.usuario.pk)

    def test_substituicao_cria_nova_versao_sem_apagar_anterior(self):
        imagem = self.criar_imagem()
        versao_anterior = imagem.versao_atual

        imagem_atualizada = substituir_imagem(
            imagem_id=imagem.pk,
            usuario=self.usuario,
            **self.metadados(nome_arquivo="nova-imagem.webp",
                             mime_type="image/webp"),
        )

        imagem_atualizada.refresh_from_db()
        versao_anterior.refresh_from_db()

        self.assertEqual(
            VersaoImagemInstitucional.objects.filter(
                imagem=imagem,
            ).count(),
            2,
        )
        self.assertEqual(imagem_atualizada.versao_atual.numero, 2)
        self.assertNotEqual(
            imagem_atualizada.versao_atual_id,
            versao_anterior.pk,
        )
        self.assertEqual(versao_anterior.numero, 1)

        evento = HistoricoImagemInstitucional.objects.get(
            imagem=imagem,
            tipo_evento=HistoricoImagemInstitucional.TipoEvento.SUBSTITUICAO,
        )
        self.assertEqual(evento.versao_id, imagem_atualizada.versao_atual_id)
        self.assertIsNotNone(evento.dados_anteriores)

    def test_imagem_arquivada_e_restaurada_com_historico(self):
        imagem = self.criar_imagem()

        arquivar_imagem(imagem_id=imagem.pk, usuario=self.usuario)
        imagem.refresh_from_db()

        self.assertEqual(
            imagem.status,
            ImagemInstitucional.Status.ARQUIVADA,
        )

        restaurar_imagem(imagem_id=imagem.pk, usuario=self.usuario)
        imagem.refresh_from_db()

        self.assertEqual(imagem.status, ImagemInstitucional.Status.ATIVA)
        self.assertEqual(
            HistoricoImagemInstitucional.objects.filter(
                imagem=imagem,
            ).count(),
            3,
        )

        self.assertTrue(
            HistoricoImagemInstitucional.objects.filter(
                imagem=imagem,
                tipo_evento=HistoricoImagemInstitucional.TipoEvento.ARQUIVAMENTO,
            ).exists()
        )
        self.assertTrue(
            HistoricoImagemInstitucional.objects.filter(
                imagem=imagem,
                tipo_evento=HistoricoImagemInstitucional.TipoEvento.RESTAURACAO,
            ).exists()
        )

    def test_nao_substitui_imagem_arquivada(self):
        imagem = self.criar_imagem()
        arquivar_imagem(imagem_id=imagem.pk, usuario=self.usuario)

        with self.assertRaises(ValidationError):
            substituir_imagem(
                imagem_id=imagem.pk,
                usuario=self.usuario,
                **self.metadados(),
            )

        self.assertEqual(
            VersaoImagemInstitucional.objects.filter(imagem=imagem).count(),
            1,
        )

    def test_validacoes_de_metadados_rejeitam_arquivo_invalido(self):
        casos_invalidos = [
            {"mime_type": "image/svg+xml"},
            {"tamanho_bytes": 10 * 1024 * 1024 + 1},
            {"tamanho_bytes": True},
            {"largura": 0},
            {"altura": -1},
            {"largura": True},
            {"largura": 10000, "altura": 10000},
            {"storage_key": "../arquivo.png"},
            {"storage_key": "pasta/arquivo.png"},
            {"storage_key": "pasta\\arquivo.png"},
            {"checksum_sha256": "invalido"},
        ]

        for alteracoes in casos_invalidos:
            with self.subTest(alteracoes=alteracoes):
                with self.assertRaises(ValidationError):
                    self.criar_imagem(**alteracoes)

        self.assertEqual(ImagemInstitucional.objects.count(), 0)
        self.assertEqual(VersaoImagemInstitucional.objects.count(), 0)
        self.assertEqual(HistoricoImagemInstitucional.objects.count(), 0)

    def test_falha_no_historico_reverte_criacao_inteira(self):
        with patch(
            "apps.site_institucional.image_services._registrar_historico",
            side_effect=ValidationError("Falha simulada no histórico."),
        ):
            with self.assertRaises(ValidationError):
                self.criar_imagem()

        self.assertEqual(ImagemInstitucional.objects.count(), 0)
        self.assertEqual(VersaoImagemInstitucional.objects.count(), 0)
        self.assertEqual(HistoricoImagemInstitucional.objects.count(), 0)

    def test_permissao_de_adicao_exige_concessao_individual(self):
        usuario = self.criar_usuario("biblioteca.sem.permissao@teste.com")

        with self.assertRaises(PermissionDenied):
            criar_imagem(
                usuario=usuario,
                titulo="Sem permissão",
                **self.metadados(),
            )

        usuario.user_permissions.add(
            self.permissao("imageminstitucional", "add_imageminstitucional")
        )

        imagem = criar_imagem(
            usuario=usuario,
            titulo="Com permissão",
            **self.metadados(),
        )
        self.assertIsNotNone(imagem.pk)

    def test_permissao_concedida_por_grupo_nao_autoriza_adicao(self):
        usuario = self.criar_usuario("biblioteca.grupo@teste.com")
        grupo = Group.objects.create(name="Grupo biblioteca")
        grupo.permissions.add(
            self.permissao("imageminstitucional", "add_imageminstitucional")
        )
        usuario.groups.add(grupo)

        with self.assertRaises(PermissionDenied):
            criar_imagem(
                usuario=usuario,
                titulo="Acesso por grupo",
                **self.metadados(),
            )

        self.assertEqual(ImagemInstitucional.objects.count(), 0)

    def test_usuario_inativo_nao_pode_adicionar_imagem(self):
        usuario = self.criar_usuario("biblioteca.inativo@teste.com")
        usuario.is_active = False
        usuario.save(update_fields=["is_active"])

        with self.assertRaises(PermissionDenied):
            criar_imagem(
                usuario=usuario,
                titulo="Usuário inativo",
                **self.metadados(),
            )

    def test_consulta_da_biblioteca_exige_permissao_view(self):
        imagem = self.criar_imagem()
        usuario = self.criar_usuario("biblioteca.consulta@teste.com")

        with self.assertRaises(PermissionDenied):
            obter_imagem(imagem_id=imagem.pk, usuario=usuario)

        usuario.user_permissions.add(
            self.permissao("imageminstitucional", "view_imageminstitucional")
        )

        consultada = obter_imagem(imagem_id=imagem.pk, usuario=usuario)
        self.assertEqual(consultada.pk, imagem.pk)

        resultado = listar_imagens(usuario=usuario)
        self.assertIn(imagem.pk, list(resultado.values_list("pk", flat=True)))

    def test_historico_exige_permissao_propria(self):
        imagem = self.criar_imagem()
        usuario = self.criar_usuario("biblioteca.historico@teste.com")

        usuario.user_permissions.add(
            self.permissao("imageminstitucional", "view_imageminstitucional")
        )

        with self.assertRaises(PermissionDenied):
            obter_historico_imagem(imagem_id=imagem.pk, usuario=usuario)

        usuario.user_permissions.add(
            self.permissao(
                "historicoimageminstitucional",
                "view_historicoimageminstitucional",
            )
        )

        historico = obter_historico_imagem(
            imagem_id=imagem.pk,
            usuario=usuario,
        )
        self.assertEqual(historico.count(), 1)

    def test_associacao_de_imagem_a_versao_em_rascunho(self):
        imagem = self.criar_imagem()
        _, versao_conteudo = self.criar_conteudo_rascunho()

        vinculo = vincular_imagem_a_versao_conteudo(
            versao_conteudo_id=versao_conteudo.pk,
            versao_imagem_id=imagem.versao_atual_id,
            usuario=self.usuario,
            campo="imagem_destaque",
            posicao=0,
        )

        self.assertEqual(vinculo.versao_conteudo_id, versao_conteudo.pk)
        self.assertEqual(vinculo.versao_imagem_id, imagem.versao_atual_id)

        listagem = listar_imagens_da_versao_conteudo(
            versao_conteudo_id=versao_conteudo.pk,
            usuario=self.usuario,
        )
        self.assertEqual(listagem.count(), 1)

    def test_salvar_rascunho_preserva_imagens_quando_lista_omitida(self):
        imagem = self.criar_imagem()
        conteudo, versao_original = self.criar_conteudo_rascunho()

        vincular_imagem_a_versao_conteudo(
            versao_conteudo_id=versao_original.pk,
            versao_imagem_id=imagem.versao_atual_id,
            usuario=self.usuario,
            campo="hero",
            posicao=0,
        )

        with patch(
            "apps.site_institucional.image_storage_backend.arquivo_existe",
            return_value=True,
        ):
            nova_versao = salvar_rascunho(
                conteudo_id=conteudo.pk,
                usuario=self.usuario,
                dados={"texto": "Texto atualizado"},
            )

        vinculos_novos = VinculoImagemConteudo.objects.filter(
            versao_conteudo=nova_versao,
        )

        self.assertEqual(vinculos_novos.count(), 1)
        self.assertEqual(
            vinculos_novos.get().versao_imagem_id,
            imagem.versao_atual_id,
        )
        self.assertEqual(
            VinculoImagemConteudo.objects.filter(
                versao_conteudo=versao_original,
            ).count(),
            1,
        )

    def test_salvar_rascunho_substitui_selecao_explicita_de_imagens(self):
        imagem_antiga = self.criar_imagem()
        imagem_nova = self.criar_imagem()
        conteudo, versao_original = self.criar_conteudo_rascunho()

        vincular_imagem_a_versao_conteudo(
            versao_conteudo_id=versao_original.pk,
            versao_imagem_id=imagem_antiga.versao_atual_id,
            usuario=self.usuario,
            campo="hero",
            posicao=0,
        )

        nova_versao = salvar_rascunho(
            conteudo_id=conteudo.pk,
            usuario=self.usuario,
            dados={"texto": "Nova imagem"},
            imagens=[
                {
                    "versao_imagem_id": imagem_nova.versao_atual_id,
                    "campo": "hero",
                    "posicao": 0,
                }
            ],
        )

        vinculos_novos = VinculoImagemConteudo.objects.filter(
            versao_conteudo=nova_versao,
        )

        self.assertEqual(vinculos_novos.count(), 1)
        self.assertEqual(
            vinculos_novos.get().versao_imagem_id,
            imagem_nova.versao_atual_id,
        )
        self.assertEqual(
            VinculoImagemConteudo.objects.filter(
                versao_conteudo=versao_original,
            ).count(),
            1,
        )

    def test_lista_vazia_remove_imagens_somente_da_nova_versao(self):
        imagem = self.criar_imagem()
        conteudo, versao_original = self.criar_conteudo_rascunho()

        vincular_imagem_a_versao_conteudo(
            versao_conteudo_id=versao_original.pk,
            versao_imagem_id=imagem.versao_atual_id,
            usuario=self.usuario,
            campo="hero",
            posicao=0,
        )

        nova_versao = salvar_rascunho(
            conteudo_id=conteudo.pk,
            usuario=self.usuario,
            dados={"texto": "Imagem removida"},
            imagens=[],
        )

        self.assertEqual(
            VinculoImagemConteudo.objects.filter(
                versao_conteudo=nova_versao,
            ).count(),
            0,
        )
        self.assertEqual(
            VinculoImagemConteudo.objects.filter(
                versao_conteudo=versao_original,
            ).count(),
            1,
        )

    def test_nao_associa_imagem_arquivada(self):
        imagem = self.criar_imagem()
        _, versao_conteudo = self.criar_conteudo_rascunho()
        arquivar_imagem(imagem_id=imagem.pk, usuario=self.usuario)

        with self.assertRaises(ValidationError):
            vincular_imagem_a_versao_conteudo(
                versao_conteudo_id=versao_conteudo.pk,
                versao_imagem_id=imagem.versao_atual_id,
                usuario=self.usuario,
                campo="imagem_destaque",
            )

        self.assertEqual(VinculoImagemConteudo.objects.count(), 0)

    def test_nao_associa_duas_imagens_na_mesma_posicao_do_campo(self):
        imagem_a = self.criar_imagem()
        imagem_b = self.criar_imagem()
        _, versao_conteudo = self.criar_conteudo_rascunho()

        vincular_imagem_a_versao_conteudo(
            versao_conteudo_id=versao_conteudo.pk,
            versao_imagem_id=imagem_a.versao_atual_id,
            usuario=self.usuario,
            campo="galeria",
            posicao=0,
        )

        with self.assertRaises(ValidationError):
            vincular_imagem_a_versao_conteudo(
                versao_conteudo_id=versao_conteudo.pk,
                versao_imagem_id=imagem_b.versao_atual_id,
                usuario=self.usuario,
                campo="galeria",
                posicao=0,
            )

        self.assertEqual(VinculoImagemConteudo.objects.count(), 1)

    def test_modelos_historicos_nao_permitem_alteracao_direta(self):
        imagem = self.criar_imagem()
        versao = imagem.versao_atual
        evento = HistoricoImagemInstitucional.objects.get(imagem=imagem)

        versao.nome_arquivo = "alterado.png"
        with self.assertRaises(ValidationError):
            versao.save()

        with self.assertRaises(ValidationError):
            versao.delete()

        evento.descricao = "Histórico adulterado"
        with self.assertRaises(ValidationError):
            evento.save()

        with self.assertRaises(ValidationError):
            evento.delete()

        with self.assertRaises(ValidationError):
            imagem.delete()

        with self.assertRaises(ValidationError):
            VersaoImagemInstitucional.objects.filter(pk=versao.pk).update(
                nome_arquivo="alterado.png"
            )

        with self.assertRaises(ValidationError):
            HistoricoImagemInstitucional.objects.filter(pk=evento.pk).delete()
