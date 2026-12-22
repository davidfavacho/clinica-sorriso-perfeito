
from datetime import date, time

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from rest_framework.exceptions import ValidationError
from rest_framework.test import APITestCase

from apps.agenda.models import Consulta, CancelamentoConsulta, HistoricoConsulta
from apps.notificacoes.models import Notificacao
from apps.agenda.serializers import ConsultaSerializer
from apps.pacientes.models import Paciente
from apps.profissionais.models import Profissional


Usuario = get_user_model()


class ConsultaSerializerTests(TestCase):

    def setUp(self):

        self.paciente = Paciente.objects.create(
            nome_completo="Paciente Teste",
            telefone="91999990000"
        )

        self.paciente2 = Paciente.objects.create(
            nome_completo="Segundo Paciente",
            telefone="91999990001"
        )

        self.profissional = Profissional.objects.create(
            nome_completo="Dentista Teste",
            cro="CRO-TESTE-001",
            especialidade="CLINICO_GERAL",
            telefone="91988880000",
            email="dentista.teste@example.com"
        )

        self.profissional2 = Profissional.objects.create(
            nome_completo="Segundo Dentista",
            cro="CRO-TESTE-002",
            especialidade="ORTODONTIA",
            telefone="91988880001",
            email="dentista2.teste@example.com"
        )

        self.dados_consulta = {
            "paciente": self.paciente.id,
            "profissional": self.profissional.id,
            "data": date(2026, 12, 10),
            "horario_inicio": time(14, 0),
            "horario_fim": time(15, 0),
            "procedimento": "Limpeza dentária",
            "status": "AGENDADA",
        }

    def criar_consulta(self, **alteracoes):

        dados = {
            **self.dados_consulta,
            **alteracoes,
        }

        dados["paciente"] = Paciente.objects.get(
            pk=dados["paciente"]
        )

        dados["profissional"] = Profissional.objects.get(
            pk=dados["profissional"]
        )

        return Consulta.objects.create(**dados)

    def validar_serializer(self, dados):

        serializer = ConsultaSerializer(data=dados)
        serializer.is_valid(raise_exception=True)

        return serializer

    def test_permite_consulta_sem_conflito(self):

        serializer = self.validar_serializer(
            self.dados_consulta
        )

        self.assertTrue(serializer.is_valid())

    def test_bloqueia_conflito_de_profissional(self):

        self.criar_consulta()

        dados = {
            **self.dados_consulta,
            "paciente": self.paciente2.id,
            "horario_inicio": time(14, 30),
            "horario_fim": time(15, 30),
        }

        with self.assertRaises(ValidationError):
            self.validar_serializer(dados)

    def test_bloqueia_conflito_de_paciente(self):

        self.criar_consulta()

        dados = {
            **self.dados_consulta,
            "profissional": self.profissional2.id,
            "horario_inicio": time(14, 30),
            "horario_fim": time(15, 30),
        }

        with self.assertRaises(ValidationError):
            self.validar_serializer(dados)

    def test_permite_horarios_sem_sobreposicao(self):

        self.criar_consulta()

        dados = {
            **self.dados_consulta,
            "paciente": self.paciente2.id,
            "horario_inicio": time(15, 0),
            "horario_fim": time(16, 0),
        }

        serializer = self.validar_serializer(dados)

        self.assertTrue(serializer.is_valid())

    def test_ignora_consulta_cancelada(self):

        self.criar_consulta(status="CANCELADA")

        serializer = self.validar_serializer(
            self.dados_consulta
        )

        self.assertTrue(serializer.is_valid())

    def test_ignora_consulta_concluida(self):

        self.criar_consulta(status="CONCLUIDA")

        serializer = self.validar_serializer(
            self.dados_consulta
        )

        self.assertTrue(serializer.is_valid())

    def test_rejeita_horario_fim_anterior_ao_inicio(self):

        dados = {
            **self.dados_consulta,
            "horario_inicio": time(15, 0),
            "horario_fim": time(14, 0),
        }

        with self.assertRaises(ValidationError):
            self.validar_serializer(dados)

    def test_nao_permite_paciente_inativo(self):

        self.paciente.ativo = False
        self.paciente.save()

        with self.assertRaises(ValidationError):
            self.validar_serializer(self.dados_consulta)

    def test_nao_permite_profissional_inativo(self):

        self.profissional.ativo = False
        self.profissional.save()

        with self.assertRaises(ValidationError):
            self.validar_serializer(self.dados_consulta)


class AgendaPermissionTests(APITestCase):

    def setUp(self):

        self.dentista = Usuario.objects.create_user(
            email="dentista.api@example.com",
            password="TesteSeguro123!",
            tipo="DENTISTA"
        )

        self.outro_dentista = Usuario.objects.create_user(
            email="outro.dentista@example.com",
            password="TesteSeguro123!",
            tipo="DENTISTA"
        )

        self.recepcionista = Usuario.objects.create_user(
            email="recepcao.api@example.com",
            password="TesteSeguro123!",
            tipo="RECEP"
        )

        self.administrador = Usuario.objects.create_user(
            email="admin.api@example.com",
            password="TesteSeguro123!",
            tipo="ADMIN"
        )

        # As permissões dos usuários de teste são concedidas explicitamente.
        permissoes_agenda = Permission.objects.filter(
            content_type__app_label="agenda",
            content_type__model="consulta",
            codename__in=[
                "view_consulta",
                "add_consulta",
                "change_consulta",
            ],
        )

        permissoes_por_codigo = {
            permissao.codename: permissao
            for permissao in permissoes_agenda
        }

        codigos_necessarios = {
            "view_consulta",
            "add_consulta",
            "change_consulta",
        }

        if set(permissoes_por_codigo) != codigos_necessarios:
            raise RuntimeError(
                "Não foi possível localizar todas as permissões da Agenda."
            )

        somente_visualizacao_e_alteracao = [
            permissoes_por_codigo["view_consulta"],
            permissoes_por_codigo["change_consulta"],
        ]

        permissao_cancelamento = Permission.objects.get(
            content_type__app_label="agenda",
            content_type__model="cancelamentoconsulta",
            codename="add_cancelamentoconsulta",
        )

        todas_permissoes_agenda = (
            list(permissoes_por_codigo.values())
            + [permissao_cancelamento]
        )

        self.dentista.user_permissions.add(
            *somente_visualizacao_e_alteracao
        )

        self.outro_dentista.user_permissions.add(
            *somente_visualizacao_e_alteracao
        )

        self.recepcionista.user_permissions.add(
            *todas_permissoes_agenda
        )

        self.administrador.user_permissions.add(
            *todas_permissoes_agenda
        )

        self.paciente = Paciente.objects.create(
            nome_completo="Paciente da Agenda",
            telefone="91977770000"
        )

        self.paciente2 = Paciente.objects.create(
            nome_completo="Outro Paciente",
            telefone="91977770001"
        )

        self.profissional = Profissional.objects.create(
            nome_completo="Dentista da Agenda",
            cro="CRO-API-001",
            especialidade="CLINICO_GERAL",
            telefone="91966660000",
            email="dentista.agenda@example.com",
            usuario=self.dentista
        )

        self.profissional2 = Profissional.objects.create(
            nome_completo="Outro Dentista",
            cro="CRO-API-002",
            especialidade="ORTODONTIA",
            telefone="91966660001",
            email="outro.dentista.agenda@example.com",
            usuario=self.outro_dentista
        )

        self.consulta = Consulta.objects.create(
            paciente=self.paciente,
            profissional=self.profissional,
            data=date(2026, 12, 15),
            horario_inicio=time(14, 0),
            horario_fim=time(15, 0),
            procedimento="Consulta de avaliação",
            status="AGENDADA"
        )

        self.consulta_outro_dentista = Consulta.objects.create(
            paciente=self.paciente2,
            profissional=self.profissional2,
            data=date(2026, 12, 15),
            horario_inicio=time(16, 0),
            horario_fim=time(17, 0),
            procedimento="Avaliação odontológica",
            status="AGENDADA"
        )

        self.client.force_authenticate(
            user=self.dentista
        )

        self.url = reverse(
            "consulta-detail",
            kwargs={"pk": self.consulta.pk}
        )

    def test_recepcionista_consulta_lista_reduzida_de_profissionais(self):
        self.client.force_authenticate(user=self.recepcionista)

        response = self.client.get(reverse("consulta-profissionais"))

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(response.data), 2)

        campos_esperados = {
            "id",
            "nome_completo",
            "cro",
            "especialidade",
            "especialidade_display",
            "ativo",
        }
        self.assertEqual(set(response.data[0].keys()), campos_esperados)

        permissao_cadastro = self.recepcionista.user_permissions.filter(
            content_type__app_label="profissionais",
            content_type__model="profissional",
            codename="view_profissional",
        ).exists()
        self.assertFalse(permissao_cadastro)

    def test_usuario_com_apenas_add_consulta_consulta_profissionais(self):
        usuario = Usuario.objects.create_user(
            email="agenda.add@example.com",
            password="TesteSeguro123!",
            tipo="AUXILIAR",
        )
        permissao = Permission.objects.get(
            content_type__app_label="agenda",
            content_type__model="consulta",
            codename="add_consulta",
        )
        usuario.user_permissions.add(permissao)
        self.client.force_authenticate(user=usuario)

        response = self.client.get(reverse("consulta-profissionais"))

        self.assertEqual(response.status_code, 200, response.data)

    def test_dentista_consulta_somente_proprio_profissional(self):
        self.client.force_authenticate(user=self.dentista)

        response = self.client.get(reverse("consulta-profissionais"))

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            [item["id"] for item in response.data],
            [self.profissional.id],
        )

    def test_superusuario_dentista_consulta_somente_proprio_profissional(self):
        self.autenticar_superusuario_dentista()

        response = self.client.get(reverse("consulta-profissionais"))

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            [item["id"] for item in response.data],
            [self.profissional.id],
        )

    def test_usuario_sem_permissao_nao_consulta_profissionais(self):
        usuario = Usuario.objects.create_user(
            email="sem.agenda@example.com",
            password="TesteSeguro123!",
            tipo="ADMIN",
        )
        self.client.force_authenticate(user=usuario)

        response = self.client.get(reverse("consulta-profissionais"))

        self.assertEqual(response.status_code, 403)

    def test_usuario_inativo_nao_consulta_profissionais(self):
        self.recepcionista.is_active = False
        self.recepcionista.save(update_fields=["is_active"])
        self.client.force_authenticate(user=self.recepcionista)

        response = self.client.get(reverse("consulta-profissionais"))

        self.assertEqual(response.status_code, 403)

    def test_rejeita_usuario_anonimo_na_lista_de_profissionais(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(reverse("consulta-profissionais"))

        self.assertEqual(response.status_code, 403)

    def test_criacao_registra_historico_e_responsavel(self):

        self.client.force_authenticate(user=self.recepcionista)

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse("consulta-list"),
                {
                    "paciente": self.paciente.id,
                    "profissional": self.profissional.id,
                    "data": "2026-12-20",
                    "horario_inicio": "10:00",
                    "horario_fim": "11:00",
                    "procedimento": "Avaliação inicial",
                },
                format="json",
            )

        self.assertEqual(response.status_code, 201, response.data)

        notificacao = Notificacao.objects.get(
            usuario=self.recepcionista,
            tipo=Notificacao.Tipo.AGENDAMENTO,
            referencia_tipo="Consulta",
            referencia_id=response.data["id"],
        )
        self.assertEqual(notificacao.titulo, "Novo agendamento")
        self.assertFalse(notificacao.lida)

        historico = HistoricoConsulta.objects.get(
            consulta_id=response.data["id"]
        )

        self.assertEqual(historico.usuario, self.recepcionista)
        self.assertEqual(historico.acao, "CRIACAO")
        self.assertEqual(historico.valores_anteriores, {})
        self.assertEqual(historico.valores_novos["status"], "AGENDADA")
        self.assertIn("procedimento", historico.campos_alterados)

    def test_alteracao_registra_campos_e_valores(self):

        response = self.client.patch(
            self.url,
            {"status": "CONFIRMADA"},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)

        historico = HistoricoConsulta.objects.get(
            consulta=self.consulta
        )

        self.assertEqual(historico.usuario, self.dentista)
        self.assertEqual(historico.acao, "ALTERACAO")
        self.assertEqual(historico.campos_alterados, ["status"])
        self.assertEqual(
            historico.valores_anteriores,
            {"status": "AGENDADA"}
        )
        self.assertEqual(
            historico.valores_novos,
            {"status": "CONFIRMADA"}
        )

    def test_cancelamento_registra_historico_e_responsavel(self):

        self.client.force_authenticate(user=self.recepcionista)

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.delete(
                self.url,
                {"motivo": "Solicitação do paciente."},
                format="json",
            )

        self.assertEqual(response.status_code, 200, response.data)

        notificacao = Notificacao.objects.get(
            usuario=self.recepcionista,
            tipo=Notificacao.Tipo.CANCELAMENTO,
            referencia_tipo="CancelamentoConsulta",
            referencia_id=response.data["cancelamento_id"],
        )
        self.assertEqual(notificacao.titulo, "Consulta cancelada")
        self.assertFalse(notificacao.lida)

        historico = HistoricoConsulta.objects.get(
            consulta=self.consulta
        )

        self.assertEqual(historico.usuario, self.recepcionista)
        self.assertEqual(historico.acao, "ALTERACAO")
        self.assertEqual(historico.campos_alterados, ["status"])
        self.assertEqual(
            historico.valores_anteriores,
            {"status": "AGENDADA"}
        )
        self.assertEqual(
            historico.valores_novos,
            {"status": "CANCELADA"}
        )

    def test_dentista_pode_atualizar_status(self):

        response = self.client.patch(
            self.url,
            {"status": "CONFIRMADA"},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        self.consulta.refresh_from_db()

        self.assertEqual(
            self.consulta.status,
            "CONFIRMADA"
        )

    def test_dentista_nao_pode_alterar_horario(self):

        response = self.client.patch(
            self.url,
            {"horario_inicio": "15:00"},
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_dentista_nao_pode_trocar_paciente(self):

        response = self.client.patch(
            self.url,
            {"paciente": self.paciente2.id},
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_dentista_nao_pode_trocar_profissional(self):

        response = self.client.patch(
            self.url,
            {"profissional": self.profissional2.id},
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_dentista_nao_pode_cancelar_consulta(self):

        response = self.client.patch(
            self.url,
            {"status": "CANCELADA"},
            format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_dentista_nao_pode_cancelar_consulta_por_delete(self):

        response = self.client.delete(
            self.url,
            {"motivo": "Tentativa de cancelamento."},
            format="json"
        )

        self.assertEqual(response.status_code, 403)

        self.consulta.refresh_from_db()
        self.assertEqual(self.consulta.status, "AGENDADA")

        self.assertFalse(
            CancelamentoConsulta.objects.filter(
                consulta=self.consulta
            ).exists()
        )

    def test_dentista_nao_acessa_consulta_de_outro_profissional(self):

        outra_url = reverse(
            "consulta-detail",
            kwargs={
                "pk": self.consulta_outro_dentista.pk
            }
        )

        response = self.client.get(outra_url)

        self.assertEqual(response.status_code, 404)

    def test_dentista_nao_pode_criar_consulta(self):

        response = self.client.post(
            reverse("consulta-list"),
            {
                "paciente": self.paciente.id,
                "profissional": self.profissional.id,
                "data": "2026-12-20",
                "horario_inicio": "10:00",
                "horario_fim": "11:00",
                "procedimento": "Avaliação"
            },
            format="json"
        )

        self.assertEqual(response.status_code, 403)

    def autenticar_superusuario_dentista(self):
        self.dentista.is_superuser = True
        self.dentista.save(update_fields=["is_superuser"])
        self.client.force_authenticate(user=self.dentista)

    def test_superusuario_dentista_lista_somente_proprias_consultas(self):
        self.autenticar_superusuario_dentista()

        response = self.client.get(reverse("consulta-list"))

        self.assertEqual(response.status_code, 200, response.data)

        resultados = (
            response.data.get("results", response.data)
            if isinstance(response.data, dict)
            else response.data
        )

        ids = {item["id"] for item in resultados}

        self.assertIn(self.consulta.pk, ids)
        self.assertNotIn(self.consulta_outro_dentista.pk, ids)

    def test_superusuario_dentista_nao_acessa_consulta_de_outro(self):
        self.autenticar_superusuario_dentista()

        outra_url = reverse(
            "consulta-detail",
            kwargs={"pk": self.consulta_outro_dentista.pk},
        )

        response = self.client.get(outra_url)

        self.assertEqual(response.status_code, 404)

    def test_superusuario_dentista_pode_atualizar_status_com_permissao(self):
        self.autenticar_superusuario_dentista()

        response = self.client.patch(
            self.url,
            {"status": "CONFIRMADA"},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)

        self.consulta.refresh_from_db()
        self.assertEqual(self.consulta.status, "CONFIRMADA")

    def test_superusuario_dentista_nao_pode_alterar_outros_campos(self):
        self.autenticar_superusuario_dentista()

        response = self.client.patch(
            self.url,
            {"horario_inicio": "15:00"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.consulta.refresh_from_db()
        self.assertEqual(self.consulta.horario_inicio, time(14, 0))

    def test_superusuario_dentista_nao_pode_criar_consulta(self):
        self.autenticar_superusuario_dentista()

        response = self.client.post(
            reverse("consulta-list"),
            {
                "paciente": self.paciente.id,
                "profissional": self.profissional.id,
                "data": "2026-12-20",
                "horario_inicio": "10:00",
                "horario_fim": "11:00",
                "procedimento": "Avaliação",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_superusuario_dentista_nao_pode_cancelar_consulta(self):
        self.autenticar_superusuario_dentista()

        response = self.client.delete(
            self.url,
            {"motivo": "Tentativa de cancelamento."},
            format="json",
        )

        self.assertEqual(response.status_code, 403)

        self.consulta.refresh_from_db()
        self.assertEqual(self.consulta.status, "AGENDADA")

        self.assertFalse(
            CancelamentoConsulta.objects.filter(
                consulta=self.consulta
            ).exists()
        )

    def test_superusuario_admin_mantem_acesso_global_a_agenda(self):
        self.administrador.is_superuser = True
        self.administrador.save(update_fields=["is_superuser"])
        self.client.force_authenticate(user=self.administrador)

        response = self.client.get(reverse("consulta-list"))

        self.assertEqual(response.status_code, 200, response.data)

        resultados = (
            response.data.get("results", response.data)
            if isinstance(response.data, dict)
            else response.data
        )

        ids = {item["id"] for item in resultados}

        self.assertIn(self.consulta.pk, ids)
        self.assertIn(self.consulta_outro_dentista.pk, ids)

    def test_recepcionista_pode_cancelar_consulta(self):

        self.client.force_authenticate(
            user=self.recepcionista
        )

        response = self.client.delete(
            self.url,
            {"motivo": "Cancelamento solicitado pelo paciente."},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        self.consulta.refresh_from_db()

        self.assertEqual(self.consulta.status, "CANCELADA")

        cancelamento = CancelamentoConsulta.objects.get(
            consulta=self.consulta
        )
        self.assertEqual(cancelamento.responsavel, self.recepcionista)
        self.assertEqual(
            cancelamento.motivo,
            "Cancelamento solicitado pelo paciente."
        )

    def test_administrador_pode_cancelar_consulta(self):

        self.client.force_authenticate(
            user=self.administrador
        )

        response = self.client.delete(
            self.url,
            {"motivo": "Cancelamento administrativo."},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        self.consulta.refresh_from_db()

        self.assertEqual(self.consulta.status, "CANCELADA")

        cancelamento = CancelamentoConsulta.objects.get(
            consulta=self.consulta
        )
        self.assertEqual(cancelamento.responsavel, self.administrador)
        self.assertEqual(
            cancelamento.motivo,
            "Cancelamento administrativo."
        )

    def test_nao_pode_cancelar_sem_motivo(self):

        self.client.force_authenticate(user=self.recepcionista)

        response = self.client.delete(self.url, {}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertFalse(
            CancelamentoConsulta.objects.filter(
                consulta=self.consulta
            ).exists()
        )

        self.consulta.refresh_from_db()
        self.assertEqual(self.consulta.status, "AGENDADA")

    def test_nao_pode_cancelar_consulta_concluida(self):

        self.consulta.status = "CONCLUIDA"
        self.consulta.save()

        self.client.force_authenticate(
            user=self.recepcionista
        )

        response = self.client.delete(self.url)

        self.assertEqual(response.status_code, 400)

        self.consulta.refresh_from_db()

        self.assertEqual(
            self.consulta.status,
            "CONCLUIDA"
        )

    def test_nao_pode_cancelar_consulta_ja_cancelada(self):

        self.consulta.status = "CANCELADA"
        self.consulta.save()

        self.client.force_authenticate(
            user=self.recepcionista
        )

        response = self.client.delete(self.url)

        self.assertEqual(response.status_code, 400)

    def test_nao_pode_cancelar_consulta_com_falta_registrada(self):

        self.consulta.status = "FALTOU"
        self.consulta.save()

        self.client.force_authenticate(
            user=self.recepcionista
        )

        response = self.client.delete(self.url)

        self.assertEqual(response.status_code, 400)


class AgendaPermissoesIndividuaisExtrasTests(APITestCase):

    def criar_usuario(self, email, tipo="RECEP", permissao=None):
        usuario = Usuario.objects.create_user(
            email=email,
            password="TesteSeguro123!",
            tipo=tipo,
        )

        if permissao:
            usuario.user_permissions.add(
                Permission.objects.get(
                    content_type__app_label="agenda",
                    content_type__model="consulta",
                    codename=permissao,
                )
            )

        return usuario

    def test_admin_sem_permissao_nao_acessa_agenda(self):
        usuario = self.criar_usuario(
            "admin.sem.permissao@example.com",
            tipo="ADMIN",
        )

        self.client.force_authenticate(user=usuario)

        response = self.client.get(reverse("consulta-list"))

        self.assertEqual(response.status_code, 403)

    def test_recepcionista_sem_permissao_nao_acessa_agenda(self):
        usuario = self.criar_usuario(
            "recepcao.sem.permissao@example.com",
        )

        self.client.force_authenticate(user=usuario)

        response = self.client.get(reverse("consulta-list"))

        self.assertEqual(response.status_code, 403)

    def test_permissao_de_grupo_nao_concede_acesso(self):
        from django.contrib.auth.models import Group

        usuario = self.criar_usuario(
            "recepcao.grupo@example.com",
        )

        permissao = Permission.objects.get(
            content_type__app_label="agenda",
            content_type__model="consulta",
            codename="view_consulta",
        )

        grupo = Group.objects.create(name="Grupo com acesso à Agenda")
        grupo.permissions.add(permissao)
        usuario.groups.add(grupo)

        self.client.force_authenticate(user=usuario)

        response = self.client.get(reverse("consulta-list"))

        self.assertEqual(response.status_code, 403)

    def test_usuario_inativo_nao_acessa_agenda(self):
        usuario = self.criar_usuario(
            "recepcao.inativo@example.com",
            permissao="view_consulta",
        )

        usuario.is_active = False
        usuario.save(update_fields=["is_active"])

        self.client.force_authenticate(user=usuario)

        response = self.client.get(reverse("consulta-list"))

        self.assertEqual(response.status_code, 403)


class AgendaProfissionalInativoTests(AgendaPermissionTests):

    def desativar_profissional(self):
        self.profissional.ativo = False
        self.profissional.save(update_fields=["ativo"])

    def test_dentista_com_profissional_inativo_nao_pode_listar_consultas(self):
        self.desativar_profissional()

        response = self.client.get(reverse("consulta-list"))

        self.assertEqual(response.status_code, 403)

    def test_dentista_com_profissional_inativo_nao_pode_acessar_consulta(self):
        self.desativar_profissional()

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

    def test_dentista_com_profissional_inativo_nao_pode_alterar_consulta(self):
        self.desativar_profissional()

        response = self.client.patch(
            self.url,
            {"status": "CONFIRMADA"},
            format="json",
        )

        self.assertEqual(response.status_code, 403)

        self.consulta.refresh_from_db()
        self.assertEqual(self.consulta.status, "AGENDADA")

    def test_dentista_com_profissional_inativo_nao_pode_cancelar_consulta(self):
        self.desativar_profissional()

        response = self.client.delete(
            self.url,
            {"motivo": "Teste de bloqueio."},
            format="json",
        )

        self.assertEqual(response.status_code, 403)

        self.consulta.refresh_from_db()
        self.assertEqual(self.consulta.status, "AGENDADA")

        self.assertFalse(
            CancelamentoConsulta.objects.filter(
                consulta=self.consulta
            ).exists()
        )
