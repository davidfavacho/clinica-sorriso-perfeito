
from datetime import time
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.contrib.auth.models import Permission
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.agenda.models import Consulta
from apps.financeiro.models import ContaReceber, Pagamento
from apps.pacientes.models import Paciente
from apps.profissionais.models import Profissional
from apps.usuarios.models import Usuario


class DashboardPrincipalTests(APITestCase):

    url = "/api/dashboard/"

    def criar_usuario(
        self,
        email,
        tipo="AUXILIAR",
        ativo=True,
    ):
        return Usuario.objects.create_user(
            email=email,
            password="Teste123!",
            tipo=tipo,
            is_active=ativo,
        )

    def conceder_permissao(
        self,
        usuario,
        app,
        modelo,
        operacao="view",
    ):
        permissao = Permission.objects.get(
            content_type__app_label=app,
            content_type__model=modelo,
            codename=f"{operacao}_{modelo}",
        )
        usuario.user_permissions.add(permissao)

    def criar_dentista(self, identificador):
        usuario = self.criar_usuario(
            f"dentista{identificador}@dashboard.test",
            tipo="DENTISTA",
        )

        profissional = Profissional.objects.create(
            usuario=usuario,
            nome_completo=f"Dentista {identificador}",
            cro=f"CRO-DASH-{identificador}",
            telefone=f"9199999000{identificador}",
            email=f"profissional{identificador}@dashboard.test",
            ativo=True,
        )

        return usuario, profissional

    def criar_paciente(self, identificador):
        return Paciente.objects.create(
            nome_completo=f"Paciente Dashboard {identificador}",
            telefone=f"918888800{identificador:02d}",
            ativo=True,
        )

    def criar_consulta(
        self,
        paciente,
        profissional,
        horario,
        status="AGENDADA",
    ):
        hoje = timezone.now().astimezone(
            ZoneInfo("America/Sao_Paulo")
        ).date()

        return Consulta.objects.create(
            paciente=paciente,
            profissional=profissional,
            data=hoje,
            horario_inicio=horario,
            horario_fim=time(
                horario.hour + 1,
                horario.minute,
            ),
            procedimento="Consulta de teste do dashboard",
            status=status,
        )

    def test_usuario_nao_autenticado_nao_acessa_dashboard(self):
        resposta = self.client.get(self.url)

        self.assertIn(resposta.status_code, (401, 403))

    def test_usuario_inativo_nao_acessa_dashboard(self):
        usuario = self.criar_usuario(
            "inativo@dashboard.test",
            ativo=False,
        )
        self.client.force_authenticate(user=usuario)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 403)
        self.assertEqual(
            resposta.data["detail"],
            "Usuário inativo.",
        )

    def test_usuario_sem_permissoes_nao_recebe_dados_restritos(self):
        usuario = self.criar_usuario(
            "sem.permissao@dashboard.test"
        )
        self.client.force_authenticate(user=usuario)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 200)

        self.assertFalse(resposta.data["pacientes"]["acesso"])
        self.assertIsNone(resposta.data["pacientes"]["total"])

        self.assertFalse(resposta.data["profissionais"]["acesso"])
        self.assertIsNone(resposta.data["profissionais"]["ativos"])

        self.assertFalse(resposta.data["agenda"]["acesso"])
        self.assertIsNone(resposta.data["agenda"]["consultas"])
        self.assertIsNone(resposta.data["agenda"]["resumo"])

        self.assertFalse(resposta.data["financeiro"]["acesso"])
        self.assertIsNone(
            resposta.data["financeiro"]["pagamentos_liquidos"]
        )
        self.assertIsNone(
            resposta.data["financeiro"]["quantidade_registros"]
        )

    def test_dentista_visualiza_somente_sua_agenda_e_resumo_correto(self):
        dentista, profissional = self.criar_dentista(1)
        outro_usuario, outro_profissional = self.criar_dentista(2)

        self.conceder_permissao(
            dentista, "agenda", "consulta"
        )
        self.conceder_permissao(
            dentista, "pacientes", "paciente"
        )

        status_horarios = [
            ("AGENDADA", time(8, 0)),
            ("CONFIRMADA", time(9, 0)),
            ("EM_ANDAMENTO", time(10, 0)),
            ("CONCLUIDA", time(11, 0)),
            ("CANCELADA", time(12, 0)),
            ("FALTOU", time(13, 0)),
        ]

        pacientes_proprios = []

        for indice, (status, horario) in enumerate(
            status_horarios,
            start=1,
        ):
            paciente = self.criar_paciente(indice)
            pacientes_proprios.append(paciente)

            self.criar_consulta(
                paciente,
                profissional,
                horario,
                status,
            )

        paciente_outro = self.criar_paciente(20)

        self.criar_consulta(
            paciente_outro,
            outro_profissional,
            time(14, 0),
            "CONCLUIDA",
        )

        self.client.force_authenticate(user=dentista)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 200)

        agenda = resposta.data["agenda"]

        self.assertTrue(agenda["acesso"])
        self.assertEqual(agenda["total_hoje"], 6)
        self.assertEqual(len(agenda["consultas"]), 6)

        resumo = agenda["resumo"]

        self.assertEqual(resumo["realizadas"], 1)
        self.assertEqual(resumo["pendentes"], 3)
        self.assertEqual(resumo["canceladas"], 1)
        self.assertEqual(resumo["faltas"], 1)

        ids_profissionais = {
            consulta["profissional"]
            for consulta in agenda["consultas"]
        }

        self.assertEqual(
            ids_profissionais,
            {profissional.nome_completo},
        )

        self.assertTrue(resposta.data["pacientes"]["acesso"])
        self.assertEqual(
            resposta.data["pacientes"]["total"],
            6,
        )

    def test_financeiro_desconta_estorno_parcial_do_total(self):
        admin = self.criar_usuario(
            "admin.financeiro@dashboard.test",
            tipo="ADMIN",
        )

        self.conceder_permissao(
            admin,
            "financeiro",
            "pagamento",
        )

        paciente = self.criar_paciente(30)

        conta = ContaReceber.objects.create(
            paciente=paciente,
            descricao="Cobrança para teste do dashboard",
            valor_original=Decimal("200.00"),
            data_vencimento=timezone.localdate(),
        )

        pagamento = Pagamento.objects.create(
            conta=conta,
            valor=Decimal("100.00"),
            forma_pagamento="PIX",
            registrado_por=admin,
        )

        from apps.financeiro.services import (
            registrar_estorno_pagamento,
        )

        estorno = registrar_estorno_pagamento(
            pagamento_id=pagamento.pk,
            valor=Decimal("25.00"),
            motivo="Estorno parcial para teste do dashboard",
            usuario=admin,
        )

        self.assertEqual(estorno.valor, Decimal("25.00"))

        self.client.force_authenticate(user=admin)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 200)

        financeiro = resposta.data["financeiro"]

        self.assertTrue(financeiro["acesso"])
        self.assertEqual(
            Decimal(financeiro["pagamentos_liquidos"]),
            Decimal("75.00"),
        )
        self.assertEqual(
            financeiro["quantidade_registros"],
            1,
        )

    def test_superusuario_tem_acesso_aos_indicadores(self):
        superusuario = Usuario.objects.create_superuser(
            email="super.dashboard@test.com",
            password="Teste123!",
            tipo="ADMIN",
        )

        self.client.force_authenticate(user=superusuario)

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 200)

        self.assertTrue(resposta.data["pacientes"]["acesso"])
        self.assertTrue(resposta.data["profissionais"]["acesso"])
        self.assertTrue(resposta.data["agenda"]["acesso"])
        self.assertTrue(resposta.data["financeiro"]["acesso"])

        self.assertEqual(
            resposta.data["financeiro"]["quantidade_registros"],
            0,
        )
        self.assertEqual(
            Decimal(resposta.data["financeiro"]["pagamentos_liquidos"]),
            Decimal("0.00"),
        )
