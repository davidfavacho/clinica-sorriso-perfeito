
from datetime import date, time

from django.test import TestCase
from django.contrib.auth.models import Group, Permission
from rest_framework.test import APIClient

from apps.usuarios.models import Usuario
from apps.pacientes.models import Paciente
from apps.profissionais.models import Profissional
from apps.agenda.models import Consulta
from apps.prontuarios.models import Prontuario, EvolucaoClinica


class PermissaoPacienteTests(TestCase):

    def setUp(self):

        self.admin = Usuario.objects.create_superuser(
            email="admin.teste@clinica.com",
            password="AdminTeste@123",
            first_name="Administrador",
        )

        self.dentista = Usuario.objects.create_user(
            email="dentista.teste@clinica.com",
            password="DentistaTeste@123",
            first_name="Dentista",
            tipo="DENTISTA",
        )

        self.recepcionista = Usuario.objects.create_user(
            email="recepcionista.teste@clinica.com",
            password="RecepcaoTeste@123",
            first_name="Recepcionista",
            tipo="RECEP",
        )

        self.auxiliar = Usuario.objects.create_user(
            email="auxiliar.teste@clinica.com",
            password="AuxiliarTeste@123",
            first_name="Auxiliar",
            tipo="AUXILIAR",
        )

        self.paciente = Paciente.objects.create(
            nome_completo="Paciente de Teste",
            telefone="91999999999",
        )

        self.outro_dentista = Usuario.objects.create_user(
            email="outro.dentista@clinica.com",
            password="OutroDentista@123",
            first_name="Outro Dentista",
            tipo="DENTISTA",
        )

        self.outro_paciente = Paciente.objects.create(
            nome_completo="Paciente de Outro Dentista",
            telefone="91999990000",
        )

        self.profissional = Profissional.objects.create(
            usuario=self.dentista,
            nome_completo="Dentista de Teste",
            cro="CRO-PACIENTE-001",
            telefone="91988880000",
            email="dentista.paciente@clinica.com",
        )

        self.profissional_outro = Profissional.objects.create(
            usuario=self.outro_dentista,
            nome_completo="Outro Dentista",
            cro="CRO-PACIENTE-002",
            telefone="91988880001",
            email="outro.profissional@clinica.com",
        )

        consulta = Consulta.objects.create(
            paciente=self.paciente,
            profissional=self.profissional,
            data=date.today(),
            horario_inicio=time(14, 0),
            horario_fim=time(15, 0),
            procedimento="Consulta de teste",
            status="CONCLUIDA",
        )

        outra_consulta = Consulta.objects.create(
            paciente=self.outro_paciente,
            profissional=self.profissional_outro,
            data=date.today(),
            horario_inicio=time(15, 0),
            horario_fim=time(16, 0),
            procedimento="Consulta de teste",
            status="CONCLUIDA",
        )

        prontuario = Prontuario.objects.create(
            paciente=self.paciente,
        )

        outro_prontuario = Prontuario.objects.create(
            paciente=self.outro_paciente,
        )

        EvolucaoClinica.objects.create(
            prontuario=prontuario,
            consulta=consulta,
            profissional=self.profissional,
            registrado_por=self.dentista,
            evolucao="Evolução clínica válida de teste.",
        )

        EvolucaoClinica.objects.create(
            prontuario=outro_prontuario,
            consulta=outra_consulta,
            profissional=self.profissional_outro,
            registrado_por=self.outro_dentista,
            evolucao="Evolução clínica válida de outro dentista.",
        )

        self.url = "/api/pacientes/"

        self.client = APIClient()

        # Permissões individuais explícitas para os cenários de teste.
        self.permissao_view = Permission.objects.get(
            content_type__app_label="pacientes",
            content_type__model="paciente",
            codename="view_paciente",
        )
        self.permissao_add = Permission.objects.get(
            content_type__app_label="pacientes",
            content_type__model="paciente",
            codename="add_paciente",
        )
        self.permissao_change = Permission.objects.get(
            content_type__app_label="pacientes",
            content_type__model="paciente",
            codename="change_paciente",
        )

        self.dentista.user_permissions.add(self.permissao_view)

        self.recepcionista.user_permissions.add(
            self.permissao_view,
            self.permissao_add,
            self.permissao_change,
        )

    def autenticar(self, usuario):
        self.client.force_authenticate(user=usuario)

    def test_admin_comum_sem_permissao_nao_pode_consultar(self):
        admin_comum = Usuario.objects.create_user(
            email="admin.comum@clinica.com",
            password="SenhaSegura123!",
            first_name="Administrador Comum",
            tipo="ADMIN",
        )

        self.autenticar(admin_comum)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 403)

    def test_permissao_recebida_por_grupo_nao_libera_acesso(self):
        grupo = Group.objects.create(name="Grupo pacientes")
        grupo.permissions.add(self.permissao_view)
        self.auxiliar.groups.add(grupo)

        self.autenticar(self.auxiliar)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 403)

    def test_view_sem_change_nao_permite_desativacao(self):
        usuario = Usuario.objects.create_user(
            email="consulta.paciente@clinica.com",
            password="SenhaSegura123!",
            first_name="Consulta",
            tipo="RECEP",
        )
        usuario.user_permissions.add(self.permissao_view)

        self.autenticar(usuario)

        resposta = self.client.delete(
            f"{self.url}{self.paciente.id}/"
        )

        self.assertEqual(resposta.status_code, 403)

        self.paciente.refresh_from_db()
        self.assertTrue(self.paciente.ativo)

    def test_admin_comum_com_permissao_individual_pode_consultar(self):
        admin_comum = Usuario.objects.create_user(
            email="admin.permitido@clinica.com",
            password="SenhaSegura123!",
            first_name="Administrador Permitido",
            tipo="ADMIN",
        )
        admin_comum.user_permissions.add(self.permissao_view)

        self.autenticar(admin_comum)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 200)

    def test_usuario_inativo_com_permissao_nao_pode_consultar(self):
        usuario = Usuario.objects.create_user(
            email="inativo.paciente@clinica.com",
            password="SenhaSegura123!",
            first_name="Usuário Inativo",
            tipo="RECEP",
        )
        usuario.user_permissions.add(self.permissao_view)
        usuario.is_active = False
        usuario.save(update_fields=["is_active"])

        self.autenticar(usuario)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 403)

    def test_dentista_sem_vinculo_profissional_ativo_nao_pode_consultar(self):
        self.profissional.ativo = False
        self.profissional.save(update_fields=["ativo"])

        self.autenticar(self.dentista)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 403)

    def test_administrador_pode_consultar(self):

        self.autenticar(self.admin)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 200)

    def test_dentista_pode_consultar(self):

        self.autenticar(self.dentista)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 200)

    def test_auxiliar_nao_pode_consultar(self):

        self.autenticar(self.auxiliar)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 403)

    def test_recepcionista_pode_cadastrar(self):

        self.autenticar(self.recepcionista)

        resposta = self.client.post(
            self.url,
            {
                "nome_completo": "Novo Paciente",
                "telefone": "91988887777",
            },
        )

        self.assertEqual(resposta.status_code, 201)

    def test_dentista_nao_pode_cadastrar(self):

        self.autenticar(self.dentista)

        resposta = self.client.post(
            self.url,
            {
                "nome_completo": "Novo Paciente",
                "telefone": "91988887777",
            },
        )

        self.assertEqual(resposta.status_code, 403)

    def test_auxiliar_nao_pode_cadastrar(self):

        self.autenticar(self.auxiliar)

        resposta = self.client.post(
            self.url,
            {
                "nome_completo": "Novo Paciente",
                "telefone": "91988887777",
            },
        )

        self.assertEqual(resposta.status_code, 403)

    def test_recepcionista_pode_editar(self):

        self.autenticar(self.recepcionista)

        resposta = self.client.patch(
            f"{self.url}{self.paciente.id}/",
            {"telefone": "91977776666"},
            format="json",
        )

        self.assertEqual(resposta.status_code, 200)

    def test_dentista_nao_pode_editar(self):

        self.autenticar(self.dentista)

        resposta = self.client.patch(
            f"{self.url}{self.paciente.id}/",
            {"telefone": "91977776666"},
            format="json",
        )

        self.assertEqual(resposta.status_code, 403)

    def test_auxiliar_nao_pode_editar(self):

        self.autenticar(self.auxiliar)

        resposta = self.client.patch(
            f"{self.url}{self.paciente.id}/",
            {"telefone": "91977776666"},
            format="json",
        )

        self.assertEqual(resposta.status_code, 403)

    def test_recepcionista_com_change_pode_desativar_logicamente(self):

        self.autenticar(self.recepcionista)

        resposta = self.client.delete(
            f"{self.url}{self.paciente.id}/"
        )

        self.assertEqual(resposta.status_code, 204)

        self.paciente.refresh_from_db()
        self.assertFalse(self.paciente.ativo)

    def test_administrador_pode_desativar(self):

        self.autenticar(self.admin)

        resposta = self.client.delete(
            f"{self.url}{self.paciente.id}/"
        )

        self.assertEqual(resposta.status_code, 204)

        self.paciente.refresh_from_db()

        self.assertFalse(self.paciente.ativo)

    def test_auxiliar_nao_recebe_dados_de_pacientes(self):

        self.autenticar(self.auxiliar)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 403)

    def test_usuario_nao_autenticado_nao_pode_consultar(self):

        resposta = self.client.get(self.url)

        self.assertIn(resposta.status_code, [401, 403])

    def test_administrador_pode_cadastrar(self):

        self.autenticar(self.admin)

        resposta = self.client.post(
            self.url,
            {
                "nome_completo": "Paciente pelo Administrador",
                "telefone": "91988887777",
            },
        )

        self.assertEqual(resposta.status_code, 201)

    def test_administrador_pode_editar(self):

        self.autenticar(self.admin)

        resposta = self.client.patch(
            f"{self.url}{self.paciente.id}/",
            {"telefone": "91977776666"},
            format="json",
        )

        self.assertEqual(resposta.status_code, 200)

    def test_recepcionista_pode_consultar(self):

        self.autenticar(self.recepcionista)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 200)

    def test_dentista_nao_pode_desativar(self):

        self.autenticar(self.dentista)

        resposta = self.client.delete(
            f"{self.url}{self.paciente.id}/"
        )

        self.assertEqual(resposta.status_code, 403)

    def test_dentista_nao_visualiza_paciente_de_outro_dentista(self):

        self.autenticar(self.dentista)

        resposta_lista = self.client.get(self.url)

        self.assertEqual(resposta_lista.status_code, 200)
        ids_visiveis = {item["id"] for item in resposta_lista.data}
        self.assertIn(self.paciente.id, ids_visiveis)
        self.assertNotIn(self.outro_paciente.id, ids_visiveis)

        resposta_detalhe = self.client.get(
            f"{self.url}{self.outro_paciente.id}/"
        )

        self.assertEqual(resposta_detalhe.status_code, 404)

    def test_superusuario_dentista_sem_permissao_nao_pode_consultar(self):
        self.dentista.user_permissions.remove(self.permissao_view)
        self.dentista.is_superuser = True
        self.dentista.save(update_fields=["is_superuser"])

        self.autenticar(self.dentista)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 403)

    def test_superusuario_dentista_visualiza_somente_pacientes_vinculados(self):
        self.dentista.is_superuser = True
        self.dentista.save(update_fields=["is_superuser"])

        self.autenticar(self.dentista)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 200)
        ids_visiveis = {item["id"] for item in resposta.data}

        self.assertIn(self.paciente.id, ids_visiveis)
        self.assertNotIn(self.outro_paciente.id, ids_visiveis)

    def test_superusuario_dentista_nao_acessa_paciente_de_outro(self):
        self.dentista.is_superuser = True
        self.dentista.save(update_fields=["is_superuser"])

        self.autenticar(self.dentista)

        resposta = self.client.get(
            f"{self.url}{self.outro_paciente.id}/"
        )

        self.assertEqual(resposta.status_code, 404)

    def test_superusuario_dentista_recebe_dados_basicos(self):
        self.dentista.is_superuser = True
        self.dentista.save(update_fields=["is_superuser"])

        self.autenticar(self.dentista)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 200)
        campos = set(resposta.data[0].keys())

        self.assertIn("nome_completo", campos)
        self.assertIn("telefone", campos)
        self.assertNotIn("cpf", campos)
        self.assertNotIn("endereco", campos)
        self.assertNotIn("observacoes", campos)

    def test_superusuario_dentista_nao_pode_cadastrar_paciente(self):
        self.dentista.is_superuser = True
        self.dentista.save(update_fields=["is_superuser"])

        self.autenticar(self.dentista)

        resposta = self.client.post(
            self.url,
            {
                "nome_completo": "Paciente não autorizado",
                "telefone": "91988887777",
            },
        )

        self.assertEqual(resposta.status_code, 403)

    def test_dentista_recebe_dados_basicos(self):

        self.autenticar(self.dentista)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 200)

        campos = set(resposta.data[0].keys())

        self.assertIn("nome_completo", campos)
        self.assertIn("telefone", campos)

        self.assertNotIn("cpf", campos)
        self.assertNotIn("endereco", campos)
        self.assertNotIn("observacoes", campos)
