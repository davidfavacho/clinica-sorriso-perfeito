from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase

from apps.configuracoes.models import (
    ConfiguracaoClinica,
    HistoricoConfiguracaoClinica,
)
from apps.configuracoes.services import (
    obter_configuracao,
    obter_historico,
    alterar_configuracao,
    restaurar_configuracao,
)


class ConfiguracoesClinicaServiceTests(TestCase):

    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser(
            email="config.admin@teste.com",
            password="SenhaTeste123!",
            first_name="Administrador",
        )

    def criar_usuario_com_permissoes(self, email, *codenames, ativo=True):
        User = get_user_model()
        usuario = User.objects.create_user(
            email=email,
            password="SenhaTeste123!",
        )
        usuario.is_active = ativo
        usuario.save(update_fields=["is_active"])

        permissoes = Permission.objects.filter(
            content_type__app_label="configuracoes",
            codename__in=codenames,
        )

        encontrados = set(permissoes.values_list("codename", flat=True))
        self.assertEqual(encontrados, set(codenames))

        usuario.user_permissions.add(*permissoes)
        return usuario

    def configurar(self, dados, motivo="Configuração inicial"):
        return alterar_configuracao(
            usuario=self.admin,
            dados=dados,
            motivo=motivo,
        )

    def test_consulta_nao_cria_configuracao_automaticamente(self):
        resultado = obter_configuracao(usuario=self.admin)

        self.assertIsNone(resultado)
        self.assertFalse(ConfiguracaoClinica.objects.exists())

    def test_criacao_inicial_gera_revisao_e_historico(self):
        dados = {
            "clinica": {"nome": "Clínica Sorriso Perfeito"},
            "contato": {"telefone": "000000000"},
        }

        configuracao = self.configurar(dados)

        self.assertEqual(configuracao.chave, "principal")
        self.assertEqual(configuracao.dados, dados)
        self.assertEqual(configuracao.revisao, 1)
        self.assertEqual(configuracao.criado_por, self.admin)
        self.assertEqual(configuracao.atualizado_por, self.admin)

        historico = HistoricoConfiguracaoClinica.objects.get()

        self.assertEqual(
            historico.tipo_evento,
            HistoricoConfiguracaoClinica.TipoEvento.CRIACAO,
        )
        self.assertIsNone(historico.revisao_anterior)
        self.assertEqual(historico.revisao_nova, 1)
        self.assertEqual(historico.dados_anteriores, None)
        self.assertEqual(historico.dados_novos, dados)
        self.assertEqual(
            historico.campos_alterados,
            ["clinica", "contato"],
        )

    def test_alteracao_incrementa_revisao_e_preserva_snapshot(self):
        inicial = {"clinica": {"nome": "Nome antigo"}}
        atualizado = {"clinica": {"nome": "Nome novo"}}

        configuracao = self.configurar(inicial)
        alterada = self.configurar(
            atualizado,
            motivo="Atualização dos dados",
        )

        self.assertEqual(alterada.pk, configuracao.pk)
        self.assertEqual(alterada.revisao, 2)
        self.assertEqual(alterada.dados, atualizado)

        historicos = list(
            HistoricoConfiguracaoClinica.objects.order_by("revisao_nova")
        )

        self.assertEqual(len(historicos), 2)
        self.assertEqual(
            historicos[1].tipo_evento,
            HistoricoConfiguracaoClinica.TipoEvento.ALTERACAO,
        )
        self.assertEqual(historicos[1].revisao_anterior, 1)
        self.assertEqual(historicos[1].revisao_nova, 2)
        self.assertEqual(historicos[1].dados_anteriores, inicial)
        self.assertEqual(historicos[1].dados_novos, atualizado)
        self.assertEqual(historicos[1].campos_alterados, ["clinica"])

    def test_restauracao_cria_nova_revisao_sem_apagar_historico(self):
        original = {"clinica": {"nome": "Nome original"}}
        atualizado = {"clinica": {"nome": "Nome atualizado"}}

        self.configurar(original)
        self.configurar(atualizado, motivo="Alteração")

        historico_original = HistoricoConfiguracaoClinica.objects.get(
            revisao_nova=1
        )

        restaurada = restaurar_configuracao(
            usuario=self.admin,
            historico_id=historico_original.pk,
            motivo="Retorno aos dados anteriores",
        )

        self.assertEqual(restaurada.revisao, 3)
        self.assertEqual(restaurada.dados, original)
        self.assertEqual(
            HistoricoConfiguracaoClinica.objects.count(),
            3,
        )

        evento = HistoricoConfiguracaoClinica.objects.get(
            revisao_nova=3
        )
        self.assertEqual(
            evento.tipo_evento,
            HistoricoConfiguracaoClinica.TipoEvento.RESTAURACAO,
        )
        self.assertEqual(evento.revisao_anterior, 2)
        self.assertEqual(evento.dados_anteriores, atualizado)
        self.assertEqual(evento.dados_novos, original)

    def test_rejeita_alteracao_sem_mudanca(self):
        dados = {"clinica": {"nome": "Nome"}}
        self.configurar(dados)

        with self.assertRaises(ValidationError):
            self.configurar(dados, motivo="Tentativa repetida")

        self.assertEqual(ConfiguracaoClinica.objects.get().revisao, 1)
        self.assertEqual(HistoricoConfiguracaoClinica.objects.count(), 1)

    def test_rejeita_dados_que_nao_sao_objeto_json(self):
        for dados in ([], "texto", 123, None):
            with self.subTest(dados=dados):
                with self.assertRaises(ValidationError):
                    self.configurar(dados)

        self.assertFalse(ConfiguracaoClinica.objects.exists())
        self.assertFalse(HistoricoConfiguracaoClinica.objects.exists())

    def test_rejeita_valores_nao_compativeis_com_json(self):
        with self.assertRaises(ValidationError):
            self.configurar(
                {"valor": float("nan")},
                motivo="Teste de JSON inválido",
            )

        self.assertFalse(ConfiguracaoClinica.objects.exists())

    def test_motivo_e_obrigatorio(self):
        with self.assertRaises(ValidationError):
            self.configurar({"clinica": {"nome": "Teste"}}, motivo="   ")

        self.assertFalse(ConfiguracaoClinica.objects.exists())

    def test_falha_no_historico_reverte_criacao_da_configuracao(self):
        with patch(
            "apps.configuracoes.services._registrar_historico",
            side_effect=ValidationError("Falha simulada no histórico."),
        ):
            with self.assertRaises(ValidationError):
                self.configurar({"clinica": {"nome": "Teste"}})

        self.assertFalse(ConfiguracaoClinica.objects.exists())
        self.assertFalse(HistoricoConfiguracaoClinica.objects.exists())

    def test_falha_no_historico_reverte_alteracao(self):
        original = {"clinica": {"nome": "Nome original"}}
        atualizado = {"clinica": {"nome": "Nome atualizado"}}

        configuracao = self.configurar(original)

        with patch(
            "apps.configuracoes.services._registrar_historico",
            side_effect=ValidationError("Falha simulada no histórico."),
        ):
            with self.assertRaises(ValidationError):
                self.configurar(atualizado, motivo="Alteração")

        configuracao.refresh_from_db()
        self.assertEqual(configuracao.dados, original)
        self.assertEqual(configuracao.revisao, 1)
        self.assertEqual(HistoricoConfiguracaoClinica.objects.count(), 1)

    def test_usuario_sem_permissao_nao_consulta_nem_altera(self):
        usuario = self.criar_usuario_com_permissoes(
            "sem.permissao@teste.com"
        )

        with self.assertRaises(PermissionDenied):
            obter_configuracao(usuario=usuario)

        with self.assertRaises(PermissionDenied):
            alterar_configuracao(
                usuario=usuario,
                dados={"clinica": {"nome": "Teste"}},
                motivo="Tentativa não autorizada",
            )

        self.assertFalse(ConfiguracaoClinica.objects.exists())

    def test_permissoes_individuais_nao_se_concedem_automaticamente(self):
        usuario = self.criar_usuario_com_permissoes(
            "somente.visualiza@teste.com",
            "visualizar_configuracoes_clinica",
        )

        self.configurar({"clinica": {"nome": "Teste"}})

        self.assertIsNotNone(obter_configuracao(usuario=usuario))

        with self.assertRaises(PermissionDenied):
            alterar_configuracao(
                usuario=usuario,
                dados={"clinica": {"nome": "Outro nome"}},
                motivo="Tentativa de edição",
            )

    def test_usuario_inativo_nao_pode_operar(self):
        usuario = self.criar_usuario_com_permissoes(
            "inativo@teste.com",
            "visualizar_configuracoes_clinica",
            ativo=False,
        )

        with self.assertRaises(PermissionDenied):
            obter_configuracao(usuario=usuario)

    def test_permissao_de_historico_e_independente(self):
        self.configurar({"clinica": {"nome": "Teste"}})

        usuario = self.criar_usuario_com_permissoes(
            "somente.historico@teste.com",
            "visualizar_historico_configuracoes_clinica",
        )

        historico = list(obter_historico(usuario=usuario))

        self.assertEqual(len(historico), 1)

        with self.assertRaises(PermissionDenied):
            obter_configuracao(usuario=usuario)

    def test_limite_do_historico_e_validado(self):
        for limite in (0, -1, 201, True, "50"):
            with self.subTest(limite=limite):
                with self.assertRaises(ValidationError):
                    obter_historico(
                        usuario=self.admin,
                        limite=limite,
                    )

    def test_restauracao_rejeita_historico_de_outra_configuracao(self):
        self.configurar({"clinica": {"nome": "Teste"}})
        historico = HistoricoConfiguracaoClinica.objects.get()

        with self.assertRaises(ValidationError):
            restaurar_configuracao(
                usuario=self.admin,
                historico_id=historico.pk + 999,
                motivo="Histórico inexistente",
            )

        configuracao = ConfiguracaoClinica.objects.get()
        self.assertEqual(configuracao.revisao, 1)
        self.assertEqual(HistoricoConfiguracaoClinica.objects.count(), 1)


class ProtecaoModelosConfiguracoesTests(TestCase):

    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser(
            email="protecao.config@teste.com",
            password="SenhaTeste123!",
            first_name="Administrador",
        )

        self.configuracao = alterar_configuracao(
            usuario=self.admin,
            dados={"clinica": {"nome": "Clínica original"}},
            motivo="Criação para testes de proteção",
        )

        self.historico = HistoricoConfiguracaoClinica.objects.get()

    def novo_historico(self):
        return HistoricoConfiguracaoClinica(
            configuracao=self.configuracao,
            usuario=self.admin,
            tipo_evento=HistoricoConfiguracaoClinica.TipoEvento.ALTERACAO,
            motivo="Tentativa de gravação direta",
            revisao_anterior=1,
            revisao_nova=2,
            campos_alterados=["clinica"],
            dados_anteriores={"clinica": {"nome": "Antigo"}},
            dados_novos={"clinica": {"nome": "Novo"}},
        )

    def test_configuracao_nao_pode_ser_criada_diretamente(self):
        with self.assertRaises(ValidationError):
            ConfiguracaoClinica.objects.create(
                chave="outra",
                dados={"clinica": {"nome": "Teste"}},
            )

    def test_configuracao_nao_pode_ser_gravada_diretamente(self):
        self.configuracao.dados = {"clinica": {"nome": "Adulterado"}}

        with self.assertRaises(ValidationError):
            self.configuracao.save()

        self.configuracao.refresh_from_db()
        self.assertEqual(
            self.configuracao.dados,
            {"clinica": {"nome": "Clínica original"}},
        )

    def test_configuracao_nao_pode_ser_excluida(self):
        with self.assertRaises(ValidationError):
            self.configuracao.delete()

        with self.assertRaises(ValidationError):
            ConfiguracaoClinica.objects.filter(
                pk=self.configuracao.pk
            ).delete()

        self.assertTrue(
            ConfiguracaoClinica.objects.filter(
                pk=self.configuracao.pk
            ).exists()
        )

    def test_queryset_da_configuracao_bloqueia_operacoes_em_lote(self):
        with self.assertRaises(ValidationError):
            ConfiguracaoClinica.objects.filter(
                pk=self.configuracao.pk
            ).update(revisao=99)

        with self.assertRaises(ValidationError):
            ConfiguracaoClinica.objects.bulk_create([
                ConfiguracaoClinica(
                    chave="lote",
                    dados={"clinica": {"nome": "Lote"}},
                )
            ])

        with self.assertRaises(ValidationError):
            ConfiguracaoClinica.objects.bulk_update(
                [self.configuracao],
                ["dados"],
            )

        self.configuracao.refresh_from_db()
        self.assertEqual(self.configuracao.revisao, 1)
        self.assertEqual(ConfiguracaoClinica.objects.count(), 1)

    def test_historico_nao_pode_ser_criado_diretamente(self):
        with self.assertRaises(ValidationError):
            self.novo_historico().save()

    def test_historico_existente_nao_pode_ser_alterado_ou_excluido(self):
        self.historico.motivo = "Motivo adulterado"

        with self.assertRaises(ValidationError):
            self.historico.save()

        with self.assertRaises(ValidationError):
            self.historico.delete()

        self.historico.refresh_from_db()
        self.assertEqual(
            self.historico.motivo,
            "Criação para testes de proteção",
        )

        self.assertTrue(
            HistoricoConfiguracaoClinica.objects.filter(
                pk=self.historico.pk
            ).exists()
        )

    def test_queryset_do_historico_bloqueia_operacoes_em_lote(self):
        with self.assertRaises(ValidationError):
            HistoricoConfiguracaoClinica.objects.filter(
                pk=self.historico.pk
            ).update(motivo="Adulterado")

        with self.assertRaises(ValidationError):
            HistoricoConfiguracaoClinica.objects.filter(
                pk=self.historico.pk
            ).delete()

        with self.assertRaises(ValidationError):
            HistoricoConfiguracaoClinica.objects.bulk_create([
                self.novo_historico()
            ])

        with self.assertRaises(ValidationError):
            HistoricoConfiguracaoClinica.objects.bulk_update(
                [self.historico],
                ["motivo"],
            )

        self.historico.refresh_from_db()
        self.assertEqual(
            self.historico.motivo,
            "Criação para testes de proteção",
        )
        self.assertEqual(HistoricoConfiguracaoClinica.objects.count(), 1)


from rest_framework import status
from rest_framework.test import APITestCase


class ConfiguracoesClinicaAPITests(APITestCase):

    URL_CONFIGURACOES = "/api/configuracoes/"
    URL_HISTORICO = "/api/configuracoes/historico/"
    URL_RESTAURAR = "/api/configuracoes/restaurar/"

    def setUp(self):
        User = get_user_model()

        self.admin = User.objects.create_superuser(
            email="api.config.admin@teste.com",
            password="SenhaTeste123!",
            first_name="Administrador API",
        )

        self.client.force_authenticate(user=self.admin)

    def criar_usuario(self, email, *codenames, ativo=True):
        User = get_user_model()

        usuario = User.objects.create_user(
            email=email,
            password="SenhaTeste123!",
        )

        usuario.is_active = ativo
        usuario.save(update_fields=["is_active"])

        permissoes = Permission.objects.filter(
            content_type__app_label="configuracoes",
            codename__in=codenames,
        )

        encontrados = set(
            permissoes.values_list("codename", flat=True)
        )
        self.assertEqual(encontrados, set(codenames))

        usuario.user_permissions.add(*permissoes)
        return usuario

    def salvar_configuracao(self, dados, motivo="Teste pela API"):
        return self.client.put(
            self.URL_CONFIGURACOES,
            {
                "dados": dados,
                "motivo": motivo,
            },
            format="json",
        )

    def test_consultar_sem_configuracao_nao_cria_registro(self):
        resposta = self.client.get(self.URL_CONFIGURACOES)

        self.assertEqual(resposta.status_code, status.HTTP_200_OK)
        self.assertIsNone(resposta.data["configuracao"])
        self.assertFalse(ConfiguracaoClinica.objects.exists())

    def test_criar_configuracao_pela_api(self):
        dados = {
            "clinica": {"nome": "Clínica Sorriso Perfeito"},
            "contato": {"telefone": "000000000"},
        }

        resposta = self.salvar_configuracao(dados)

        self.assertEqual(resposta.status_code, status.HTTP_200_OK)
        self.assertEqual(
            resposta.data["configuracao"]["dados"],
            dados,
        )
        self.assertEqual(
            resposta.data["configuracao"]["revisao"],
            1,
        )
        self.assertEqual(ConfiguracaoClinica.objects.count(), 1)
        self.assertEqual(HistoricoConfiguracaoClinica.objects.count(), 1)

    def test_alterar_configuracao_incrementa_revisao(self):
        self.salvar_configuracao(
            {"clinica": {"nome": "Nome antigo"}}
        )

        resposta = self.salvar_configuracao(
            {"clinica": {"nome": "Nome novo"}},
            motivo="Atualização pela API",
        )

        self.assertEqual(resposta.status_code, status.HTTP_200_OK)
        self.assertEqual(
            resposta.data["configuracao"]["revisao"],
            2,
        )
        self.assertEqual(HistoricoConfiguracaoClinica.objects.count(), 2)

    def test_rejeitar_dados_que_nao_sao_objeto_json(self):
        for dados in ([], "texto", 123, None):
            with self.subTest(dados=dados):
                resposta = self.salvar_configuracao(dados)
                self.assertEqual(
                    resposta.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )

        self.assertFalse(ConfiguracaoClinica.objects.exists())

    def test_rejeitar_motivo_vazio(self):
        resposta = self.salvar_configuracao(
            {"clinica": {"nome": "Teste"}},
            motivo="   ",
        )

        self.assertEqual(
            resposta.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertFalse(ConfiguracaoClinica.objects.exists())

    def test_consultar_historico(self):
        self.salvar_configuracao(
            {"clinica": {"nome": "Teste"}}
        )

        resposta = self.client.get(self.URL_HISTORICO)

        self.assertEqual(resposta.status_code, status.HTTP_200_OK)
        self.assertEqual(len(resposta.data["resultados"]), 1)
        self.assertEqual(
            resposta.data["resultados"][0]["tipo_evento"],
            HistoricoConfiguracaoClinica.TipoEvento.CRIACAO,
        )

    def test_limite_do_historico_e_validado_na_api(self):
        for limite in ("0", "-1", "201", "abc"):
            with self.subTest(limite=limite):
                resposta = self.client.get(
                    self.URL_HISTORICO,
                    {"limite": limite},
                )
                self.assertEqual(
                    resposta.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )

    def test_restaurar_configuracao_pela_api(self):
        self.salvar_configuracao(
            {"clinica": {"nome": "Nome original"}}
        )

        self.salvar_configuracao(
            {"clinica": {"nome": "Nome atualizado"}},
            motivo="Atualização",
        )

        historico_original = HistoricoConfiguracaoClinica.objects.get(
            revisao_nova=1
        )

        resposta = self.client.post(
            self.URL_RESTAURAR,
            {
                "historico_id": historico_original.pk,
                "motivo": "Restaurar versão original",
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, status.HTTP_200_OK)
        self.assertEqual(
            resposta.data["configuracao"]["dados"],
            {"clinica": {"nome": "Nome original"}},
        )
        self.assertEqual(
            resposta.data["configuracao"]["revisao"],
            3,
        )
        self.assertEqual(HistoricoConfiguracaoClinica.objects.count(), 3)

    def test_usuario_sem_permissao_nao_pode_consultar_nem_alterar(self):
        usuario = self.criar_usuario(
            "api.sem.permissao@teste.com"
        )

        self.client.force_authenticate(user=usuario)

        consulta = self.client.get(self.URL_CONFIGURACOES)
        alteracao = self.salvar_configuracao(
            {"clinica": {"nome": "Não autorizado"}}
        )

        self.assertEqual(
            consulta.status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            alteracao.status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertFalse(ConfiguracaoClinica.objects.exists())

    def test_permissoes_de_visualizacao_e_alteracao_sao_independentes(self):
        visualizador = self.criar_usuario(
            "api.visualizador@teste.com",
            "visualizar_configuracoes_clinica",
        )

        self.client.force_authenticate(user=visualizador)

        consulta = self.client.get(self.URL_CONFIGURACOES)
        alteracao = self.salvar_configuracao(
            {"clinica": {"nome": "Não autorizado"}}
        )

        self.assertEqual(consulta.status_code, status.HTTP_200_OK)
        self.assertEqual(
            alteracao.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        editor = self.criar_usuario(
            "api.editor@teste.com",
            "alterar_configuracoes_clinica",
        )

        self.client.force_authenticate(user=editor)

        consulta = self.client.get(self.URL_CONFIGURACOES)
        alteracao = self.salvar_configuracao(
            {"clinica": {"nome": "Alteração autorizada"}}
        )

        self.assertEqual(
            consulta.status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            alteracao.status_code,
            status.HTTP_200_OK,
        )

    def test_permissao_de_historico_e_independente(self):
        self.salvar_configuracao(
            {"clinica": {"nome": "Teste"}}
        )

        usuario = self.criar_usuario(
            "api.historico@teste.com",
            "visualizar_historico_configuracoes_clinica",
        )

        self.client.force_authenticate(user=usuario)

        historico = self.client.get(self.URL_HISTORICO)
        configuracao = self.client.get(self.URL_CONFIGURACOES)

        self.assertEqual(historico.status_code, status.HTTP_200_OK)
        self.assertEqual(
            configuracao.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_usuario_inativo_nao_pode_operar_pela_api(self):
        usuario = self.criar_usuario(
            "api.inativo@teste.com",
            "visualizar_configuracoes_clinica",
            ativo=False,
        )

        self.client.force_authenticate(user=usuario)

        resposta = self.client.get(self.URL_CONFIGURACOES)

        self.assertEqual(
            resposta.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_restauracao_exige_permissao_especifica(self):
        self.salvar_configuracao(
            {"clinica": {"nome": "Teste"}}
        )

        historico = HistoricoConfiguracaoClinica.objects.get()

        usuario = self.criar_usuario(
            "api.sem.restauracao@teste.com",
            "visualizar_configuracoes_clinica",
        )

        self.client.force_authenticate(user=usuario)

        resposta = self.client.post(
            self.URL_RESTAURAR,
            {
                "historico_id": historico.pk,
                "motivo": "Tentativa sem permissão",
            },
            format="json",
        )

        self.assertEqual(
            resposta.status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(ConfiguracaoClinica.objects.get().revisao, 1)
        self.assertEqual(HistoricoConfiguracaoClinica.objects.count(), 1)
