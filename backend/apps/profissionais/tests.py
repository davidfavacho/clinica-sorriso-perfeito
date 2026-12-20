
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.usuarios.models import Usuario
from django.contrib.auth.models import Permission
from django.contrib.auth.models import Group
from apps.profissionais.models import Profissional, DisponibilidadeProfissional


class ProfissionalAPITests(APITestCase):

    def setUp(self):
        # Usuários de teste
        self.admin = Usuario.objects.create_superuser(
            email="admin.teste@clinica.com",
            password="TesteAdmin123!",
            first_name="Administrador",
            last_name="Teste",
        )

        self.recepcionista = Usuario.objects.create_user(
            email="recepcionista.api@clinica.com",
            password="TesteRecep123!",
            first_name="Recepcionista",
            last_name="Teste",
            tipo="RECEP",
        )

        self.dentista = Usuario.objects.create_user(
            email="dentista.api@clinica.com",
            password="TesteDentista123!",
            first_name="Dentista",
            last_name="Teste",
            tipo="DENTISTA",
        )

        self.auxiliar = Usuario.objects.create_user(
            email="auxiliar.api@clinica.com",
            password="TesteAuxiliar123!",
            first_name="Auxiliar",
            last_name="Teste",
            tipo="AUXILIAR",
        )

        # Permissões individuais de consulta para os usuários de teste.
        permissao_visualizar = Permission.objects.get(
            content_type__app_label="profissionais",
            codename="view_profissional",
        )
        for usuario in (self.recepcionista, self.dentista, self.auxiliar):
            usuario.user_permissions.add(permissao_visualizar)

        # Profissional de teste
        self.profissional = Profissional.objects.create(
            nome_completo="Dentista Automatizado",
            cro="PA-99999",
            especialidade="CLINICO_GERAL",
            telefone="91999999999",
            email="dentista.automatizado@clinica.com",
        )

        self.url = reverse("profissional-list")
        self.detail_url = reverse(
            "profissional-detail",
            kwargs={"pk": self.profissional.pk},
        )

        self.dados_profissional = {
            "nome_completo": "Novo Profissional",
            "cro": "PA-88888",
            "especialidade": "ORTODONTIA",
            "telefone": "91988887777",
            "email": "novo.profissional@clinica.com",
        }

    def autenticar(self, usuario):
        self.client.force_authenticate(user=usuario)

    # AUTENTICAÇÃO

    def test_usuario_anonimo_nao_pode_consultar(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    # ADMINISTRADOR

    def test_admin_pode_listar_profissionais(self):
        self.autenticar(self.admin)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_admin_pode_cadastrar_profissional(self):
        self.autenticar(self.admin)
        response = self.client.post(
            self.url,
            self.dados_profissional,
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_admin_pode_editar_profissional(self):
        self.autenticar(self.admin)
        response = self.client.patch(
            self.detail_url,
            {"telefone": "91977776666"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_admin_pode_excluir_logicamente(self):
        self.autenticar(self.admin)
        response = self.client.delete(self.detail_url)

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        self.profissional.refresh_from_db()
        self.assertFalse(self.profissional.ativo)

    # RECEPCIONISTA

    def test_recepcionista_pode_consultar(self):
        self.autenticar(self.recepcionista)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_recepcionista_nao_pode_cadastrar(self):
        self.autenticar(self.recepcionista)
        response = self.client.post(
            self.url,
            self.dados_profissional,
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_recepcionista_nao_pode_editar(self):
        self.autenticar(self.recepcionista)
        response = self.client.patch(
            self.detail_url,
            {"telefone": "91977776666"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_recepcionista_nao_pode_excluir(self):
        self.autenticar(self.recepcionista)
        response = self.client.delete(self.detail_url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    # DENTISTA

    def test_dentista_pode_consultar(self):
        self.autenticar(self.dentista)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_dentista_nao_pode_cadastrar(self):
        self.autenticar(self.dentista)
        response = self.client.post(
            self.url,
            self.dados_profissional,
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_dentista_nao_pode_editar(self):
        self.autenticar(self.dentista)
        response = self.client.patch(
            self.detail_url,
            {"telefone": "91977776666"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_dentista_nao_pode_excluir(self):
        self.autenticar(self.dentista)
        response = self.client.delete(self.detail_url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    # AUXILIAR

    def test_auxiliar_pode_consultar(self):
        self.autenticar(self.auxiliar)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_auxiliar_nao_pode_cadastrar(self):
        self.autenticar(self.auxiliar)
        response = self.client.post(
            self.url,
            self.dados_profissional,
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_auxiliar_nao_pode_editar(self):
        self.autenticar(self.auxiliar)
        response = self.client.patch(
            self.detail_url,
            {"telefone": "91977776666"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_auxiliar_nao_pode_excluir(self):
        self.autenticar(self.auxiliar)
        response = self.client.delete(self.detail_url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    # REGRAS DE VISIBILIDADE

    def test_profissional_inativo_nao_aparece_para_recepcionista(self):
        self.profissional.ativo = False
        self.profissional.save()

        self.autenticar(self.recepcionista)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 0)

    def test_admin_visualiza_profissional_inativo(self):
        self.profissional.ativo = False
        self.profissional.save()

        self.autenticar(self.admin)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

    # DADOS DA API

    def test_api_retorna_especialidade_formatada(self):
        self.autenticar(self.admin)
        response = self.client.get(self.detail_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data["especialidade_display"],
            "Clínico Geral",
        )

    # VÍNCULO CENTRALIZADO DE USUÁRIOS

    def test_profissional_pode_existir_sem_usuario_vinculado(self):
        self.autenticar(self.admin)
        response = self.client.get(self.detail_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsNone(response.data["usuario"])
        self.assertIsNone(response.data["usuario_email"])

    def test_api_nao_permite_vincular_usuario_diretamente(self):
        self.autenticar(self.admin)

        response = self.client.patch(
            self.detail_url,
            {"usuario": self.dentista.id},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.profissional.refresh_from_db()
        self.assertIsNone(self.profissional.usuario)
        self.assertIsNone(response.data["usuario"])
        self.assertIsNone(response.data["usuario_email"])




    def test_usuario_com_change_visualiza_profissional_inativo(self):
        self.profissional.ativo = False
        self.profissional.save()

        usuario = Usuario.objects.create_user(
            email="change.profissionais@clinica.com",
            password="Teste123!",
            tipo="AUXILIAR",
        )
        permissao = Permission.objects.get(
            content_type__app_label="profissionais",
            codename="change_profissional",
        )
        usuario.user_permissions.add(permissao)

        self.autenticar(usuario)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

    def test_usuario_com_view_e_change_visualiza_profissional_inativo(self):
        self.profissional.ativo = False
        self.profissional.save()

        usuario = Usuario.objects.create_user(
            email="view.change.profissionais@clinica.com",
            password="Teste123!",
            tipo="RECEP",
        )
        permissoes = Permission.objects.filter(
            content_type__app_label="profissionais",
            codename__in=["view_profissional", "change_profissional"],
        )
        usuario.user_permissions.add(*permissoes)

        self.autenticar(usuario)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)


    # PERMISSÕES DAS DISPONIBILIDADES ANINHADAS

    def test_nao_pode_criar_disponibilidade_sem_permissao_add_especifica(self):
        usuario = Usuario.objects.create_user(
            email="add.sem.disponibilidade@clinica.com",
            password="Teste123!",
            tipo="AUXILIAR",
        )
        permissao = Permission.objects.get(
            content_type__app_label="profissionais",
            codename="add_profissional",
        )
        usuario.user_permissions.add(permissao)

        dados = {
            **self.dados_profissional,
            "disponibilidades": [
                {
                    "dia_semana": "SEGUNDA",
                    "horario_inicio": "08:00",
                    "horario_fim": "12:00",
                }
            ],
        }

        self.autenticar(usuario)
        response = self.client.post(self.url, dados, format="json")

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(
            Profissional.objects.filter(
                email=self.dados_profissional["email"]
            ).exists()
        )

    def test_pode_criar_profissional_com_permissoes_de_disponibilidade(self):
        usuario = Usuario.objects.create_user(
            email="add.com.disponibilidade@clinica.com",
            password="Teste123!",
            tipo="AUXILIAR",
        )
        permissoes = Permission.objects.filter(
            content_type__app_label="profissionais",
            codename__in=[
                "add_profissional",
                "add_disponibilidadeprofissional",
            ],
        )
        usuario.user_permissions.add(*permissoes)

        dados = {
            **self.dados_profissional,
            "disponibilidades": [
                {
                    "dia_semana": "SEGUNDA",
                    "horario_inicio": "08:00",
                    "horario_fim": "12:00",
                }
            ],
        }

        self.autenticar(usuario)
        response = self.client.post(self.url, dados, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        profissional = Profissional.objects.get(
            email=self.dados_profissional["email"]
        )
        self.assertEqual(
            profissional.disponibilidades.count(),
            1,
        )

    def test_nao_pode_alterar_disponibilidades_sem_change_especifica(self):
        DisponibilidadeProfissional.objects.create(
            profissional=self.profissional,
            dia_semana="SEGUNDA",
            horario_inicio="08:00",
            horario_fim="12:00",
        )

        usuario = Usuario.objects.create_user(
            email="change.sem.disponibilidade@clinica.com",
            password="Teste123!",
            tipo="AUXILIAR",
        )
        permissao = Permission.objects.get(
            content_type__app_label="profissionais",
            codename="change_profissional",
        )
        usuario.user_permissions.add(permissao)

        self.autenticar(usuario)
        response = self.client.patch(
            self.detail_url,
            {
                "disponibilidades": [
                    {
                        "dia_semana": "TERCA",
                        "horario_inicio": "13:00",
                        "horario_fim": "17:00",
                    }
                ]
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(
            self.profissional.disponibilidades.filter(
                dia_semana="SEGUNDA"
            ).exists()
        )

    def test_pode_substituir_disponibilidades_com_permissoes_especificas(self):
        DisponibilidadeProfissional.objects.create(
            profissional=self.profissional,
            dia_semana="SEGUNDA",
            horario_inicio="08:00",
            horario_fim="12:00",
        )

        usuario = Usuario.objects.create_user(
            email="change.com.disponibilidade@clinica.com",
            password="Teste123!",
            tipo="AUXILIAR",
        )
        permissoes = Permission.objects.filter(
            content_type__app_label="profissionais",
            codename__in=[
                "change_profissional",
                "change_disponibilidadeprofissional",
            ],
        )
        usuario.user_permissions.add(*permissoes)

        self.autenticar(usuario)
        response = self.client.patch(
            self.detail_url,
            {
                "disponibilidades": [
                    {
                        "dia_semana": "TERCA",
                        "horario_inicio": "13:00",
                        "horario_fim": "17:00",
                    }
                ]
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        disponibilidades = self.profissional.disponibilidades.all()
        self.assertEqual(disponibilidades.count(), 1)
        self.assertEqual(disponibilidades.first().dia_semana, "TERCA")

    def test_disponibilidades_nao_sao_expostas_sem_view_especifica(self):
        DisponibilidadeProfissional.objects.create(
            profissional=self.profissional,
            dia_semana="SEGUNDA",
            horario_inicio="08:00",
            horario_fim="12:00",
        )

        usuario = Usuario.objects.create_user(
            email="sem.view.disponibilidade@clinica.com",
            password="Teste123!",
            tipo="AUXILIAR",
        )
        permissoes = Permission.objects.filter(
            content_type__app_label="profissionais",
            codename__in=["view_profissional"],
        )
        usuario.user_permissions.add(*permissoes)

        self.autenticar(usuario)
        response = self.client.get(self.detail_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn("disponibilidades", response.data)
        self.assertTrue(
            self.profissional.disponibilidades.filter(
                dia_semana="SEGUNDA"
            ).exists()
        )

    def test_disponibilidades_sao_expostas_com_view_especifica(self):
        DisponibilidadeProfissional.objects.create(
            profissional=self.profissional,
            dia_semana="SEGUNDA",
            horario_inicio="08:00",
            horario_fim="12:00",
        )

        usuario = Usuario.objects.create_user(
            email="com.view.disponibilidade@clinica.com",
            password="Teste123!",
            tipo="AUXILIAR",
        )
        permissoes = Permission.objects.filter(
            content_type__app_label="profissionais",
            codename__in=[
                "view_profissional",
                "view_disponibilidadeprofissional",
            ],
        )
        usuario.user_permissions.add(*permissoes)

        self.autenticar(usuario)
        response = self.client.get(self.detail_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("disponibilidades", response.data)
        self.assertEqual(len(response.data["disponibilidades"]), 1)

    def test_edicao_cadastral_preserva_horarios_sem_change_especifica(self):
        disponibilidade = DisponibilidadeProfissional.objects.create(
            profissional=self.profissional,
            dia_semana="SEGUNDA",
            horario_inicio="08:00",
            horario_fim="12:00",
        )

        usuario = Usuario.objects.create_user(
            email="edicao.cadastral.sem.horario@clinica.com",
            password="Teste123!",
            tipo="AUXILIAR",
        )
        permissao = Permission.objects.get(
            content_type__app_label="profissionais",
            codename="change_profissional",
        )
        usuario.user_permissions.add(permissao)

        self.autenticar(usuario)
        response = self.client.patch(
            self.detail_url,
            {"telefone": "91977776666"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.profissional.refresh_from_db()
        self.assertEqual(self.profissional.telefone, "91977776666")
        self.assertTrue(
            DisponibilidadeProfissional.objects.filter(
                pk=disponibilidade.pk,
                profissional=self.profissional,
                dia_semana="SEGUNDA",
            ).exists()
        )

    # SEGURANÇA DAS PERMISSÕES INDIVIDUAIS

    def test_usuario_sem_permissao_individual_nao_pode_consultar(self):
        usuario = Usuario.objects.create_user(
            email="sem.permissao.profissionais@clinica.com",
            password="Teste123!",
            tipo="RECEP",
        )
        self.autenticar(usuario)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_permissao_de_grupo_nao_concede_acesso(self):
        usuario = Usuario.objects.create_user(
            email="grupo.permissao.profissionais@clinica.com",
            password="Teste123!",
            tipo="RECEP",
        )
        permissao = Permission.objects.get(
            content_type__app_label="profissionais",
            codename="view_profissional",
        )
        grupo = Group.objects.create(name="Grupo de teste profissionais")
        grupo.permissions.add(permissao)
        usuario.groups.add(grupo)

        self.autenticar(usuario)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_usuario_inativo_nao_pode_consultar_mesmo_com_permissao(self):
        usuario = Usuario.objects.create_user(
            email="inativo.profissionais@clinica.com",
            password="Teste123!",
            tipo="RECEP",
            is_active=False,
        )
        permissao = Permission.objects.get(
            content_type__app_label="profissionais",
            codename="view_profissional",
        )
        usuario.user_permissions.add(permissao)

        self.autenticar(usuario)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class AcessoProfissionalTests(APITestCase):

    def setUp(self):
        from apps.profissionais.access import obter_profissional_ativo

        self.obter_profissional_ativo = obter_profissional_ativo

        self.dentista = Usuario.objects.create_user(
            email="dentista.acesso@clinica.com",
            password="TesteDentista123!",
            first_name="Dentista",
            last_name="Acesso",
            tipo="DENTISTA",
        )

        self.profissional = Profissional.objects.create(
            usuario=self.dentista,
            nome_completo="Dentista de Acesso",
            cro="PA-77771",
            especialidade="CLINICO_GERAL",
            telefone="91999991111",
            email="dentista.acesso.profissional@clinica.com",
            ativo=True,
        )

    def test_dentista_com_profissional_ativo_e_reconhecido(self):
        resultado = self.obter_profissional_ativo(self.dentista)

        self.assertEqual(resultado, self.profissional)

    def test_dentista_com_profissional_inativo_nao_e_reconhecido(self):
        self.profissional.ativo = False
        self.profissional.save()

        resultado = self.obter_profissional_ativo(self.dentista)

        self.assertIsNone(resultado)

    def test_dentista_sem_profissional_vinculado_nao_e_reconhecido(self):
        outro_dentista = Usuario.objects.create_user(
            email="dentista.sem.vinculo@clinica.com",
            password="TesteDentista123!",
            tipo="DENTISTA",
        )

        resultado = self.obter_profissional_ativo(outro_dentista)

        self.assertIsNone(resultado)

    def test_usuario_que_nao_e_dentista_nao_e_reconhecido(self):
        recepcionista = Usuario.objects.create_user(
            email="recepcao.acesso@clinica.com",
            password="TesteRecep123!",
            tipo="RECEP",
        )

        resultado = self.obter_profissional_ativo(recepcionista)

        self.assertIsNone(resultado)

    def test_usuario_inativo_nao_e_reconhecido(self):
        self.dentista.is_active = False
        self.dentista.save()

        resultado = self.obter_profissional_ativo(self.dentista)

        self.assertIsNone(resultado)

    def test_usuario_anonimo_nao_e_reconhecido(self):
        resultado = self.obter_profissional_ativo(None)

        self.assertIsNone(resultado)
