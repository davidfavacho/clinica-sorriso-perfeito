

from decimal import Decimal
from datetime import date, datetime, timedelta
from unittest.mock import patch
from django.test import TestCase
from django.db.models import Sum
from django.contrib.auth.models import Permission
from rest_framework.test import APIClient

from apps.usuarios.models import Usuario
from apps.notificacoes.models import Notificacao
from apps.pacientes.models import Paciente
from apps.financeiro.services import conceder_acesso_caixa, abrir_caixa
from apps.financeiro.models import (
    Procedimento,
    ContaReceber,
    Pagamento,
    Parcela,
    AlocacaoPagamento,
    EstornoPagamento,
    CancelamentoConta,
    HistoricoFinanceiro,
    Unidade,
    Caixa,
    ConferenciaCaixa,
    MovimentacaoCaixa,
    OperadoraCartao,
    Maquininha,
    TaxaCartao,
    RecebivelCartao,
    EstornoRecebivelCartao,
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

        # Permissões individuais usadas nos testes financeiros.
        permissoes_admin = [
            ("contareceber", "view"),
            ("contareceber", "add"),
            ("contareceber", "change"),
            ("pagamento", "view"),
            ("pagamento", "add"),
            ("pagamento", "change"),
            ("parcela", "view"),
            ("parcela", "add"),
            ("parcela", "change"),
            ("alocacaopagamento", "view"),
            ("alocacaopagamento", "add"),
            ("procedimento", "view"),
            ("procedimento", "add"),
            ("procedimento", "change"),
            ("acessocaixa", "change"),
        ]

        permissoes_recepcao = [
            ("contareceber", "view"),
            ("pagamento", "view"),
            ("pagamento", "add"),
            ("parcela", "view"),
            ("alocacaopagamento", "view"),
            ("alocacaopagamento", "add"),
            ("procedimento", "view"),
        ]

        for usuario, permissoes in (
            (self.admin, permissoes_admin),
            (self.recepcionista, permissoes_recepcao),
        ):
            objetos = [
                Permission.objects.get(
                    content_type__app_label="financeiro",
                    content_type__model=modelo,
                    codename=f"{operacao}_{modelo}",
                )
                for modelo, operacao in permissoes
            ]
            usuario.user_permissions.add(*objetos)

        self.unidade = Unidade.objects.create(
            nome="Unidade Teste API",
            codigo="TESTE-API-CAIXA",
            limite_dinheiro_fisico=Decimal("2000.00"),
            limite_comprovante_despesa=Decimal("100.00"),
            prazo_prestacao_adiantamento_dias=7,
            criado_por=self.admin,
        )

        conceder_acesso_caixa(
            unidade_id=self.unidade.id,
            usuario_id=self.admin.id,
            administrador=self.admin,
        )
        conceder_acesso_caixa(
            unidade_id=self.unidade.id,
            usuario_id=self.recepcionista.id,
            administrador=self.admin,
        )

        self.caixa = abrir_caixa(
            unidade_id=self.unidade.id,
            usuario=self.admin,
            fundo_inicial=Decimal("150.00"),
            observacao="Sessão para testes da API",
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

    def test_admin_registra_conta_com_historico(self):

        self.autenticar(self.admin)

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

        self.assertEqual(historico.usuario, self.admin)
        self.assertEqual(historico.dados["conta_id"], conta.id)
        self.assertEqual(historico.dados["paciente_id"], self.paciente.id)
        self.assertEqual(historico.dados["valor_original"], "500.00")
        self.assertEqual(historico.dados["desconto"], "50.00")
        self.assertEqual(historico.dados["valor_liquido"], "450.00")

    def test_falha_no_historico_reverte_criacao_conta(self):

        self.autenticar(self.admin)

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

    def test_detalhe_pagamento_retorna_estornos_sem_alterar_valor_original(self):

        self.autenticar(self.admin)

        resposta_pagamento = self.client.post(
            "/api/pagamentos/",
            {
                "conta": self.conta.id,
                "valor": "100.00",
                "forma_pagamento": "PIX",
                "data_pagamento": str(date.today()),
                "caixa_id": self.caixa.id,
            },
        )

        self.assertEqual(
            resposta_pagamento.status_code,
            201,
            resposta_pagamento.data,
        )

        pagamento = Pagamento.objects.get()

        resposta_estorno = self.client.post(
            f"/api/pagamentos/{pagamento.id}/estornar/",
            {
                "valor": "40.00",
                "motivo": "Teste de estorno parcial",
            },
            format="json",
        )

        self.assertEqual(
            resposta_estorno.status_code,
            201,
            resposta_estorno.data,
        )

        resposta_detalhe = self.client.get(
            f"/api/pagamentos/{pagamento.id}/"
        )

        self.assertEqual(
            resposta_detalhe.status_code,
            200,
            resposta_detalhe.data,
        )
        self.assertEqual(
            resposta_detalhe.data["valor"],
            "100.00",
        )
        self.assertEqual(
            len(resposta_detalhe.data["estornos"]),
            1,
        )
        self.assertEqual(
            resposta_detalhe.data["estornos"][0]["valor"],
            "40.00",
        )

    @patch(
        "apps.notificacoes.services.notificacao_habilitada",
        return_value=True,
    )
    def test_recepcionista_registra_pagamento(self, _preferencia_habilitada):

        self.autenticar(self.recepcionista)

        with self.captureOnCommitCallbacks(execute=True):
            resposta = self.client.post(
                "/api/pagamentos/",
                {
                    "conta": self.conta.id,
                    "valor": "100.00",
                    "forma_pagamento": "PIX",
                    "data_pagamento": str(date.today()),
                    "caixa_id": self.caixa.id,
                },
            )

        self.assertEqual(resposta.status_code, 201)

        pagamento = Pagamento.objects.get()

        notificacao = Notificacao.objects.get(
            usuario=self.recepcionista,
            tipo=Notificacao.Tipo.PAGAMENTO,
            referencia_tipo="Pagamento",
            referencia_id=pagamento.id,
        )
        self.assertEqual(notificacao.titulo, "Pagamento registrado")
        self.assertFalse(notificacao.lida)

        self.assertEqual(
            pagamento.registrado_por,
            self.recepcionista,
        )

        movimentacoes = MovimentacaoCaixa.objects.filter(
            pagamento=pagamento,
        )
        self.assertEqual(movimentacoes.count(), 1)

        movimentacao = movimentacoes.get()
        self.assertEqual(movimentacao.caixa, self.caixa)
        self.assertEqual(movimentacao.unidade, self.unidade)
        self.assertEqual(movimentacao.responsavel, self.recepcionista)
        self.assertEqual(
            movimentacao.natureza,
            MovimentacaoCaixa.Natureza.ENTRADA,
        )
        self.assertEqual(
            movimentacao.origem,
            MovimentacaoCaixa.Origem.PAGAMENTO_PACIENTE,
        )
        self.assertEqual(
            movimentacao.forma_pagamento,
            MovimentacaoCaixa.FormaPagamento.PIX,
        )
        self.assertEqual(movimentacao.valor, Decimal("100.00"))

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

    def test_registro_pagamento_aloca_automaticamente_por_vencimento(self):

        self.autenticar(self.recepcionista)

        parcela_1 = Parcela.objects.create(
            conta=self.conta,
            numero=1,
            valor=Decimal("150.00"),
            data_vencimento=date.today() + timedelta(days=10),
        )

        parcela_2 = Parcela.objects.create(
            conta=self.conta,
            numero=2,
            valor=Decimal("150.00"),
            data_vencimento=date.today() + timedelta(days=20),
        )

        resposta = self.client.post(
            "/api/pagamentos/",
            {
                "conta": self.conta.id,
                "valor": "200.00",
                "forma_pagamento": "PIX",
                "data_pagamento": str(date.today()),
                "caixa_id": self.caixa.id,
            },
        )

        self.assertEqual(
            resposta.status_code,
            201,
            getattr(resposta, "data", None),
        )

        pagamento = Pagamento.objects.get(conta=self.conta)

        self.assertEqual(pagamento.valor, Decimal("200.00"))
        self.assertEqual(pagamento.registrado_por, self.recepcionista)

        alocacoes = list(
            AlocacaoPagamento.objects.filter(
                pagamento=pagamento,
            )
            .select_related("parcela")
            .order_by(
                "parcela__data_vencimento",
                "parcela__numero",
                "id",
            )
        )

        self.assertEqual(len(alocacoes), 2)

        self.assertEqual(
            [
                (alocacao.parcela_id, alocacao.valor)
                for alocacao in alocacoes
            ],
            [
                (parcela_1.id, Decimal("150.00")),
                (parcela_2.id, Decimal("50.00")),
            ],
        )

        parcela_1.refresh_from_db()
        parcela_2.refresh_from_db()

        self.assertEqual(parcela_1.valor_pago, Decimal("150.00"))
        self.assertEqual(parcela_1.saldo_devedor, Decimal("0.00"))
        self.assertEqual(parcela_1.status, "PAGA")

        self.assertEqual(parcela_2.valor_pago, Decimal("50.00"))
        self.assertEqual(parcela_2.saldo_devedor, Decimal("100.00"))
        self.assertEqual(parcela_2.status, "PARCIAL")

        self.conta.refresh_from_db()
        self.assertEqual(self.conta.status, "PARCIAL")

        historicos = HistoricoFinanceiro.objects.filter(
            conta=self.conta,
            tipo_evento=HistoricoFinanceiro.TipoEvento.ALOCACAO_REALIZADA,
        ).order_by("id")

        self.assertEqual(historicos.count(), 2)

        dados_historicos = [
            historico.dados
            for historico in historicos
        ]

        self.assertEqual(
            {
                (
                    dados["pagamento_id"],
                    dados["parcela_id"],
                    dados["valor"],
                )
                for dados in dados_historicos
            },
            {
                (pagamento.id, parcela_1.id, "150.00"),
                (pagamento.id, parcela_2.id, "50.00"),
            },
        )

        self.assertTrue(
            all(
                historico.usuario == self.recepcionista
                for historico in historicos
            )
        )

    def test_pagamento_acima_do_saldo_retorna_erro_400_sem_criar_registros(self):

        self.autenticar(self.recepcionista)
        self.client.raise_request_exception = False

        resposta = self.client.post(
            "/api/pagamentos/",
            {
                "conta": self.conta.id,
                "valor": "301.00",
                "forma_pagamento": "PIX",
                "data_pagamento": str(date.today()),
                "caixa_id": self.caixa.id,
            },
        )

        self.assertEqual(resposta.status_code, 400, getattr(resposta, "data", None))
        self.assertIn("valor", resposta.data)
        self.assertIn(
            "O pagamento ultrapassa o saldo devedor",
            str(resposta.data["valor"]),
        )

        self.assertFalse(Pagamento.objects.filter(conta=self.conta).exists())

        self.assertFalse(
            MovimentacaoCaixa.objects.filter(
                origem=MovimentacaoCaixa.Origem.PAGAMENTO_PACIENTE,
            ).exists()
        )

        self.assertFalse(
            HistoricoFinanceiro.objects.filter(
                conta=self.conta,
                tipo_evento=HistoricoFinanceiro.TipoEvento.PAGAMENTO_REGISTRADO,
            ).exists()
        )


    def test_pagamento_credito_gera_recebiveis_por_parcela(self):

        self.autenticar(self.admin)

        operadora = OperadoraCartao.objects.create(
            nome="Operadora Teste Recebíveis",
        )

        maquininha = Maquininha.objects.create(
            unidade=self.unidade,
            operadora=operadora,
            identificacao="MAQ-TESTE-RECEBIVEIS",
            apelido="Maquininha de Teste",
            criado_por=self.admin,
        )

        TaxaCartao.objects.create(
            maquininha=maquininha,
            modalidade="CREDITO",
            numero_parcelas=3,
            percentual=Decimal("3.8000"),
            tarifa_fixa=Decimal("0.50"),
            prazo_recebimento_dias=30,
            vigencia_inicio=date.today(),
        )

        resposta = self.client.post(
            "/api/pagamentos/",
            {
                "conta": self.conta.id,
                "valor": "90.00",
                "forma_pagamento": "CREDITO",
                "data_pagamento": str(date.today()),
                "caixa_id": self.caixa.id,
                "maquininha_id": maquininha.id,
                "numero_parcelas": 3,
            },
        )

        self.assertEqual(resposta.status_code, 201, resposta.data)

        pagamento = Pagamento.objects.get()
        recebiveis = RecebivelCartao.objects.filter(
            pagamento=pagamento,
        ).order_by("numero_parcela")

        self.assertEqual(recebiveis.count(), 3)
        self.assertEqual(
            recebiveis.aggregate(total=Sum("valor_bruto"))["total"],
            Decimal("90.00"),
        )
        self.assertEqual(
            recebiveis.aggregate(total=Sum("tarifa_fixa_rateada"))["total"],
            Decimal("0.50"),
        )
        self.assertEqual(
            recebiveis.aggregate(total=Sum("valor_taxa"))["total"],
            Decimal("3.92"),
        )
        self.assertEqual(
            recebiveis.aggregate(total=Sum("valor_liquido_previsto"))["total"],
            Decimal("86.08"),
        )

        for indice, recebivel in enumerate(recebiveis):
            self.assertEqual(recebivel.numero_parcela, indice + 1)
            self.assertEqual(recebivel.total_parcelas, 3)
            self.assertEqual(recebivel.maquininha, maquininha)
            self.assertEqual(
                recebivel.data_prevista_recebimento,
                date.today() + timedelta(days=30 * (indice + 1)),
            )

        movimentacao = MovimentacaoCaixa.objects.get(
            pagamento=pagamento,
        )
        self.assertEqual(movimentacao.valor, Decimal("90.00"))

    def test_pagamento_debito_gera_um_recebivel(self):

        self.autenticar(self.admin)

        operadora = OperadoraCartao.objects.create(
            nome="Operadora Teste Débito",
        )

        maquininha = Maquininha.objects.create(
            unidade=self.unidade,
            operadora=operadora,
            identificacao="MAQ-TESTE-DEBITO",
            criado_por=self.admin,
        )

        TaxaCartao.objects.create(
            maquininha=maquininha,
            modalidade="DEBITO",
            numero_parcelas=1,
            percentual=Decimal("2.5000"),
            tarifa_fixa=Decimal("0.25"),
            prazo_recebimento_dias=5,
            vigencia_inicio=date.today(),
        )

        resposta = self.client.post(
            "/api/pagamentos/",
            {
                "conta": self.conta.id,
                "valor": "100.00",
                "forma_pagamento": "DEBITO",
                "data_pagamento": str(date.today()),
                "caixa_id": self.caixa.id,
                "maquininha_id": maquininha.id,
            },
        )

        self.assertEqual(resposta.status_code, 201, resposta.data)

        pagamento = Pagamento.objects.get()
        recebiveis = RecebivelCartao.objects.filter(
            pagamento=pagamento,
        )

        self.assertEqual(recebiveis.count(), 1)

        recebivel = recebiveis.get()
        self.assertEqual(recebivel.numero_parcela, 1)
        self.assertEqual(recebivel.total_parcelas, 1)
        self.assertEqual(recebivel.valor_bruto, Decimal("100.00"))
        self.assertEqual(recebivel.valor_taxa, Decimal("2.75"))
        self.assertEqual(
            recebivel.valor_liquido_previsto,
            Decimal("97.25"),
        )
        self.assertEqual(
            recebivel.data_prevista_recebimento,
            date.today() + timedelta(days=5),
        )
        self.assertEqual(recebivel.maquininha, maquininha)

    def test_estorno_parcial_cartao_distribui_recebiveis_sem_devolver_taxas(self):

        self.autenticar(self.admin)

        operadora = OperadoraCartao.objects.create(
            nome="Operadora Teste Estorno Parcial",
        )

        maquininha = Maquininha.objects.create(
            unidade=self.unidade,
            operadora=operadora,
            identificacao="MAQ-TESTE-ESTORNO-PARCIAL",
            criado_por=self.admin,
        )

        TaxaCartao.objects.create(
            maquininha=maquininha,
            modalidade="CREDITO",
            numero_parcelas=3,
            percentual=Decimal("3.8000"),
            tarifa_fixa=Decimal("0.50"),
            prazo_recebimento_dias=30,
            vigencia_inicio=date.today(),
        )

        resposta_pagamento = self.client.post(
            "/api/pagamentos/",
            {
                "conta": self.conta.id,
                "valor": "90.00",
                "forma_pagamento": "CREDITO",
                "data_pagamento": str(date.today()),
                "caixa_id": self.caixa.id,
                "maquininha_id": maquininha.id,
                "numero_parcelas": 3,
            },
        )

        self.assertEqual(
            resposta_pagamento.status_code,
            201,
            resposta_pagamento.data,
        )

        pagamento = Pagamento.objects.get()
        recebiveis = list(
            RecebivelCartao.objects.filter(
                pagamento=pagamento,
            ).order_by("numero_parcela")
        )

        taxas_originais = [
            (
                recebivel.valor_bruto,
                recebivel.percentual_taxa,
                recebivel.tarifa_fixa_rateada,
                recebivel.valor_taxa,
                recebivel.valor_liquido_previsto,
            )
            for recebivel in recebiveis
        ]

        resposta_estorno = self.client.post(
            f"/api/pagamentos/{pagamento.id}/estornar/",
            {
                "valor": "40.00",
                "motivo": "Devolução parcial de pagamento no cartão",
            },
            format="json",
        )

        self.assertEqual(
            resposta_estorno.status_code,
            201,
            resposta_estorno.data,
        )

        estorno = EstornoPagamento.objects.get(
            pagamento=pagamento,
        )

        distribuicoes = list(
            EstornoRecebivelCartao.objects.filter(
                estorno=estorno,
            ).select_related("recebivel").order_by(
                "-recebivel__numero_parcela"
            )
        )

        self.assertEqual(len(distribuicoes), 2)
        self.assertEqual(
            distribuicoes[0].recebivel.numero_parcela,
            3,
        )
        self.assertEqual(
            distribuicoes[0].valor_bruto,
            Decimal("30.00"),
        )
        self.assertEqual(
            distribuicoes[1].recebivel.numero_parcela,
            2,
        )
        self.assertEqual(
            distribuicoes[1].valor_bruto,
            Decimal("10.00"),
        )

        self.assertEqual(
            sum(
                (item.valor_bruto for item in distribuicoes),
                Decimal("0.00"),
            ),
            Decimal("40.00"),
        )

        for recebivel, valores_originais in zip(recebiveis, taxas_originais):
            recebivel.refresh_from_db()
            self.assertEqual(
                (
                    recebivel.valor_bruto,
                    recebivel.percentual_taxa,
                    recebivel.tarifa_fixa_rateada,
                    recebivel.valor_taxa,
                    recebivel.valor_liquido_previsto,
                ),
                valores_originais,
            )

        self.assertEqual(
            distribuicoes[0].status_recebivel_no_estorno,
            "PREVISTO",
        )
        self.assertEqual(
            distribuicoes[1].status_recebivel_no_estorno,
            "PREVISTO",
        )

    def test_estorno_integral_cartao_esgota_recebiveis_e_impede_excedente(self):

        self.autenticar(self.admin)

        operadora = OperadoraCartao.objects.create(
            nome="Operadora Teste Estorno Integral",
        )

        maquininha = Maquininha.objects.create(
            unidade=self.unidade,
            operadora=operadora,
            identificacao="MAQ-TESTE-ESTORNO-INTEGRAL",
            criado_por=self.admin,
        )

        TaxaCartao.objects.create(
            maquininha=maquininha,
            modalidade="CREDITO",
            numero_parcelas=3,
            percentual=Decimal("3.8000"),
            tarifa_fixa=Decimal("0.50"),
            prazo_recebimento_dias=30,
            vigencia_inicio=date.today(),
        )

        resposta_pagamento = self.client.post(
            "/api/pagamentos/",
            {
                "conta": self.conta.id,
                "valor": "90.00",
                "forma_pagamento": "CREDITO",
                "data_pagamento": str(date.today()),
                "caixa_id": self.caixa.id,
                "maquininha_id": maquininha.id,
                "numero_parcelas": 3,
            },
        )

        self.assertEqual(
            resposta_pagamento.status_code,
            201,
            resposta_pagamento.data,
        )

        pagamento = Pagamento.objects.get()

        resposta_estorno = self.client.post(
            f"/api/pagamentos/{pagamento.id}/estornar/",
            {
                "valor": "90.00",
                "motivo": "Devolução integral do pagamento no cartão",
            },
            format="json",
        )

        self.assertEqual(
            resposta_estorno.status_code,
            201,
            resposta_estorno.data,
        )

        estorno = EstornoPagamento.objects.get(
            pagamento=pagamento,
        )

        distribuicoes = list(
            EstornoRecebivelCartao.objects.filter(
                estorno=estorno,
            ).select_related("recebivel").order_by(
                "recebivel__numero_parcela"
            )
        )

        self.assertEqual(len(distribuicoes), 3)
        self.assertEqual(
            [
                item.recebivel.numero_parcela
                for item in distribuicoes
            ],
            [1, 2, 3],
        )
        self.assertEqual(
            [
                item.valor_bruto
                for item in distribuicoes
            ],
            [
                Decimal("30.00"),
                Decimal("30.00"),
                Decimal("30.00"),
            ],
        )

        self.assertEqual(
            sum(
                (item.valor_bruto for item in distribuicoes),
                Decimal("0.00"),
            ),
            Decimal("90.00"),
        )

        for recebivel in RecebivelCartao.objects.filter(
            pagamento=pagamento,
        ):
            total_estornado = sum(
                (
                    item.valor_bruto
                    for item in EstornoRecebivelCartao.objects.filter(
                        recebivel=recebivel,
                    )
                ),
                Decimal("0.00"),
            )
            self.assertEqual(total_estornado, recebivel.valor_bruto)

        resposta_excedente = self.client.post(
            f"/api/pagamentos/{pagamento.id}/estornar/",
            {
                "valor": "0.01",
                "motivo": "Tentativa de estorno acima do valor pago",
            },
            format="json",
        )

        self.assertEqual(
            resposta_excedente.status_code,
            400,
            resposta_excedente.data,
        )
        self.assertEqual(
            EstornoPagamento.objects.filter(
                pagamento=pagamento,
            ).count(),
            1,
        )
        self.assertEqual(
            EstornoRecebivelCartao.objects.filter(
                estorno__pagamento=pagamento,
            ).count(),
            3,
        )

    def test_pagamento_cartao_exige_maquininha(self):

        self.autenticar(self.admin)

        resposta = self.client.post(
            "/api/pagamentos/",
            {
                "conta": self.conta.id,
                "valor": "100.00",
                "forma_pagamento": "CREDITO",
                "data_pagamento": str(date.today()),
                "caixa_id": self.caixa.id,
                "numero_parcelas": 1,
            },
        )

        self.assertEqual(resposta.status_code, 400, resposta.data)
        self.assertEqual(Pagamento.objects.count(), 0)
        self.assertEqual(RecebivelCartao.objects.count(), 0)
        self.assertEqual(MovimentacaoCaixa.objects.count(), 0)

    def test_pagamento_credito_exige_numero_parcelas(self):

        self.autenticar(self.admin)

        operadora = OperadoraCartao.objects.create(
            nome="Operadora Teste Parcelas Obrigatórias",
        )

        maquininha = Maquininha.objects.create(
            unidade=self.unidade,
            operadora=operadora,
            identificacao="MAQ-TESTE-PARCELAS",
            criado_por=self.admin,
        )

        resposta = self.client.post(
            "/api/pagamentos/",
            {
                "conta": self.conta.id,
                "valor": "100.00",
                "forma_pagamento": "CREDITO",
                "data_pagamento": str(date.today()),
                "caixa_id": self.caixa.id,
                "maquininha_id": maquininha.id,
            },
        )

        self.assertEqual(resposta.status_code, 400, resposta.data)
        self.assertEqual(Pagamento.objects.count(), 0)
        self.assertEqual(RecebivelCartao.objects.count(), 0)
        self.assertEqual(MovimentacaoCaixa.objects.count(), 0)

    def test_pagamento_cartao_exige_taxa_vigente(self):

        self.autenticar(self.admin)

        operadora = OperadoraCartao.objects.create(
            nome="Operadora Teste Sem Taxa",
        )

        maquininha = Maquininha.objects.create(
            unidade=self.unidade,
            operadora=operadora,
            identificacao="MAQ-TESTE-SEM-TAXA",
            criado_por=self.admin,
        )

        resposta = self.client.post(
            "/api/pagamentos/",
            {
                "conta": self.conta.id,
                "valor": "100.00",
                "forma_pagamento": "DEBITO",
                "data_pagamento": str(date.today()),
                "caixa_id": self.caixa.id,
                "maquininha_id": maquininha.id,
            },
        )

        self.assertEqual(resposta.status_code, 400, resposta.data)
        self.assertEqual(Pagamento.objects.count(), 0)
        self.assertEqual(RecebivelCartao.objects.count(), 0)
        self.assertEqual(MovimentacaoCaixa.objects.count(), 0)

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
                        "caixa_id": self.caixa.id,
                    },
                )

        self.assertEqual(
            Pagamento.objects.count(),
            0,
        )

        self.assertEqual(
            MovimentacaoCaixa.objects.count(),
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

        self.assertEqual(resposta.status_code, 403)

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

        self.assertEqual(resposta.status_code, 403)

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

        self.assertEqual(resposta.status_code, 403)
        self.assertEqual(Parcela.objects.count(), 0)

    def test_admin_registra_parcela_com_historico(self):

        self.autenticar(self.admin)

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

        self.assertEqual(historico.usuario, self.admin)
        self.assertEqual(historico.dados["parcela_id"], parcela.id)
        self.assertEqual(historico.dados["conta_id"], self.conta.id)
        self.assertEqual(historico.dados["numero"], 1)
        self.assertEqual(historico.dados["valor"], "150.00")

    def test_falha_no_historico_reverte_criacao_parcela(self):

        self.autenticar(self.admin)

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

        self.assertEqual(resposta.status_code, 403)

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
                "caixa_id": self.caixa.id,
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
                "caixa_id": self.caixa.id,
            },
        )

        self.assertEqual(resposta.status_code, 201)

        self.conta.refresh_from_db()

        self.assertEqual(self.conta.status, "PAGO")


    def test_estorno_parcial_pix_reverte_alocacao_e_preserva_historico(self):

        parcela = Parcela.objects.create(
            conta=self.conta,
            numero=1,
            valor=Decimal("150.00"),
            data_vencimento=date.today() + timedelta(days=10),
        )

        self.autenticar(self.recepcionista)

        resposta_pagamento = self.client.post(
            "/api/pagamentos/",
            {
                "conta": self.conta.id,
                "valor": "150.00",
                "forma_pagamento": "PIX",
                "data_pagamento": str(date.today()),
                "caixa_id": self.caixa.id,
            },
        )

        self.assertEqual(
            resposta_pagamento.status_code,
            201,
            resposta_pagamento.data,
        )

        pagamento = Pagamento.objects.get()

        alocacao = AlocacaoPagamento.objects.get(
            pagamento=pagamento,
            parcela=parcela,
        )

        self.assertEqual(alocacao.valor, Decimal("150.00"))

        self.autenticar(self.admin)

        resposta_estorno = self.client.post(
            f"/api/pagamentos/{pagamento.id}/estornar/",
            {
                "valor": "40.00",
                "motivo": "Teste de estorno parcial PIX",
            },
            format="json",
        )

        self.assertEqual(
            resposta_estorno.status_code,
            201,
            resposta_estorno.data,
        )

        pagamento.refresh_from_db()
        parcela.refresh_from_db()
        self.conta.refresh_from_db()

        estorno = EstornoPagamento.objects.get(
            pagamento=pagamento,
        )

        self.assertEqual(pagamento.valor, Decimal("150.00"))
        self.assertEqual(estorno.valor, Decimal("40.00"))
        self.assertEqual(
            estorno.valor_nao_alocado,
            Decimal("0.00"),
        )

        self.assertEqual(alocacao.reversoes.count(), 1)
        self.assertEqual(
            alocacao.reversoes.aggregate(
                total=Sum("valor")
            )["total"],
            Decimal("40.00"),
        )

        self.assertEqual(parcela.valor_pago, Decimal("110.00"))
        self.assertEqual(parcela.saldo_devedor, Decimal("40.00"))
        self.assertEqual(parcela.status, "PARCIAL")

        self.assertEqual(self.conta.total_pago, Decimal("110.00"))
        self.assertEqual(self.conta.saldo_devedor, Decimal("190.00"))
        self.assertEqual(self.conta.status, "PARCIAL")

        movimentacao_estorno = MovimentacaoCaixa.objects.get(
            estorno_id=estorno.pk,
        )

        self.assertEqual(movimentacao_estorno.caixa, self.caixa)
        self.assertEqual(
            movimentacao_estorno.natureza,
            MovimentacaoCaixa.Natureza.ESTORNO,
        )
        self.assertEqual(
            movimentacao_estorno.origem,
            MovimentacaoCaixa.Origem.ESTORNO,
        )
        self.assertEqual(
            movimentacao_estorno.valor,
            Decimal("40.00"),
        )

        historico = HistoricoFinanceiro.objects.get(
            conta=self.conta,
            tipo_evento=(
                HistoricoFinanceiro.TipoEvento.PAGAMENTO_ESTORNADO
            ),
        )

        self.assertEqual(historico.usuario, self.admin)
        self.assertEqual(historico.dados["pagamento_id"], pagamento.pk)
        self.assertEqual(historico.dados["estorno_id"], estorno.pk)
        self.assertEqual(historico.dados["valor"], "40.00")
        self.assertEqual(
            historico.dados["valor_revertido_alocacoes"],
            "40.00",
        )

    def test_recepcionista_nao_pode_estornar_pagamento(self):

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

        self.assertEqual(resposta.status_code, 403)
        self.assertEqual(EstornoPagamento.objects.count(), 0)
    def test_recepcionista_nao_pode_cancelar_conta(self):

        self.autenticar(self.recepcionista)

        resposta = self.client.post(
            f"/api/contas-receber/{self.conta.id}/cancelar/",
            {
                "motivo": "Cancelamento solicitado",
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 403)
        self.assertEqual(CancelamentoConta.objects.count(), 0)

        self.conta.refresh_from_db()
        self.assertNotEqual(self.conta.status, "CANCELADO")

    def test_admin_cancela_conta_apos_estorno_integral(self):

        pagamento = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("100.00"),
            forma_pagamento="PIX",
            registrado_por=self.recepcionista,
        )

        self.autenticar(self.admin)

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
            self.admin,
        )

    def test_api_impede_cancelamento_com_pagamento_liquido(self):

        Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("100.00"),
            forma_pagamento="PIX",
            registrado_por=self.recepcionista,
        )

        self.autenticar(self.admin)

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

        self.assertEqual(resposta.status_code, 403)

    def test_historico_financeiro_nao_pode_ser_excluido_pela_api(self):

        evento = HistoricoFinanceiro.objects.create(
            conta=self.conta,
            tipo_evento=HistoricoFinanceiro.TipoEvento.CONTA_CRIADA,
            descricao="Conta criada para teste",
            usuario=self.admin,
            dados={},
        )

        self.autenticar(self.admin)

        resposta = self.client.delete(
            f"/api/historico/{evento.id}/"
        )

        self.assertEqual(resposta.status_code, 405)
        self.assertTrue(
            HistoricoFinanceiro.objects.filter(pk=evento.id).exists()
        )


    def test_admin_registra_transferencia_sem_movimentacao_de_caixa(self):
        self.autenticar(self.admin)

        resposta = self.client.post(
            "/api/pagamentos/",
            {
                "conta": self.conta.id,
                "valor": "100.00",
                "forma_pagamento": "TRANSFERENCIA",
                "data_pagamento": str(date.today()),
                "unidade_id": self.unidade.id,
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 201)

        pagamento = Pagamento.objects.get()
        self.assertEqual(pagamento.forma_pagamento, "TRANSFERENCIA")
        self.assertEqual(pagamento.registrado_por, self.admin)
        self.assertEqual(MovimentacaoCaixa.objects.count(), 0)

        historico = HistoricoFinanceiro.objects.get(
            conta=self.conta,
            tipo_evento=HistoricoFinanceiro.TipoEvento.PAGAMENTO_REGISTRADO,
        )
        self.assertEqual(historico.dados["unidade_id"], self.unidade.id)

    def test_recepcionista_nao_pode_registrar_transferencia(self):
        self.autenticar(self.recepcionista)

        resposta = self.client.post(
            "/api/pagamentos/",
            {
                "conta": self.conta.id,
                "valor": "100.00",
                "forma_pagamento": "TRANSFERENCIA",
                "data_pagamento": str(date.today()),
                "unidade_id": self.unidade.id,
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(Pagamento.objects.count(), 0)
        self.assertEqual(MovimentacaoCaixa.objects.count(), 0)

    def test_transferencia_exige_unidade(self):
        self.autenticar(self.admin)

        resposta = self.client.post(
            "/api/pagamentos/",
            {
                "conta": self.conta.id,
                "valor": "100.00",
                "forma_pagamento": "TRANSFERENCIA",
                "data_pagamento": str(date.today()),
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(Pagamento.objects.count(), 0)

    def test_transferencia_rejeita_unidade_inativa(self):
        unidade_inativa = Unidade.objects.create(
            nome="Unidade Inativa Teste API",
            codigo="TESTE-API-INATIVA",
            ativo=False,
            criado_por=self.admin,
        )

        self.autenticar(self.admin)

        resposta = self.client.post(
            "/api/pagamentos/",
            {
                "conta": self.conta.id,
                "valor": "100.00",
                "forma_pagamento": "TRANSFERENCIA",
                "data_pagamento": str(date.today()),
                "unidade_id": unidade_inativa.id,
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(Pagamento.objects.count(), 0)
        self.assertEqual(MovimentacaoCaixa.objects.count(), 0)

    def test_admin_registra_entrada_avulsa_na_api_de_movimentacoes(self):
        self.autenticar(self.admin)
        resposta = self.client.post(
            "/api/movimentacoes-caixa/",
            {
                "caixa_id": self.caixa.id,
                "natureza": "ENTRADA",
                "valor": "25.00",
                "descricao": "Entrada avulsa de teste",
                "origem": "ESTORNO",
                "forma_pagamento": "PIX",
                "unidade": self.unidade.id,
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 201, resposta.data)
        movimentacao = MovimentacaoCaixa.objects.get()
        self.assertEqual(movimentacao.natureza, "ENTRADA")
        self.assertEqual(movimentacao.origem, "MOVIMENTACAO_AVULSA")
        self.assertEqual(movimentacao.forma_pagamento, "DINHEIRO")
        self.assertEqual(movimentacao.valor, Decimal("25.00"))
        self.assertEqual(movimentacao.unidade, self.unidade)
        self.assertEqual(movimentacao.caixa, self.caixa)
        self.assertEqual(movimentacao.responsavel, self.admin)
        self.assertEqual(movimentacao.saldo_dinheiro_apos, Decimal("175.00"))

    def test_recepcionista_com_acesso_registra_saida_avulsa(self):
        self.autenticar(self.recepcionista)
        resposta = self.client.post(
            "/api/movimentacoes-caixa/",
            {
                "caixa_id": self.caixa.id,
                "natureza": "SAIDA",
                "valor": "20.00",
                "descricao": "Saída avulsa de teste",
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 201, resposta.data)
        movimentacao = MovimentacaoCaixa.objects.get()
        self.assertEqual(movimentacao.responsavel, self.recepcionista)
        self.assertEqual(movimentacao.saldo_dinheiro_apos, Decimal("130.00"))

    def test_sangria_sem_entrega_a_terceiro_permite_recebedor_vazio_na_api(self):
        self.autenticar(self.admin)
        resposta = self.client.post(
            "/api/movimentacoes-caixa/",
            {
                "caixa_id": self.caixa.id,
                "natureza": "SANGRIA",
                "valor": "30.00",
                "descricao": "Retirada para guarda no cofre",
                "destino_sangria": "Cofre da unidade",
                "entregue_a_terceiro": False,
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 201, resposta.data)
        movimentacao = MovimentacaoCaixa.objects.get()
        self.assertEqual(movimentacao.destino_sangria, "Cofre da unidade")
        self.assertFalse(movimentacao.entregue_a_terceiro)
        self.assertEqual(movimentacao.recebedor_sangria, "")
        self.assertEqual(movimentacao.saldo_dinheiro_apos, Decimal("120.00"))

    def test_sangria_entregue_a_terceiro_exige_recebedor_na_api(self):
        self.autenticar(self.admin)
        resposta = self.client.post(
            "/api/movimentacoes-caixa/",
            {
                "caixa_id": self.caixa.id,
                "natureza": "SANGRIA",
                "valor": "30.00",
                "descricao": "Sangria entregue a terceiro",
                "destino_sangria": "Entrega externa",
                "entregue_a_terceiro": True,
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(MovimentacaoCaixa.objects.count(), 0)

    def test_suprimento_registra_origem_e_entregador_pela_api(self):
        self.autenticar(self.recepcionista)
        resposta = self.client.post(
            "/api/movimentacoes-caixa/",
            {
                "caixa_id": self.caixa.id,
                "natureza": "SUPRIMENTO",
                "valor": "50.00",
                "descricao": "Reforço de troco",
                "origem_suprimento": "Retirada do cofre central",
                "entregador_suprimento": "Responsável pelo cofre",
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 201, resposta.data)
        movimentacao = MovimentacaoCaixa.objects.get()
        self.assertEqual(movimentacao.origem_suprimento, "Retirada do cofre central")
        self.assertEqual(movimentacao.entregador_suprimento, "Responsável pelo cofre")
        self.assertEqual(movimentacao.saldo_dinheiro_apos, Decimal("200.00"))

    def test_suprimento_exige_origem_e_entregador_na_api(self):
        self.autenticar(self.admin)
        resposta = self.client.post(
            "/api/movimentacoes-caixa/",
            {
                "caixa_id": self.caixa.id,
                "natureza": "SUPRIMENTO",
                "valor": "50.00",
                "descricao": "Suprimento sem identificação completa",
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(MovimentacaoCaixa.objects.count(), 0)

    def test_usuario_sem_acesso_operacional_nao_consulta_nem_registra_movimentacao(self):
        self.autenticar(self.dentista)
        consulta = self.client.get("/api/movimentacoes-caixa/")
        self.assertEqual(consulta.status_code, 200)
        dados = consulta.data.get("results", []) if isinstance(consulta.data, dict) else consulta.data
        self.assertEqual(dados, [])

        resposta = self.client.post(
            "/api/movimentacoes-caixa/",
            {
                "caixa_id": self.caixa.id,
                "natureza": "ENTRADA",
                "valor": "10.00",
                "descricao": "Tentativa sem acesso operacional",
            },
            format="json",
        )
        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(MovimentacaoCaixa.objects.count(), 0)

    def test_movimentacao_de_caixa_nao_pode_ser_editada_ou_excluida_pela_api(self):
        self.autenticar(self.admin)
        criacao = self.client.post(
            "/api/movimentacoes-caixa/",
            {
                "caixa_id": self.caixa.id,
                "natureza": "ENTRADA",
                "valor": "10.00",
                "descricao": "Movimentação imutável",
            },
            format="json",
        )
        self.assertEqual(criacao.status_code, 201, criacao.data)
        movimentacao_id = criacao.data["id"]

        edicao = self.client.patch(
            f"/api/movimentacoes-caixa/{movimentacao_id}/",
            {"descricao": "Descrição alterada"},
            format="json",
        )
        exclusao = self.client.delete(
            f"/api/movimentacoes-caixa/{movimentacao_id}/"
        )

        self.assertEqual(edicao.status_code, 405)
        self.assertEqual(exclusao.status_code, 405)
        movimentacao = MovimentacaoCaixa.objects.get(pk=movimentacao_id)
        self.assertEqual(movimentacao.descricao, "Movimentação imutável")

    def test_admin_abre_caixa_pela_api(self):
        unidade = Unidade.objects.create(
            nome="Unidade Nova para Abertura API",
            codigo="TESTE-API-ABERTURA",
            limite_dinheiro_fisico=Decimal("2000.00"),
            limite_comprovante_despesa=Decimal("100.00"),
            prazo_prestacao_adiantamento_dias=7,
            criado_por=self.admin,
        )
        conceder_acesso_caixa(
            unidade_id=unidade.id,
            usuario_id=self.admin.id,
            administrador=self.admin,
        )
        self.autenticar(self.admin)

        resposta = self.client.post(
            "/api/caixas/abrir/",
            {
                "unidade_id": unidade.id,
                "fundo_inicial": "250.00",
                "observacao": "Abertura pela API",
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 201, resposta.data)
        caixa = Caixa.objects.get(unidade=unidade)
        self.assertEqual(caixa.status, Caixa.Status.ABERTO)
        self.assertEqual(caixa.aberto_por, self.admin)
        self.assertEqual(caixa.fundo_inicial, Decimal("250.00"))
        self.assertEqual(resposta.data["id"], caixa.id)

    def test_unidades_disponiveis_do_caixa_respeitam_acesso_operacional(self):
        self.autenticar(self.recepcionista)

        resposta = self.client.get("/api/caixas/unidades-disponiveis/")

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(
            [item["id"] for item in resposta.data],
            [self.unidade.id],
        )

    def test_usuario_sem_perfil_operacional_nao_abre_caixa_pela_api(self):
        self.autenticar(self.dentista)

        resposta = self.client.post(
            "/api/caixas/abrir/",
            {
                "unidade_id": self.unidade.id,
                "fundo_inicial": "100.00",
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 400, resposta.data)
        self.assertEqual(
            Caixa.objects.filter(status=Caixa.Status.ABERTO).count(),
            1,
        )

    def test_admin_fecha_caixa_pela_api(self):
        self.autenticar(self.admin)
        resposta = self.client.post(
            f"/api/caixas/{self.caixa.id}/fechar/",
            {
                "saldo_dinheiro_contado": "150.00",
                "observacao": "Fechamento realizado pelo ADMIN",
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.caixa.refresh_from_db()
        self.assertEqual(self.caixa.status, Caixa.Status.FECHADO)
        conferencia = ConferenciaCaixa.objects.get(caixa=self.caixa)
        self.assertEqual(
            conferencia.saldo_dinheiro_esperado,
            Decimal("150.00"),
        )
        self.assertEqual(
            conferencia.saldo_dinheiro_contado,
            Decimal("150.00"),
        )

    def test_recepcionista_autorizada_fecha_caixa_pela_api(self):
        self.autenticar(self.recepcionista)
        resposta = self.client.post(
            f"/api/caixas/{self.caixa.id}/fechar/",
            {"saldo_dinheiro_contado": "150.00"},
            format="json",
        )

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.caixa.refresh_from_db()
        self.assertEqual(self.caixa.status, Caixa.Status.FECHADO)
        self.assertEqual(
            ConferenciaCaixa.objects.filter(caixa=self.caixa).count(),
            1,
        )

    def test_usuario_sem_acesso_operacional_nao_fecha_caixa_pela_api(self):
        self.autenticar(self.dentista)
        resposta = self.client.post(
            f"/api/caixas/{self.caixa.id}/fechar/",
            {"saldo_dinheiro_contado": "150.00"},
            format="json",
        )

        self.assertIn(resposta.status_code, (400, 403, 404))
        self.caixa.refresh_from_db()
        self.assertEqual(self.caixa.status, Caixa.Status.ABERTO)
        self.assertFalse(
            ConferenciaCaixa.objects.filter(caixa=self.caixa).exists()
        )

    def test_fechamento_com_divergencia_sem_justificativa_e_rejeitado_pela_api(self):
        self.autenticar(self.admin)
        resposta = self.client.post(
            f"/api/caixas/{self.caixa.id}/fechar/",
            {"saldo_dinheiro_contado": "140.00"},
            format="json",
        )

        self.assertEqual(resposta.status_code, 400, resposta.data)
        self.caixa.refresh_from_db()
        self.assertEqual(self.caixa.status, Caixa.Status.ABERTO)
        self.assertFalse(
            ConferenciaCaixa.objects.filter(caixa=self.caixa).exists()
        )

    def test_caixa_ja_fechado_nao_aceita_novo_fechamento_pela_api(self):
        self.autenticar(self.admin)
        url = f"/api/caixas/{self.caixa.id}/fechar/"
        dados = {"saldo_dinheiro_contado": "150.00"}

        primeiro_fechamento = self.client.post(
            url,
            dados,
            format="json",
        )
        self.assertEqual(
            primeiro_fechamento.status_code,
            200,
            primeiro_fechamento.data,
        )

        segundo_fechamento = self.client.post(
            url,
            dados,
            format="json",
        )
        self.assertEqual(
            segundo_fechamento.status_code,
            400,
            segundo_fechamento.data,
        )
        self.assertEqual(
            ConferenciaCaixa.objects.filter(caixa=self.caixa).count(),
            1,
        )

    def test_admin_consulta_caixas_abertos_pela_api(self):
        self.autenticar(self.admin)

        resposta = self.client.get("/api/caixas/abertos/")

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(len(resposta.data), 1)

        caixa = resposta.data[0]
        self.assertEqual(caixa["id"], self.caixa.id)
        self.assertEqual(caixa["status"], Caixa.Status.ABERTO)
        self.assertEqual(caixa["unidade"], self.unidade.id)
        self.assertEqual(caixa["unidade_nome"], self.unidade.nome)
        self.assertEqual(caixa["aberto_por"], self.admin.id)
        self.assertEqual(caixa["responsavel_atual"], self.admin.id)

    def test_recepcionista_autorizada_consulta_caixas_abertos_pela_api(self):
        self.autenticar(self.recepcionista)

        resposta = self.client.get("/api/caixas/abertos/")

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(len(resposta.data), 1)
        self.assertEqual(resposta.data[0]["id"], self.caixa.id)

    def test_dentista_nao_consulta_caixas_abertos_pela_api(self):
        self.autenticar(self.dentista)

        resposta = self.client.get("/api/caixas/abertos/")

        self.assertIn(resposta.status_code, (403, 200), resposta.data)
        if resposta.status_code == 200:
            self.assertEqual(resposta.data, [])

    def test_usuario_sem_acesso_operacional_nao_consulta_caixas(self):
        outro_admin = Usuario.objects.create_user(
            email="outro_admin_caixa@teste.com",
            password="teste123",
            tipo="ADMIN",
        )

        self.autenticar(outro_admin)

        resposta = self.client.get("/api/caixas/abertos/")

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(resposta.data, [])

    def test_caixa_fechado_nao_aparece_na_consulta_de_abertos(self):
        self.autenticar(self.admin)

        fechamento = self.client.post(
            f"/api/caixas/{self.caixa.id}/fechar/",
            {"saldo_dinheiro_contado": "150.00"},
            format="json",
        )
        self.assertEqual(fechamento.status_code, 200, fechamento.data)

        resposta = self.client.get("/api/caixas/abertos/")

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(resposta.data, [])


    def test_admin_consulta_resumo_do_caixa_pela_api(self):
        self.autenticar(self.admin)

        resposta = self.client.get(
            f"/api/caixas/{self.caixa.id}/resumo/"
        )

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(resposta.data["caixa_id"], self.caixa.id)
        self.assertEqual(resposta.data["status"], Caixa.Status.ABERTO)
        self.assertEqual(
            Decimal(resposta.data["fundo_inicial"]),
            Decimal("150.00"),
        )
        self.assertEqual(
            Decimal(resposta.data["saldo_dinheiro_esperado"]),
            Decimal("150.00"),
        )
        self.assertEqual(Decimal(resposta.data["pix_liquido"]), Decimal("0.00"))

    def test_recepcionista_autorizada_consulta_resumo_do_caixa(self):
        self.autenticar(self.recepcionista)

        resposta = self.client.get(
            f"/api/caixas/{self.caixa.id}/resumo/"
        )

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(resposta.data["caixa_id"], self.caixa.id)

    def test_resumo_separa_formas_de_pagamento_e_considera_estorno(self):
        self.autenticar(self.admin)

        operadora = OperadoraCartao.objects.create(
            nome="Operadora Teste Resumo",
        )
        maquininha = Maquininha.objects.create(
            unidade=self.unidade,
            operadora=operadora,
            identificacao="MAQ-TESTE-RESUMO",
            criado_por=self.admin,
        )

        for modalidade in ("DEBITO", "CREDITO"):
            TaxaCartao.objects.create(
                maquininha=maquininha,
                modalidade=modalidade,
                numero_parcelas=1,
                percentual=Decimal("0.0000"),
                tarifa_fixa=Decimal("0.00"),
                prazo_recebimento_dias=30,
                vigencia_inicio=date.today(),
            )

        formas = (
            ("DINHEIRO", "10.00"),
            ("PIX", "10.00"),
            ("DEBITO", "10.00"),
            ("CREDITO", "10.00"),
        )

        for forma_pagamento, valor in formas:
            dados_pagamento = {
                "conta": self.conta.id,
                "valor": valor,
                "forma_pagamento": forma_pagamento,
                "data_pagamento": str(date.today()),
                "caixa_id": self.caixa.id,
            }

            if forma_pagamento in ("DEBITO", "CREDITO"):
                dados_pagamento["maquininha_id"] = maquininha.id

            if forma_pagamento == "CREDITO":
                dados_pagamento["numero_parcelas"] = 1

            resposta_pagamento = self.client.post(
                "/api/pagamentos/",
                dados_pagamento,
            )
            self.assertEqual(
                resposta_pagamento.status_code,
                201,
                resposta_pagamento.data,
            )

        pagamento_pix = Pagamento.objects.get(
            forma_pagamento="PIX",
        )

        resposta_estorno = self.client.post(
            f"/api/pagamentos/{pagamento_pix.id}/estornar/",
            {
                "valor": "4.00",
                "motivo": "Teste de estorno parcial no resumo",
            },
            format="json",
        )
        self.assertEqual(
            resposta_estorno.status_code,
            201,
            resposta_estorno.data,
        )

        resposta = self.client.get(
            f"/api/caixas/{self.caixa.id}/resumo/"
        )

        self.assertEqual(resposta.status_code, 200, resposta.data)

        dados = resposta.data
        self.assertEqual(
            Decimal(dados["dinheiro_entradas"]),
            Decimal("10.00"),
        )
        self.assertEqual(
            Decimal(dados["saldo_dinheiro_esperado"]),
            Decimal("160.00"),
        )
        self.assertEqual(
            Decimal(dados["pix_entradas"]),
            Decimal("10.00"),
        )
        self.assertEqual(
            Decimal(dados["pix_estornos"]),
            Decimal("4.00"),
        )
        self.assertEqual(
            Decimal(dados["pix_liquido"]),
            Decimal("6.00"),
        )
        self.assertEqual(
            Decimal(dados["debito_liquido"]),
            Decimal("10.00"),
        )
        self.assertEqual(
            Decimal(dados["credito_liquido"]),
            Decimal("10.00"),
        )

    def test_resumo_nao_disponivel_sem_acesso_ou_com_caixa_fechado(self):
        outro_admin = Usuario.objects.create_user(
            email="outro_admin_resumo@teste.com",
            password="teste123",
            tipo="ADMIN",
        )
        self.autenticar(outro_admin)

        sem_acesso = self.client.get(
            f"/api/caixas/{self.caixa.id}/resumo/"
        )
        self.assertEqual(sem_acesso.status_code, 404)

        self.autenticar(self.admin)
        fechamento = self.client.post(
            f"/api/caixas/{self.caixa.id}/fechar/",
            {"saldo_dinheiro_contado": "150.00"},
            format="json",
        )
        self.assertEqual(fechamento.status_code, 200, fechamento.data)

        resumo_fechado = self.client.get(
            f"/api/caixas/{self.caixa.id}/resumo/"
        )
        self.assertEqual(resumo_fechado.status_code, 400)


class RecebiveisCartaoAPITests(TestCase):

    def setUp(self):
        self.admin = Usuario.objects.create_user(
            email="admin_recebiveis_api@teste.com",
            password="teste123",
            tipo="ADMIN",
        )
        self.sem_permissao = Usuario.objects.create_user(
            email="sem_permissao_recebiveis@teste.com",
            password="teste123",
            tipo="ADMIN",
        )

        permissoes = [
            ("recebivelcartao", "view"),
            ("recebivelcartao", "add"),
            ("recebivelcartao", "change"),
            ("estornorecebivelcartao", "view"),
            ("estornorecebivelcartao", "add"),
            ("estornorecebivelcartao", "change"),
        ]
        objetos = [
            Permission.objects.get(
                content_type__app_label="financeiro",
                content_type__model=modelo,
                codename=f"{operacao}_{modelo}",
            )
            for modelo, operacao in permissoes
        ]
        self.admin.user_permissions.add(*objetos)

        paciente = Paciente.objects.create(
            nome_completo="Paciente API Cartão",
            telefone="91988887777",
        )
        conta = ContaReceber.objects.create(
            paciente=paciente,
            descricao="Tratamento pago com cartão",
            valor_original=Decimal("100.00"),
            data_vencimento=date.today() + timedelta(days=10),
        )
        self.pagamento = Pagamento.objects.create(
            conta=conta,
            valor=Decimal("100.00"),
            forma_pagamento=Pagamento.FormaPagamento.CARTAO_CREDITO,
            registrado_por=self.admin,
        )
        unidade = Unidade.objects.create(nome="Unidade API Cartão")
        operadora = OperadoraCartao.objects.create(
            nome="Operadora API Cartão",
        )
        maquininha = Maquininha.objects.create(
            unidade=unidade,
            operadora=operadora,
            identificacao="POS-API-001",
            apelido="Principal API",
        )
        taxa = TaxaCartao.objects.create(
            maquininha=maquininha,
            modalidade=TaxaCartao.Modalidade.CREDITO,
            numero_parcelas=1,
            percentual=Decimal("2.5000"),
            tarifa_fixa=Decimal("0.00"),
            prazo_recebimento_dias=30,
            vigencia_inicio=date(2026, 1, 1),
        )
        self.recebivel = RecebivelCartao.objects.create(
            pagamento=self.pagamento,
            maquininha=maquininha,
            taxa_cartao=taxa,
            numero_parcela=1,
            total_parcelas=1,
            valor_bruto=Decimal("100.00"),
            percentual_taxa=Decimal("2.5000"),
            tarifa_fixa_rateada=Decimal("0.00"),
            valor_taxa=Decimal("2.50"),
            valor_liquido_previsto=Decimal("97.50"),
            prazo_recebimento_dias=30,
            data_prevista_recebimento=date(2027, 1, 7),
        )

        self.client = APIClient()

    def autenticar(self, usuario):
        self.client.force_authenticate(user=usuario)

    def test_admin_com_permissao_consulta_recebiveis(self):
        self.autenticar(self.admin)

        resposta = self.client.get("/api/recebiveis-cartao/")

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(len(resposta.data), 1)
        self.assertEqual(
            Decimal(resposta.data[0]["valor_bruto"]),
            Decimal("100.00"),
        )
        self.assertEqual(
            resposta.data[0]["maquininha_nome"],
            "Principal API",
        )

    def test_admin_com_permissao_consulta_estornos(self):
        self.autenticar(self.admin)

        resposta = self.client.get("/api/estornos-recebiveis-cartao/")

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(len(resposta.data), 0)

    def test_usuario_sem_permissao_nao_consulta_recebiveis(self):
        self.autenticar(self.sem_permissao)

        resposta = self.client.get("/api/recebiveis-cartao/")

        self.assertEqual(resposta.status_code, 403)

    def test_usuario_sem_permissao_nao_consulta_estornos(self):
        self.autenticar(self.sem_permissao)

        resposta = self.client.get("/api/estornos-recebiveis-cartao/")

        self.assertEqual(resposta.status_code, 403)

    def test_endpoints_nao_permitem_escrita(self):
        self.autenticar(self.admin)

        urls = [
            "/api/recebiveis-cartao/",
            f"/api/recebiveis-cartao/{self.recebivel.pk}/",
            "/api/estornos-recebiveis-cartao/",
            "/api/estornos-recebiveis-cartao/1/",
        ]

        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(
                    self.client.post(url, {}, format="json").status_code,
                    405,
                )

        for url in urls[1::2]:
            with self.subTest(url=url):
                self.assertEqual(
                    self.client.put(url, {}, format="json").status_code,
                    405,
                )
                self.assertEqual(
                    self.client.patch(url, {}, format="json").status_code,
                    405,
                )
                self.assertEqual(
                    self.client.delete(url).status_code,
                    405,
                )

    def test_admin_consulta_estorno_real_de_recebivel(self):
        from apps.financeiro.services import registrar_estorno_pagamento

        estorno = registrar_estorno_pagamento(
            pagamento_id=self.pagamento.pk,
            valor=Decimal("25.00"),
            motivo="Teste de consulta do estorno pela API",
            usuario=self.admin,
        )

        self.autenticar(self.admin)

        resposta = self.client.get("/api/estornos-recebiveis-cartao/")

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(len(resposta.data), 1)

        distribuicao = resposta.data[0]

        self.assertEqual(distribuicao["estorno"], estorno.pk)
        self.assertEqual(distribuicao["recebivel"], self.recebivel.pk)
        self.assertEqual(distribuicao["pagamento"], self.pagamento.pk)
        self.assertEqual(
            Decimal(distribuicao["valor_bruto"]),
            Decimal("25.00"),
        )
        self.assertEqual(
            distribuicao["status_recebivel_no_estorno"],
            "PREVISTO",
        )


class RelatorioResultadoFinanceiroAPITests(TestCase):

    def setUp(self):
        from django.utils import timezone
        from apps.financeiro.models import (
            Fornecedor,
            CategoriaDespesa,
        )

        from zoneinfo import ZoneInfo

        self.hoje = timezone.localdate(
            timezone.now(),
            timezone=ZoneInfo("America/Sao_Paulo"),
        )
        self.usuario = Usuario.objects.create_user(
            email="relatorio_resultado@teste.com",
            password="teste123",
            tipo="ADMIN",
        )

        modelos = [
            "contareceber",
            "pagamento",
            "despesa",
            "rateiodespesa",
            "contapagar",
            "parcelapagar",
            "pagamentopagar",
            "estornopagamentopagar",
        ]

        permissoes = Permission.objects.filter(
            content_type__app_label="financeiro",
            content_type__model__in=modelos,
        )
        self.usuario.user_permissions.add(*permissoes)

        self.cliente = APIClient()
        self.cliente.force_authenticate(user=self.usuario)
        self.url = "/api/relatorios/resultado/"

        self.unidade = Unidade.objects.create(
            nome="Unidade Relatório Resultado",
        )

        self.paciente = Paciente.objects.create(
            nome_completo="Paciente Relatório Resultado",
            telefone="11999999999",
        )

        self.conta_receber = ContaReceber.objects.create(
            paciente=self.paciente,
            descricao="Tratamento odontológico",
            valor_original=Decimal("100.00"),
            data_vencimento=self.hoje,
        )

        self.pagamento = Pagamento.objects.create(
            conta=self.conta_receber,
            valor=Decimal("100.00"),
            forma_pagamento=Pagamento.FormaPagamento.TRANSFERENCIA,
            data_pagamento=self.hoje,
            registrado_por=self.usuario,
        )

        self.fornecedor = Fornecedor.objects.create(
            tipo_pessoa="JURIDICA",
            documento="12345678000195",
            nome="Fornecedor Teste Resultado",
            criado_por=self.usuario,
        )

        self.categoria = CategoriaDespesa.objects.create(
            nome="Categoria Teste Resultado",
        )

    def test_calcula_resultado_liquido_com_recebimentos_e_estornos(self):
        from apps.financeiro.services import (
            registrar_estorno_pagamento,
            criar_despesa,
            confirmar_despesa,
            gerar_conta_pagar,
            registrar_pagamento_pagar,
            estornar_pagamento_pagar,
        )

        registrar_estorno_pagamento(
            pagamento_id=self.pagamento.pk,
            valor=Decimal("25.00"),
            motivo="Estorno de teste",
            usuario=self.usuario,
        )

        despesa = criar_despesa(
            usuario=self.usuario,
            fornecedor_id=self.fornecedor.pk,
            categoria_id=self.categoria.pk,
            descricao="Despesa de teste do relatório",
            valor_total=Decimal("80.00"),
            data_emissao=self.hoje,
            data_vencimento=self.hoje,
            rateios=[
                {
                    "unidade_id": self.unidade.pk,
                    "valor": Decimal("80.00"),
                }
            ],
        )

        confirmar_despesa(
            despesa_id=despesa.pk,
            usuario=self.usuario,
        )

        conta_pagar = gerar_conta_pagar(
            despesa_id=despesa.pk,
            usuario=self.usuario,
            parcelas=[
                {
                    "numero": 1,
                    "valor": Decimal("80.00"),
                    "data_vencimento": self.hoje,
                }
            ],
        )

        parcela = conta_pagar.parcelas.get()

        pagamento_fornecedor = registrar_pagamento_pagar(
            parcela_id=parcela.pk,
            valor=Decimal("80.00"),
            forma_pagamento="PIX",
            origem="EXTERNO",
            usuario=self.usuario,
            data_pagamento=self.hoje,
        )

        estornar_pagamento_pagar(
            pagamento_id=pagamento_fornecedor.pk,
            valor=Decimal("20.00"),
            motivo="Devolução de teste",
            origem_devolucao="EXTERNO",
            forma_devolucao="PIX",
            usuario=self.usuario,
            data_estorno=self.hoje,
        )

        resposta = self.cliente.get(
            self.url,
            {
                "inicio": self.hoje.isoformat(),
                "fim": self.hoje.isoformat(),
            },
        )

        self.assertEqual(resposta.status_code, 200, resposta.data)

        resumo = resposta.data["resumo"]

        self.assertEqual(
            Decimal(str(resumo["recebimentos_brutos"])),
            Decimal("100.00"),
        )
        self.assertEqual(
            Decimal(str(resumo["estornos_recebimentos"])),
            Decimal("25.00"),
        )
        self.assertEqual(
            Decimal(str(resumo["recebimentos_liquidos"])),
            Decimal("75.00"),
        )
        self.assertEqual(
            Decimal(str(resumo["pagamentos_fornecedores_brutos"])),
            Decimal("80.00"),
        )
        self.assertEqual(
            Decimal(str(resumo["estornos_fornecedores"])),
            Decimal("20.00"),
        )
        self.assertEqual(
            Decimal(str(resumo["pagamentos_fornecedores_liquidos"])),
            Decimal("60.00"),
        )
        self.assertEqual(
            Decimal(str(resumo["resultado_liquido"])),
            Decimal("15.00"),
        )

        evolucao = resposta.data["evolucao_mensal"]
        self.assertEqual(len(evolucao), 1)
        self.assertEqual(
            evolucao[0]["mes"],
            self.hoje.strftime("%Y-%m"),
        )
        self.assertEqual(
            Decimal(str(evolucao[0]["receita_liquida"])),
            Decimal("75.00"),
        )
        self.assertEqual(
            Decimal(str(evolucao[0]["despesas_liquidas"])),
            Decimal("60.00"),
        )
        self.assertEqual(
            Decimal(str(evolucao[0]["resultado"])),
            Decimal("15.00"),
        )

    def test_estorno_as_23h30_sp_pertence_ao_dia_local(self):
        from zoneinfo import ZoneInfo
        from apps.financeiro.services import registrar_estorno_pagamento

        estorno = registrar_estorno_pagamento(
            pagamento_id=self.pagamento.pk,
            valor=Decimal("25.00"),
            motivo="Teste de limite do dia em São Paulo",
            usuario=self.usuario,
        )

        dia = self.hoje
        timestamp_utc = datetime.combine(
            dia + timedelta(days=1),
            datetime.min.time().replace(hour=2, minute=30),
            tzinfo=ZoneInfo("UTC"),
        )

        EstornoPagamento.objects.filter(pk=estorno.pk).update(
            criado_em=timestamp_utc,
        )

        resposta_dia_local = self.cliente.get(
            self.url,
            {
                "inicio": dia.isoformat(),
                "fim": dia.isoformat(),
            },
        )
        self.assertEqual(
            resposta_dia_local.status_code,
            200,
            resposta_dia_local.data,
        )
        self.assertEqual(
            Decimal(str(
                resposta_dia_local.data["resumo"]["estornos_recebimentos"]
            )),
            Decimal("25.00"),
        )
        self.assertEqual(
            resposta_dia_local.data["resumo"]["quantidade_estornos_recebimentos"],
            1,
        )

        dia_seguinte = dia + timedelta(days=1)
        resposta_dia_seguinte = self.cliente.get(
            self.url,
            {
                "inicio": dia_seguinte.isoformat(),
                "fim": dia_seguinte.isoformat(),
            },
        )
        self.assertEqual(
            resposta_dia_seguinte.status_code,
            200,
            resposta_dia_seguinte.data,
        )
        self.assertEqual(
            Decimal(str(
                resposta_dia_seguinte.data["resumo"]["estornos_recebimentos"]
            )),
            Decimal("0.00"),
        )

    def test_rejeita_periodo_invertido_e_operacoes_de_escrita(self):
        amanha = self.hoje + timedelta(days=1)

        resposta = self.cliente.get(
            self.url,
            {
                "inicio": amanha.isoformat(),
                "fim": self.hoje.isoformat(),
            },
        )
        self.assertEqual(resposta.status_code, 400, resposta.data)

        resposta = self.cliente.post(self.url, {}, format="json")
        self.assertEqual(resposta.status_code, 403)

        resposta = self.cliente.put(self.url, {}, format="json")
        self.assertEqual(resposta.status_code, 403)

        resposta = self.cliente.patch(self.url, {}, format="json")
        self.assertEqual(resposta.status_code, 403)

        resposta = self.cliente.delete(self.url)
        self.assertEqual(resposta.status_code, 403)

    def test_bloqueia_usuario_sem_todas_as_permissoes_de_consulta(self):
        permissao = Permission.objects.get(
            content_type__app_label="financeiro",
            content_type__model="estornopagamentopagar",
            codename="view_estornopagamentopagar",
        )

        self.usuario.user_permissions.remove(permissao)

        usuario_atualizado = Usuario.objects.get(pk=self.usuario.pk)
        cliente = APIClient()
        cliente.force_authenticate(user=usuario_atualizado)

        resposta = cliente.get(self.url)

        self.assertEqual(resposta.status_code, 403, resposta.data)


class RelatorioFluxoCaixaAPITests(TestCase):

    def setUp(self):
        self.usuario = Usuario.objects.create_user(
            email="relatorio_fluxo_fuso@teste.com",
            password="teste123",
            tipo="ADMIN",
        )

        permissoes = Permission.objects.filter(
            content_type__app_label="financeiro",
            content_type__model__in=[
                "movimentacaocaixa",
                "acessocaixa",
            ],
            codename__in=[
                "view_movimentacaocaixa",
                "change_acessocaixa",
            ],
        )
        self.usuario.user_permissions.add(*permissoes)

        self.cliente = APIClient()
        self.cliente.force_authenticate(user=self.usuario)
        self.url = "/api/relatorios/fluxo-caixa/"

        self.unidade = Unidade.objects.create(
            nome="Unidade Teste Fluxo Fuso",
            codigo="TESTE-FLUXO-FUSO",
            limite_dinheiro_fisico=Decimal("2000.00"),
            limite_comprovante_despesa=Decimal("100.00"),
            prazo_prestacao_adiantamento_dias=7,
            criado_por=self.usuario,
        )

        conceder_acesso_caixa(
            unidade_id=self.unidade.pk,
            usuario_id=self.usuario.pk,
            administrador=self.usuario,
        )

        self.caixa = None

    def test_abertura_e_movimentacao_as_23h30_sp_pertencem_ao_dia_local(self):
        from zoneinfo import ZoneInfo
        from apps.financeiro.services import registrar_movimentacao_caixa

        dia = date(2026, 12, 10)
        instante = datetime(2026, 12, 11, 2, 30, tzinfo=ZoneInfo("UTC"))

        with patch("django.utils.timezone.now", return_value=instante):
            self.caixa = abrir_caixa(
                unidade_id=self.unidade.pk,
                usuario=self.usuario,
                fundo_inicial=Decimal("150.00"),
                observacao="Teste de fuso do fluxo de caixa",
            )
            registrar_movimentacao_caixa(
                caixa_id=self.caixa.pk,
                usuario=self.usuario,
                natureza=MovimentacaoCaixa.Natureza.ENTRADA,
                origem=MovimentacaoCaixa.Origem.MOVIMENTACAO_AVULSA,
                forma_pagamento=MovimentacaoCaixa.FormaPagamento.DINHEIRO,
                valor=Decimal("30.00"),
                descricao="Entrada de teste às 23h30 de São Paulo",
            )

        resposta_dia = self.cliente.get(
            self.url,
            {
                "inicio": dia.isoformat(),
                "fim": dia.isoformat(),
                "unidade_id": self.unidade.pk,
            },
        )
        self.assertEqual(resposta_dia.status_code, 200, resposta_dia.data)

        resumo_dia = resposta_dia.data["resumo"]

        self.assertEqual(resumo_dia["quantidade_movimentacoes"], 1)
        self.assertEqual(resumo_dia["quantidade_caixas_abertos_no_periodo"], 1)
        self.assertEqual(
            Decimal(str(resumo_dia["total_entradas"])),
            Decimal("30.00"),
        )
        self.assertEqual(
            Decimal(str(
                resumo_dia["saldo_fisico_em_caixas_abertos_ate_fim"]
            )),
            Decimal("180.00"),
        )
        self.assertEqual(len(resposta_dia.data["movimentacoes"]), 1)

        dia_seguinte = dia + timedelta(days=1)
        resposta_dia_seguinte = self.cliente.get(
            self.url,
            {
                "inicio": dia_seguinte.isoformat(),
                "fim": dia_seguinte.isoformat(),
                "unidade_id": self.unidade.pk,
            },
        )
        self.assertEqual(
            resposta_dia_seguinte.status_code,
            200,
            resposta_dia_seguinte.data,
        )

        resumo_seguinte = resposta_dia_seguinte.data["resumo"]

        self.assertEqual(resumo_seguinte["quantidade_movimentacoes"], 0)
        self.assertEqual(
            resumo_seguinte["quantidade_caixas_abertos_no_periodo"],
            0,
        )
        self.assertEqual(
            Decimal(str(
                resumo_seguinte["saldo_fisico_em_caixas_abertos_ate_fim"]
            )),
            Decimal("180.00"),
        )
        self.assertEqual(resposta_dia_seguinte.data["movimentacoes"], [])



class RelatorioReceitasAPITests(TestCase):

    def setUp(self):
        self.usuario = Usuario.objects.create_user(
            email="relatorio_receitas_periodos@teste.com",
            password="teste123",
            tipo="ADMIN",
        )

        permissoes = Permission.objects.filter(
            content_type__app_label="financeiro",
        )
        self.usuario.user_permissions.add(*permissoes)

        self.cliente = APIClient()
        self.cliente.force_authenticate(user=self.usuario)
        self.url = "/api/relatorios/receitas/"

        self.paciente = Paciente.objects.create(
            nome_completo="Paciente Relatório Receitas Períodos",
            telefone="11988887777",
        )

        self.conta = ContaReceber.objects.create(
            paciente=self.paciente,
            descricao="Recebimento para teste de períodos",
            valor_original=Decimal("100.00"),
            data_vencimento=date(2026, 11, 20),
        )

        self.pagamento = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("100.00"),
            forma_pagamento=Pagamento.FormaPagamento.TRANSFERENCIA,
            data_pagamento=date(2026, 11, 20),
            registrado_por=self.usuario,
        )

    def test_pagamento_e_estorno_em_meses_diferentes(self):
        from django.utils import timezone
        from apps.financeiro.services import registrar_estorno_pagamento

        data_estorno = datetime(
            2026, 12, 5, 12, 0,
            tzinfo=timezone.get_fixed_timezone(-180),
        )

        with patch(
            "django.utils.timezone.now",
            return_value=data_estorno,
        ):
            registrar_estorno_pagamento(
                pagamento_id=self.pagamento.pk,
                valor=Decimal("25.00"),
                motivo="Estorno registrado em dezembro.",
                usuario=self.usuario,
            )

        novembro = self.cliente.get(
            self.url,
            {
                "inicio": "2026-11-01",
                "fim": "2026-11-30",
            },
        )
        self.assertEqual(novembro.status_code, 200, novembro.data)

        resumo_novembro = novembro.data["resumo"]

        self.assertEqual(
            Decimal(str(resumo_novembro["recebimentos_brutos"])),
            Decimal("100.00"),
        )
        self.assertEqual(
            Decimal(str(resumo_novembro["estornos"])),
            Decimal("0.00"),
        )
        self.assertEqual(
            Decimal(str(resumo_novembro["recebimentos_liquidos"])),
            Decimal("100.00"),
        )
        self.assertEqual(resumo_novembro["quantidade_pagamentos"], 1)
        self.assertEqual(resumo_novembro["quantidade_estornos"], 0)

        dezembro = self.cliente.get(
            self.url,
            {
                "inicio": "2026-12-01",
                "fim": "2026-12-31",
            },
        )
        self.assertEqual(dezembro.status_code, 200, dezembro.data)

        resumo_dezembro = dezembro.data["resumo"]

        self.assertEqual(
            Decimal(str(resumo_dezembro["recebimentos_brutos"])),
            Decimal("0.00"),
        )
        self.assertEqual(
            Decimal(str(resumo_dezembro["estornos"])),
            Decimal("25.00"),
        )
        self.assertEqual(
            Decimal(str(resumo_dezembro["recebimentos_liquidos"])),
            Decimal("-25.00"),
        )
        self.assertEqual(resumo_dezembro["quantidade_pagamentos"], 0)
        self.assertEqual(resumo_dezembro["quantidade_estornos"], 1)


class RelatorioDespesasAPITests(TestCase):

    def setUp(self):
        from apps.financeiro.models import Fornecedor, CategoriaDespesa

        self.usuario = Usuario.objects.create_user(
            email="relatorio_despesas_cancelamento@teste.com",
            password="teste123",
            tipo="ADMIN",
        )

        modelos = [
            "despesa",
            "rateiodespesa",
            "contapagar",
            "parcelapagar",
            "pagamentopagar",
            "estornopagamentopagar",
        ]

        permissoes = Permission.objects.filter(
            content_type__app_label="financeiro",
            content_type__model__in=modelos,
        )
        self.usuario.user_permissions.add(*permissoes)

        self.cliente = APIClient()
        self.cliente.force_authenticate(user=self.usuario)
        self.url = "/api/relatorios/despesas/"

        self.unidade = Unidade.objects.create(
            nome="Unidade Relatório Despesas Cancelamento",
        )

        self.fornecedor = Fornecedor.objects.create(
            tipo_pessoa="JURIDICA",
            documento="12345678000195",
            nome="Fornecedor Relatório Despesas Cancelamento",
            criado_por=self.usuario,
        )

        self.categoria = CategoriaDespesa.objects.create(
            nome="Categoria Relatório Despesas Cancelamento",
        )

    def _criar_despesa(self, descricao, valor):
        from apps.financeiro.services import criar_despesa

        return criar_despesa(
            usuario=self.usuario,
            fornecedor_id=self.fornecedor.pk,
            categoria_id=self.categoria.pk,
            descricao=descricao,
            valor_total=Decimal(valor),
            data_emissao=date(2026, 11, 10),
            data_vencimento=date(2026, 12, 20),
            rateios=[
                {
                    "unidade_id": self.unidade.pk,
                    "valor": Decimal(valor),
                }
            ],
        )

    def test_cancelamento_de_despesa_confirmada_aparece_no_mes_do_evento(self):
        from django.utils import timezone
        from apps.financeiro.services import (
            confirmar_despesa,
            cancelar_despesa,
        )

        fuso = timezone.get_fixed_timezone(-180)

        despesa_confirmada = self._criar_despesa(
            "Despesa confirmada em novembro e cancelada em dezembro",
            "300.00",
        )

        data_confirmacao = datetime(
            2026, 11, 15, 12, 0,
            tzinfo=fuso,
        )
        with patch(
            "django.utils.timezone.now",
            return_value=data_confirmacao,
        ):
            confirmar_despesa(
                despesa_id=despesa_confirmada.pk,
                usuario=self.usuario,
            )

        data_cancelamento = datetime(
            2026, 12, 5, 12, 0,
            tzinfo=fuso,
        )
        with patch(
            "django.utils.timezone.now",
            return_value=data_cancelamento,
        ):
            cancelar_despesa(
                despesa_id=despesa_confirmada.pk,
                usuario=self.usuario,
                motivo="Cancelamento de teste em dezembro.",
            )

        despesa_rascunho = self._criar_despesa(
            "Rascunho cancelado em dezembro",
            "80.00",
        )

        data_cancelamento_rascunho = datetime(
            2026, 12, 8, 12, 0,
            tzinfo=fuso,
        )
        with patch(
            "django.utils.timezone.now",
            return_value=data_cancelamento_rascunho,
        ):
            cancelar_despesa(
                despesa_id=despesa_rascunho.pk,
                usuario=self.usuario,
                motivo="Cancelamento de rascunho de teste.",
            )

        novembro = self.cliente.get(
            self.url,
            {
                "inicio": "2026-11-01",
                "fim": "2026-11-30",
            },
        )
        self.assertEqual(novembro.status_code, 200, novembro.data)

        resumo_novembro = novembro.data["resumo"]
        self.assertEqual(
            Decimal(str(resumo_novembro["obrigacoes_confirmadas"])),
            Decimal("300.00"),
        )
        self.assertEqual(
            Decimal(str(resumo_novembro["cancelamentos_no_periodo"])),
            Decimal("0.00"),
        )
        self.assertEqual(
            resumo_novembro["quantidade_cancelamentos"],
            0,
        )

        dezembro = self.cliente.get(
            self.url,
            {
                "inicio": "2026-12-01",
                "fim": "2026-12-31",
            },
        )
        self.assertEqual(dezembro.status_code, 200, dezembro.data)

        resumo_dezembro = dezembro.data["resumo"]
        self.assertEqual(
            Decimal(str(resumo_dezembro["obrigacoes_confirmadas"])),
            Decimal("0.00"),
        )
        self.assertEqual(
            Decimal(str(resumo_dezembro["cancelamentos_no_periodo"])),
            Decimal("300.00"),
        )
        self.assertEqual(
            resumo_dezembro["quantidade_cancelamentos"],
            1,
        )


    def test_pagamento_e_devolucao_em_periodos_diferentes(self):
        from apps.financeiro.services import (
            confirmar_despesa,
            gerar_conta_pagar,
            registrar_pagamento_pagar,
            estornar_pagamento_pagar,
        )

        despesa = self._criar_despesa(
            "Despesa confirmada em novembro e paga em dezembro",
            "300.00",
        )

        data_confirmacao = datetime(
            2026, 11, 15, 12, 0,
            tzinfo=__import__(
                "django.utils.timezone",
                fromlist=["get_fixed_timezone"],
            ).get_fixed_timezone(-180),
        )

        with patch(
            "django.utils.timezone.now",
            return_value=data_confirmacao,
        ):
            confirmar_despesa(
                despesa_id=despesa.pk,
                usuario=self.usuario,
            )

        conta = gerar_conta_pagar(
            despesa_id=despesa.pk,
            usuario=self.usuario,
            parcelas=[
                {
                    "numero": 1,
                    "valor": Decimal("300.00"),
                    "data_vencimento": date(2026, 12, 20),
                }
            ],
        )

        parcela = conta.parcelas.get()

        pagamento = registrar_pagamento_pagar(
            parcela_id=parcela.pk,
            valor=Decimal("300.00"),
            forma_pagamento="PIX",
            origem="EXTERNO",
            usuario=self.usuario,
            data_pagamento=date(2026, 12, 10),
        )

        estornar_pagamento_pagar(
            pagamento_id=pagamento.pk,
            valor=Decimal("50.00"),
            motivo="Devolução registrada em janeiro.",
            origem_devolucao="EXTERNO",
            forma_devolucao="PIX",
            usuario=self.usuario,
            data_estorno=date(2027, 1, 5),
        )

        novembro = self.cliente.get(
            self.url,
            {
                "inicio": "2026-11-01",
                "fim": "2026-11-30",
            },
        )
        self.assertEqual(novembro.status_code, 200, novembro.data)

        resumo_novembro = novembro.data["resumo"]

        self.assertEqual(
            Decimal(str(resumo_novembro["obrigacoes_confirmadas"])),
            Decimal("300.00"),
        )
        self.assertEqual(
            Decimal(str(resumo_novembro["pagamentos_brutos"])),
            Decimal("0.00"),
        )
        self.assertEqual(
            Decimal(str(resumo_novembro["estornos"])),
            Decimal("0.00"),
        )
        self.assertEqual(
            Decimal(str(resumo_novembro["valor_contas_a_pagar_ativas"])),
            Decimal("300.00"),
        )
        self.assertEqual(
            Decimal(str(resumo_novembro["saldo_atual_contas_a_pagar"])),
            Decimal("50.00"),
        )

        dezembro = self.cliente.get(
            self.url,
            {
                "inicio": "2026-12-01",
                "fim": "2026-12-31",
            },
        )
        self.assertEqual(dezembro.status_code, 200, dezembro.data)

        resumo_dezembro = dezembro.data["resumo"]

        self.assertEqual(
            Decimal(str(resumo_dezembro["obrigacoes_confirmadas"])),
            Decimal("0.00"),
        )
        self.assertEqual(
            Decimal(str(resumo_dezembro["pagamentos_brutos"])),
            Decimal("300.00"),
        )
        self.assertEqual(
            Decimal(str(resumo_dezembro["estornos"])),
            Decimal("0.00"),
        )
        self.assertEqual(
            Decimal(str(resumo_dezembro["valor_contas_a_pagar_ativas"])),
            Decimal("0.00"),
        )

        janeiro = self.cliente.get(
            self.url,
            {
                "inicio": "2027-01-01",
                "fim": "2027-01-31",
            },
        )
        self.assertEqual(janeiro.status_code, 200, janeiro.data)

        resumo_janeiro = janeiro.data["resumo"]

        self.assertEqual(
            Decimal(str(resumo_janeiro["pagamentos_brutos"])),
            Decimal("0.00"),
        )
        self.assertEqual(
            Decimal(str(resumo_janeiro["estornos"])),
            Decimal("50.00"),
        )
        self.assertEqual(
            Decimal(str(resumo_janeiro["desembolsos_liquidos"])),
            Decimal("-50.00"),
        )


class RelatorioCartoesAPITests(TestCase):

    def setUp(self):
        from django.utils import timezone

        from zoneinfo import ZoneInfo

        self.hoje = timezone.localdate(
            timezone.now(),
            timezone=ZoneInfo("America/Sao_Paulo"),
        )

        self.usuario = Usuario.objects.create_user(
            email="relatorio_cartoes@teste.com",
            password="teste123",
            tipo="ADMIN",
        )

        permissoes = Permission.objects.filter(
            content_type__app_label="financeiro",
            content_type__model__in=[
                "recebivelcartao",
                "estornorecebivelcartao",
            ],
            codename__in=[
                "view_recebivelcartao",
                "view_estornorecebivelcartao",
            ],
        )
        self.usuario.user_permissions.add(*permissoes)

        self.cliente = APIClient()
        self.cliente.force_authenticate(user=self.usuario)
        self.url = "/api/relatorios/cartoes/"

        paciente = Paciente.objects.create(
            nome_completo="Paciente Relatório Cartões",
            telefone="11988887777",
        )

        conta = ContaReceber.objects.create(
            paciente=paciente,
            descricao="Pagamento de teste com cartão",
            valor_original=Decimal("100.00"),
            data_vencimento=self.hoje,
        )

        self.pagamento = Pagamento.objects.create(
            conta=conta,
            valor=Decimal("100.00"),
            forma_pagamento=Pagamento.FormaPagamento.CARTAO_CREDITO,
            data_pagamento=self.hoje,
            registrado_por=self.usuario,
        )

        self.unidade = Unidade.objects.create(
            nome="Unidade Relatório Cartões",
        )

        self.operadora = OperadoraCartao.objects.create(
            nome="Operadora Relatório Cartões",
        )

        self.maquininha = Maquininha.objects.create(
            unidade=self.unidade,
            operadora=self.operadora,
            identificacao="POS-REL-001",
            apelido="POS Relatório",
        )

        self.taxa = TaxaCartao.objects.create(
            maquininha=self.maquininha,
            modalidade=TaxaCartao.Modalidade.CREDITO,
            numero_parcelas=1,
            percentual=Decimal("2.5000"),
            tarifa_fixa=Decimal("0.00"),
            prazo_recebimento_dias=30,
            vigencia_inicio=self.hoje,
        )

        self.recebivel = RecebivelCartao.objects.create(
            pagamento=self.pagamento,
            maquininha=self.maquininha,
            taxa_cartao=self.taxa,
            numero_parcela=1,
            total_parcelas=1,
            valor_bruto=Decimal("100.00"),
            percentual_taxa=Decimal("2.5000"),
            tarifa_fixa_rateada=Decimal("0.00"),
            valor_taxa=Decimal("2.50"),
            valor_liquido_previsto=Decimal("97.50"),
            prazo_recebimento_dias=30,
            data_prevista_recebimento=self.hoje,
        )

    def test_relatorio_calcula_valores_e_agrupamentos(self):
        from apps.financeiro.services import registrar_estorno_pagamento

        registrar_estorno_pagamento(
            pagamento_id=self.pagamento.pk,
            valor=Decimal("25.00"),
            motivo="Estorno para relatório de cartões",
            usuario=self.usuario,
        )

        resposta = self.cliente.get(
            self.url,
            {
                "inicio": self.hoje.isoformat(),
                "fim": self.hoje.isoformat(),
            },
        )

        self.assertEqual(resposta.status_code, 200, resposta.data)

        resumo = resposta.data["resumo"]

        self.assertEqual(resumo["quantidade_recebiveis"], 1)
        self.assertEqual(
            Decimal(str(resumo["valor_bruto"])),
            Decimal("100.00"),
        )
        self.assertEqual(
            Decimal(str(resumo["valor_taxas"])),
            Decimal("2.50"),
        )
        self.assertEqual(
            Decimal(str(resumo["valor_liquido_previsto"])),
            Decimal("97.50"),
        )
        self.assertEqual(resumo["quantidade_estornos"], 1)
        self.assertEqual(
            Decimal(str(resumo["valor_estornos"])),
            Decimal("25.00"),
        )
        self.assertNotIn(
            "liquido_apos_estornos_registrados_no_periodo",
            resumo,
        )

        self.assertEqual(
            resposta.data["recebiveis_por_status"][0]["status"],
            "PREVISTO",
        )

        operadora = resposta.data["recebiveis_por_operadora"][0]
        self.assertEqual(
            operadora["maquininha__operadora__nome"],
            self.operadora.nome,
        )

        maquininha = resposta.data["recebiveis_por_maquininha"][0]
        self.assertEqual(
            maquininha["maquininha__identificacao"],
            self.maquininha.identificacao,
        )

        credito = next(
            item for item in resposta.data["recebiveis_por_modalidade"]
            if item["modalidade"] == "CREDITO"
        )
        self.assertEqual(credito["quantidade"], 1)

        parcelas = resposta.data["recebiveis_por_total_parcelas"]
        self.assertEqual(parcelas[0]["total_parcelas"], 1)

        self.assertEqual(
            resposta.data["estornos_por_operadora"][0][
                "recebivel__maquininha__operadora__nome"
            ],
            self.operadora.nome,
        )
        self.assertEqual(
            Decimal(str(
                resposta.data["estornos_por_maquininha"][0][
                    "valor_estornado"
                ]
            )),
            Decimal("25.00"),
        )

    def test_estorno_no_fim_do_dia_sp_pertence_ao_dia_local(self):
        from django.utils import timezone
        from apps.financeiro.services import registrar_estorno_pagamento

        dia_sp = self.hoje + timedelta(days=1)
        dia_utc = dia_sp + timedelta(days=1)

        instante_utc = datetime(
            dia_utc.year,
            dia_utc.month,
            dia_utc.day,
            2,
            30,
            tzinfo=timezone.get_fixed_timezone(0),
        )

        with patch(
            "django.utils.timezone.now",
            return_value=instante_utc,
        ):
            registrar_estorno_pagamento(
                pagamento_id=self.pagamento.pk,
                valor=Decimal("25.00"),
                motivo="Teste de limite do dia em São Paulo.",
                usuario=self.usuario,
            )

        resposta_dia_local = self.cliente.get(
            self.url,
            {
                "inicio": dia_sp.isoformat(),
                "fim": dia_sp.isoformat(),
            },
        )

        self.assertEqual(
            resposta_dia_local.status_code,
            200,
            resposta_dia_local.data,
        )
        resumo = resposta_dia_local.data["resumo"]

        self.assertEqual(resumo["quantidade_recebiveis"], 0)
        self.assertEqual(resumo["quantidade_estornos"], 1)
        self.assertEqual(
            Decimal(str(resumo["valor_estornos"])),
            Decimal("25.00"),
        )

        dia_seguinte = dia_sp + timedelta(days=1)
        resposta_dia_seguinte = self.cliente.get(
            self.url,
            {
                "inicio": dia_seguinte.isoformat(),
                "fim": dia_seguinte.isoformat(),
            },
        )

        self.assertEqual(
            resposta_dia_seguinte.status_code,
            200,
            resposta_dia_seguinte.data,
        )
        self.assertEqual(
            resposta_dia_seguinte.data["resumo"]["quantidade_estornos"],
            0,
        )

    def test_usuario_sem_permissoes_nao_consulta_relatorio(self):
        usuario = Usuario.objects.create_user(
            email="sem_permissao_relatorio_cartoes@teste.com",
            password="teste123",
            tipo="ADMIN",
        )

        cliente = APIClient()
        cliente.force_authenticate(user=usuario)

        resposta = cliente.get(self.url)

        self.assertEqual(resposta.status_code, 403)

    def test_rejeita_periodo_invertido_e_datas_invalidas(self):
        resposta = self.cliente.get(
            self.url,
            {
                "inicio": self.hoje.isoformat(),
                "fim": (self.hoje - timedelta(days=1)).isoformat(),
            },
        )
        self.assertEqual(resposta.status_code, 400)

        resposta = self.cliente.get(
            self.url,
            {
                "inicio": "data-invalida",
                "fim": self.hoje.isoformat(),
            },
        )
        self.assertEqual(resposta.status_code, 400)

    def test_relatorio_nao_permite_escrita(self):
        resposta = self.cliente.post(self.url, {}, format="json")
        self.assertEqual(resposta.status_code, 403)



class RelatorioProducaoClinicaAPITests(TestCase):
    def setUp(self):
        from zoneinfo import ZoneInfo
        from django.utils import timezone
        from apps.odontograma.models import Dente

        self.agora = timezone.now()
        fuso = ZoneInfo("America/Sao_Paulo")
        self.hoje = timezone.localtime(
            self.agora,
            timezone=fuso,
        ).date()
        self.usuario = Usuario.objects.create_user(
            email="relatorio_producao@teste.com",
            password="teste123",
            tipo="ADMIN",
        )
        self.cliente = APIClient()
        self.cliente.force_authenticate(user=self.usuario)
        self.url = "/api/relatorios/producao-clinica/"

        self._conceder_permissao_clinica(self.usuario)

        self.profissional = self._criar_profissional(
            "Profissional Relatório",
            "CRO-REL-001",
            "profissional_relatorio@teste.com",
        )
        self.paciente, self.odontograma = self._criar_odontograma(
            "Paciente Relatório Produção"
        )
        self.dente, _ = Dente.objects.get_or_create(
            codigo_fdi="11",
            defaults={
                "nome": "Incisivo central superior direito",
                "denticao": "PERMANENTE",
                "posicao": 1,
            },
        )

    def _conceder_permissao_clinica(self, usuario):
        permissao = Permission.objects.get(
            content_type__app_label="odontograma",
            content_type__model="procedimentoodontologico",
            codename="relatorio_procedimentoodontologico",
        )
        usuario.user_permissions.add(permissao)

    def _criar_profissional(self, nome, cro, email, usuario=None):
        from apps.profissionais.models import Profissional

        return Profissional.objects.create(
            usuario=usuario,
            nome_completo=nome,
            cro=cro,
            telefone="11999990000",
            email=email,
            especialidade="CLINICO_GERAL",
            ativo=True,
        )

    def _criar_odontograma(self, nome_paciente):
        from apps.prontuarios.models import Prontuario
        from apps.odontograma.models import Odontograma

        paciente = Paciente.objects.create(
            nome_completo=nome_paciente,
            telefone="11988887777",
        )
        prontuario = Prontuario.objects.create(paciente=paciente)
        odontograma = Odontograma.objects.create(prontuario=prontuario)
        return paciente, odontograma

    def _criar_procedimento(
        self,
        profissional,
        odontograma=None,
        descricao="Restauração",
        status="CONCLUIDO",
    ):
        from apps.odontograma.models import ProcedimentoOdontologico

        return ProcedimentoOdontologico.objects.create(
            odontograma=odontograma or self.odontograma,
            dente=self.dente,
            profissional=profissional,
            descricao=descricao,
            status=status,
            realizado_em=(
                self.agora if status == "CONCLUIDO" else None
            ),
        )

    def test_usuario_sem_permissao_clinica_recebe_403(self):
        usuario = Usuario.objects.create_user(
            email="sem_permissao_producao@teste.com",
            password="teste123",
            tipo="ADMIN",
        )
        cliente = APIClient()
        cliente.force_authenticate(user=usuario)

        resposta = cliente.get(self.url)

        self.assertEqual(resposta.status_code, 403)

    def test_conta_somente_procedimentos_concluidos(self):
        self._criar_procedimento(
            self.profissional,
            descricao="Restauração concluída",
        )
        self._criar_procedimento(
            self.profissional,
            descricao="Limpeza planejada",
            status="PLANEJADO",
        )

        resposta = self.cliente.get(self.url, {
            "inicio": self.hoje.isoformat(),
            "fim": self.hoje.isoformat(),
        })

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(
            resposta.data["resumo"]["quantidade_procedimentos_concluidos"],
            1,
        )
        self.assertEqual(
            resposta.data["resumo"]["quantidade_pacientes"],
            1,
        )
        self.assertEqual(
            resposta.data["producao_por_procedimento"][0]["procedimento"],
            "Restauração concluída",
        )
        self.assertIsNone(resposta.data["agenda"])
        self.assertFalse(resposta.data["agenda_disponivel"])

    def test_rejeita_periodo_invertido_e_data_invalida(self):
        resposta = self.cliente.get(self.url, {
            "inicio": self.hoje.isoformat(),
            "fim": (self.hoje - timedelta(days=1)).isoformat(),
        })
        self.assertEqual(resposta.status_code, 400)

        resposta = self.cliente.get(self.url, {
            "inicio": "data-invalida",
            "fim": self.hoje.isoformat(),
        })
        self.assertEqual(resposta.status_code, 400)

    def test_dentista_visualiza_somente_propria_producao(self):
        dentista = Usuario.objects.create_user(
            email="dentista_relatorio_producao@teste.com",
            password="teste123",
            tipo="DENTISTA",
        )
        profissional_proprio = self._criar_profissional(
            "Dentista Próprio",
            "CRO-REL-002",
            "dentista_proprio_relatorio@teste.com",
            usuario=dentista,
        )
        self._conceder_permissao_clinica(dentista)

        permissao_agenda = Permission.objects.get(
            content_type__app_label="agenda",
            content_type__model="consulta",
            codename="view_consulta",
        )
        dentista.user_permissions.add(permissao_agenda)

        outro_profissional = self._criar_profissional(
            "Outro Dentista",
            "CRO-REL-003",
            "outro_dentista_relatorio@teste.com",
        )

        self._criar_procedimento(
            profissional_proprio,
            descricao="Procedimento do dentista",
        )
        _, outro_odontograma = self._criar_odontograma(
            "Paciente de outro profissional"
        )
        self._criar_procedimento(
            outro_profissional,
            odontograma=outro_odontograma,
            descricao="Procedimento de outro profissional",
        )

        cliente = APIClient()
        cliente.force_authenticate(user=dentista)
        resposta = cliente.get(self.url, {
            "inicio": self.hoje.isoformat(),
            "fim": self.hoje.isoformat(),
        })

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(
            resposta.data["resumo"]["quantidade_procedimentos_concluidos"],
            1,
        )
        self.assertEqual(
            resposta.data["producao_por_profissional"][0]["profissional"],
            profissional_proprio.nome_completo,
        )

    def test_agenda_so_aparece_com_permissao_de_consulta(self):
        from datetime import time
        from apps.agenda.models import Consulta

        self._criar_procedimento(self.profissional)

        permissao_agenda = Permission.objects.get(
            content_type__app_label="agenda",
            content_type__model="consulta",
            codename="view_consulta",
        )
        self.usuario.user_permissions.add(permissao_agenda)

        Consulta.objects.create(
            paciente=self.paciente,
            profissional=self.profissional,
            data=self.hoje,
            horario_inicio=time(9, 0),
            horario_fim=time(10, 0),
            procedimento="Consulta de avaliação",
            status="AGENDADA",
        )

        resposta = self.cliente.get(self.url, {
            "inicio": self.hoje.isoformat(),
            "fim": self.hoje.isoformat(),
        })

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertTrue(resposta.data["agenda_disponivel"])
        self.assertEqual(
            resposta.data["agenda"]["quantidade_consultas"],
            1,
        )
        self.assertEqual(
            resposta.data["agenda"]["criterio_data"],
            "Data agendada da consulta.",
        )


    def test_superusuario_ativo_pode_consultar_sem_permissao_clinica_individual(self):
        superusuario = Usuario.objects.create_superuser(
            email="superusuario_relatorio_clinico@teste.com",
            password="teste123",
            first_name="Superusuário Relatório",
        )
        superusuario.tipo = "ADMIN"
        superusuario.save(update_fields=["tipo"])

        self.assertFalse(
            superusuario.user_permissions.filter(
                content_type__app_label="odontograma",
                content_type__model="procedimentoodontologico",
                codename="relatorio_procedimentoodontologico",
            ).exists()
        )

        cliente = APIClient()
        cliente.force_authenticate(user=superusuario)

        resposta = cliente.get(self.url, {
            "inicio": self.hoje.isoformat(),
            "fim": self.hoje.isoformat(),
        })

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertTrue(resposta.data["agenda_disponivel"])

class RelatorioInadimplenciaAPITests(TestCase):

    def setUp(self):
        from zoneinfo import ZoneInfo

        self.hoje = date(2026, 12, 11)
        self.agora = datetime(
            2026, 12, 11, 12, 0,
            tzinfo=ZoneInfo("America/Sao_Paulo"),
        )

        self.usuario = Usuario.objects.create_user(
            email="relatorio_inadimplencia@teste.com",
            password="teste123",
            tipo="ADMIN",
        )

        modelos = [
            "contareceber",
            "parcela",
            "alocacaopagamento",
        ]

        permissoes = Permission.objects.filter(
            content_type__app_label="financeiro",
            content_type__model__in=modelos,
            codename__startswith="view_",
        )
        self.usuario.user_permissions.add(*permissoes)

        self.cliente = APIClient()
        self.cliente.force_authenticate(user=self.usuario)
        self.url = "/api/relatorios/inadimplencia/"

        self.paciente = Paciente.objects.create(
            nome_completo="Paciente Relatório Inadimplência",
            telefone="11977776666",
        )

    def criar_conta_parcela(
        self,
        *,
        descricao,
        valor,
        vencimento,
    ):
        conta = ContaReceber.objects.create(
            paciente=self.paciente,
            descricao=descricao,
            valor_original=Decimal(str(valor)),
            data_vencimento=vencimento,
        )

        parcela = Parcela.objects.create(
            conta=conta,
            numero=1,
            valor=Decimal(str(valor)),
            data_vencimento=vencimento,
        )

        return conta, parcela

    def criar_pagamento_alocado(self, conta, parcela, valor):
        from apps.financeiro.services import registrar_alocacao_pagamento

        pagamento = Pagamento.objects.create(
            conta=conta,
            valor=Decimal(str(valor)),
            forma_pagamento=Pagamento.FormaPagamento.PIX,
            data_pagamento=self.hoje,
            registrado_por=self.usuario,
        )

        alocacao = registrar_alocacao_pagamento(
            pagamento=pagamento,
            parcela=parcela,
            valor=Decimal(str(valor)),
            usuario=self.usuario,
        )

        return pagamento, alocacao

    def consultar(self, parametros=None):
        with patch(
            "django.utils.timezone.now",
            return_value=self.agora,
        ):
            return self.cliente.get(
                self.url,
                parametros or {
                    "inicio": "2026-12-01",
                    "fim": "2026-12-11",
                },
            )

    def test_considera_somente_saldo_positivo_e_exclui_canceladas(self):
        from apps.financeiro.services import registrar_cancelamento_conta

        conta_parcial, parcela_parcial = self.criar_conta_parcela(
            descricao="Conta parcialmente paga",
            valor="100.00",
            vencimento=date(2026, 12, 5),
        )
        self.criar_pagamento_alocado(
            conta_parcial,
            parcela_parcial,
            "40.00",
        )

        conta_quitada, parcela_quitada = self.criar_conta_parcela(
            descricao="Conta quitada",
            valor="80.00",
            vencimento=date(2026, 12, 6),
        )
        self.criar_pagamento_alocado(
            conta_quitada,
            parcela_quitada,
            "80.00",
        )

        conta_cancelada, _ = self.criar_conta_parcela(
            descricao="Conta cancelada",
            valor="70.00",
            vencimento=date(2026, 12, 7),
        )
        registrar_cancelamento_conta(
            conta_id=conta_cancelada.pk,
            motivo="Cancelamento para teste do relatório",
            usuario=self.usuario,
        )

        resposta = self.consultar()

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(resposta.data["resumo"]["quantidade_parcelas"], 1)
        self.assertEqual(resposta.data["resumo"]["quantidade_pacientes"], 1)
        self.assertEqual(
            Decimal(str(resposta.data["resumo"]["valor_original"])),
            Decimal("100.00"),
        )
        self.assertEqual(
            Decimal(str(resposta.data["resumo"]["valor_pago_liquido"])),
            Decimal("40.00"),
        )
        self.assertEqual(
            Decimal(str(resposta.data["resumo"]["valor_total_vencido"])),
            Decimal("60.00"),
        )

        item = resposta.data["parcelas"][0]
        self.assertEqual(item["conta_id"], conta_parcial.pk)
        self.assertEqual(item["parcela_id"], parcela_parcial.pk)
        self.assertEqual(
            Decimal(str(item["saldo_devedor"])),
            Decimal("60.00"),
        )

    def test_reversao_de_alocacao_recompoe_saldo_devedor(self):
        from apps.financeiro.services import registrar_estorno_pagamento

        conta, parcela = self.criar_conta_parcela(
            descricao="Conta com reversão",
            valor="100.00",
            vencimento=date(2026, 12, 5),
        )

        pagamento, _ = self.criar_pagamento_alocado(
            conta,
            parcela,
            "40.00",
        )

        registrar_estorno_pagamento(
            pagamento_id=pagamento.pk,
            valor=Decimal("10.00"),
            motivo="Reversão parcial para teste de inadimplência",
            usuario=self.usuario,
        )

        parcela.refresh_from_db()
        self.assertEqual(parcela.valor_pago, Decimal("30.00"))
        self.assertEqual(parcela.saldo_devedor, Decimal("70.00"))

        resposta = self.consultar()

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(resposta.data["resumo"]["quantidade_parcelas"], 1)
        self.assertEqual(
            Decimal(str(resposta.data["resumo"]["valor_pago_liquido"])),
            Decimal("30.00"),
        )
        self.assertEqual(
            Decimal(str(resposta.data["resumo"]["valor_total_vencido"])),
            Decimal("70.00"),
        )

    def test_considera_somente_parcelas_vencidas_antes_da_referencia(self):
        self.criar_conta_parcela(
            descricao="Parcela vencida",
            valor="100.00",
            vencimento=date(2026, 12, 10),
        )
        self.criar_conta_parcela(
            descricao="Parcela vencendo hoje",
            valor="200.00",
            vencimento=date(2026, 12, 11),
        )
        self.criar_conta_parcela(
            descricao="Parcela futura",
            valor="300.00",
            vencimento=date(2026, 12, 12),
        )

        resposta = self.consultar({
            "inicio": "2026-12-01",
            "fim": "2026-12-31",
        })

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(resposta.data["resumo"]["quantidade_parcelas"], 1)
        self.assertEqual(
            Decimal(str(resposta.data["resumo"]["valor_total_vencido"])),
            Decimal("100.00"),
        )
        self.assertEqual(
            resposta.data["parcelas"][0]["data_vencimento"],
            date(2026, 12, 10),
        )

    def test_bloqueia_usuario_sem_todas_as_permissoes(self):
        permissao = Permission.objects.get(
            content_type__app_label="financeiro",
            content_type__model="alocacaopagamento",
            codename="view_alocacaopagamento",
        )
        self.usuario.user_permissions.remove(permissao)

        resposta = self.consultar()

        self.assertEqual(resposta.status_code, 403)

    def test_rejeita_periodo_invertido_e_datas_invalidas(self):
        invertido = self.consultar({
            "inicio": "2026-12-12",
            "fim": "2026-12-01",
        })
        self.assertEqual(invertido.status_code, 400)

        data_invalida = self.consultar({
            "inicio": "data-invalida",
            "fim": "2026-12-11",
        })
        self.assertEqual(data_invalida.status_code, 400)

    def test_relatorio_nao_permite_operacoes_de_escrita(self):
        with patch(
            "django.utils.timezone.now",
            return_value=self.agora,
        ):
            resposta = self.cliente.post(
                self.url,
                {},
                format="json",
            )

        self.assertEqual(resposta.status_code, 403)


class UnidadeAPITests(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.admin = Usuario.objects.create_user(
            email="admin_unidade_api@teste.com",
            password="teste123",
            tipo="ADMIN",
        )

        self.admin_sem_permissao = Usuario.objects.create_user(
            email="admin_sem_permissao_unidade@teste.com",
            password="teste123",
            tipo="ADMIN",
        )

        self.recepcionista = Usuario.objects.create_user(
            email="recepcao_unidade_api@teste.com",
            password="teste123",
            tipo="RECEP",
        )

        permissoes = [
            Permission.objects.get(
                content_type__app_label="financeiro",
                content_type__model="unidade",
                codename=f"{operacao}_unidade",
            )
            for operacao in ("view", "add", "change")
        ]

        self.admin.user_permissions.add(*permissoes)

        self.unidade = Unidade.objects.create(
            nome="Unidade API Original",
            codigo="UN-API-001",
            endereco="Rua de Teste, 100",
            telefone="91999990000",
        )

    def autenticar(self, usuario):
        self.client.force_authenticate(user=usuario)

    def test_admin_com_permissao_consulta_unidades(self):
        self.autenticar(self.admin)

        resposta = self.client.get("/api/unidades/")

        self.assertEqual(resposta.status_code, 200)
        self.assertTrue(
            any(
                item["id"] == self.unidade.id
                for item in resposta.data
            )
        )

    def test_admin_com_permissao_cria_unidade(self):
        self.autenticar(self.admin)

        resposta = self.client.post(
            "/api/unidades/",
            {
                "nome": "Unidade Criada pela API",
                "codigo": "UN-API-002",
                "endereco": "Avenida de Teste, 200",
                "telefone": "91988887777",
            },
            format="json",
        )

        self.assertEqual(
            resposta.status_code,
            201,
            resposta.data,
        )

        unidade = Unidade.objects.get(
            nome="Unidade Criada pela API",
        )

        self.assertEqual(unidade.codigo, "UN-API-002")
        self.assertEqual(unidade.criado_por, self.admin)

    def test_admin_com_permissao_edita_unidade(self):
        self.autenticar(self.admin)

        resposta = self.client.patch(
            f"/api/unidades/{self.unidade.id}/",
            {
                "nome": "Unidade API Editada",
                "endereco": "Rua Nova, 300",
            },
            format="json",
        )

        self.assertEqual(
            resposta.status_code,
            200,
            resposta.data,
        )

        self.unidade.refresh_from_db()

        self.assertEqual(
            self.unidade.nome,
            "Unidade API Editada",
        )
        self.assertEqual(
            self.unidade.endereco,
            "Rua Nova, 300",
        )

    def test_admin_com_permissao_desativa_unidade(self):
        self.autenticar(self.admin)

        resposta = self.client.post(
            f"/api/unidades/{self.unidade.id}/desativar/",
            {},
            format="json",
        )

        self.assertEqual(
            resposta.status_code,
            200,
            resposta.data,
        )

        self.unidade.refresh_from_db()

        self.assertFalse(self.unidade.ativo)

    def test_admin_sem_permissao_nao_consulta_unidades(self):
        self.autenticar(self.admin_sem_permissao)

        resposta = self.client.get("/api/unidades/")

        self.assertEqual(resposta.status_code, 403)

    def test_admin_sem_permissao_nao_cria_unidade(self):
        self.autenticar(self.admin_sem_permissao)

        resposta = self.client.post(
            "/api/unidades/",
            {"nome": "Unidade Não Autorizada"},
            format="json",
        )

        self.assertEqual(resposta.status_code, 403)

        self.assertFalse(
            Unidade.objects.filter(
                nome="Unidade Não Autorizada",
            ).exists()
        )

    def test_recepcionista_nao_administra_unidades(self):
        self.autenticar(self.recepcionista)

        resposta = self.client.get("/api/unidades/")

        self.assertEqual(resposta.status_code, 403)

    def test_usuario_nao_autenticado_nao_acessa_unidades(self):
        resposta = self.client.get("/api/unidades/")

        self.assertIn(resposta.status_code, (401, 403))
