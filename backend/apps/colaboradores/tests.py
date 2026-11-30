from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.usuarios.models import Usuario
from django.contrib.auth.models import Permission
from django.contrib.auth.models import Group
from apps.colaboradores.models import Colaborador


class ColaboradorAPITests(APITestCase):

    def setUp(self):
        self.admin = Usuario.objects.create_superuser(
            email="admin.colaborador@clinica.com",
            password="TesteAdmin123!",
            first_name="Administrador",
            last_name="Teste",
        )

        self.recepcionista = Usuario.objects.create_user(
            email="recepcao.colaborador@clinica.com",
            password="TesteRecep123!",
            tipo="RECEP",
        )

        self.dentista = Usuario.objects.create_user(
            email="dentista.colaborador@clinica.com",
            password="TesteDentista123!",
            tipo="DENTISTA",
        )

        self.auxiliar = Usuario.objects.create_user(
            email="auxiliar.colaborador@clinica.com",
            password="TesteAuxiliar123!",
            tipo="AUXILIAR",
        )

        # Permissões individuais de consulta para os usuários de teste.
        permissao_visualizar = Permission.objects.get(
            content_type__app_label="colaboradores",
            codename="view_colaborador",
        )
        for usuario in (self.recepcionista, self.dentista, self.auxiliar):
            usuario.user_permissions.add(permissao_visualizar)

        self.colaborador = Colaborador.objects.create(
            nome_completo="Colaborador Automatizado",
            cpf="52998224725",
            cargo="RECEPCIONISTA",
            departamento="ATENDIMENTO",
            telefone="91999999999",
            email="colaborador@clinica.com",
        )

        self.url = reverse("colaborador-list")
        self.detail_url = reverse(
            "colaborador-detail",
            kwargs={"pk": self.colaborador.pk},
        )

        self.dados_colaborador = {
            "nome_completo": "Novo Colaborador",
            "cpf": "11144477735",
            "cargo": "ASB",
            "departamento": "CLINICO",
            "telefone": "91988887777",
            "email": "novo.colaborador@clinica.com",
        }

    def autenticar(self, usuario):
        self.client.force_authenticate(user=usuario)

    # AUTENTICAÇÃO

    def test_usuario_anonimo_nao_pode_consultar(self):
        response = self.client.get(self.url)
        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN
        )

    # ADMINISTRADOR

    def test_admin_pode_listar_colaboradores(self):
        self.autenticar(self.admin)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_admin_pode_cadastrar_colaborador(self):
        self.autenticar(self.admin)
        response = self.client.post(
            self.url,
            self.dados_colaborador,
            format="json",
        )
        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )

    def test_admin_pode_editar_colaborador(self):
        self.autenticar(self.admin)
        response = self.client.patch(
            self.detail_url,
            {"telefone": "91977776666"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_admin_pode_desativar_colaborador(self):
        self.autenticar(self.admin)
        response = self.client.delete(self.detail_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_204_NO_CONTENT
        )

        self.colaborador.refresh_from_db()
        self.assertFalse(self.colaborador.ativo)

    # RECEPCIONISTA

    def test_recepcionista_pode_consultar(self):
        self.autenticar(self.recepcionista)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_recepcionista_nao_pode_cadastrar(self):
        self.autenticar(self.recepcionista)
        response = self.client.post(
            self.url,
            self.dados_colaborador,
            format="json",
        )
        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN
        )

    def test_recepcionista_nao_pode_editar(self):
        self.autenticar(self.recepcionista)
        response = self.client.patch(
            self.detail_url,
            {"telefone": "91977776666"},
            format="json",
        )
        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN
        )

    def test_recepcionista_nao_pode_desativar(self):
        self.autenticar(self.recepcionista)
        response = self.client.delete(self.detail_url)
        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN
        )

    # DENTISTA E AUXILIAR

    def test_dentista_pode_consultar(self):
        self.autenticar(self.dentista)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_auxiliar_pode_consultar(self):
        self.autenticar(self.auxiliar)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_dentista_nao_pode_cadastrar(self):
        self.autenticar(self.dentista)
        response = self.client.post(
            self.url,
            self.dados_colaborador,
            format="json",
        )
        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN
        )

    def test_auxiliar_nao_pode_editar(self):
        self.autenticar(self.auxiliar)
        response = self.client.patch(
            self.detail_url,
            {"telefone": "91977776666"},
            format="json",
        )
        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN
        )

    # CPF

    def test_api_aceita_cpf_valido(self):
        self.autenticar(self.admin)
        response = self.client.post(
            self.url,
            self.dados_colaborador,
            format="json",
        )
        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )

    def test_api_rejeita_cpf_invalido(self):
        self.autenticar(self.admin)

        dados = {
            **self.dados_colaborador,
            "cpf": "11111111111",
        }

        response = self.client.post(
            self.url,
            dados,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

    def test_api_rejeita_cpf_duplicado(self):
        self.autenticar(self.admin)

        dados = {
            **self.dados_colaborador,
            "cpf": "52998224725",
        }

        response = self.client.post(
            self.url,
            dados,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

    def test_api_aceita_cadastro_sem_cpf(self):
        self.autenticar(self.admin)

        dados = {
            **self.dados_colaborador,
            "cpf": "",
        }

        response = self.client.post(
            self.url,
            dados,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )

    # VÍNCULO CENTRALIZADO DE USUÁRIOS

    def test_colaborador_pode_existir_sem_usuario(self):
        self.autenticar(self.admin)
        response = self.client.get(self.detail_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsNone(response.data["usuario"])
        self.assertIsNone(response.data["usuario_email"])

    def test_api_nao_permite_vincular_usuario_diretamente(self):
        self.autenticar(self.admin)

        response = self.client.patch(
            self.detail_url,
            {"usuario": self.recepcionista.id},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.colaborador.refresh_from_db()
        self.assertIsNone(self.colaborador.usuario)
        self.assertIsNone(response.data["usuario"])
        self.assertIsNone(response.data["usuario_email"])

    def test_desativar_colaborador_nao_desativa_usuario(self):
        self.colaborador.usuario = self.recepcionista
        self.colaborador.save()

        self.autenticar(self.admin)
        response = self.client.delete(self.detail_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_204_NO_CONTENT
        )

        self.recepcionista.refresh_from_db()
        self.assertTrue(self.recepcionista.is_active)

    # REGRAS DE VISIBILIDADE

    def test_colaborador_inativo_nao_aparece_para_recepcionista(self):
        self.colaborador.ativo = False
        self.colaborador.save()

        self.autenticar(self.recepcionista)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 0)

    def test_admin_visualiza_colaborador_inativo(self):
        self.colaborador.ativo = False
        self.colaborador.save()

        self.autenticar(self.admin)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

    # DADOS FORMATADOS

    def test_api_retorna_cargo_e_departamento_formatados(self):
        self.autenticar(self.admin)
        response = self.client.get(self.detail_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data["cargo_display"],
            "Recepcionista",
        )
        self.assertEqual(
            response.data["departamento_display"],
            "Atendimento",
        )

    # CRIAÇÃO DE CONTAS CENTRALIZADA NO MÓDULO DE USUÁRIOS

    def test_api_de_colaboradores_nao_cria_conta_de_acesso(self):
        self.autenticar(self.admin)

        dados = {
            **self.dados_colaborador,
            "criar_acesso": True,
            "email_acesso": "conta.nao.criada@clinica.com",
            "senha_acesso": "SenhaForte!2026",
            "confirmar_senha": "SenhaForte!2026",
            "tipo_usuario": "RECEP",
        }

        quantidade_usuarios = Usuario.objects.count()

        response = self.client.post(
            self.url,
            dados,
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Usuario.objects.count(), quantidade_usuarios)
        self.assertFalse(
            Usuario.objects.filter(
                email="conta.nao.criada@clinica.com"
            ).exists()
        )

        colaborador = Colaborador.objects.get(
            nome_completo="Novo Colaborador"
        )
        self.assertIsNone(colaborador.usuario)


    def test_usuario_com_change_visualiza_colaborador_inativo(self):
        self.colaborador.ativo = False
        self.colaborador.save()

        usuario = Usuario.objects.create_user(
            email="change.colaboradores@clinica.com",
            password="Teste123!",
            tipo="AUXILIAR",
        )
        permissao = Permission.objects.get(
            content_type__app_label="colaboradores",
            codename="change_colaborador",
        )
        usuario.user_permissions.add(permissao)

        self.autenticar(usuario)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

    def test_usuario_com_view_e_change_visualiza_colaborador_inativo(self):
        self.colaborador.ativo = False
        self.colaborador.save()

        usuario = Usuario.objects.create_user(
            email="view.change.colaboradores@clinica.com",
            password="Teste123!",
            tipo="RECEP",
        )
        permissoes = Permission.objects.filter(
            content_type__app_label="colaboradores",
            codename__in=["view_colaborador", "change_colaborador"],
        )
        usuario.user_permissions.add(*permissoes)

        self.autenticar(usuario)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

    # SEGURANÇA DAS PERMISSÕES INDIVIDUAIS

    def test_usuario_sem_permissao_individual_nao_pode_consultar(self):
        usuario = Usuario.objects.create_user(
            email="sem.permissao.colaboradores@clinica.com",
            password="Teste123!",
            tipo="RECEP",
        )
        self.autenticar(usuario)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_permissao_de_grupo_nao_concede_acesso(self):
        usuario = Usuario.objects.create_user(
            email="grupo.permissao.colaboradores@clinica.com",
            password="Teste123!",
            tipo="RECEP",
        )
        permissao = Permission.objects.get(
            content_type__app_label="colaboradores",
            codename="view_colaborador",
        )
        grupo = Group.objects.create(name="Grupo de teste colaboradores")
        grupo.permissions.add(permissao)
        usuario.groups.add(grupo)

        self.autenticar(usuario)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_usuario_inativo_nao_pode_consultar_mesmo_com_permissao(self):
        usuario = Usuario.objects.create_user(
            email="inativo.colaboradores@clinica.com",
            password="Teste123!",
            tipo="RECEP",
            is_active=False,
        )
        permissao = Permission.objects.get(
            content_type__app_label="colaboradores",
            codename="view_colaborador",
        )
        usuario.user_permissions.add(permissao)

        self.autenticar(usuario)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

