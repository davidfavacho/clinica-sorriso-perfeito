from unittest.mock import patch

from django.contrib.auth.models import Permission
from django.test import TestCase

from .models import HistoricoPermissaoUsuario, Usuario
from .services import (
    ErroServicoPermissoes,
    PermissaoNaoAutorizada,
    conceder_permissao,
    revogar_permissao,
)


class ServicoPermissoesTests(TestCase):

    def setUp(self):
        self.superusuario = Usuario.objects.create_superuser(
            email="super@clinica.com",
            password="SenhaSegura123!",
            first_name="Super",
            last_name="Usuário",
            tipo="ADMIN",
        )

        self.admin = Usuario.objects.create_user(
            email="admin@clinica.com",
            password="SenhaSegura123!",
            first_name="Administrador",
            tipo="ADMIN",
        )

        self.gestor = Usuario.objects.create_user(
            email="gestor@clinica.com",
            password="SenhaSegura123!",
            first_name="Gestor",
            tipo="ADMIN",
        )

        self.alvo = Usuario.objects.create_user(
            email="alvo@clinica.com",
            password="SenhaSegura123!",
            first_name="Usuário",
            tipo="RECEP",
        )

        self.permissao_gerenciar = Permission.objects.get(
            content_type__app_label="usuarios",
            content_type__model="usuario",
            codename="gerenciar_usuarios",
        )

        self.permissao_visualizar_paciente = Permission.objects.get(
            content_type__app_label="pacientes",
            codename="view_paciente",
        )

        self.permissao_excluir_paciente = Permission.objects.get(
            content_type__app_label="pacientes",
            codename="delete_paciente",
        )

        self.permissao_historico_financeiro = Permission.objects.get(
            content_type__app_label="financeiro",
            codename="view_historicofinanceiro",
        )

        # O gestor recebe explicitamente a autorização de gerenciamento.
        self.gestor.user_permissions.add(self.permissao_gerenciar)

    def test_conceder_permissao_registra_historico(self):
        resultado = conceder_permissao(
            ator=self.gestor,
            usuario_afetado=self.alvo,
            permissao=self.permissao_visualizar_paciente,
        )

        self.assertTrue(resultado)
        self.assertTrue(
            self.alvo.user_permissions.filter(
                pk=self.permissao_visualizar_paciente.pk
            ).exists()
        )

        historico = HistoricoPermissaoUsuario.objects.get(
            usuario_afetado=self.alvo,
            permissao=self.permissao_visualizar_paciente,
        )

        self.assertEqual(historico.alterado_por, self.gestor)
        self.assertFalse(historico.permissao_anterior)
        self.assertTrue(historico.permissao_nova)

    def test_revogar_permissao_registra_historico(self):
        self.alvo.user_permissions.add(
            self.permissao_visualizar_paciente
        )

        resultado = revogar_permissao(
            ator=self.gestor,
            usuario_afetado=self.alvo,
            permissao=self.permissao_visualizar_paciente,
        )

        self.assertTrue(resultado)
        self.assertFalse(
            self.alvo.user_permissions.filter(
                pk=self.permissao_visualizar_paciente.pk
            ).exists()
        )

        historico = HistoricoPermissaoUsuario.objects.get(
            usuario_afetado=self.alvo,
            permissao=self.permissao_visualizar_paciente,
        )

        self.assertTrue(historico.permissao_anterior)
        self.assertFalse(historico.permissao_nova)

    def test_operacoes_repetidas_nao_duplicam_historico(self):
        primeira = conceder_permissao(
            ator=self.gestor,
            usuario_afetado=self.alvo,
            permissao=self.permissao_visualizar_paciente,
        )

        segunda = conceder_permissao(
            ator=self.gestor,
            usuario_afetado=self.alvo,
            permissao=self.permissao_visualizar_paciente,
        )

        self.assertTrue(primeira)
        self.assertFalse(segunda)

        primeira_revogacao = revogar_permissao(
            ator=self.gestor,
            usuario_afetado=self.alvo,
            permissao=self.permissao_visualizar_paciente,
        )

        segunda_revogacao = revogar_permissao(
            ator=self.gestor,
            usuario_afetado=self.alvo,
            permissao=self.permissao_visualizar_paciente,
        )

        self.assertTrue(primeira_revogacao)
        self.assertFalse(segunda_revogacao)

        self.assertEqual(
            HistoricoPermissaoUsuario.objects.filter(
                usuario_afetado=self.alvo,
                permissao=self.permissao_visualizar_paciente,
            ).count(),
            2,
        )

    def test_admin_sem_gerenciar_usuarios_nao_pode_alterar(self):
        with self.assertRaises(PermissaoNaoAutorizada):
            conceder_permissao(
                ator=self.admin,
                usuario_afetado=self.alvo,
                permissao=self.permissao_visualizar_paciente,
            )

    def test_admin_nao_pode_conceder_gerenciar_usuarios(self):
        with self.assertRaises(PermissaoNaoAutorizada):
            conceder_permissao(
                ator=self.gestor,
                usuario_afetado=self.alvo,
                permissao=self.permissao_gerenciar,
            )

    def test_admin_nao_pode_revogar_gerenciar_usuarios(self):
        self.alvo.user_permissions.add(self.permissao_gerenciar)

        with self.assertRaises(PermissaoNaoAutorizada):
            revogar_permissao(
                ator=self.gestor,
                usuario_afetado=self.alvo,
                permissao=self.permissao_gerenciar,
            )

    def test_admin_pode_conceder_permissoes_comuns_de_prontuario_e_odontograma(self):
        permissoes = [
            ("prontuarios", "prontuario", "view_prontuario"),
            ("odontograma", "odontograma", "view_odontograma"),
        ]

        for app, modelo, codename in permissoes:
            with self.subTest(permissao=codename):
                permissao = Permission.objects.get(
                    content_type__app_label=app,
                    content_type__model=modelo,
                    codename=codename,
                )

                self.assertTrue(
                    conceder_permissao(
                        ator=self.gestor,
                        usuario_afetado=self.alvo,
                        permissao=permissao,
                    )
                )
                self.assertTrue(
                    self.alvo.user_permissions.filter(pk=permissao.pk).exists()
                )

    def test_admin_pode_revogar_permissoes_comuns_de_prontuario_e_odontograma(self):
        permissoes = [
            ("prontuarios", "prontuario", "view_prontuario"),
            ("odontograma", "odontograma", "view_odontograma"),
        ]

        for app, modelo, codename in permissoes:
            with self.subTest(permissao=codename):
                permissao = Permission.objects.get(
                    content_type__app_label=app,
                    content_type__model=modelo,
                    codename=codename,
                )
                self.alvo.user_permissions.add(permissao)

                self.assertTrue(
                    revogar_permissao(
                        ator=self.gestor,
                        usuario_afetado=self.alvo,
                        permissao=permissao,
                    )
                )
                self.assertFalse(
                    self.alvo.user_permissions.filter(pk=permissao.pk).exists()
                )

    def test_admin_nao_pode_conceder_documentacao_clinica(self):
        permissao = Permission.objects.get(
            content_type__app_label="documentacao_clinica",
            content_type__model="arquivoclinico",
            codename="view_arquivoclinico",
        )

        with self.assertRaises(PermissaoNaoAutorizada):
            conceder_permissao(
                ator=self.gestor,
                usuario_afetado=self.alvo,
                permissao=permissao,
            )

        self.assertFalse(
            self.alvo.user_permissions.filter(pk=permissao.pk).exists()
        )

    def test_admin_nao_pode_revogar_documentacao_clinica(self):
        permissao = Permission.objects.get(
            content_type__app_label="documentacao_clinica",
            content_type__model="arquivoclinico",
            codename="view_arquivoclinico",
        )
        self.alvo.user_permissions.add(permissao)

        with self.assertRaises(PermissaoNaoAutorizada):
            revogar_permissao(
                ator=self.gestor,
                usuario_afetado=self.alvo,
                permissao=permissao,
            )

        self.assertTrue(
            self.alvo.user_permissions.filter(pk=permissao.pk).exists()
        )

    def test_superusuario_pode_administrar_permissoes_clinicas(self):
        permissoes = [
            ("prontuarios", "prontuario", "view_prontuario"),
            ("odontograma", "odontograma", "view_odontograma"),
            ("documentacao_clinica", "arquivoclinico", "view_arquivoclinico"),
        ]

        for app, modelo, codename in permissoes:
            with self.subTest(permissao=codename):
                permissao = Permission.objects.get(
                    content_type__app_label=app,
                    content_type__model=modelo,
                    codename=codename,
                )

                self.assertTrue(
                    conceder_permissao(
                        ator=self.superusuario,
                        usuario_afetado=self.alvo,
                        permissao=permissao,
                    )
                )
                self.assertTrue(
                    self.alvo.user_permissions.filter(pk=permissao.pk).exists()
                )

                self.assertTrue(
                    revogar_permissao(
                        ator=self.superusuario,
                        usuario_afetado=self.alvo,
                        permissao=permissao,
                    )
                )
                self.assertFalse(
                    self.alvo.user_permissions.filter(pk=permissao.pk).exists()
                )

    def test_superusuario_pode_conceder_gerenciar_usuarios(self):
        resultado = conceder_permissao(
            ator=self.superusuario,
            usuario_afetado=self.alvo,
            permissao=self.permissao_gerenciar,
        )

        self.assertTrue(resultado)
        self.assertTrue(
            self.alvo.user_permissions.filter(
                pk=self.permissao_gerenciar.pk
            ).exists()
        )

    def test_superusuario_pode_revogar_gerenciar_usuarios(self):
        self.alvo.user_permissions.add(self.permissao_gerenciar)

        resultado = revogar_permissao(
            ator=self.superusuario,
            usuario_afetado=self.alvo,
            permissao=self.permissao_gerenciar,
        )

        self.assertTrue(resultado)
        self.assertFalse(
            self.alvo.user_permissions.filter(
                pk=self.permissao_gerenciar.pk
            ).exists()
        )

    def test_nao_permite_permissao_de_exclusao(self):
        with self.assertRaises(PermissaoNaoAutorizada):
            conceder_permissao(
                ator=self.gestor,
                usuario_afetado=self.alvo,
                permissao=self.permissao_excluir_paciente,
            )

    def test_nao_permite_permissao_de_historico_financeiro(self):
        with self.assertRaises(PermissaoNaoAutorizada):
            conceder_permissao(
                ator=self.gestor,
                usuario_afetado=self.alvo,
                permissao=self.permissao_historico_financeiro,
            )

    def test_admin_nao_pode_alterar_permissoes_de_superusuario(self):
        with self.assertRaises(PermissaoNaoAutorizada):
            conceder_permissao(
                ator=self.gestor,
                usuario_afetado=self.superusuario,
                permissao=self.permissao_visualizar_paciente,
            )

    def test_usuario_inativo_nao_pode_alterar_permissoes(self):
        self.gestor.is_active = False
        self.gestor.save(update_fields=["is_active"])

        with self.assertRaises(PermissaoNaoAutorizada):
            conceder_permissao(
                ator=self.gestor,
                usuario_afetado=self.alvo,
                permissao=self.permissao_visualizar_paciente,
            )

    def test_usuario_nao_autenticado_nao_pode_alterar_permissoes(self):
        with self.assertRaises(PermissaoNaoAutorizada):
            conceder_permissao(
                ator=None,
                usuario_afetado=self.alvo,
                permissao=self.permissao_visualizar_paciente,
            )

    def test_falha_na_auditoria_reverte_concessao(self):
        with patch.object(
            HistoricoPermissaoUsuario.objects,
            "create",
            side_effect=RuntimeError("Falha simulada na auditoria"),
        ):
            with self.assertRaises(RuntimeError):
                conceder_permissao(
                    ator=self.gestor,
                    usuario_afetado=self.alvo,
                    permissao=self.permissao_visualizar_paciente,
                )

        self.assertFalse(
            self.alvo.user_permissions.filter(
                pk=self.permissao_visualizar_paciente.pk
            ).exists()
        )

        self.assertFalse(
            HistoricoPermissaoUsuario.objects.filter(
                usuario_afetado=self.alvo,
                permissao=self.permissao_visualizar_paciente,
            ).exists()
        )
