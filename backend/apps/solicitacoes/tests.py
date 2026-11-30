from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.utils import timezone
from rest_framework.test import APITestCase, APIClient

from apps.solicitacoes.models import SolicitacaoAgendamento

from apps.agenda.models import Consulta, HistoricoConsulta
from apps.pacientes.models import Paciente
from apps.profissionais.models import Profissional


Usuario = get_user_model()


class SolicitacaoAPItests(APITestCase):

    def setUp(self):
        self.url = "/api/solicitacoes/"
        self.data = {
            "nome_completo": "Pessoa de Teste",
            "email": "pessoa.teste@example.com",
            "telefone": "91999990000",
            "tratamento": "Avaliação odontológica",
            "data_desejada": (timezone.localdate() + timedelta(days=7)).isoformat(),
            "horario_desejado": "09:00",
            "observacoes": "Solicitação de teste automatizado",
            "consentimento": True,
        }

        self.admin = Usuario.objects.create_user(
            email="admin.solicitacoes@teste.com",
            password="SenhaTeste@123",
            first_name="Admin",
            tipo="ADMIN",
        )
        self.recepcionista = Usuario.objects.create_user(
            email="recepcao.solicitacoes@teste.com",
            password="SenhaTeste@123",
            first_name="Recepção",
            tipo="RECEP",
        )
        self.dentista = Usuario.objects.create_user(
            email="dentista.solicitacoes@teste.com",
            password="SenhaTeste@123",
            first_name="Dentista",
            tipo="DENTISTA",
        )
        self.auxiliar = Usuario.objects.create_user(
            email="auxiliar.solicitacoes@teste.com",
            password="SenhaTeste@123",
            first_name="Auxiliar",
            tipo="AUXILIAR",
        )

        self.permissao_view = Permission.objects.get(
            content_type__app_label="solicitacoes",
            content_type__model="solicitacaoagendamento",
            codename="view_solicitacaoagendamento",
        )
        self.permissao_change = Permission.objects.get(
            content_type__app_label="solicitacoes",
            content_type__model="solicitacaoagendamento",
            codename="change_solicitacaoagendamento",
        )

        self.admin.user_permissions.add(
            self.permissao_view, self.permissao_change
        )
        self.recepcionista.user_permissions.add(
            self.permissao_view, self.permissao_change
        )

    def autenticar(self, usuario):
        self.client.force_authenticate(user=usuario)

    def criar_solicitacao(self, **alteracoes):
        dados = {**self.data, **alteracoes}
        serializer_data = {
            **dados,
            "data_desejada": timezone.localdate() + timedelta(days=7),
        }
        return SolicitacaoAgendamento.objects.create(**serializer_data)

    def test_visitante_pode_enviar_solicitacao_valida(self):
        resposta = self.client.post(self.url, self.data, format="json")

        self.assertEqual(resposta.status_code, 201)
        self.assertEqual(SolicitacaoAgendamento.objects.count(), 1)
        solicitacao = SolicitacaoAgendamento.objects.get()
        self.assertEqual(solicitacao.status, "PENDENTE")

    def test_envio_publico_nao_cria_usuario_ou_paciente(self):
        resposta = self.client.post(self.url, self.data, format="json")

        self.assertEqual(resposta.status_code, 201)
        self.assertFalse(
            Usuario.objects.filter(email=self.data["email"]).exists()
        )

    def test_rejeita_data_passada(self):
        dados = {
            **self.data,
            "data_desejada": (
                timezone.localdate() - timedelta(days=1)
            ).isoformat(),
        }

        resposta = self.client.post(self.url, dados, format="json")

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(SolicitacaoAgendamento.objects.count(), 0)

    def test_rejeita_solicitacao_sem_consentimento(self):
        dados = {**self.data, "consentimento": False}

        resposta = self.client.post(self.url, dados, format="json")

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(SolicitacaoAgendamento.objects.count(), 0)

    def test_rejeita_email_invalido(self):
        dados = {**self.data, "email": "email-invalido"}

        resposta = self.client.post(self.url, dados, format="json")

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(SolicitacaoAgendamento.objects.count(), 0)

    def test_usuario_autenticado_pode_enviar_pelo_endpoint_publico(self):
        self.autenticar(self.recepcionista)

        resposta = self.client.post(self.url, self.data, format="json")

        self.assertEqual(resposta.status_code, 201)
        self.assertEqual(SolicitacaoAgendamento.objects.count(), 1)

    def test_visitante_nao_pode_listar_solicitacoes(self):
        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 403)

    def test_admin_com_permissao_pode_listar_solicitacoes(self):
        self.criar_solicitacao()
        self.autenticar(self.admin)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(len(resposta.data), 1)

    def test_recepcionista_com_permissao_pode_listar_solicitacoes(self):
        self.criar_solicitacao()
        self.autenticar(self.recepcionista)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 200)

    def test_dentista_nao_pode_listar_solicitacoes(self):
        self.autenticar(self.dentista)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 403)

    def test_auxiliar_nao_pode_listar_solicitacoes(self):
        self.autenticar(self.auxiliar)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 403)

    def test_admin_sem_permissao_individual_nao_pode_listar(self):
        admin_sem_permissao = Usuario.objects.create_user(
            email="admin.sem.permissao@teste.com",
            password="SenhaTeste@123",
            tipo="ADMIN",
        )
        self.autenticar(admin_sem_permissao)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 403)

    def test_recepcionista_pode_alterar_status_com_permissao(self):
        solicitacao = self.criar_solicitacao()
        self.autenticar(self.recepcionista)

        resposta = self.client.patch(
            f"{self.url}{solicitacao.pk}/",
            {"status": "EM_CONTATO"},
            format="json",
        )

        self.assertEqual(resposta.status_code, 200)
        solicitacao.refresh_from_db()
        self.assertEqual(solicitacao.status, "EM_CONTATO")

    def test_bloqueia_transicao_de_status_invalida(self):
        solicitacao = self.criar_solicitacao(status="CONFIRMADA")
        self.autenticar(self.admin)

        resposta = self.client.patch(
            f"{self.url}{solicitacao.pk}/",
            {"status": "PENDENTE"},
            format="json",
        )

        self.assertEqual(resposta.status_code, 400)
        solicitacao.refresh_from_db()
        self.assertEqual(solicitacao.status, "CONFIRMADA")

    def test_dentista_nao_pode_alterar_status(self):
        solicitacao = self.criar_solicitacao()
        self.autenticar(self.dentista)

        resposta = self.client.patch(
            f"{self.url}{solicitacao.pk}/",
            {"status": "EM_CONTATO"},
            format="json",
        )

        self.assertEqual(resposta.status_code, 403)
        solicitacao.refresh_from_db()
        self.assertEqual(solicitacao.status, "PENDENTE")

class ConfirmacaoSolicitacaoTests(APITestCase):

    def setUp(self):
        self.url = "/api/solicitacoes/"
        self.admin = Usuario.objects.create_user(
            email="admin.confirmacao@teste.com",
            password="SenhaTeste@123",
            tipo="ADMIN",
        )

        permissoes = [
            ("solicitacoes", "solicitacaoagendamento", "change"),
            ("agenda", "consulta", "add"),
            ("pacientes", "paciente", "view"),
            ("pacientes", "paciente", "add"),
        ]

        for app, modelo, operacao in permissoes:
            permissao = Permission.objects.get(
                content_type__app_label=app,
                content_type__model=modelo,
                codename=f"{operacao}_{modelo}",
            )
            self.admin.user_permissions.add(permissao)

        self.profissional = Profissional.objects.create(
            nome_completo="Profissional de Teste",
            cro="CRO-TESTE-001",
            telefone="91999990001",
            email="profissional.confirmacao@teste.com",
            ativo=True,
        )

        self.data = (
            timezone.localdate() + timedelta(days=10)
        )

        self.solicitacao = SolicitacaoAgendamento.objects.create(
            nome_completo="Pessoa Solicitante",
            email="solicitante@teste.com",
            telefone="91999990002",
            tratamento="Avaliação odontológica",
            data_desejada=self.data,
            horario_desejado="09:00",
            observacoes="Observação da solicitação",
            consentimento=True,
        )

        self.dados_confirmacao = {
            "criar_paciente": True,
            "profissional": self.profissional.pk,
            "data": self.data.isoformat(),
            "horario_inicio": "09:00",
            "horario_fim": "10:00",
            "procedimento": "Avaliação odontológica",
            "observacoes": "Consulta originada de solicitação",
        }

        self.client.force_authenticate(user=self.admin)

    def confirmar(self, dados=None):
        return self.client.post(
            f"{self.url}{self.solicitacao.pk}/confirmar/",
            dados or self.dados_confirmacao,
            format="json",
        )

    def test_confirmacao_cria_paciente_consulta_e_historico(self):
        resposta = self.confirmar()

        self.assertEqual(resposta.status_code, 201)

        self.solicitacao.refresh_from_db()
        self.assertEqual(self.solicitacao.status, "CONFIRMADA")
        self.assertIsNotNone(self.solicitacao.consulta_id)

        consulta = self.solicitacao.consulta
        paciente = consulta.paciente

        self.assertEqual(paciente.nome_completo, "Pessoa Solicitante")
        self.assertEqual(paciente.telefone, "91999990002")
        self.assertEqual(paciente.email, "solicitante@teste.com")
        self.assertIsNone(paciente.cpf)
        self.assertIsNone(paciente.data_nascimento)

        self.assertEqual(consulta.status, "AGENDADA")
        self.assertTrue(
            HistoricoConsulta.objects.filter(
                consulta=consulta,
                usuario=self.admin,
                acao="CRIACAO",
            ).exists()
        )

    def test_confirmacao_aceita_paciente_existente(self):
        paciente = Paciente.objects.create(
            nome_completo="Paciente Existente",
            telefone="91999990003",
            email="existente@teste.com",
        )

        dados = {
            "paciente_id": paciente.pk,
            "profissional": self.profissional.pk,
            "data": self.data.isoformat(),
            "horario_inicio": "10:00",
            "horario_fim": "11:00",
            "procedimento": "Avaliação odontológica",
        }

        resposta = self.confirmar(dados)

        self.assertEqual(resposta.status_code, 201)
        self.assertEqual(Paciente.objects.count(), 1)

        self.solicitacao.refresh_from_db()
        self.assertEqual(
            self.solicitacao.consulta.paciente_id,
            paciente.pk,
        )

    def test_conflito_impede_confirmacao_e_reverte_cadastro(self):
        outro_paciente = Paciente.objects.create(
            nome_completo="Outro Paciente",
            telefone="91999990004",
        )

        Consulta.objects.create(
            paciente=outro_paciente,
            profissional=self.profissional,
            data=self.data,
            horario_inicio="09:30",
            horario_fim="10:30",
            procedimento="Consulta existente",
        )

        resposta = self.confirmar()

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(Paciente.objects.count(), 1)
        self.assertEqual(Consulta.objects.count(), 1)

        self.solicitacao.refresh_from_db()
        self.assertEqual(self.solicitacao.status, "PENDENTE")
        self.assertIsNone(self.solicitacao.consulta_id)

    def test_bloqueia_confirmacao_duplicada(self):
        primeira = self.confirmar()
        segunda = self.confirmar()

        self.assertEqual(primeira.status_code, 201)
        self.assertEqual(segunda.status_code, 409)
        self.assertEqual(Consulta.objects.count(), 1)
        self.assertEqual(HistoricoConsulta.objects.count(), 1)

    def test_bloqueia_usuario_sem_permissao_de_criar_consulta(self):
        permissao = Permission.objects.get(
            content_type__app_label="agenda",
            content_type__model="consulta",
            codename="add_consulta",
        )
        self.admin.user_permissions.remove(permissao)

        resposta = self.confirmar()

        self.assertEqual(resposta.status_code, 403)
        self.assertEqual(Consulta.objects.count(), 0)

    def test_bloqueia_confirmacao_sem_permissao_de_cadastrar_paciente(self):
        permissao = Permission.objects.get(
            content_type__app_label="pacientes",
            content_type__model="paciente",
            codename="add_paciente",
        )
        self.admin.user_permissions.remove(permissao)

        resposta = self.confirmar()

        self.assertEqual(resposta.status_code, 403)
        self.assertEqual(Paciente.objects.count(), 0)
        self.assertEqual(Consulta.objects.count(), 0)

