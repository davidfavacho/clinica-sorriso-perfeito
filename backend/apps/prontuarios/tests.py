
from datetime import date, time

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.urls import reverse

from rest_framework.test import APITestCase, APIClient

from apps.pacientes.models import Paciente
from apps.profissionais.models import Profissional
from apps.agenda.models import Consulta
from apps.prontuarios.models import Prontuario, EvolucaoClinica


Usuario = get_user_model()


class ProntuarioAPITests(APITestCase):

    def setUp(self):

        self.admin = Usuario.objects.create_user(
            email="admin@teste.com",
            password="senha123",
            tipo="ADMIN"
        )

        self.dentista = Usuario.objects.create_user(
            email="dentista@teste.com",
            password="senha123",
            tipo="DENTISTA"
        )

        self.outro_dentista = Usuario.objects.create_user(
            email="outro@teste.com",
            password="senha123",
            tipo="DENTISTA"
        )

        self.recepcionista = Usuario.objects.create_user(
            email="recepcao@teste.com",
            password="senha123",
            tipo="RECEP"
        )

        self.auxiliar = Usuario.objects.create_user(
            email="auxiliar@teste.com",
            password="senha123",
            tipo="AUXILIAR"
        )

        permissoes = {
            p.codename: p
            for p in Permission.objects.filter(
                content_type__app_label="prontuarios",
                codename__in=[
                    "view_prontuario",
                    "add_prontuario",
                    "change_prontuario",
                    "view_evolucaoclinica",
                    "add_evolucaoclinica",
                ],
            )
        }
        self.admin.user_permissions.add(
            permissoes["view_prontuario"],
            permissoes["view_evolucaoclinica"],
        )
        self.dentista.user_permissions.add(
            permissoes["view_prontuario"],
            permissoes["add_prontuario"],
            permissoes["view_evolucaoclinica"],
            permissoes["add_evolucaoclinica"],
        )
        self.outro_dentista.user_permissions.add(
            permissoes["view_prontuario"],
            permissoes["view_evolucaoclinica"],
        )

        self.profissional = Profissional.objects.create(
            nome_completo="Dentista Principal",
            cro="CRO-100",
            telefone="91999990000",
            email="dentista@teste.com",
            usuario=self.dentista
        )

        self.outro_profissional = Profissional.objects.create(
            nome_completo="Outro Dentista",
            cro="CRO-200",
            telefone="91999991111",
            email="outro@teste.com",
            usuario=self.outro_dentista
        )

        self.paciente = Paciente.objects.create(
            nome_completo="Paciente de Teste",
            telefone="91988887777"
        )

        self.consulta = Consulta.objects.create(
            paciente=self.paciente,
            profissional=self.profissional,
            data=date(2026, 11, 24),
            horario_inicio=time(9, 0),
            horario_fim=time(10, 0),
            procedimento="Avaliação odontológica",
            status="CONCLUIDA"
        )

        self.prontuario = Prontuario.objects.create(
            paciente=self.paciente,
            anamnese="Paciente sem histórico relevante."
        )

        self.evolucao = EvolucaoClinica.objects.create(
            prontuario=self.prontuario,
            consulta=self.consulta,
            profissional=self.profissional,
            queixa_principal="Dor de dente.",
            diagnostico="Cárie dentária.",
            procedimento_realizado="Avaliação clínica.",
            evolucao="Paciente avaliado."
        )

        self.client = APIClient()

    def autenticar(self, usuario):

        self.client.force_authenticate(user=usuario)


    def test_superusuario_precisa_permissao_individual_para_consultar_prontuario(self):
        usuario = Usuario.objects.create_user(
            email="superusuario@teste.com",
            password="senha123",
            tipo="ADMIN",
            is_superuser=True,
        )
        self.autenticar(usuario)
        url = reverse("prontuario-list")

        self.assertEqual(self.client.get(url).status_code, 403)

        permissao = Permission.objects.get(
            content_type__app_label="prontuarios",
            codename="view_prontuario",
        )
        usuario.user_permissions.add(permissao)
        self.assertEqual(self.client.get(url).status_code, 200)


    def test_administrador_pode_listar_prontuarios(self):

        self.autenticar(self.admin)

        response = self.client.get(
            reverse("prontuario-list")
        )

        self.assertEqual(response.status_code, 200)


    def test_administrador_nao_pode_excluir_prontuario(self):

        self.autenticar(self.admin)

        response = self.client.delete(
            reverse(
                "prontuario-detail",
                args=[self.prontuario.id]
            )
        )

        self.assertEqual(response.status_code, 403)


    def test_dentista_pode_consultar_prontuario_vinculado(self):

        self.autenticar(self.dentista)

        response = self.client.get(
            reverse(
                "prontuario-detail",
                args=[self.prontuario.id]
            )
        )

        self.assertEqual(response.status_code, 200)


    def test_dentista_nao_acessa_prontuario_sem_vinculo(self):

        outro_paciente = Paciente.objects.create(
            nome_completo="Paciente de Outro Dentista",
            telefone="91977776666"
        )

        outro_prontuario = Prontuario.objects.create(
            paciente=outro_paciente
        )

        self.autenticar(self.dentista)

        response = self.client.get(
            reverse(
                "prontuario-detail",
                args=[outro_prontuario.id]
            )
        )

        self.assertEqual(response.status_code, 404)


    def test_recepcionista_nao_pode_acessar_prontuarios(self):

        self.autenticar(self.recepcionista)

        response = self.client.get(
            reverse("prontuario-list")
        )

        self.assertEqual(response.status_code, 403)


    def test_auxiliar_nao_pode_acessar_prontuarios(self):

        self.autenticar(self.auxiliar)

        response = self.client.get(
            reverse("prontuario-list")
        )

        self.assertEqual(response.status_code, 403)


    def test_dentista_autorizado_pode_criar_prontuario_de_paciente_vinculado(self):
        paciente_novo = Paciente.objects.create(
            nome_completo="Paciente Novo",
            telefone="91966665555"
        )
        Consulta.objects.create(
            paciente=paciente_novo,
            profissional=self.profissional,
            data=date(2026, 11, 26),
            horario_inicio=time(14, 0),
            horario_fim=time(15, 0),
            procedimento="Avaliação odontológica",
            status="CONCLUIDA"
        )

        self.autenticar(self.dentista)
        response = self.client.post(
            reverse("prontuario-list"),
            {
                "paciente": paciente_novo.id,
                "anamnese": "Anamnese inicial."
            },
            format="json"
        )

        self.assertEqual(response.status_code, 201)
        prontuario_criado = Prontuario.objects.get(paciente=paciente_novo)
        self.assertEqual(response.data["id"], prontuario_criado.id)
        self.assertEqual(prontuario_criado.anamnese, "Anamnese inicial.")

    def test_dentista_sem_permissao_add_nao_pode_criar_prontuario(self):
        paciente_novo = Paciente.objects.create(
            nome_completo="Paciente Sem Permissão",
            telefone="91966664444"
        )
        Consulta.objects.create(
            paciente=paciente_novo,
            profissional=self.outro_profissional,
            data=date(2026, 11, 26),
            horario_inicio=time(15, 0),
            horario_fim=time(16, 0),
            procedimento="Avaliação odontológica",
            status="CONCLUIDA"
        )

        self.autenticar(self.outro_dentista)
        response = self.client.post(
            reverse("prontuario-list"),
            {"paciente": paciente_novo.id},
            format="json"
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(Prontuario.objects.filter(paciente=paciente_novo).exists())

    def test_dentista_pode_criar_prontuario_sem_consulta_mas_nao_ganha_acesso(self):
        paciente_novo = Paciente.objects.create(
            nome_completo="Paciente Sem Consulta",
            telefone="91966663333"
        )

        self.autenticar(self.dentista)
        response = self.client.post(
            reverse("prontuario-list"),
            {"paciente": paciente_novo.id},
            format="json"
        )

        self.assertEqual(response.status_code, 201)
        prontuario_criado = Prontuario.objects.get(paciente=paciente_novo)
        self.assertEqual(response.data["id"], prontuario_criado.id)

        # A criação do prontuário, sem evolução clínica válida,
        # não estabelece vínculo assistencial nem libera seu acesso.
        detalhe = self.client.get(
            reverse("prontuario-detail", args=[prontuario_criado.id])
        )
        self.assertEqual(detalhe.status_code, 404)

        self.assertFalse(
            EvolucaoClinica.objects.filter(
                prontuario=prontuario_criado
            ).exists()
        )

    def test_dentista_nao_pode_criar_prontuario_duplicado(self):
        self.autenticar(self.dentista)
        response = self.client.post(
            reverse("prontuario-list"),
            {"paciente": self.paciente.id},
            format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            Prontuario.objects.filter(paciente=self.paciente).count(),
            1
        )

    def test_administrador_nao_pode_criar_prontuario(self):
        self.autenticar(self.admin)
        response = self.client.post(
            reverse("prontuario-list"),
            {"paciente": self.paciente.id},
            format="json"
        )
        self.assertEqual(response.status_code, 403)

    def test_recepcionista_nao_pode_criar_prontuario(self):
        self.autenticar(self.recepcionista)
        response = self.client.post(
            reverse("prontuario-list"),
            {"paciente": self.paciente.id},
            format="json"
        )
        self.assertEqual(response.status_code, 403)


    def test_dentista_com_profissional_inativo_nao_pode_listar_prontuarios(self):
        self.profissional.ativo = False
        self.profissional.save(update_fields=["ativo"])
        self.autenticar(self.dentista)

        response = self.client.get(reverse("prontuario-list"))

        self.assertEqual(response.status_code, 403)

    def test_dentista_com_profissional_inativo_nao_pode_acessar_prontuario(self):
        self.profissional.ativo = False
        self.profissional.save(update_fields=["ativo"])
        self.autenticar(self.dentista)

        response = self.client.get(
            reverse("prontuario-detail", args=[self.prontuario.id])
        )

        self.assertEqual(response.status_code, 403)


    def test_dentista_com_permissao_change_pode_editar_anamnese(self):
        permissao = Permission.objects.get(content_type__app_label="prontuarios", codename="change_prontuario")
        self.dentista.user_permissions.add(permissao)
        dados = {
            "anamnese": "Relata sensibilidade dentária.",
            "historico_medico": "Hipertensão informada pelo paciente.",
            "alergias": "Alergia relatada a dipirona.",
            "medicamentos_em_uso": "Medicamento informado pelo paciente.",
            "observacoes_clinicas": "Avaliar sensibilidade na próxima consulta.",
        }
        self.autenticar(self.dentista)
        response = self.client.patch(reverse("prontuario-detail", args=[self.prontuario.id]), dados, format="json")
        self.assertEqual(response.status_code, 200)
        self.prontuario.refresh_from_db()
        for campo, valor in dados.items():
            self.assertEqual(getattr(self.prontuario, campo), valor)

    def test_dentista_sem_permissao_change_nao_pode_editar_anamnese(self):
        self.autenticar(self.dentista)
        response = self.client.patch(reverse("prontuario-detail", args=[self.prontuario.id]), {"anamnese": "Alteração não autorizada."}, format="json")
        self.assertEqual(response.status_code, 403)
        self.prontuario.refresh_from_db()
        self.assertEqual(self.prontuario.anamnese, "Paciente sem histórico relevante.")

    def test_outro_dentista_nao_pode_editar_prontuario(self):
        permissao = Permission.objects.get(content_type__app_label="prontuarios", codename="change_prontuario")
        self.outro_dentista.user_permissions.add(permissao)
        self.autenticar(self.outro_dentista)
        response = self.client.patch(reverse("prontuario-detail", args=[self.prontuario.id]), {"anamnese": "Alteração indevida."}, format="json")
        self.assertEqual(response.status_code, 404)
        self.prontuario.refresh_from_db()
        self.assertEqual(self.prontuario.anamnese, "Paciente sem histórico relevante.")

    def test_administrador_nao_pode_editar_anamnese(self):
        self.autenticar(self.admin)
        response = self.client.patch(reverse("prontuario-detail", args=[self.prontuario.id]), {"anamnese": "Alteração administrativa."}, format="json")
        self.assertEqual(response.status_code, 403)

    def test_dentista_nao_pode_transferir_prontuario_ao_editar(self):
        permissao = Permission.objects.get(content_type__app_label="prontuarios", codename="change_prontuario")
        self.dentista.user_permissions.add(permissao)
        outro_paciente = Paciente.objects.create(nome_completo="Paciente Destino", telefone="91977776666")
        self.autenticar(self.dentista)
        response = self.client.patch(reverse("prontuario-detail", args=[self.prontuario.id]), {"paciente": outro_paciente.id}, format="json")
        self.assertEqual(response.status_code, 400)
        self.prontuario.refresh_from_db()
        self.assertEqual(self.prontuario.paciente_id, self.paciente.id)


class EvolucaoClinicaAPITests(APITestCase):

    def setUp(self):

        self.admin = Usuario.objects.create_user(
            email="admin@teste.com",
            password="senha123",
            tipo="ADMIN"
        )

        self.dentista = Usuario.objects.create_user(
            email="dentista@teste.com",
            password="senha123",
            tipo="DENTISTA"
        )

        self.outro_dentista = Usuario.objects.create_user(
            email="outro@teste.com",
            password="senha123",
            tipo="DENTISTA"
        )

        self.recepcionista = Usuario.objects.create_user(
            email="recepcao@teste.com",
            password="senha123",
            tipo="RECEP"
        )

        self.auxiliar = Usuario.objects.create_user(
            email="auxiliar@teste.com",
            password="senha123",
            tipo="AUXILIAR"
        )

        permissoes = {
            p.codename: p
            for p in Permission.objects.filter(
                content_type__app_label="prontuarios",
                codename__in=[
                    "view_prontuario",
                    "view_evolucaoclinica",
                    "add_evolucaoclinica",
                ],
            )
        }
        self.admin.user_permissions.add(
            permissoes["view_prontuario"],
            permissoes["view_evolucaoclinica"],
        )
        self.dentista.user_permissions.add(
            permissoes["view_prontuario"],
            permissoes["view_evolucaoclinica"],
            permissoes["add_evolucaoclinica"],
        )
        self.outro_dentista.user_permissions.add(
            permissoes["view_prontuario"],
            permissoes["view_evolucaoclinica"],
        )

        self.profissional = Profissional.objects.create(
            nome_completo="Dentista Principal",
            cro="CRO-300",
            telefone="91999990000",
            email="dentista@teste.com",
            usuario=self.dentista
        )

        self.outro_profissional = Profissional.objects.create(
            nome_completo="Outro Dentista",
            cro="CRO-400",
            telefone="91999991111",
            email="outro@teste.com",
            usuario=self.outro_dentista
        )

        self.paciente = Paciente.objects.create(
            nome_completo="Paciente de Teste",
            telefone="91988887777"
        )

        self.consulta = Consulta.objects.create(
            paciente=self.paciente,
            profissional=self.profissional,
            data=date(2026, 11, 24),
            horario_inicio=time(9, 0),
            horario_fim=time(10, 0),
            procedimento="Avaliação odontológica",
            status="CONCLUIDA"
        )

        self.prontuario = Prontuario.objects.create(
            paciente=self.paciente
        )

        self.evolucao = EvolucaoClinica.objects.create(
            prontuario=self.prontuario,
            consulta=self.consulta,
            profissional=self.profissional,
            queixa_principal="Dor de dente.",
            diagnostico="Cárie dentária.",
            procedimento_realizado="Avaliação clínica.",
            evolucao="Paciente avaliado."
        )

        self.client = APIClient()

    def autenticar(self, usuario):

        self.client.force_authenticate(user=usuario)


    def test_dentista_lista_apenas_consultas_concluidas_proprias_para_evolucao(self):
        self.autenticar(self.dentista)

        response = self.client.get(
            reverse("prontuario-disponiveis-para-evolucao")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]["prontuario"],
            self.prontuario.id,
        )
        self.assertEqual(
            response.data[0]["consulta"],
            self.consulta.id,
        )
        self.assertNotIn("anamnese", response.data[0])
        self.assertNotIn("alergias", response.data[0])
        self.assertNotIn("historico_medico", response.data[0])

    def test_dentista_nao_recebe_consulta_de_outro_profissional(self):
        consulta_alheia = Consulta.objects.create(
            paciente=self.paciente,
            profissional=self.outro_profissional,
            data=date(2026, 11, 25),
            horario_inicio=time(10, 0),
            horario_fim=time(11, 0),
            procedimento="Atendimento de outro profissional",
            status="CONCLUIDA",
        )

        self.autenticar(self.dentista)
        response = self.client.get(
            reverse("prontuario-disponiveis-para-evolucao")
        )

        self.assertEqual(response.status_code, 200)
        ids_consultas = [item["consulta"] for item in response.data]
        self.assertIn(self.consulta.id, ids_consultas)
        self.assertNotIn(consulta_alheia.id, ids_consultas)

    def test_consulta_cancelada_nao_aparece_para_iniciar_evolucao(self):
        outro_paciente = Paciente.objects.create(
            nome_completo="Paciente com consulta cancelada",
            telefone="91977776666",
        )
        Prontuario.objects.create(paciente=outro_paciente)
        consulta_cancelada = Consulta.objects.create(
            paciente=outro_paciente,
            profissional=self.profissional,
            data=date(2026, 11, 26),
            horario_inicio=time(11, 0),
            horario_fim=time(12, 0),
            procedimento="Consulta cancelada",
            status="CANCELADA",
        )

        self.autenticar(self.dentista)
        response = self.client.get(
            reverse("prontuario-disponiveis-para-evolucao")
        )

        self.assertEqual(response.status_code, 200)
        ids_consultas = [item["consulta"] for item in response.data]
        self.assertNotIn(consulta_cancelada.id, ids_consultas)

    def test_dentista_pode_criar_primeira_evolucao_pelo_atendimento_concluido(self):
        novo_paciente = Paciente.objects.create(
            nome_completo="Paciente da primeira evolução",
            telefone="91977775555",
        )
        novo_prontuario = Prontuario.objects.create(
            paciente=novo_paciente,
        )
        nova_consulta = Consulta.objects.create(
            paciente=novo_paciente,
            profissional=self.profissional,
            data=date(2026, 11, 27),
            horario_inicio=time(13, 0),
            horario_fim=time(14, 0),
            procedimento="Avaliação inicial",
            status="CONCLUIDA",
        )

        self.autenticar(self.dentista)
        response = self.client.post(
            reverse("evolucao-clinica-list"),
            {
                "prontuario": novo_prontuario.id,
                "consulta": nova_consulta.id,
                "evolucao": "Primeira evolução clínica do atendimento.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(
            EvolucaoClinica.objects.filter(
                prontuario=novo_prontuario,
                consulta=nova_consulta,
                profissional=self.profissional,
            ).exists()
        )

    def test_superusuario_precisa_permissao_individual_para_consultar_evolucoes(self):
        usuario = Usuario.objects.create_user(
            email="superusuario@teste.com",
            password="senha123",
            tipo="ADMIN",
            is_superuser=True,
        )
        self.autenticar(usuario)
        url = reverse("evolucao-clinica-list")

        self.assertEqual(self.client.get(url).status_code, 403)

        permissao = Permission.objects.get(
            content_type__app_label="prontuarios",
            codename="view_evolucaoclinica",
        )
        usuario.user_permissions.add(permissao)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_superusuario_dentista_precisa_permissao_add_para_registrar(self):
        usuario = Usuario.objects.create_user(
            email="superdentista@teste.com",
            password="senha123",
            tipo="DENTISTA",
            is_superuser=True,
        )
        profissional = Profissional.objects.create(
            nome_completo="Super Dentista",
            cro="CRO-500",
            telefone="91999992222",
            email="superdentista@teste.com",
            usuario=usuario,
        )
        Consulta.objects.create(
            paciente=self.paciente,
            profissional=profissional,
            data=date(2026, 11, 26),
            horario_inicio=time(11, 0),
            horario_fim=time(12, 0),
            procedimento="Avaliação odontológica",
            status="CONCLUIDA",
        )
        usuario.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="prontuarios",
                codename="view_evolucaoclinica",
            )
        )
        self.autenticar(usuario)

        response = self.client.post(
            reverse("evolucao-clinica-list"),
            {
                "prontuario": self.prontuario.id,
                "queixa_principal": "Registro sem permissão de inclusão.",
                "evolucao": "Tentativa de registro.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(
            EvolucaoClinica.objects.filter(
                prontuario=self.prontuario,
                profissional=profissional,
            ).exists()
        )


    def test_administrador_pode_listar_evolucoes(self):

        self.autenticar(self.admin)

        response = self.client.get(
            reverse("evolucao-clinica-list")
        )

        self.assertEqual(response.status_code, 200)


    def test_dentista_pode_listar_suas_evolucoes(self):

        self.autenticar(self.dentista)

        response = self.client.get(
            reverse("evolucao-clinica-list")
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(len(response.data), 1)


    def test_dentista_nao_visualiza_evolucao_de_outro_profissional(self):

        self.autenticar(self.outro_dentista)

        response = self.client.get(
            reverse("evolucao-clinica-list")
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(len(response.data), 0)


    def test_dentista_pode_registrar_propria_evolucao(self):

        self.autenticar(self.dentista)

        response = self.client.post(
            reverse("evolucao-clinica-list"),
            {
                "prontuario": self.prontuario.id,
                "consulta": self.consulta.id,
                "profissional": self.profissional.id,
                "registrado_por": self.admin.id,
                "queixa_principal": "Sensibilidade dentária.",
                "diagnostico": "Sensibilidade.",
                "procedimento_realizado": "Avaliação.",
                "evolucao": "Paciente orientado.",
                "prescricao_orientacoes": "Retornar se persistir."
            },
            format="json"
        )

        self.assertEqual(response.status_code, 201)

        evolucao_criada = EvolucaoClinica.objects.get(
            id=response.data["id"]
        )

        self.assertEqual(
            evolucao_criada.registrado_por_id,
            self.dentista.id
        )

        self.assertEqual(
            response.data["registrado_por_email"],
            self.dentista.email
        )


    def test_dentista_nao_pode_registrar_evolucao_sem_campo_evolucao(self):

        self.autenticar(self.dentista)

        response = self.client.post(
            reverse("evolucao-clinica-list"),
            {
                "prontuario": self.prontuario.id,
                "consulta": self.consulta.id,
                "queixa_principal": "Teste de validação.",
            },
            format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("evolucao", response.data)

        self.assertEqual(
            EvolucaoClinica.objects.filter(
                prontuario=self.prontuario
            ).count(),
            1
        )


    def test_administrador_nao_pode_transferir_prontuario(self):

        outro_paciente = Paciente.objects.create(
            nome_completo="Outro Paciente",
            telefone="91977776666"
        )

        self.autenticar(self.admin)

        response = self.client.patch(
            reverse(
                "prontuario-detail",
                args=[self.prontuario.id]
            ),
            {
                "paciente": outro_paciente.id
            },
            format="json"
        )

        self.assertEqual(response.status_code, 403)

        self.prontuario.refresh_from_db()

        self.assertEqual(
            self.prontuario.paciente_id,
            self.paciente.id
        )

    def test_dentista_nao_pode_registrar_evolucao_sem_consulta_de_paciente_de_outro_profissional(self):

        outro_paciente = Paciente.objects.create(
            nome_completo="Paciente Exclusivo de Outro Dentista",
            telefone="91977776666"
        )

        Consulta.objects.create(
            paciente=outro_paciente,
            profissional=self.outro_profissional,
            data=date(2026, 11, 25),
            horario_inicio=time(10, 0),
            horario_fim=time(11, 0),
            procedimento="Consulta de avaliação",
            status="CONCLUIDA"
        )

        outro_prontuario = Prontuario.objects.create(
            paciente=outro_paciente
        )

        self.autenticar(self.dentista)

        response = self.client.post(
            reverse("evolucao-clinica-list"),
            {
                "prontuario": outro_prontuario.id,
                "profissional": self.profissional.id,
                "evolucao": "Tentativa sem consulta vinculada."
            },
            format="json"
        )

        self.assertEqual(response.status_code, 400)

        self.assertFalse(
            EvolucaoClinica.objects.filter(
                prontuario=outro_prontuario
            ).exists()
        )


    def test_dentista_nao_pode_registrar_evolucao_em_nome_de_outro(self):

        consulta_outro_dentista = Consulta.objects.create(
            paciente=self.paciente,
            profissional=self.outro_profissional,
            data=date(2026, 11, 25),
            horario_inicio=time(10, 0),
            horario_fim=time(11, 0),
            procedimento="Consulta de avaliação",
            status="CONCLUIDA"
        )

        self.autenticar(self.dentista)

        response = self.client.post(
            reverse("evolucao-clinica-list"),
            {
                "prontuario": self.prontuario.id,
                "consulta": consulta_outro_dentista.id,
                "profissional": self.outro_profissional.id,
                "evolucao": "Registro não autorizado."
            },
            format="json"
        )

        self.assertEqual(response.status_code, 400)

        self.assertEqual(
            EvolucaoClinica.objects.filter(
                prontuario=self.prontuario
            ).count(),
            1
        )

    def test_recepcionista_nao_pode_acessar_evolucoes(self):

        self.autenticar(self.recepcionista)

        response = self.client.get(
            reverse("evolucao-clinica-list")
        )

        self.assertEqual(response.status_code, 403)


    def test_auxiliar_nao_pode_acessar_evolucoes(self):

        self.autenticar(self.auxiliar)

        response = self.client.get(
            reverse("evolucao-clinica-list")
        )

        self.assertEqual(response.status_code, 403)


    def test_recepcionista_nao_pode_criar_evolucao(self):

        self.autenticar(self.recepcionista)

        response = self.client.post(
            reverse("evolucao-clinica-list"),
            {
                "prontuario": self.prontuario.id,
                "profissional": self.profissional.id,
                "evolucao": "Registro não autorizado."
            },
            format="json"
        )

        self.assertEqual(response.status_code, 403)


    def test_evolucao_nao_pode_ser_editada(self):

        self.autenticar(self.admin)

        response = self.client.patch(
            reverse(
                "evolucao-clinica-detail",
                args=[self.evolucao.id]
            ),
            {
                "evolucao": "Tentativa de alteração."
            },
            format="json"
        )

        self.assertEqual(response.status_code, 403)


    def test_evolucao_nao_pode_ser_excluida(self):

        self.autenticar(self.admin)

        response = self.client.delete(
            reverse(
                "evolucao-clinica-detail",
                args=[self.evolucao.id]
            )
        )

        self.assertEqual(response.status_code, 403)

        self.assertTrue(
            EvolucaoClinica.objects.filter(
                id=self.evolucao.id
            ).exists()
        )

    def test_dentista_com_profissional_inativo_nao_pode_listar_evolucoes(self):
        self.profissional.ativo = False
        self.profissional.save(update_fields=["ativo"])
        self.autenticar(self.dentista)

        response = self.client.get(reverse("evolucao-clinica-list"))

        self.assertEqual(response.status_code, 403)

    def test_dentista_com_profissional_inativo_nao_pode_registrar_evolucao(self):
        self.profissional.ativo = False
        self.profissional.save(update_fields=["ativo"])
        self.autenticar(self.dentista)

        response = self.client.post(
            reverse("evolucao-clinica-list"),
            {
                "prontuario": self.prontuario.id,
                "consulta": self.consulta.id,
                "profissional": self.profissional.id,
                "evolucao": "Tentativa de registro.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)

        self.assertEqual(
            EvolucaoClinica.objects.filter(
                prontuario=self.prontuario
            ).count(),
            1,
        )

    def test_administrador_nao_pode_criar_evolucao(self):

        self.autenticar(self.admin)

        response = self.client.post(
            reverse("evolucao-clinica-list"),
            {
                "prontuario": self.prontuario.id,
                "consulta": self.consulta.id,
                "profissional": self.profissional.id,
                "evolucao": "Tentativa de registro pelo administrador."
            },
            format="json"
        )

        self.assertEqual(response.status_code, 403)

        self.assertEqual(
            EvolucaoClinica.objects.filter(
                prontuario=self.prontuario
            ).count(),
            1
        )


    def test_modelo_impede_consulta_de_outro_paciente(self):

        outro_paciente = Paciente.objects.create(
            nome_completo="Segundo Paciente",
            telefone="91977776666"
        )

        outra_consulta = Consulta.objects.create(
            paciente=outro_paciente,
            profissional=self.profissional,
            data=date(2026, 11, 25),
            horario_inicio=time(11, 0),
            horario_fim=time(12, 0),
            procedimento="Consulta de outro paciente",
            status="CONCLUIDA"
        )

        with self.assertRaises(ValidationError):
            EvolucaoClinica.objects.create(
                prontuario=self.prontuario,
                consulta=outra_consulta,
                profissional=self.profissional,
                evolucao="Tentativa de associação incorreta."
            )


    def test_modelo_impede_profissional_diferente_da_consulta(self):

        with self.assertRaises(ValidationError):
            EvolucaoClinica.objects.create(
                prontuario=self.prontuario,
                consulta=self.consulta,
                profissional=self.outro_profissional,
                evolucao="Tentativa de atribuição incorreta."
            )


    def test_modelo_permite_evolucao_sem_consulta(self):

        evolucao = EvolucaoClinica.objects.create(
            prontuario=self.prontuario,
            consulta=None,
            profissional=self.profissional,
            evolucao="Registro clínico sem consulta agendada."
        )

        self.assertIsNotNone(evolucao.id)
        self.assertIsNone(evolucao.consulta)

