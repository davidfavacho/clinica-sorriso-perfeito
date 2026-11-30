

from decimal import Decimal
from datetime import date, timedelta
from unittest.mock import patch
from django.test import TestCase
from rest_framework.test import APIClient

from apps.usuarios.models import Usuario
from apps.pacientes.models import Paciente
from apps.financeiro.models import (
    Procedimento,
    ContaReceber,
    Pagamento,
    Parcela,
    AlocacaoPagamento,
    EstornoPagamento,
    CancelamentoConta,
    HistoricoFinanceiro,
)


class FinanceiroAPITests(TestCase):

    def setUp(self):

        self.admin = Usuario.objects.create_user(
            email="admin_api@teste.com",
            password="teste123",
            tipo="ADMIN",
        )

        self.recepcionista = Usuario.objects.create_user(
            email="recepcao_api@teste.com",
            password="teste123",
            tipo="RECEP",
        )

        self.dentista = Usuario.objects.create_user(
            email="dentista_api@teste.com",
            password="teste123",
            tipo="DENTISTA",
        )

        self.auxiliar = Usuario.objects.create_user(
            email="auxiliar_api@teste.com",
            password="teste123",
            tipo="AUXILIAR",
        )

        self.paciente = Paciente.objects.create(
            nome_completo="Paciente de Teste",
            telefone="91999999999",
        )

        self.procedimento = Procedimento.objects.create(
            nome="Limpeza dentária",
            descricao="Profilaxia odontológica",
            valor=Decimal("150.00"),
        )

        self.conta = ContaReceber.objects.create(
            paciente=self.paciente,
            descricao="Limpeza dentária",
            valor_original=Decimal("300.00"),
            data_vencimento=date.today() + timedelta(days=10),
        )

        self.client = APIClient()

    def autenticar(self, usuario):
        self.client.force_authenticate(user=usuario)

    def test_admin_acessa_financeiro(self):

        self.autenticar(self.admin)

        resposta = self.client.get("/api/contas-receber/")

        self.assertEqual(resposta.status_code, 200)

    def test_recepcionista_acessa_financeiro(self):

        self.autenticar(self.recepcionista)

        resposta = self.client.get("/api/contas-receber/")

        self.assertEqual(resposta.status_code, 200)

    def test_dentista_nao_acessa_financeiro(self):

        self.autenticar(self.dentista)

        resposta = self.client.get("/api/contas-receber/")

        self.assertEqual(resposta.status_code, 403)

    def test_auxiliar_nao_acessa_financeiro(self):

        self.autenticar(self.auxiliar)

        resposta = self.client.get("/api/contas-receber/")

        self.assertEqual(resposta.status_code, 403)

    def test_usuario_nao_autenticado_nao_acessa_financeiro(self):

        resposta = self.client.get("/api/contas-receber/")

        self.assertEqual(resposta.status_code, 403)

    def test_recepcionista_apenas_consulta_procedimentos(self):

        self.autenticar(self.recepcionista)

        resposta = self.client.get("/api/procedimentos/")

        self.assertEqual(resposta.status_code, 200)

        resposta = self.client.post(
            "/api/procedimentos/",
            {
                "nome": "Restauração",
                "descricao": "Restauração dentária",
                "valor": "200.00",
            },
        )

        self.assertEqual(resposta.status_code, 403)

    def test_admin_cadastra_procedimento(self):

        self.autenticar(self.admin)

        resposta = self.client.post(
            "/api/procedimentos/",
            {
                "nome": "Restauração",
                "descricao": "Restauração dentária",
                "valor": "200.00",
                "duracao_minutos": 40,
            },
        )

        self.assertEqual(resposta.status_code, 201)

    def test_recepcionista_registra_conta_com_historico(self):

        self.autenticar(self.recepcionista)

        resposta = self.client.post(
            "/api/contas-receber/",
            {
                "paciente": self.paciente.id,
                "descricao": "Tratamento odontológico",
                "valor_original": "500.00",
                "desconto": "50.00",
                "data_vencimento": str(
                    date.today() + timedelta(days=15)
                ),
            },
        )

        self.assertEqual(resposta.status_code, 201)

        conta = ContaReceber.objects.get(
            descricao="Tratamento odontológico"
        )

        historicos = HistoricoFinanceiro.objects.filter(
            conta=conta,
            tipo_evento=HistoricoFinanceiro.TipoEvento.CONTA_CRIADA,
        )

        self.assertEqual(historicos.count(), 1)

        historico = historicos.first()

        self.assertEqual(historico.usuario, self.recepcionista)
        self.assertEqual(historico.dados["conta_id"], conta.id)
        self.assertEqual(historico.dados["paciente_id"], self.paciente.id)
        self.assertEqual(historico.dados["valor_original"], "500.00")
        self.assertEqual(historico.dados["desconto"], "50.00")
        self.assertEqual(historico.dados["valor_liquido"], "450.00")

    def test_falha_no_historico_reverte_criacao_conta(self):

        self.autenticar(self.recepcionista)

        quantidade_contas = ContaReceber.objects.count()

        with patch(
            "apps.financeiro.serializers.HistoricoFinanceiro.objects.create",
            side_effect=RuntimeError("Falha simulada no histórico"),
        ):
            with self.assertRaises(RuntimeError):
                self.client.post(
                    "/api/contas-receber/",
                    {
                        "paciente": self.paciente.id,
                        "descricao": "Conta para teste de rollback",
                        "valor_original": "500.00",
                        "desconto": "0.00",
                        "data_vencimento": str(
                            date.today() + timedelta(days=15)
                        ),
                    },
                )

        self.assertEqual(
            ContaReceber.objects.count(),
            quantidade_contas,
        )

        self.assertFalse(
            ContaReceber.objects.filter(
                descricao="Conta para teste de rollback"
            ).exists()
        )

    def test_recepcionista_registra_pagamento(self):

        self.autenticar(self.recepcionista)

        resposta = self.client.post(
            "/api/pagamentos/",
            {
                "conta": self.conta.id,
                "valor": "100.00",
                "forma_pagamento": "PIX",
                "data_pagamento": str(date.today()),
            },
        )

        self.assertEqual(resposta.status_code, 201)

        pagamento = Pagamento.objects.get()

        self.assertEqual(
            pagamento.registrado_por,
            self.recepcionista,
        )

        historicos = HistoricoFinanceiro.objects.filter(
            conta=self.conta,
            tipo_evento=(
                HistoricoFinanceiro.TipoEvento.PAGAMENTO_REGISTRADO
            ),
        )

        self.assertEqual(historicos.count(), 1)

        historico = historicos.first()

        self.assertEqual(
            historico.usuario,
            self.recepcionista,
        )

        self.assertEqual(
            historico.dados["pagamento_id"],
            pagamento.id,
        )

        self.assertEqual(
            historico.dados["valor"],
            "100.00",
        )

        self.assertEqual(
            historico.dados["forma_pagamento"],
            "PIX",
        )

    def test_falha_no_historico_reverte_criacao_pagamento(self):

        self.autenticar(self.recepcionista)

        with patch(
            "apps.financeiro.serializers.HistoricoFinanceiro.objects.create",
            side_effect=RuntimeError("Falha simulada no histórico"),
        ):

            with self.assertRaises(RuntimeError):
                self.client.post(
                    "/api/pagamentos/",
                    {
                        "conta": self.conta.id,
                        "valor": "100.00",
                        "forma_pagamento": "PIX",
                        "data_pagamento": str(date.today()),
                    },
                )

        self.assertEqual(
            Pagamento.objects.count(),
            0,
        )

        self.assertEqual(
            HistoricoFinanceiro.objects.filter(
                conta=self.conta,
                tipo_evento=(
                    HistoricoFinanceiro.TipoEvento.PAGAMENTO_REGISTRADO
                ),
            ).count(),
            0,
        )

    def test_recepcionista_nao_pode_alterar_pagamento(self):

        pagamento = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("100.00"),
            forma_pagamento="PIX",
            registrado_por=self.admin,
        )

        self.autenticar(self.recepcionista)

        resposta = self.client.patch(
            f"/api/pagamentos/{pagamento.id}/",
            {"valor": "150.00"},
        )

        self.assertEqual(resposta.status_code, 405)

    def test_recepcionista_nao_pode_excluir_pagamento(self):

        pagamento = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("100.00"),
            forma_pagamento="PIX",
            registrado_por=self.admin,
        )

        self.autenticar(self.recepcionista)

        resposta = self.client.delete(
            f"/api/pagamentos/{pagamento.id}/"
        )

        self.assertEqual(resposta.status_code, 405)

    def test_recepcionista_cadastra_parcela(self):

        self.autenticar(self.recepcionista)

        resposta = self.client.post(
            "/api/parcelas/",
            {
                "conta": self.conta.id,
                "numero": 1,
                "valor": "150.00",
                "data_vencimento": str(date.today() + timedelta(days=10)),
            },
        )

        self.assertEqual(resposta.status_code, 201)

    def test_recepcionista_registra_parcela_com_historico(self):

        self.autenticar(self.recepcionista)

        resposta = self.client.post(
            "/api/parcelas/",
            {
                "conta": self.conta.id,
                "numero": 1,
                "valor": "150.00",
                "data_vencimento": str(
                    date.today() + timedelta(days=10)
                ),
            },
        )

        self.assertEqual(resposta.status_code, 201)

        parcela = Parcela.objects.get(
            conta=self.conta,
            numero=1,
        )

        historicos = HistoricoFinanceiro.objects.filter(
            conta=self.conta,
            tipo_evento=HistoricoFinanceiro.TipoEvento.PARCELA_CRIADA,
        )

        self.assertEqual(historicos.count(), 1)

        historico = historicos.first()

        self.assertEqual(historico.usuario, self.recepcionista)
        self.assertEqual(historico.dados["parcela_id"], parcela.id)
        self.assertEqual(historico.dados["conta_id"], self.conta.id)
        self.assertEqual(historico.dados["numero"], 1)
        self.assertEqual(historico.dados["valor"], "150.00")

    def test_falha_no_historico_reverte_criacao_parcela(self):

        self.autenticar(self.recepcionista)

        quantidade_parcelas = Parcela.objects.count()

        with patch(
            "apps.financeiro.serializers.HistoricoFinanceiro.objects.create",
            side_effect=RuntimeError("Falha simulada no histórico"),
        ):
            with self.assertRaises(RuntimeError):
                self.client.post(
                    "/api/parcelas/",
                    {
                        "conta": self.conta.id,
                        "numero": 1,
                        "valor": "150.00",
                        "data_vencimento": str(
                            date.today() + timedelta(days=10)
                        ),
                    },
                )

        self.assertEqual(
            Parcela.objects.count(),
            quantidade_parcelas,
        )

        self.assertFalse(
            Parcela.objects.filter(
                conta=self.conta,
                numero=1,
            ).exists()
        )

    def test_recepcionista_consulta_parcelas(self):

        Parcela.objects.create(
            conta=self.conta,
            numero=1,
            valor=Decimal("150.00"),
            data_vencimento=date.today() + timedelta(days=10),
        )

        self.autenticar(self.recepcionista)

        resposta = self.client.get("/api/parcelas/")

        self.assertEqual(resposta.status_code, 200)

    def test_recepcionista_nao_exclui_parcela(self):

        parcela = Parcela.objects.create(
            conta=self.conta,
            numero=1,
            valor=Decimal("150.00"),
            data_vencimento=date.today() + timedelta(days=10),
        )

        self.autenticar(self.recepcionista)

        resposta = self.client.delete(
            f"/api/parcelas/{parcela.id}/"
        )

        self.assertEqual(resposta.status_code, 405)

    def test_recepcionista_aloca_pagamento_em_parcela(self):

        pagamento = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("150.00"),
            forma_pagamento="PIX",
            registrado_por=self.recepcionista,
        )

        parcela = Parcela.objects.create(
            conta=self.conta,
            numero=1,
            valor=Decimal("150.00"),
            data_vencimento=date.today() + timedelta(days=10),
        )

        self.autenticar(self.recepcionista)

        resposta = self.client.post(
            "/api/alocacoes-pagamento/",
            {
                "pagamento": pagamento.id,
                "parcela": parcela.id,
                "valor": "150.00",
            },
        )

        self.assertEqual(resposta.status_code, 201)

        parcela.refresh_from_db()

        self.assertEqual(parcela.status, "PAGA")
        self.assertEqual(parcela.saldo_devedor, Decimal("0.00"))

    def test_recepcionista_registra_alocacao_com_historico(self):

        pagamento = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("150.00"),
            forma_pagamento="PIX",
            registrado_por=self.recepcionista,
        )

        parcela = Parcela.objects.create(
            conta=self.conta,
            numero=1,
            valor=Decimal("150.00"),
            data_vencimento=date.today() + timedelta(days=10),
        )

        self.autenticar(self.recepcionista)

        resposta = self.client.post(
            "/api/alocacoes-pagamento/",
            {
                "pagamento": pagamento.id,
                "parcela": parcela.id,
                "valor": "150.00",
            },
        )

        self.assertEqual(resposta.status_code, 201)

        alocacao = AlocacaoPagamento.objects.get(
            pagamento=pagamento,
            parcela=parcela,
        )

        historicos = HistoricoFinanceiro.objects.filter(
            conta=self.conta,
            tipo_evento=HistoricoFinanceiro.TipoEvento.ALOCACAO_REALIZADA,
        )

        self.assertEqual(historicos.count(), 1)

        historico = historicos.first()

        self.assertEqual(historico.usuario, self.recepcionista)
        self.assertEqual(historico.dados["alocacao_id"], alocacao.id)
        self.assertEqual(historico.dados["pagamento_id"], pagamento.id)
        self.assertEqual(historico.dados["parcela_id"], parcela.id)
        self.assertEqual(historico.dados["conta_id"], self.conta.id)
        self.assertEqual(historico.dados["valor"], "150.00")

        parcela.refresh_from_db()
        self.assertEqual(parcela.status, "PAGA")

    def test_falha_no_historico_reverte_criacao_alocacao(self):

        pagamento = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("150.00"),
            forma_pagamento="PIX",
            registrado_por=self.recepcionista,
        )

        parcela = Parcela.objects.create(
            conta=self.conta,
            numero=1,
            valor=Decimal("150.00"),
            data_vencimento=date.today() + timedelta(days=10),
        )

        quantidade_alocacoes = AlocacaoPagamento.objects.count()

        self.autenticar(self.recepcionista)

        with patch(
            "apps.financeiro.serializers.HistoricoFinanceiro.objects.create",
            side_effect=RuntimeError("Falha simulada no histórico"),
        ):
            with self.assertRaises(RuntimeError):
                self.client.post(
                    "/api/alocacoes-pagamento/",
                    {
                        "pagamento": pagamento.id,
                        "parcela": parcela.id,
                        "valor": "150.00",
                    },
                )

        self.assertEqual(
            AlocacaoPagamento.objects.count(),
            quantidade_alocacoes,
        )

        self.assertFalse(
            AlocacaoPagamento.objects.filter(
                pagamento=pagamento,
                parcela=parcela,
            ).exists()
        )

        parcela.refresh_from_db()
        self.assertEqual(parcela.status, "PENDENTE")

        self.assertFalse(
            HistoricoFinanceiro.objects.filter(
                conta=self.conta,
                tipo_evento=HistoricoFinanceiro.TipoEvento.ALOCACAO_REALIZADA,
            ).exists()
        )

    def test_nao_permite_alocacao_acima_do_pagamento(self):

        pagamento = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("100.00"),
            forma_pagamento="PIX",
            registrado_por=self.recepcionista,
        )

        parcela = Parcela.objects.create(
            conta=self.conta,
            numero=1,
            valor=Decimal("150.00"),
            data_vencimento=date.today() + timedelta(days=10),
        )

        self.autenticar(self.recepcionista)

        resposta = self.client.post(
            "/api/alocacoes-pagamento/",
            {
                "pagamento": pagamento.id,
                "parcela": parcela.id,
                "valor": "120.00",
            },
        )

        self.assertEqual(resposta.status_code, 400)

    def test_permite_pagamento_parcial_de_parcela(self):

        pagamento = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("50.00"),
            forma_pagamento="PIX",
            registrado_por=self.recepcionista,
        )

        parcela = Parcela.objects.create(
            conta=self.conta,
            numero=1,
            valor=Decimal("150.00"),
            data_vencimento=date.today() + timedelta(days=10),
        )

        self.autenticar(self.recepcionista)

        resposta = self.client.post(
            "/api/alocacoes-pagamento/",
            {
                "pagamento": pagamento.id,
                "parcela": parcela.id,
                "valor": "50.00",
            },
        )

        self.assertEqual(resposta.status_code, 201)

        parcela.refresh_from_db()

        self.assertEqual(parcela.status, "PARCIAL")
        self.assertEqual(
            parcela.saldo_devedor,
            Decimal("100.00"),
        )

    def test_impede_alocacao_acima_do_saldo_da_parcela(self):

        pagamento = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("200.00"),
            forma_pagamento="PIX",
            registrado_por=self.recepcionista,
        )

        parcela = Parcela.objects.create(
            conta=self.conta,
            numero=1,
            valor=Decimal("100.00"),
            data_vencimento=date.today() + timedelta(days=10),
        )

        self.autenticar(self.recepcionista)

        resposta = self.client.post(
            "/api/alocacoes-pagamento/",
            {
                "pagamento": pagamento.id,
                "parcela": parcela.id,
                "valor": "120.00",
            },
        )

        self.assertEqual(resposta.status_code, 400)

    def test_impede_alocacao_em_parcela_de_outra_conta(self):

        outra_conta = ContaReceber.objects.create(
            paciente=self.paciente,
            descricao="Tratamento odontológico",
            valor_original=Decimal("200.00"),
            data_vencimento=date.today() + timedelta(days=15),
        )

        pagamento = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("100.00"),
            forma_pagamento="PIX",
            registrado_por=self.recepcionista,
        )

        parcela = Parcela.objects.create(
            conta=outra_conta,
            numero=1,
            valor=Decimal("100.00"),
            data_vencimento=date.today() + timedelta(days=15),
        )

        self.autenticar(self.recepcionista)

        resposta = self.client.post(
            "/api/alocacoes-pagamento/",
            {
                "pagamento": pagamento.id,
                "parcela": parcela.id,
                "valor": "50.00",
            },
        )

        self.assertEqual(resposta.status_code, 400)

    def test_impede_alocacao_acumulada_acima_do_pagamento(self):

        pagamento = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("100.00"),
            forma_pagamento="PIX",
            registrado_por=self.recepcionista,
        )

        parcela1 = Parcela.objects.create(
            conta=self.conta,
            numero=1,
            valor=Decimal("100.00"),
            data_vencimento=date.today() + timedelta(days=10),
        )

        parcela2 = Parcela.objects.create(
            conta=self.conta,
            numero=2,
            valor=Decimal("100.00"),
            data_vencimento=date.today() + timedelta(days=20),
        )

        AlocacaoPagamento.objects.create(
            pagamento=pagamento,
            parcela=parcela1,
            valor=Decimal("70.00"),
        )

        self.autenticar(self.recepcionista)

        resposta = self.client.post(
            "/api/alocacoes-pagamento/",
            {
                "pagamento": pagamento.id,
                "parcela": parcela2.id,
                "valor": "50.00",
            },
        )

        self.assertEqual(resposta.status_code, 400)

    def test_pagamento_atualiza_status_da_conta(self):

        self.autenticar(self.recepcionista)

        resposta = self.client.post(
            "/api/pagamentos/",
            {
                "conta": self.conta.id,
                "valor": "100.00",
                "forma_pagamento": "PIX",
                "data_pagamento": str(date.today()),
            },
        )

        self.assertEqual(resposta.status_code, 201)

        self.conta.refresh_from_db()

        self.assertEqual(self.conta.status, "PARCIAL")

        resposta = self.client.post(
            "/api/pagamentos/",
            {
                "conta": self.conta.id,
                "valor": "200.00",
                "forma_pagamento": "DINHEIRO",
                "data_pagamento": str(date.today()),
            },
        )

        self.assertEqual(resposta.status_code, 201)

        self.conta.refresh_from_db()

        self.assertEqual(self.conta.status, "PAGO")


    def test_recepcionista_realiza_estorno_parcial(self):

        pagamento = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("100.00"),
            forma_pagamento="PIX",
            registrado_por=self.recepcionista,
        )

        self.autenticar(self.recepcionista)

        resposta = self.client.post(
            f"/api/pagamentos/{pagamento.id}/estornar/",
            {
                "valor": "40.00",
                "motivo": "Devolução parcial ao paciente",
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 201)

        estorno = EstornoPagamento.objects.get()

        self.assertEqual(estorno.valor, Decimal("40.00"))
        self.assertEqual(
            estorno.registrado_por,
            self.recepcionista,
        )

    def test_recepcionista_cancela_conta_apos_estorno_integral(self):

        pagamento = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("100.00"),
            forma_pagamento="PIX",
            registrado_por=self.recepcionista,
        )

        self.autenticar(self.recepcionista)

        resposta_estorno = self.client.post(
            f"/api/pagamentos/{pagamento.id}/estornar/",
            {
                "valor": "100.00",
                "motivo": "Devolução integral",
            },
            format="json",
        )

        self.assertEqual(resposta_estorno.status_code, 201)

        resposta_cancelamento = self.client.post(
            f"/api/contas-receber/{self.conta.id}/cancelar/",
            {
                "motivo": "Tratamento cancelado pelo paciente",
            },
            format="json",
        )

        self.assertEqual(resposta_cancelamento.status_code, 201)

        self.conta.refresh_from_db()

        self.assertEqual(self.conta.status, "CANCELADO")

        cancelamento = CancelamentoConta.objects.get()

        self.assertEqual(
            cancelamento.cancelado_por,
            self.recepcionista,
        )

    def test_api_impede_cancelamento_com_pagamento_liquido(self):

        Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("100.00"),
            forma_pagamento="PIX",
            registrado_por=self.recepcionista,
        )

        self.autenticar(self.recepcionista)

        resposta = self.client.post(
            f"/api/contas-receber/{self.conta.id}/cancelar/",
            {
                "motivo": "Cancelamento solicitado",
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 400)

        self.conta.refresh_from_db()

        self.assertNotEqual(self.conta.status, "CANCELADO")

    def test_dentista_nao_pode_estornar_pagamento(self):

        pagamento = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("100.00"),
            forma_pagamento="PIX",
            registrado_por=self.admin,
        )

        self.autenticar(self.dentista)

        resposta = self.client.post(
            f"/api/pagamentos/{pagamento.id}/estornar/",
            {
                "valor": "50.00",
                "motivo": "Teste de permissão",
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 403)
        self.assertEqual(EstornoPagamento.objects.count(), 0)

    def test_auxiliar_nao_pode_cancelar_conta(self):

        self.autenticar(self.auxiliar)

        resposta = self.client.post(
            f"/api/contas-receber/{self.conta.id}/cancelar/",
            {
                "motivo": "Teste de permissão",
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 403)
        self.assertEqual(CancelamentoConta.objects.count(), 0)

    def test_recepcionista_consulta_historico_financeiro(self):

        self.autenticar(self.recepcionista)

        resposta = self.client.get("/api/historico/")

        self.assertEqual(resposta.status_code, 200)

    def test_historico_financeiro_nao_pode_ser_excluido_pela_api(self):

        evento = HistoricoFinanceiro.objects.create(
            conta=self.conta,
            tipo_evento=HistoricoFinanceiro.TipoEvento.CONTA_CRIADA,
            descricao="Conta criada para teste",
            usuario=self.admin,
            dados={},
        )

        self.autenticar(self.recepcionista)

        resposta = self.client.delete(
            f"/api/historico/{evento.id}/"
        )

        self.assertEqual(resposta.status_code, 405)
        self.assertTrue(
            HistoricoFinanceiro.objects.filter(pk=evento.id).exists()
        )
