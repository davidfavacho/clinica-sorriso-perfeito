
from decimal import Decimal
from unittest.mock import patch, PropertyMock
from datetime import date, time

from django.test import TestCase
from django.db.models import Sum
from django.core.exceptions import ValidationError
from django.db.models.deletion import ProtectedError
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission

from apps.pacientes.models import Paciente
from apps.profissionais.models import Profissional
from apps.agenda.models import Consulta

from apps.financeiro.models import (
    Procedimento,
    ContaReceber,
    CancelamentoConta,
    Pagamento,
    Parcela,
    AlocacaoPagamento,
    EstornoPagamento,
    EstornoAlocacao,
    HistoricoFinanceiro,
    Unidade,
    OperadoraCartao,
    Maquininha,
    TaxaCartao,
    RecebivelCartao,
    EstornoRecebivelCartao,
    HistoricoConfiguracaoUnidade,
    AcessoCaixa,
    HistoricoAcessoCaixa,
    Caixa,
    ConferenciaCaixa,
    HistoricoTurnoCaixa,
    MovimentacaoCaixa,
    OcorrenciaFinanceiraExterna,
)

from apps.financeiro.services import (
    registrar_estorno_pagamento,
    registrar_cancelamento_conta,
    conceder_acesso_caixa,
    revogar_acesso_caixa,
    abrir_caixa,
    transferir_responsabilidade_caixa,
    configurar_unidade,
    criar_unidade,
    editar_unidade,
    desativar_unidade,
    registrar_movimentacao_caixa,
    fechar_caixa,
    _saldo_dinheiro_caixa,
)
from rest_framework.test import APITestCase, APIClient
from rest_framework import status


class ProcedimentoModelTests(TestCase):

    def setUp(self):
        self.procedimento = Procedimento.objects.create(
            nome="Limpeza dentária",
            descricao="Profilaxia odontológica",
            valor=Decimal("150.00"),
            duracao_minutos=40
        )

    def test_criar_procedimento(self):
        self.assertEqual(self.procedimento.nome, "Limpeza dentária")
        self.assertEqual(self.procedimento.valor, Decimal("150.00"))
        self.assertTrue(self.procedimento.ativo)

    def test_valor_deve_ser_decimal(self):
        self.assertIsInstance(self.procedimento.valor, Decimal)

    def test_valor_nao_pode_ser_negativo(self):
        procedimento = Procedimento(
            nome="Procedimento inválido",
            valor=Decimal("-50.00")
        )

        with self.assertRaises(ValidationError):
            procedimento.full_clean()

    def test_duracao_deve_ser_maior_que_zero(self):
        procedimento = Procedimento(
            nome="Procedimento inválido",
            valor=Decimal("100.00"),
            duracao_minutos=0
        )

        with self.assertRaises(ValidationError):
            procedimento.full_clean()

    def test_nome_nao_pode_ser_duplicado(self):
        procedimento = Procedimento(
            nome="Limpeza dentária",
            valor=Decimal("200.00")
        )

        with self.assertRaises(ValidationError):
            procedimento.full_clean()

    def test_duracao_padrao_e_trinta_minutos(self):
        procedimento = Procedimento.objects.create(
            nome="Consulta inicial",
            valor=Decimal("100.00")
        )

        self.assertEqual(procedimento.duracao_minutos, 30)

    def test_procedimento_pode_ser_inativado(self):
        self.procedimento.ativo = False
        self.procedimento.save()

        procedimento = Procedimento.objects.get(
            id=self.procedimento.id
        )

        self.assertFalse(procedimento.ativo)

    def test_representacao_textual(self):
        self.assertEqual(str(self.procedimento), "Limpeza dentária")


class ContaReceberModelTests(TestCase):

    def setUp(self):
        self.paciente = Paciente.objects.create(
            nome_completo="Paciente Financeiro",
            telefone="91988887777"
        )

        self.outro_paciente = Paciente.objects.create(
            nome_completo="Outro Paciente",
            telefone="91977776666"
        )

        self.profissional = Profissional.objects.create(
            nome_completo="Dentista Financeiro",
            cro="CRO-500",
            telefone="91999990000",
            email="financeiro@teste.com"
        )

        self.procedimento = Procedimento.objects.create(
            nome="Restauração",
            valor=Decimal("200.00")
        )

        self.consulta = Consulta.objects.create(
            paciente=self.paciente,
            profissional=self.profissional,
            data=date(2026, 11, 24),
            horario_inicio=time(9, 0),
            horario_fim=time(10, 0),
            procedimento="Restauração",
            status="CONCLUIDA"
        )

        self.conta = ContaReceber.objects.create(
            paciente=self.paciente,
            consulta=self.consulta,
            procedimento=self.procedimento,
            descricao="Restauração dentária",
            valor_original=Decimal("200.00"),
            desconto=Decimal("20.00"),
            data_vencimento=date(2026, 11, 30)
        )

    def test_criar_conta_receber(self):
        self.assertEqual(self.conta.paciente, self.paciente)
        self.assertEqual(
            self.conta.valor_original,
            Decimal("200.00")
        )

    def test_calcular_valor_liquido(self):
        self.assertEqual(
            self.conta.valor_liquido,
            Decimal("180.00")
        )

    def test_nao_permite_desconto_maior_que_valor(self):
        conta = ContaReceber(
            paciente=self.paciente,
            descricao="Cobrança inválida",
            valor_original=Decimal("100.00"),
            desconto=Decimal("150.00"),
            data_vencimento=date(2026, 11, 30)
        )

        with self.assertRaises(ValidationError):
            conta.full_clean()

    def test_valor_original_deve_ser_maior_que_zero(self):
        conta = ContaReceber(
            paciente=self.paciente,
            descricao="Cobrança inválida",
            valor_original=Decimal("0.00"),
            data_vencimento=date(2026, 11, 30)
        )

        with self.assertRaises(ValidationError):
            conta.full_clean()

    def test_consulta_deve_pertencer_ao_paciente(self):
        conta = ContaReceber(
            paciente=self.outro_paciente,
            consulta=self.consulta,
            descricao="Cobrança inválida",
            valor_original=Decimal("100.00"),
            data_vencimento=date(2026, 11, 30)
        )

        with self.assertRaises(ValidationError):
            conta.full_clean()

    def test_consulta_e_opcional(self):
        conta = ContaReceber.objects.create(
            paciente=self.outro_paciente,
            descricao="Atendimento sem consulta vinculada",
            valor_original=Decimal("100.00"),
            data_vencimento=date(2026, 11, 30)
        )

        self.assertIsNone(conta.consulta)

    def test_status_inicial_e_pendente(self):
        self.assertEqual(self.conta.status, "PENDENTE")

    def test_nao_permite_excluir_paciente_com_conta(self):
        with self.assertRaises(ProtectedError):
            self.paciente.delete()


class PagamentoModelTests(TestCase):

    def setUp(self):
        self.paciente = Paciente.objects.create(
            nome_completo="Paciente Pagamento",
            telefone="91988887777"
        )

        self.usuario = get_user_model().objects.create_user(
            email="recepcao@teste.com",
            password="senha123"
        )

        self.conta = ContaReceber.objects.create(
            paciente=self.paciente,
            descricao="Tratamento odontológico",
            valor_original=Decimal("200.00"),
            desconto=Decimal("20.00"),
            data_vencimento=date(2026, 11, 30)
        )

    def test_registrar_pagamento(self):
        pagamento = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("50.00"),
            forma_pagamento="PIX",
            registrado_por=self.usuario
        )

        self.assertEqual(pagamento.valor, Decimal("50.00"))
        self.assertEqual(pagamento.conta, self.conta)

    def test_pagamento_parcial_atualiza_status(self):
        Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("50.00"),
            forma_pagamento="DINHEIRO",
            registrado_por=self.usuario
        )

        self.conta.refresh_from_db()

        self.assertEqual(self.conta.status, "PARCIAL")

    def test_pagamentos_divididos_quitam_conta(self):
        Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("100.00"),
            forma_pagamento="DINHEIRO",
            registrado_por=self.usuario
        )

        Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("80.00"),
            forma_pagamento="PIX",
            registrado_por=self.usuario
        )

        self.conta.refresh_from_db()

        self.assertEqual(self.conta.status, "PAGO")
        self.assertEqual(self.conta.pagamentos.count(), 2)

    def test_nao_permite_pagamento_acima_do_saldo(self):
        pagamento = Pagamento(
            conta=self.conta,
            valor=Decimal("181.00"),
            forma_pagamento="PIX",
            registrado_por=self.usuario
        )

        with self.assertRaises(ValidationError):
            pagamento.full_clean()

    def test_nao_permite_pagamento_em_conta_cancelada(self):
        self.conta.status = "CANCELADO"
        self.conta.save()

        pagamento = Pagamento(
            conta=self.conta,
            valor=Decimal("50.00"),
            forma_pagamento="PIX",
            registrado_por=self.usuario
        )

        with self.assertRaises(ValidationError):
            pagamento.full_clean()

    def test_nao_permite_excluir_pagamento(self):
        pagamento = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("50.00"),
            forma_pagamento="PIX",
            registrado_por=self.usuario
        )

        with self.assertRaises(ValidationError):
            pagamento.delete()

    def test_pagamento_identifica_usuario_responsavel(self):
        pagamento = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("50.00"),
            forma_pagamento="PIX",
            registrado_por=self.usuario
        )

        self.assertEqual(pagamento.registrado_por, self.usuario)


class ParcelaModelTests(TestCase):

    def setUp(self):
        self.paciente = Paciente.objects.create(
            nome_completo="Paciente Parcelamento",
            telefone="91988887777"
        )

        self.conta = ContaReceber.objects.create(
            paciente=self.paciente,
            descricao="Tratamento parcelado",
            valor_original=Decimal("200.00"),
            desconto=Decimal("20.00"),
            data_vencimento=date(2026, 12, 10)
        )

    def test_criar_parcela(self):
        parcela = Parcela.objects.create(
            conta=self.conta,
            numero=1,
            valor=Decimal("90.00"),
            data_vencimento=date(2026, 12, 10)
        )

        self.assertEqual(parcela.conta, self.conta)
        self.assertEqual(parcela.valor, Decimal("90.00"))
        self.assertEqual(parcela.numero, 1)

    def test_valor_da_parcela_deve_ser_decimal(self):
        parcela = Parcela.objects.create(
            conta=self.conta,
            numero=1,
            valor=Decimal("90.00"),
            data_vencimento=date(2026, 12, 10)
        )

        self.assertIsInstance(parcela.valor, Decimal)

    def test_status_inicial_e_pendente(self):
        parcela = Parcela.objects.create(
            conta=self.conta,
            numero=1,
            valor=Decimal("90.00"),
            data_vencimento=date(2026, 12, 10)
        )

        self.assertEqual(parcela.status, "PENDENTE")

    def test_soma_das_parcelas_nao_pode_ultrapassar_conta(self):
        Parcela.objects.create(
            conta=self.conta,
            numero=1,
            valor=Decimal("100.00"),
            data_vencimento=date(2026, 12, 10)
        )

        parcela = Parcela(
            conta=self.conta,
            numero=2,
            valor=Decimal("81.00"),
            data_vencimento=date(2027, 1, 10)
        )

        with self.assertRaises(ValidationError):
            parcela.full_clean()

    def test_nao_permite_parcela_em_conta_cancelada(self):
        self.conta.status = "CANCELADO"
        self.conta.save()

        parcela = Parcela(
            conta=self.conta,
            numero=1,
            valor=Decimal("90.00"),
            data_vencimento=date(2026, 12, 10)
        )

        with self.assertRaises(ValidationError):
            parcela.full_clean()

    def test_numero_da_parcela_nao_pode_ser_repetido_na_conta(self):
        Parcela.objects.create(
            conta=self.conta,
            numero=1,
            valor=Decimal("90.00"),
            data_vencimento=date(2026, 12, 10)
        )

        parcela = Parcela(
            conta=self.conta,
            numero=1,
            valor=Decimal("90.00"),
            data_vencimento=date(2027, 1, 10)
        )

        with self.assertRaises(ValidationError):
            parcela.full_clean()

    def test_nao_permite_excluir_conta_com_parcela(self):
        Parcela.objects.create(
            conta=self.conta,
            numero=1,
            valor=Decimal("90.00"),
            data_vencimento=date(2026, 12, 10)
        )

        with self.assertRaises(ProtectedError):
            self.conta.delete()


class AlocacaoPagamentoModelTests(TestCase):

    def setUp(self):
        self.paciente = Paciente.objects.create(
            nome_completo="Paciente Alocação",
            telefone="91988887777"
        )

        self.usuario = get_user_model().objects.create_user(
            email="alocacao@teste.com",
            password="senha123"
        )

        self.conta = ContaReceber.objects.create(
            paciente=self.paciente,
            descricao="Tratamento com parcelas",
            valor_original=Decimal("200.00"),
            data_vencimento=date(2026, 12, 10)
        )

        self.pagamento = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("150.00"),
            forma_pagamento="PIX",
            registrado_por=self.usuario
        )

        self.parcela1 = Parcela.objects.create(
            conta=self.conta,
            numero=1,
            valor=Decimal("90.00"),
            data_vencimento=date(2026, 12, 10)
        )

        self.parcela2 = Parcela.objects.create(
            conta=self.conta,
            numero=2,
            valor=Decimal("90.00"),
            data_vencimento=date(2027, 1, 10)
        )

    def test_distribuir_pagamento_entre_duas_parcelas(self):
        AlocacaoPagamento.objects.create(
            pagamento=self.pagamento,
            parcela=self.parcela1,
            valor=Decimal("90.00")
        )

        AlocacaoPagamento.objects.create(
            pagamento=self.pagamento,
            parcela=self.parcela2,
            valor=Decimal("60.00")
        )

        self.parcela1.refresh_from_db()
        self.parcela2.refresh_from_db()

        self.assertEqual(self.parcela1.status, "PAGA")
        self.assertEqual(self.parcela2.status, "PARCIAL")
        self.assertEqual(self.parcela1.valor_pago, Decimal("90.00"))
        self.assertEqual(self.parcela2.saldo_devedor, Decimal("30.00"))

    def test_dois_pagamentos_na_mesma_parcela(self):
        pagamento2 = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("40.00"),
            forma_pagamento="DINHEIRO",
            registrado_por=self.usuario
        )

        AlocacaoPagamento.objects.create(
            pagamento=self.pagamento,
            parcela=self.parcela1,
            valor=Decimal("50.00")
        )

        AlocacaoPagamento.objects.create(
            pagamento=pagamento2,
            parcela=self.parcela1,
            valor=Decimal("40.00")
        )

        self.parcela1.refresh_from_db()

        self.assertEqual(self.parcela1.status, "PAGA")
        self.assertEqual(self.parcela1.valor_pago, Decimal("90.00"))

    def test_nao_permite_alocar_acima_do_pagamento(self):
        alocacao = AlocacaoPagamento(
            pagamento=self.pagamento,
            parcela=self.parcela1,
            valor=Decimal("151.00")
        )

        with self.assertRaises(ValidationError):
            alocacao.full_clean()

    def test_nao_permite_alocar_acima_do_valor_da_parcela(self):
        alocacao = AlocacaoPagamento(
            pagamento=self.pagamento,
            parcela=self.parcela1,
            valor=Decimal("91.00")
        )

        with self.assertRaises(ValidationError):
            alocacao.full_clean()

    def test_nao_permite_alocacao_entre_contas_diferentes(self):
        outra_conta = ContaReceber.objects.create(
            paciente=self.paciente,
            descricao="Outro tratamento",
            valor_original=Decimal("100.00"),
            data_vencimento=date(2027, 2, 10)
        )

        outra_parcela = Parcela.objects.create(
            conta=outra_conta,
            numero=1,
            valor=Decimal("100.00"),
            data_vencimento=date(2027, 2, 10)
        )

        alocacao = AlocacaoPagamento(
            pagamento=self.pagamento,
            parcela=outra_parcela,
            valor=Decimal("50.00")
        )

        with self.assertRaises(ValidationError):
            alocacao.full_clean()

    def test_atualiza_status_da_parcela_automaticamente(self):
        AlocacaoPagamento.objects.create(
            pagamento=self.pagamento,
            parcela=self.parcela1,
            valor=Decimal("30.00")
        )

        self.parcela1.refresh_from_db()

        self.assertEqual(self.parcela1.status, "PARCIAL")

    def test_calcula_saldo_devedor_da_parcela(self):
        AlocacaoPagamento.objects.create(
            pagamento=self.pagamento,
            parcela=self.parcela1,
            valor=Decimal("35.00")
        )

        self.assertEqual(self.parcela1.valor_pago, Decimal("35.00"))
        self.assertEqual(self.parcela1.saldo_devedor, Decimal("55.00"))

    def test_nao_permite_alterar_ou_excluir_alocacao(self):
        alocacao = AlocacaoPagamento.objects.create(
            pagamento=self.pagamento,
            parcela=self.parcela1,
            valor=Decimal("30.00")
        )

        alocacao.valor = Decimal("40.00")

        with self.assertRaises(ValidationError):
            alocacao.save()

        with self.assertRaises(ValidationError):
            alocacao.delete()

class EstornoPagamentoServiceTests(TestCase):

    def setUp(self):
        self.paciente = Paciente.objects.create(
            nome_completo="Paciente Estorno",
            telefone="91988887777"
        )

        self.usuario = get_user_model().objects.create_user(
            email="estorno@teste.com",
            password="senha123",
            tipo="ADMIN"
        )

        self.conta = ContaReceber.objects.create(
            paciente=self.paciente,
            descricao="Tratamento odontológico",
            valor_original=Decimal("200.00"),
            data_vencimento=date(2026, 12, 10)
        )

        self.pagamento = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("150.00"),
            forma_pagamento="PIX",
            registrado_por=self.usuario
        )

        self.parcela = Parcela.objects.create(
            conta=self.conta,
            numero=1,
            valor=Decimal("150.00"),
            data_vencimento=date(2026, 12, 10)
        )

    def test_estorno_total_de_valor_nao_alocado(self):
        estorno = registrar_estorno_pagamento(
            pagamento_id=self.pagamento.id,
            valor=Decimal("150.00"),
            motivo="Devolução integral",
            usuario=self.usuario
        )

        self.assertEqual(estorno.valor, Decimal("150.00"))
        self.assertEqual(
            estorno.valor_nao_alocado,
            Decimal("150.00")
        )
        self.assertEqual(estorno.alocacoes_estornadas.count(), 0)

    def test_estorno_parcial_de_valor_nao_alocado(self):
        estorno = registrar_estorno_pagamento(
            pagamento_id=self.pagamento.id,
            valor=Decimal("50.00"),
            motivo="Devolução parcial",
            usuario=self.usuario
        )

        self.assertEqual(estorno.valor, Decimal("50.00"))
        self.assertEqual(
            estorno.valor_nao_alocado,
            Decimal("50.00")
        )
        self.assertEqual(estorno.alocacoes_estornadas.count(), 0)

    def test_estorno_reverte_alocacao(self):
        AlocacaoPagamento.objects.create(
            pagamento=self.pagamento,
            parcela=self.parcela,
            valor=Decimal("100.00")
        )

        estorno = registrar_estorno_pagamento(
            pagamento_id=self.pagamento.id,
            valor=Decimal("80.00"),
            motivo="Devolução parcial",
            usuario=self.usuario
        )

        self.assertEqual(
            estorno.valor_nao_alocado,
            Decimal("50.00")
        )

        self.assertEqual(
            estorno.alocacoes_estornadas.aggregate(
                total=Sum("valor")
            )["total"],
            Decimal("30.00")
        )

        self.parcela.refresh_from_db()

        self.assertEqual(
            self.parcela.valor_pago,
            Decimal("70.00")
        )

        self.assertEqual(self.parcela.status, "PARCIAL")

    def test_estorno_nao_pode_ultrapassar_pagamento(self):
        with self.assertRaises(ValidationError):
            registrar_estorno_pagamento(
                pagamento_id=self.pagamento.id,
                valor=Decimal("200.00"),
                motivo="Estorno acima do permitido",
                usuario=self.usuario
            )

    def test_estorno_nao_pode_ser_zero(self):
        with self.assertRaises(ValidationError):
            registrar_estorno_pagamento(
                pagamento_id=self.pagamento.id,
                valor=Decimal("0.00"),
                motivo="Estorno inválido",
                usuario=self.usuario
            )

    def test_estorno_exige_motivo(self):
        with self.assertRaises(ValidationError):
            registrar_estorno_pagamento(
                pagamento_id=self.pagamento.id,
                valor=Decimal("20.00"),
                motivo="",
                usuario=self.usuario
            )

    def test_estorno_registra_historico(self):
        registrar_estorno_pagamento(
            pagamento_id=self.pagamento.id,
            valor=Decimal("30.00"),
            motivo="Devolução solicitada",
            usuario=self.usuario
        )

        historico = HistoricoFinanceiro.objects.filter(
            conta=self.conta,
            tipo_evento=(
                HistoricoFinanceiro.TipoEvento.PAGAMENTO_ESTORNADO
            )
        )

        self.assertEqual(historico.count(), 1)
        self.assertEqual(
            historico.first().usuario,
            self.usuario
        )

    def test_estorno_atualiza_status_da_conta(self):
        registrar_estorno_pagamento(
            pagamento_id=self.pagamento.id,
            valor=Decimal("50.00"),
            motivo="Devolução parcial",
            usuario=self.usuario
        )

        self.conta.refresh_from_db()

        self.assertEqual(self.conta.status, "PARCIAL")


    def test_estorno_historico_identifica_cada_alocacao_revertida(self):
        alocacao = AlocacaoPagamento.objects.create(
            pagamento=self.pagamento,
            parcela=self.parcela,
            valor=Decimal("100.00")
        )

        registrar_estorno_pagamento(
            pagamento_id=self.pagamento.id,
            valor=Decimal("80.00"),
            motivo="Devolução parcial",
            usuario=self.usuario
        )

        historico = HistoricoFinanceiro.objects.get(
            conta=self.conta,
            tipo_evento=(
                HistoricoFinanceiro.TipoEvento.PAGAMENTO_ESTORNADO
            )
        )

        reversoes = historico.dados["reversoes_alocacoes"]

        self.assertEqual(len(reversoes), 1)
        self.assertEqual(reversoes[0]["alocacao_id"], alocacao.id)
        self.assertEqual(reversoes[0]["parcela_id"], self.parcela.id)
        self.assertEqual(
            Decimal(reversoes[0]["valor_revertido"]),
            Decimal("30.00")
        )
        self.assertTrue(reversoes[0]["estorno_alocacao_id"])

    def test_falha_no_historico_reverte_todo_o_estorno(self):
        alocacao = AlocacaoPagamento.objects.create(
            pagamento=self.pagamento,
            parcela=self.parcela,
            valor=Decimal("100.00")
        )

        # Atualiza os objetos antes de registrar o estado inicial.
        self.parcela.refresh_from_db()
        self.conta.refresh_from_db()

        valor_pago_antes = self.parcela.valor_pago
        status_parcela_antes = self.parcela.status
        status_conta_antes = self.conta.status

        with patch.object(
            HistoricoFinanceiro.objects,
            "create",
            side_effect=RuntimeError("Falha simulada no histórico")
        ):
            with self.assertRaises(RuntimeError):
                registrar_estorno_pagamento(
                    pagamento_id=self.pagamento.id,
                    valor=Decimal("80.00"),
                    motivo="Devolução parcial",
                    usuario=self.usuario
                )

        self.assertEqual(
            EstornoPagamento.objects.filter(
                pagamento=self.pagamento
            ).count(),
            0
        )
        self.assertEqual(
            EstornoAlocacao.objects.filter(
                alocacao=alocacao
            ).count(),
            0
        )
        self.assertFalse(
            HistoricoFinanceiro.objects.filter(
                conta=self.conta,
                tipo_evento=(
                    HistoricoFinanceiro.TipoEvento.PAGAMENTO_ESTORNADO
                )
            ).exists()
        )

        self.parcela.refresh_from_db()
        self.conta.refresh_from_db()

        self.assertEqual(self.parcela.valor_pago, valor_pago_antes)
        self.assertEqual(self.parcela.status, status_parcela_antes)
        self.assertEqual(self.conta.status, status_conta_antes)


    def test_estorno_antigo_cria_ocorrencia_externa_sem_unidade(self):
        estorno = registrar_estorno_pagamento(
            pagamento_id=self.pagamento.id,
            valor=Decimal("40.00"),
            motivo="Devolução de pagamento antigo",
            usuario=self.usuario
        )

        ocorrencia = OcorrenciaFinanceiraExterna.objects.get(
            estorno=estorno
        )

        self.assertIsNone(ocorrencia.unidade)
        self.assertEqual(ocorrencia.valor, Decimal("40.00"))
        self.assertEqual(ocorrencia.forma_pagamento, "PIX")
        self.assertEqual(
            ocorrencia.motivo,
            "Devolução de pagamento antigo"
        )
        self.assertEqual(ocorrencia.responsavel, self.usuario)
        self.assertIsNotNone(ocorrencia.criado_em)

        historico = HistoricoFinanceiro.objects.get(
            conta=self.conta,
            tipo_evento=(
                HistoricoFinanceiro.TipoEvento.PAGAMENTO_ESTORNADO
            )
        )
        self.assertEqual(
            historico.dados["ocorrencia_financeira_externa_id"],
            ocorrencia.pk
        )
        self.assertIsNone(historico.dados["unidade_id"])

    def test_recepcionista_nao_pode_registrar_estorno_externo(self):
        recepcionista = get_user_model().objects.create_user(
            email="recepcionista-estorno@teste.com",
            password="senha123",
            tipo="RECEP"
        )

        with self.assertRaises(ValidationError):
            registrar_estorno_pagamento(
                pagamento_id=self.pagamento.id,
                valor=Decimal("40.00"),
                motivo="Tentativa de estorno externo",
                usuario=recepcionista
            )

        self.assertFalse(
            EstornoPagamento.objects.filter(
                pagamento=self.pagamento
            ).exists()
        )
        self.assertFalse(
            OcorrenciaFinanceiraExterna.objects.filter(
                estorno__pagamento=self.pagamento
            ).exists()
        )
        self.assertFalse(
            HistoricoFinanceiro.objects.filter(
                conta=self.conta,
                tipo_evento=(
                    HistoricoFinanceiro.TipoEvento.PAGAMENTO_ESTORNADO
                )
            ).exists()
        )


    def test_estorno_com_caixa_aberto_gera_movimentacao_no_mesmo_caixa(self):
        permissao = Permission.objects.get(
            content_type__app_label="financeiro",
            content_type__model="acessocaixa",
            codename="change_acessocaixa",
        )
        self.usuario.user_permissions.add(permissao)

        unidade = Unidade.objects.create(
            nome="Unidade Estorno",
            codigo="UNIDADE-ESTORNO",
            limite_dinheiro_fisico=Decimal("2000.00"),
            limite_comprovante_despesa=Decimal("100.00"),
            prazo_prestacao_adiantamento_dias=7,
            criado_por=self.usuario,
        )

        conceder_acesso_caixa(
            unidade_id=unidade.pk,
            usuario_id=self.usuario.pk,
            administrador=self.usuario,
        )

        caixa = abrir_caixa(
            unidade_id=unidade.pk,
            usuario=self.usuario,
            fundo_inicial=Decimal("150.00"),
            observacao="Abertura para teste de estorno",
        )

        movimentacao_original = registrar_movimentacao_caixa(
            caixa_id=caixa.pk,
            usuario=self.usuario,
            natureza=MovimentacaoCaixa.Natureza.ENTRADA,
            origem=MovimentacaoCaixa.Origem.PAGAMENTO_PACIENTE,
            forma_pagamento=MovimentacaoCaixa.FormaPagamento.PIX,
            valor=self.pagamento.valor,
            descricao="Pagamento original do teste",
            pagamento_id=self.pagamento.pk,
        )

        estorno = registrar_estorno_pagamento(
            pagamento_id=self.pagamento.pk,
            valor=Decimal("40.00"),
            motivo="Devolução parcial",
            usuario=self.usuario,
        )

        movimentacao_estorno = MovimentacaoCaixa.objects.get(
            estorno=estorno
        )

        self.assertEqual(movimentacao_original.caixa_id, caixa.pk)
        self.assertEqual(movimentacao_estorno.caixa_id, caixa.pk)
        self.assertEqual(
            movimentacao_estorno.natureza,
            MovimentacaoCaixa.Natureza.ESTORNO,
        )
        self.assertEqual(
            movimentacao_estorno.origem,
            MovimentacaoCaixa.Origem.ESTORNO,
        )
        self.assertEqual(
            movimentacao_estorno.forma_pagamento,
            Pagamento.FormaPagamento.PIX,
        )
        self.assertEqual(movimentacao_estorno.valor, Decimal("40.00"))
        self.assertFalse(
            OcorrenciaFinanceiraExterna.objects.filter(
                estorno=estorno
            ).exists()
        )


class CancelamentoContaServiceTests(TestCase):

    def setUp(self):
        self.paciente = Paciente.objects.create(
            nome_completo="Paciente Cancelamento",
            telefone="91977776666"
        )

        self.usuario = get_user_model().objects.create_user(
            email="cancelamento@teste.com",
            password="senha123",
            tipo="ADMIN",
        )

        self.conta = ContaReceber.objects.create(
            paciente=self.paciente,
            descricao="Tratamento para cancelamento",
            valor_original=Decimal("200.00"),
            data_vencimento=date(2026, 12, 10)
        )

    def test_cancela_conta_sem_pagamentos(self):
        cancelamento = registrar_cancelamento_conta(
            conta_id=self.conta.id,
            motivo="Tratamento não realizado",
            usuario=self.usuario
        )

        self.conta.refresh_from_db()

        self.assertEqual(self.conta.status, "CANCELADO")
        self.assertEqual(cancelamento.conta, self.conta)
        self.assertEqual(cancelamento.cancelado_por, self.usuario)

    def test_cancela_conta_apos_estorno_integral(self):
        pagamento = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("150.00"),
            forma_pagamento="PIX",
            registrado_por=self.usuario
        )

        registrar_estorno_pagamento(
            pagamento_id=pagamento.id,
            valor=Decimal("150.00"),
            motivo="Devolução integral",
            usuario=self.usuario
        )

        cancelamento = registrar_cancelamento_conta(
            conta_id=self.conta.id,
            motivo="Tratamento cancelado",
            usuario=self.usuario
        )

        self.conta.refresh_from_db()

        self.assertEqual(self.conta.status, "CANCELADO")
        self.assertIsNotNone(cancelamento.id)

    def test_nao_cancela_conta_com_pagamento_liquido(self):
        Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("50.00"),
            forma_pagamento="PIX",
            registrado_por=self.usuario
        )

        with self.assertRaises(ValidationError):
            registrar_cancelamento_conta(
                conta_id=self.conta.id,
                motivo="Cancelamento solicitado",
                usuario=self.usuario
            )

        self.conta.refresh_from_db()
        self.assertNotEqual(self.conta.status, "CANCELADO")

    def test_nao_permite_cancelamento_duplicado(self):
        registrar_cancelamento_conta(
            conta_id=self.conta.id,
            motivo="Primeiro cancelamento",
            usuario=self.usuario
        )

        with self.assertRaises(ValidationError):
            registrar_cancelamento_conta(
                conta_id=self.conta.id,
                motivo="Segundo cancelamento",
                usuario=self.usuario
            )

        self.assertEqual(
            CancelamentoConta.objects.filter(
                conta=self.conta
            ).count(),
            1
        )

    def test_cancelamento_exige_motivo(self):
        with self.assertRaises(ValidationError):
            registrar_cancelamento_conta(
                conta_id=self.conta.id,
                motivo="",
                usuario=self.usuario
            )

    def test_cancelamento_registra_historico(self):
        registrar_cancelamento_conta(
            conta_id=self.conta.id,
            motivo="Solicitação do paciente",
            usuario=self.usuario
        )

        historico = HistoricoFinanceiro.objects.filter(
            conta=self.conta,
            tipo_evento=HistoricoFinanceiro.TipoEvento.CONTA_CANCELADA
        )

        self.assertEqual(historico.count(), 1)
        self.assertEqual(historico.first().usuario, self.usuario)


class PermissoesFinanceiroAPITests(APITestCase):

    def setUp(self):
        User = get_user_model()

        self.usuarios = {
            tipo: User.objects.create_user(
                email=f"{tipo.lower()}@permissoes-teste.com",
                password="senha123",
                tipo=tipo
            )
            for tipo in ["ADMIN", "RECEP", "DENTISTA", "AUXILIAR"]
        }

        permissoes_por_perfil = {
            "ADMIN": [
                ("contareceber", "view"), ("contareceber", "add"), ("contareceber", "change"),
                ("pagamento", "view"), ("pagamento", "add"), ("pagamento", "change"),
                ("parcela", "view"), ("parcela", "add"), ("parcela", "change"),
                ("alocacaopagamento", "view"), ("alocacaopagamento", "add"),
                ("procedimento", "view"), ("procedimento", "add"), ("procedimento", "change"),
            ],
            "RECEP": [
                ("contareceber", "view"),
                ("pagamento", "view"), ("pagamento", "add"),
                ("parcela", "view"),
                ("alocacaopagamento", "view"), ("alocacaopagamento", "add"),
                ("procedimento", "view"),
            ],
        }

        for tipo, permissoes in permissoes_por_perfil.items():
            objetos = [
                Permission.objects.get(
                    content_type__app_label="financeiro",
                    content_type__model=modelo,
                    codename=f"{operacao}_{modelo}",
                )
                for modelo, operacao in permissoes
            ]
            self.usuarios[tipo].user_permissions.add(*objetos)

        permissao_caixa = Permission.objects.get(
            content_type__app_label="financeiro",
            content_type__model="acessocaixa",
            codename="change_acessocaixa",
        )
        self.usuarios["ADMIN"].user_permissions.add(permissao_caixa)

        self.unidade = Unidade.objects.create(
            nome="Unidade Teste API Pagamentos",
            codigo="TESTE-API-PAGAMENTOS",
            limite_dinheiro_fisico=Decimal("2000.00"),
            limite_comprovante_despesa=Decimal("100.00"),
            prazo_prestacao_adiantamento_dias=7,
            criado_por=self.usuarios["ADMIN"],
        )

        for tipo in ["ADMIN", "RECEP"]:
            conceder_acesso_caixa(
                unidade_id=self.unidade.id,
                usuario_id=self.usuarios[tipo].id,
                administrador=self.usuarios["ADMIN"],
            )

        self.caixa = abrir_caixa(
            unidade_id=self.unidade.id,
            usuario=self.usuarios["ADMIN"],
            fundo_inicial=Decimal("150.00"),
            observacao="Caixa compartilhado para teste de API",
        )

        self.paciente = Paciente.objects.create(
            nome_completo="Paciente Teste Permissões",
            telefone="91977776666"
        )

        self.conta = ContaReceber.objects.create(
            paciente=self.paciente,
            descricao="Tratamento para teste de permissões",
            valor_original=Decimal("500.00"),
            data_vencimento=date(2026, 12, 10)
        )

        self.endpoints_financeiros = [
            "/api/contas-receber/",
            "/api/pagamentos/",
            "/api/parcelas/",
            "/api/alocacoes-pagamento/",
            "/api/estornos/",
            "/api/cancelamentos/",
            "/api/historico/",
            "/api/procedimentos/",
        ]

    def test_contas_inativas_nao_acessam_financeiro(self):
        User = get_user_model()

        for tipo in ["ADMIN", "RECEP"]:
            usuario = self.usuarios[tipo]
            usuario.is_active = False
            usuario.save(update_fields=["is_active"])

            self.client.force_authenticate(user=usuario)

            for endpoint in self.endpoints_financeiros:
                with self.subTest(perfil=tipo, endpoint=endpoint):
                    resposta = self.client.get(endpoint)
                    self.assertEqual(
                        resposta.status_code,
                        status.HTTP_403_FORBIDDEN,
                    )

        superusuario = User.objects.create_superuser(
            email="superusuario-inativo@permissoes-teste.com",
            password="senha123",
        )
        superusuario.is_active = False
        superusuario.save(update_fields=["is_active"])

        self.client.force_authenticate(user=superusuario)

        for endpoint in self.endpoints_financeiros:
            with self.subTest(perfil="SUPERUSER_INATIVO", endpoint=endpoint):
                resposta = self.client.get(endpoint)
                self.assertEqual(
                    resposta.status_code,
                    status.HTTP_403_FORBIDDEN,
                )

    def test_admin_e_recepcao_consultam_apenas_endpoints_permitidos(self):
        for tipo in ["ADMIN", "RECEP"]:
            self.client.force_authenticate(user=self.usuarios[tipo])

            for endpoint in self.endpoints_financeiros:
                endpoints_restritos_recepcao = (
                    "/api/historico/",
                    "/api/estornos/",
                    "/api/cancelamentos/",
                )
                esperado = (
                    status.HTTP_403_FORBIDDEN
                    if tipo == "RECEP" and endpoint in endpoints_restritos_recepcao
                    else status.HTTP_200_OK
                )
                with self.subTest(perfil=tipo, endpoint=endpoint):
                    resposta = self.client.get(endpoint)
                    self.assertEqual(resposta.status_code, esperado)

    def test_dentista_e_auxiliar_nao_podem_consultar_financeiro(self):
        for tipo in ["DENTISTA", "AUXILIAR"]:
            self.client.force_authenticate(
                user=self.usuarios[tipo]
            )

            for endpoint in self.endpoints_financeiros:
                with self.subTest(perfil=tipo, endpoint=endpoint):
                    resposta = self.client.get(endpoint)

                    self.assertEqual(
                        resposta.status_code,
                        status.HTTP_403_FORBIDDEN
                    )

    def test_admin_e_recepcao_podem_registrar_pagamento(self):
        for tipo in ["ADMIN", "RECEP"]:
            self.client.force_authenticate(
                user=self.usuarios[tipo]
            )

            resposta = self.client.post(
                "/api/pagamentos/",
                {
                    "conta": self.conta.id,
                    "valor": "50.00",
                    "forma_pagamento": "PIX",
                    "caixa_id": self.caixa.id,
                },
                format="json"
            )

            with self.subTest(perfil=tipo):
                self.assertEqual(
                    resposta.status_code,
                    status.HTTP_201_CREATED
                )

                pagamento = Pagamento.objects.get(
                    id=resposta.data["id"]
                )

                self.assertEqual(
                    pagamento.registrado_por,
                    self.usuarios[tipo]
                )

    def test_dentista_e_auxiliar_nao_podem_registrar_pagamento(self):
        for tipo in ["DENTISTA", "AUXILIAR"]:
            self.client.force_authenticate(
                user=self.usuarios[tipo]
            )

            resposta = self.client.post(
                "/api/pagamentos/",
                {
                    "conta": self.conta.id,
                    "valor": "50.00",
                    "forma_pagamento": "PIX",
                },
                format="json"
            )

            with self.subTest(perfil=tipo):
                self.assertEqual(
                    resposta.status_code,
                    status.HTTP_403_FORBIDDEN
                )

        self.assertEqual(
            Pagamento.objects.filter(conta=self.conta).count(),
            0
        )

    def test_somente_admin_pode_estornar_pagamento(self):
        for tipo in ["ADMIN", "RECEP"]:
            pagamento = Pagamento.objects.create(
                conta=self.conta,
                valor=Decimal("50.00"),
                forma_pagamento="PIX",
                registrado_por=self.usuarios[tipo]
            )

            self.client.force_authenticate(user=self.usuarios[tipo])
            resposta = self.client.post(
                f"/api/pagamentos/{pagamento.id}/estornar/",
                {"valor": "20.00", "motivo": "Estorno de teste"},
                format="json"
            )

            with self.subTest(perfil=tipo):
                if tipo == "ADMIN":
                    self.assertEqual(resposta.status_code, status.HTTP_201_CREATED)
                    estorno = EstornoPagamento.objects.get(id=resposta.data["id"])
                    self.assertEqual(estorno.registrado_por, self.usuarios[tipo])
                else:
                    self.assertEqual(resposta.status_code, status.HTTP_403_FORBIDDEN)
                    self.assertFalse(EstornoPagamento.objects.filter(pagamento=pagamento).exists())

    def test_dentista_e_auxiliar_nao_podem_estornar_pagamento(self):
        pagamento = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("100.00"),
            forma_pagamento="PIX",
            registrado_por=self.usuarios["RECEP"]
        )

        for tipo in ["DENTISTA", "AUXILIAR"]:
            self.client.force_authenticate(
                user=self.usuarios[tipo]
            )

            resposta = self.client.post(
                f"/api/pagamentos/{pagamento.id}/estornar/",
                {
                    "valor": "20.00",
                    "motivo": "Tentativa de estorno não autorizado"
                },
                format="json"
            )

            with self.subTest(perfil=tipo):
                self.assertEqual(
                    resposta.status_code,
                    status.HTTP_403_FORBIDDEN
                )

        self.assertEqual(
            EstornoPagamento.objects.filter(
                pagamento=pagamento
            ).count(),
            0
        )

    def test_somente_admin_pode_cancelar_conta(self):
        for tipo in ["ADMIN", "RECEP"]:
            conta = ContaReceber.objects.create(
                paciente=self.paciente,
                descricao=f"Conta para cancelamento {tipo}",
                valor_original=Decimal("300.00"),
                data_vencimento=date(2026, 12, 15)
            )

            self.client.force_authenticate(user=self.usuarios[tipo])
            resposta = self.client.post(
                f"/api/contas-receber/{conta.id}/cancelar/",
                {"motivo": "Cancelamento solicitado pelo paciente"},
                format="json"
            )

            with self.subTest(perfil=tipo):
                if tipo == "ADMIN":
                    self.assertEqual(resposta.status_code, status.HTTP_201_CREATED)
                    cancelamento = CancelamentoConta.objects.get(conta=conta)
                    self.assertEqual(cancelamento.cancelado_por, self.usuarios[tipo])
                    conta.refresh_from_db()
                    self.assertEqual(conta.status, "CANCELADO")
                else:
                    self.assertEqual(resposta.status_code, status.HTTP_403_FORBIDDEN)
                    self.assertFalse(CancelamentoConta.objects.filter(conta=conta).exists())
                    conta.refresh_from_db()
                    self.assertNotEqual(conta.status, "CANCELADO")

    def test_dentista_e_auxiliar_nao_podem_cancelar_conta(self):
        for tipo in ["DENTISTA", "AUXILIAR"]:
            self.client.force_authenticate(
                user=self.usuarios[tipo]
            )

            resposta = self.client.post(
                f"/api/contas-receber/{self.conta.id}/cancelar/",
                {
                    "motivo": "Tentativa de cancelamento não autorizado"
                },
                format="json"
            )

            with self.subTest(perfil=tipo):
                self.assertEqual(
                    resposta.status_code,
                    status.HTTP_403_FORBIDDEN
                )

        self.assertFalse(
            CancelamentoConta.objects.filter(
                conta=self.conta
            ).exists()
        )

        self.conta.refresh_from_db()
        self.assertNotEqual(self.conta.status, "CANCELADO")


class AcessoCaixaServiceTests(TestCase):

    def setUp(self):
        User = get_user_model()

        self.admin = User.objects.create_user(
            email="admin.caixa@teste.com",
            password="senha123",
            tipo="ADMIN",
        )

        self.segundo_admin = User.objects.create_user(
            email="admin2.caixa@teste.com",
            password="senha123",
            tipo="ADMIN",
        )

        self.recepcionista = User.objects.create_user(
            email="recepcao.caixa@teste.com",
            password="senha123",
            tipo="RECEP",
        )

        self.usuario_alvo = User.objects.create_user(
            email="usuario.alvo@teste.com",
            password="senha123",
            tipo="RECEP",
        )

        permissao = Permission.objects.get(
            content_type__app_label="financeiro",
            content_type__model="acessocaixa",
            codename="change_acessocaixa",
        )

        self.admin.user_permissions.add(permissao)
        self.segundo_admin.user_permissions.add(permissao)

        self.unidade = Unidade.objects.create(
            nome="Unidade Teste Caixa",
            codigo="TESTE-CAIXA",
            criado_por=self.admin,
        )

    def test_admin_concede_acesso_e_registra_historico(self):
        acesso = conceder_acesso_caixa(
            unidade_id=self.unidade.id,
            usuario_id=self.usuario_alvo.id,
            administrador=self.admin,
            motivo="Liberação operacional",
        )

        self.assertTrue(acesso.ativo)
        self.assertEqual(acesso.unidade, self.unidade)
        self.assertEqual(acesso.usuario, self.usuario_alvo)
        self.assertEqual(acesso.concedido_por, self.admin)

        historico = HistoricoAcessoCaixa.objects.get(acesso=acesso)
        self.assertEqual(
            historico.acao,
            HistoricoAcessoCaixa.Acao.CONCEDIDO,
        )
        self.assertEqual(historico.alterado_por, self.admin)
        self.assertEqual(historico.motivo, "Liberação operacional")

    def test_admin_revoga_acesso_sem_excluir_registro(self):
        acesso = conceder_acesso_caixa(
            unidade_id=self.unidade.id,
            usuario_id=self.usuario_alvo.id,
            administrador=self.admin,
        )

        revogar_acesso_caixa(
            acesso_id=acesso.id,
            administrador=self.admin,
            motivo="Fim da autorização",
        )

        acesso.refresh_from_db()

        self.assertFalse(acesso.ativo)
        self.assertEqual(acesso.revogado_por, self.admin)
        self.assertIsNotNone(acesso.revogado_em)
        self.assertEqual(
            HistoricoAcessoCaixa.objects.filter(acesso=acesso).count(),
            2,
        )

        self.assertTrue(
            HistoricoAcessoCaixa.objects.filter(
                acesso=acesso,
                acao=HistoricoAcessoCaixa.Acao.REVOGADO,
                alterado_por=self.admin,
            ).exists()
        )

    def test_admin_reativa_acesso_com_nova_concessao(self):
        acesso = conceder_acesso_caixa(
            unidade_id=self.unidade.id,
            usuario_id=self.usuario_alvo.id,
            administrador=self.admin,
        )

        revogar_acesso_caixa(
            acesso_id=acesso.id,
            administrador=self.admin,
        )

        conceder_acesso_caixa(
            unidade_id=self.unidade.id,
            usuario_id=self.usuario_alvo.id,
            administrador=self.segundo_admin,
            motivo="Retorno à operação",
        )

        acesso.refresh_from_db()

        self.assertTrue(acesso.ativo)
        self.assertEqual(acesso.concedido_por, self.segundo_admin)
        self.assertIsNone(acesso.revogado_por)
        self.assertIsNone(acesso.revogado_em)
        self.assertEqual(
            HistoricoAcessoCaixa.objects.filter(acesso=acesso).count(),
            3,
        )

        ultima_concessao = HistoricoAcessoCaixa.objects.filter(
            acesso=acesso,
            acao=HistoricoAcessoCaixa.Acao.CONCEDIDO,
        ).order_by("-id").first()

        self.assertEqual(ultima_concessao.alterado_por, self.segundo_admin)
        self.assertEqual(ultima_concessao.motivo, "Retorno à operação")

    def test_acesso_nao_pode_ser_criado_alterado_ou_excluido_diretamente(self):
        acesso_direto = AcessoCaixa(
            unidade=self.unidade,
            usuario=self.usuario_alvo,
            concedido_por=self.admin,
        )
        with self.assertRaises(ValidationError):
            acesso_direto.save()

        acesso = conceder_acesso_caixa(
            unidade_id=self.unidade.id,
            usuario_id=self.usuario_alvo.id,
            administrador=self.admin,
        )
        acesso.ativo = False
        with self.assertRaises(ValidationError):
            acesso.save()

        with self.assertRaises(ValidationError):
            acesso.delete()

    def test_historico_acesso_nao_pode_ser_alterado_ou_excluido(self):
        acesso = conceder_acesso_caixa(
            unidade_id=self.unidade.id,
            usuario_id=self.usuario_alvo.id,
            administrador=self.admin,
        )
        historico = HistoricoAcessoCaixa.objects.get(acesso=acesso)
        historico.motivo = "Tentativa de alteração"

        with self.assertRaises(ValidationError):
            historico.save()
        with self.assertRaises(ValidationError):
            historico.delete()

    def test_recepcionista_sem_permissao_nao_concede_acesso(self):
        with self.assertRaises(ValidationError):
            conceder_acesso_caixa(
                unidade_id=self.unidade.id,
                usuario_id=self.usuario_alvo.id,
                administrador=self.recepcionista,
            )

        self.assertFalse(
            AcessoCaixa.objects.filter(
                unidade=self.unidade,
                usuario=self.usuario_alvo,
            ).exists()
        )

    def test_nao_concede_acesso_a_usuario_inativo(self):
        self.usuario_alvo.is_active = False
        self.usuario_alvo.save(update_fields=["is_active"])

        with self.assertRaises(ValidationError):
            conceder_acesso_caixa(
                unidade_id=self.unidade.id,
                usuario_id=self.usuario_alvo.id,
                administrador=self.admin,
            )

        self.assertFalse(
            AcessoCaixa.objects.filter(
                unidade=self.unidade,
                usuario=self.usuario_alvo,
            ).exists()
        )


class CaixaOperacaoServiceTests(TestCase):

    def setUp(self):
        User = get_user_model()

        self.admin = User.objects.create_user(
            email="admin.operacao@teste.com",
            password="senha123",
            tipo="ADMIN",
        )
        self.segundo_admin = User.objects.create_user(
            email="admin2.operacao@teste.com",
            password="senha123",
            tipo="ADMIN",
        )
        self.recepcionista = User.objects.create_user(
            email="recepcao.operacao@teste.com",
            password="senha123",
            tipo="RECEP",
        )

        permissao = Permission.objects.get(
            content_type__app_label="financeiro",
            content_type__model="acessocaixa",
            codename="change_acessocaixa",
        )
        self.admin.user_permissions.add(permissao)
        self.segundo_admin.user_permissions.add(permissao)

        self.unidade = Unidade.objects.create(
            nome="Unidade Operação Caixa",
            codigo="OPERACAO-CAIXA",
            limite_dinheiro_fisico=Decimal("2000.00"),
            limite_comprovante_despesa=Decimal("100.00"),
            prazo_prestacao_adiantamento_dias=7,
            criado_por=self.admin,
        )

        self.acesso_admin = conceder_acesso_caixa(
            unidade_id=self.unidade.id,
            usuario_id=self.admin.id,
            administrador=self.admin,
        )

    def conceder_acesso(self, usuario):
        return conceder_acesso_caixa(
            unidade_id=self.unidade.id,
            usuario_id=usuario.id,
            administrador=self.admin,
        )

    def abrir_sessao(self):
        return abrir_caixa(
            unidade_id=self.unidade.id,
            usuario=self.admin,
            fundo_inicial=Decimal("150.00"),
            observacao="Abertura de teste",
        )

    def test_abre_caixa_com_acesso_operacional(self):
        caixa = self.abrir_sessao()

        self.assertEqual(caixa.unidade, self.unidade)
        self.assertEqual(caixa.status, Caixa.Status.ABERTO)
        self.assertEqual(caixa.aberto_por, self.admin)
        self.assertEqual(caixa.responsavel_atual, self.admin)
        self.assertEqual(caixa.fundo_inicial, Decimal("150.00"))

    def test_nao_abre_caixa_sem_configuracoes_obrigatorias(self):
        unidade_sem_configuracao = Unidade.objects.create(
            nome="Unidade Sem Configuração",
            codigo="SEM-CONFIG-CAIXA",
            criado_por=self.admin,
        )
        conceder_acesso_caixa(
            unidade_id=unidade_sem_configuracao.id,
            usuario_id=self.admin.id,
            administrador=self.admin,
        )

        with self.assertRaisesMessage(
            ValidationError,
            "Configure a unidade antes de abrir o caixa.",
        ):
            abrir_caixa(
                unidade_id=unidade_sem_configuracao.id,
                usuario=self.admin,
                fundo_inicial=Decimal("100.00"),
            )

        self.assertFalse(
            Caixa.objects.filter(
                unidade=unidade_sem_configuracao
            ).exists()
        )

    def test_nao_abre_caixa_sem_acesso_operacional(self):
        with self.assertRaises(ValidationError):
            abrir_caixa(
                unidade_id=self.unidade.id,
                usuario=self.segundo_admin,
                fundo_inicial=Decimal("100.00"),
            )

        self.assertFalse(
            Caixa.objects.filter(unidade=self.unidade).exists()
        )

    def test_nao_permite_duas_sessoes_abertas_na_mesma_unidade(self):
        self.abrir_sessao()

        with self.assertRaises(ValidationError):
            self.abrir_sessao()

        self.assertEqual(
            Caixa.objects.filter(
                unidade=self.unidade,
                status=Caixa.Status.ABERTO,
            ).count(),
            1,
        )

    def test_responsavel_atual_transfere_e_registra_historico(self):
        self.conceder_acesso(self.recepcionista)
        caixa = self.abrir_sessao()

        transferir_responsabilidade_caixa(
            caixa_id=caixa.id,
            novo_responsavel_id=self.recepcionista.id,
            transferido_por=self.admin,
            observacao="Passagem de turno",
        )

        caixa.refresh_from_db()
        historico = HistoricoTurnoCaixa.objects.get(caixa=caixa)

        self.assertEqual(caixa.responsavel_atual, self.recepcionista)
        self.assertEqual(historico.responsavel_anterior, self.admin)
        self.assertEqual(historico.novo_responsavel, self.recepcionista)
        self.assertEqual(historico.transferido_por, self.admin)
        self.assertEqual(historico.observacao, "Passagem de turno")

    def test_terceiro_nao_transfere_enquanto_responsavel_atual_tem_acesso(self):
        self.conceder_acesso(self.segundo_admin)
        self.conceder_acesso(self.recepcionista)
        caixa = self.abrir_sessao()

        with self.assertRaises(ValidationError):
            transferir_responsabilidade_caixa(
                caixa_id=caixa.id,
                novo_responsavel_id=self.recepcionista.id,
                transferido_por=self.segundo_admin,
            )

        caixa.refresh_from_db()
        self.assertEqual(caixa.responsavel_atual, self.admin)
        self.assertFalse(
            HistoricoTurnoCaixa.objects.filter(caixa=caixa).exists()
        )

    def test_usuario_autorizado_assume_apos_revogacao_do_responsavel(self):
        self.conceder_acesso(self.segundo_admin)
        self.conceder_acesso(self.recepcionista)
        caixa = self.abrir_sessao()

        revogar_acesso_caixa(
            acesso_id=self.acesso_admin.id,
            administrador=self.admin,
            motivo="Encerramento do acesso operacional",
        )

        transferir_responsabilidade_caixa(
            caixa_id=caixa.id,
            novo_responsavel_id=self.recepcionista.id,
            transferido_por=self.segundo_admin,
            observacao="Assunção após revogação",
        )

        caixa.refresh_from_db()
        historico = HistoricoTurnoCaixa.objects.get(caixa=caixa)

        self.assertEqual(caixa.status, Caixa.Status.ABERTO)
        self.assertEqual(caixa.responsavel_atual, self.recepcionista)
        self.assertEqual(historico.responsavel_anterior, self.admin)
        self.assertEqual(historico.transferido_por, self.segundo_admin)


    def test_fundo_inicial_invalido_e_rejeitado(self):
        for valor in (Decimal("-1.00"), "valor-invalido"):
            with self.subTest(valor=valor):
                with self.assertRaises(ValidationError):
                    abrir_caixa(
                        unidade_id=self.unidade.id,
                        usuario=self.admin,
                        fundo_inicial=valor,
                    )

        self.assertFalse(Caixa.objects.filter(unidade=self.unidade).exists())

    def test_usuario_inativo_nao_abre_caixa(self):
        self.admin.is_active = False
        self.admin.save(update_fields=["is_active"])

        with self.assertRaises(ValidationError):
            abrir_caixa(
                unidade_id=self.unidade.id,
                usuario=self.admin,
                fundo_inicial=Decimal("100.00"),
            )

        self.assertFalse(Caixa.objects.filter(unidade=self.unidade).exists())

    def test_unidade_inativa_nao_permite_abertura(self):
        self.unidade.ativo = False
        self.unidade.save(update_fields=["ativo"])

        with self.assertRaises(ValidationError):
            abrir_caixa(
                unidade_id=self.unidade.id,
                usuario=self.admin,
                fundo_inicial=Decimal("100.00"),
            )

        self.assertFalse(Caixa.objects.filter(unidade=self.unidade).exists())

    def test_nao_transfere_para_usuario_sem_acesso(self):
        caixa = self.abrir_sessao()

        with self.assertRaises(ValidationError):
            transferir_responsabilidade_caixa(
                caixa_id=caixa.id,
                novo_responsavel_id=self.recepcionista.id,
                transferido_por=self.admin,
            )

        caixa.refresh_from_db()
        self.assertEqual(caixa.responsavel_atual, self.admin)
        self.assertFalse(
            HistoricoTurnoCaixa.objects.filter(caixa=caixa).exists()
        )

    def test_caixa_nao_pode_ser_criado_diretamente_ou_excluido(self):
        caixa_direto = Caixa(
            unidade=self.unidade,
            aberto_por=self.admin,
            responsavel_atual=self.admin,
            fundo_inicial=Decimal("100.00"),
        )
        with self.assertRaises(ValidationError):
            caixa_direto.save()

        caixa = self.abrir_sessao()
        with self.assertRaises(ValidationError):
            caixa.delete()

    def test_historico_turno_nao_pode_ser_alterado_ou_excluido(self):
        self.conceder_acesso(self.recepcionista)
        caixa = self.abrir_sessao()
        transferir_responsabilidade_caixa(
            caixa_id=caixa.id,
            novo_responsavel_id=self.recepcionista.id,
            transferido_por=self.admin,
        )

        historico = HistoricoTurnoCaixa.objects.get(caixa=caixa)
        historico.observacao = "Tentativa de alteração"
        with self.assertRaises(ValidationError):
            historico.save()
        with self.assertRaises(ValidationError):
            historico.delete()

    def test_fechamento_exige_servico_especifico_e_sessao_fechada_e_imutavel(self):
        caixa = self.abrir_sessao()

        caixa.status = Caixa.Status.FECHADO
        caixa._alteracao_autorizada_por_servico = True
        try:
            with self.assertRaises(ValidationError):
                caixa.save()
        finally:
            del caixa._alteracao_autorizada_por_servico

        caixa.refresh_from_db()
        self.assertEqual(caixa.status, Caixa.Status.ABERTO)
        self.assertFalse(ConferenciaCaixa.objects.filter(caixa=caixa).exists())

        caixa = fechar_caixa(
            caixa_id=caixa.id,
            usuario=self.admin,
            saldo_dinheiro_contado=Decimal("150.00"),
        )

        caixa.refresh_from_db()
        conferencia = ConferenciaCaixa.objects.get(caixa=caixa)

        self.assertEqual(caixa.status, Caixa.Status.FECHADO)
        self.assertEqual(caixa.fechado_por, self.admin)
        self.assertIsNotNone(caixa.fechado_em)
        self.assertEqual(
            conferencia.saldo_dinheiro_esperado,
            Decimal("150.00"),
        )
        self.assertEqual(
            conferencia.saldo_dinheiro_contado,
            Decimal("150.00"),
        )
        self.assertEqual(
            conferencia.diferenca_dinheiro,
            Decimal("0.00"),
        )

        caixa.observacao_abertura = "Tentativa de alteração"
        caixa._alteracao_autorizada_por_servico = True
        try:
            with self.assertRaises(ValidationError):
                caixa.save()
        finally:
            del caixa._alteracao_autorizada_por_servico

        caixa.refresh_from_db()
        self.assertEqual(caixa.observacao_abertura, "Abertura de teste")
        self.assertEqual(caixa.status, Caixa.Status.FECHADO)



    def test_fechamento_confere_pix_debito_credito_e_estornos_sem_afetar_dinheiro(self):
        caixa = self.abrir_sessao()
        paciente = Paciente.objects.create(
            nome_completo="Paciente Conferência Eletrônica",
            telefone="91988887777",
        )

        cenarios = (
            (Pagamento.FormaPagamento.PIX, Decimal("100.00"), Decimal("20.00")),
            (Pagamento.FormaPagamento.CARTAO_DEBITO, Decimal("200.00"), Decimal("50.00")),
            (Pagamento.FormaPagamento.CARTAO_CREDITO, Decimal("300.00"), Decimal("30.00")),
        )

        for indice, (forma, valor, valor_estorno) in enumerate(cenarios, start=1):
            conta = ContaReceber.objects.create(
                paciente=paciente,
                descricao=f"Cobrança teste de conferência {indice}",
                valor_original=valor,
                data_vencimento=date(2026, 12, 10),
            )
            pagamento = Pagamento.objects.create(
                conta=conta,
                valor=valor,
                forma_pagamento=forma,
                registrado_por=self.admin,
            )

            registrar_movimentacao_caixa(
                caixa_id=caixa.pk,
                usuario=self.admin,
                natureza=MovimentacaoCaixa.Natureza.ENTRADA,
                origem=MovimentacaoCaixa.Origem.PAGAMENTO_PACIENTE,
                forma_pagamento=forma,
                valor=valor,
                descricao=f"Recebimento de teste {indice}",
                pagamento_id=pagamento.pk,
            )

            registrar_estorno_pagamento(
                pagamento_id=pagamento.pk,
                valor=valor_estorno,
                motivo=f"Estorno parcial de teste {indice}",
                usuario=self.admin,
            )

        self.assertEqual(_saldo_dinheiro_caixa(caixa=caixa), Decimal("150.00"))

        caixa = fechar_caixa(
            caixa_id=caixa.pk,
            usuario=self.admin,
            saldo_dinheiro_contado=Decimal("150.00"),
        )
        conferencia = ConferenciaCaixa.objects.get(caixa=caixa)

        self.assertEqual(conferencia.saldo_dinheiro_esperado, Decimal("150.00"))
        self.assertEqual(conferencia.saldo_dinheiro_contado, Decimal("150.00"))
        self.assertEqual(conferencia.diferenca_dinheiro, Decimal("0.00"))

        self.assertEqual(conferencia.pix_entradas, Decimal("100.00"))
        self.assertEqual(conferencia.pix_estornos, Decimal("20.00"))
        self.assertEqual(conferencia.pix_liquido, Decimal("80.00"))

        self.assertEqual(conferencia.debito_entradas, Decimal("200.00"))
        self.assertEqual(conferencia.debito_estornos, Decimal("50.00"))
        self.assertEqual(conferencia.debito_liquido, Decimal("150.00"))

        self.assertEqual(conferencia.credito_entradas, Decimal("300.00"))
        self.assertEqual(conferencia.credito_estornos, Decimal("30.00"))
        self.assertEqual(conferencia.credito_liquido, Decimal("270.00"))
        self.assertEqual(caixa.status, Caixa.Status.FECHADO)

    def test_fechamento_registra_sobra_com_justificativa(self):
        caixa = self.abrir_sessao()

        caixa = fechar_caixa(
            caixa_id=caixa.id,
            usuario=self.admin,
            saldo_dinheiro_contado=Decimal("160.00"),
            justificativa_divergencia="Sobra identificada na contagem.",
        )

        conferencia = ConferenciaCaixa.objects.get(caixa=caixa)
        self.assertEqual(conferencia.saldo_dinheiro_esperado, Decimal("150.00"))
        self.assertEqual(conferencia.saldo_dinheiro_contado, Decimal("160.00"))
        self.assertEqual(conferencia.diferenca_dinheiro, Decimal("10.00"))
        self.assertEqual(
            conferencia.justificativa_divergencia,
            "Sobra identificada na contagem.",
        )
        self.assertEqual(caixa.status, Caixa.Status.FECHADO)

    def test_fechamento_registra_falta_com_justificativa(self):
        caixa = self.abrir_sessao()

        caixa = fechar_caixa(
            caixa_id=caixa.id,
            usuario=self.admin,
            saldo_dinheiro_contado=Decimal("140.00"),
            justificativa_divergencia="Falta identificada na contagem.",
        )

        conferencia = ConferenciaCaixa.objects.get(caixa=caixa)
        self.assertEqual(conferencia.saldo_dinheiro_esperado, Decimal("150.00"))
        self.assertEqual(conferencia.saldo_dinheiro_contado, Decimal("140.00"))
        self.assertEqual(conferencia.diferenca_dinheiro, Decimal("-10.00"))
        self.assertEqual(
            conferencia.justificativa_divergencia,
            "Falta identificada na contagem.",
        )
        self.assertEqual(caixa.status, Caixa.Status.FECHADO)

    def test_divergencia_sem_justificativa_impede_fechamento_e_faz_rollback(self):
        caixa = self.abrir_sessao()

        with self.assertRaises(ValidationError):
            fechar_caixa(
                caixa_id=caixa.id,
                usuario=self.admin,
                saldo_dinheiro_contado=Decimal("160.00"),
            )

        caixa.refresh_from_db()
        self.assertEqual(caixa.status, Caixa.Status.ABERTO)
        self.assertIsNone(caixa.fechado_por)
        self.assertIsNone(caixa.fechado_em)
        self.assertFalse(ConferenciaCaixa.objects.filter(caixa=caixa).exists())

    def test_nao_permite_fechar_caixa_mais_de_uma_vez(self):
        caixa = self.abrir_sessao()

        fechar_caixa(
            caixa_id=caixa.id,
            usuario=self.admin,
            saldo_dinheiro_contado=Decimal("150.00"),
        )

        with self.assertRaises(ValidationError):
            fechar_caixa(
                caixa_id=caixa.id,
                usuario=self.admin,
                saldo_dinheiro_contado=Decimal("150.00"),
            )

        self.assertEqual(ConferenciaCaixa.objects.filter(caixa=caixa).count(), 1)

    def test_usuario_sem_acesso_operacional_nao_fecha_caixa(self):
        caixa = self.abrir_sessao()

        with self.assertRaises(ValidationError):
            fechar_caixa(
                caixa_id=caixa.id,
                usuario=self.segundo_admin,
                saldo_dinheiro_contado=Decimal("150.00"),
            )

        caixa.refresh_from_db()
        self.assertEqual(caixa.status, Caixa.Status.ABERTO)
        self.assertFalse(ConferenciaCaixa.objects.filter(caixa=caixa).exists())



class MovimentacaoCaixaServiceTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_user(
            email="admin.movimentacao@teste.com",
            password="senha123",
            tipo="ADMIN",
        )

        permissao = Permission.objects.get(
            content_type__app_label="financeiro",
            content_type__model="acessocaixa",
            codename="change_acessocaixa",
        )
        self.admin.user_permissions.add(permissao)

        self.unidade = Unidade.objects.create(
            nome="Unidade Teste Movimentação",
            codigo="TESTE-MOVIMENTACAO",
            limite_dinheiro_fisico=Decimal("2000.00"),
            limite_comprovante_despesa=Decimal("100.00"),
            prazo_prestacao_adiantamento_dias=7,
            criado_por=self.admin,
        )

        self.acesso = conceder_acesso_caixa(
            unidade_id=self.unidade.id,
            usuario_id=self.admin.id,
            administrador=self.admin,
        )

        self.caixa = abrir_caixa(
            unidade_id=self.unidade.id,
            usuario=self.admin,
            fundo_inicial=Decimal("150.00"),
            observacao="Abertura de teste",
        )

    def registrar(self, **kwargs):
        dados = {
            "caixa_id": self.caixa.id,
            "usuario": self.admin,
            "natureza": MovimentacaoCaixa.Natureza.ENTRADA,
            "origem": MovimentacaoCaixa.Origem.MOVIMENTACAO_AVULSA,
            "forma_pagamento": MovimentacaoCaixa.FormaPagamento.DINHEIRO,
            "valor": Decimal("50.00"),
            "descricao": "Movimentação de teste",
        }
        dados.update(kwargs)
        return registrar_movimentacao_caixa(**dados)

    def test_entrada_em_dinheiro_aumenta_saldo_fisico(self):
        movimentacao = self.registrar()
        movimentacao.refresh_from_db()

        self.assertEqual(
            _saldo_dinheiro_caixa(caixa=self.caixa),
            Decimal("200.00"),
        )
        self.assertEqual(movimentacao.saldo_dinheiro_apos, Decimal("200.00"))
        self.assertFalse(movimentacao.alerta_limite_dinheiro)

    def test_pix_vinculado_a_pagamento_nao_altera_saldo_fisico(self):
        paciente = Paciente.objects.create(
            nome_completo="Paciente Teste PIX",
            telefone="91988887777",
        )
        conta = ContaReceber.objects.create(
            paciente=paciente,
            descricao="Tratamento odontológico",
            valor_original=Decimal("200.00"),
            desconto=Decimal("0.00"),
            data_vencimento=date(2026, 11, 30),
        )
        pagamento = Pagamento.objects.create(
            conta=conta,
            valor=Decimal("50.00"),
            forma_pagamento=Pagamento.FormaPagamento.PIX,
            registrado_por=self.admin,
        )

        movimentacao = self.registrar(
            origem=MovimentacaoCaixa.Origem.PAGAMENTO_PACIENTE,
            forma_pagamento=MovimentacaoCaixa.FormaPagamento.PIX,
            pagamento_id=pagamento.id,
        )
        movimentacao.refresh_from_db()

        self.assertEqual(movimentacao.pagamento, pagamento)
        self.assertEqual(
            _saldo_dinheiro_caixa(caixa=self.caixa),
            Decimal("150.00"),
        )
        self.assertEqual(movimentacao.saldo_dinheiro_apos, Decimal("150.00"))
        self.assertFalse(movimentacao.alerta_limite_dinheiro)

    def test_sangria_nao_permite_saldo_negativo(self):
        with self.assertRaises(ValidationError):
            self.registrar(
                natureza=MovimentacaoCaixa.Natureza.SANGRIA,
                valor=Decimal("151.00"),
                destino_sangria="Retirada para banco",
                recebedor_sangria="Responsável pelo transporte",
            )

        self.assertFalse(
            MovimentacaoCaixa.objects.filter(caixa=self.caixa).exists()
        )
        self.assertEqual(
            _saldo_dinheiro_caixa(caixa=self.caixa),
            Decimal("150.00"),
        )

    def test_sangria_sem_entrega_a_terceiro_permite_recebedor_vazio(self):
        movimentacao = self.registrar(
            natureza=MovimentacaoCaixa.Natureza.SANGRIA,
            valor=Decimal("40.00"),
            destino_sangria="Depósito bancário",
            entregue_a_terceiro=False,
        )
        movimentacao.refresh_from_db()

        self.assertEqual(movimentacao.recebedor_sangria, "")
        self.assertFalse(movimentacao.entregue_a_terceiro)
        self.assertEqual(
            movimentacao.saldo_dinheiro_apos,
            Decimal("110.00"),
        )
        self.assertEqual(
            _saldo_dinheiro_caixa(caixa=self.caixa),
            Decimal("110.00"),
        )

    def test_sangria_entregue_a_terceiro_exige_recebedor(self):
        movimentacao = self.registrar(
            natureza=MovimentacaoCaixa.Natureza.SANGRIA,
            valor=Decimal("40.00"),
            destino_sangria="Entrega ao responsável pelo depósito",
            entregue_a_terceiro=True,
            recebedor_sangria="Responsável pelo transporte",
        )
        movimentacao.refresh_from_db()

        self.assertTrue(movimentacao.entregue_a_terceiro)
        self.assertEqual(
            movimentacao.recebedor_sangria,
            "Responsável pelo transporte",
        )

    def test_sangria_entregue_a_terceiro_sem_recebedor_e_rejeitada(self):
        with self.assertRaises(ValidationError):
            self.registrar(
                natureza=MovimentacaoCaixa.Natureza.SANGRIA,
                valor=Decimal("40.00"),
                destino_sangria="Entrega a terceiro",
                entregue_a_terceiro=True,
            )

        self.assertFalse(
            MovimentacaoCaixa.objects.filter(caixa=self.caixa).exists()
        )
        self.assertEqual(
            _saldo_dinheiro_caixa(caixa=self.caixa),
            Decimal("150.00"),
        )

    def test_suprimento_aumenta_saldo_e_persiste_origem_e_entregador(self):
        movimentacao = self.registrar(
            natureza=MovimentacaoCaixa.Natureza.SUPRIMENTO,
            valor=Decimal("60.00"),
            origem_suprimento="Reforço de caixa",
            entregador_suprimento="Responsável pelo suprimento",
        )
        movimentacao.refresh_from_db()

        self.assertEqual(
            movimentacao.origem_suprimento,
            "Reforço de caixa",
        )
        self.assertEqual(
            movimentacao.entregador_suprimento,
            "Responsável pelo suprimento",
        )
        self.assertEqual(
            movimentacao.saldo_dinheiro_apos,
            Decimal("210.00"),
        )
        self.assertEqual(
            _saldo_dinheiro_caixa(caixa=self.caixa),
            Decimal("210.00"),
        )

    def test_usuario_sem_acesso_operacional_nao_movimenta(self):
        revogar_acesso_caixa(
            acesso_id=self.acesso.id,
            administrador=self.admin,
            motivo="Revogação para teste",
        )

        with self.assertRaises(ValidationError):
            self.registrar()

        self.assertFalse(
            MovimentacaoCaixa.objects.filter(caixa=self.caixa).exists()
        )

    def test_limite_fisico_gera_alerta_sem_bloquear_entrada(self):
        movimentacao = self.registrar(valor=Decimal("1900.00"))
        movimentacao.refresh_from_db()

        self.assertEqual(
            movimentacao.saldo_dinheiro_apos,
            Decimal("2050.00"),
        )
        self.assertTrue(movimentacao.alerta_limite_dinheiro)
        self.assertEqual(
            MovimentacaoCaixa.objects.filter(caixa=self.caixa).count(),
            1,
        )


class EscritaControladaQuerySetTests(TestCase):

    def test_bloqueia_operacoes_em_lote_nos_seis_modelos(self):
        modelos = (
            Unidade,
            HistoricoConfiguracaoUnidade,
            AcessoCaixa,
            HistoricoAcessoCaixa,
            Caixa,
            HistoricoTurnoCaixa,
        )

        operacoes = (
            ("update", lambda queryset: queryset.update()),
            (
                "bulk_update",
                lambda queryset: queryset.bulk_update([], ["id"]),
            ),
            (
                "bulk_create",
                lambda queryset: queryset.bulk_create([]),
            ),
            ("delete", lambda queryset: queryset.delete()),
        )

        for modelo in modelos:
            for nome_operacao, executar in operacoes:
                with self.subTest(
                    modelo=modelo.__name__,
                    operacao=nome_operacao,
                ):
                    with self.assertRaises(ValidationError):
                        executar(modelo.objects.all())


class ConfiguracaoUnidadeServiceTests(TestCase):

    def setUp(self):
        User = get_user_model()

        self.admin = User.objects.create_user(
            email="admin.config@teste.com",
            password="senha123",
            tipo="ADMIN",
        )

        self.admin_sem_permissao = User.objects.create_user(
            email="admin.sem.permissao@teste.com",
            password="senha123",
            tipo="ADMIN",
        )

        self.admin_apenas_acesso = User.objects.create_user(
            email="admin.apenas.acesso@teste.com",
            password="senha123",
            tipo="ADMIN",
        )

        self.recepcionista = User.objects.create_user(
            email="recepcao.config@teste.com",
            password="senha123",
            tipo="RECEP",
        )

        permissao_unidade = Permission.objects.get(
            content_type__app_label="financeiro",
            content_type__model="unidade",
            codename="change_unidade",
        )
        permissao_acesso = Permission.objects.get(
            content_type__app_label="financeiro",
            content_type__model="acessocaixa",
            codename="change_acessocaixa",
        )
        self.admin.user_permissions.add(permissao_unidade)
        self.admin_apenas_acesso.user_permissions.add(permissao_acesso)

        self.unidade = Unidade.objects.create(
            nome="Unidade Configuração",
            codigo="CONFIG-TESTE",
            criado_por=self.admin,
        )

    def configurar(self, **kwargs):
        dados = {
            "unidade_id": self.unidade.id,
            "administrador": self.admin,
            "limite_dinheiro_fisico": Decimal("500.00"),
            "limite_comprovante_despesa": Decimal("150.00"),
            "prazo_prestacao_adiantamento_dias": 7,
            "motivo": "Configuração inicial da unidade",
        }
        dados.update(kwargs)
        return configurar_unidade(**dados)

    def test_admin_configura_os_tres_parametros_e_registra_historico(self):
        self.configurar()

        self.unidade.refresh_from_db()

        self.assertEqual(
            self.unidade.limite_dinheiro_fisico,
            Decimal("500.00"),
        )
        self.assertEqual(
            self.unidade.limite_comprovante_despesa,
            Decimal("150.00"),
        )
        self.assertEqual(
            self.unidade.prazo_prestacao_adiantamento_dias,
            7,
        )
        self.assertEqual(
            HistoricoConfiguracaoUnidade.objects.filter(
                unidade=self.unidade
            ).count(),
            3,
        )

    def test_alteracao_registra_valores_anterior_e_novo(self):
        self.configurar()

        self.configurar(
            limite_dinheiro_fisico=Decimal("800.00"),
            motivo="Atualização do limite físico",
        )

        historico = HistoricoConfiguracaoUnidade.objects.get(
            unidade=self.unidade,
            configuracao=(
                HistoricoConfiguracaoUnidade.Configuracao.LIMITE_DINHEIRO
            ),
            valor_novo="800.00",
        )

        self.assertEqual(historico.valor_anterior, "500.00")
        self.assertEqual(historico.valor_novo, "800.00")
        self.assertEqual(historico.motivo, "Atualização do limite físico")
        self.assertEqual(historico.alterado_por, self.admin)

    def test_rejeita_limites_negativos(self):
        with self.assertRaises(ValidationError):
            self.configurar(limite_dinheiro_fisico=Decimal("-1.00"))

        with self.assertRaises(ValidationError):
            self.configurar(limite_comprovante_despesa=Decimal("-1.00"))

    def test_rejeita_prazo_invalido(self):
        with self.assertRaises(ValidationError):
            self.configurar(prazo_prestacao_adiantamento_dias=0)

        with self.assertRaises(ValidationError):
            self.configurar(prazo_prestacao_adiantamento_dias=1.5)

    def test_exige_motivo(self):
        with self.assertRaises(ValidationError):
            self.configurar(motivo="   ")

    def test_recepcionista_nao_pode_configurar_unidade(self):
        with self.assertRaises(ValidationError):
            self.configurar(administrador=self.recepcionista)

    def test_admin_sem_permissao_nao_pode_configurar_unidade(self):
        with self.assertRaises(ValidationError):
            self.configurar(administrador=self.admin_sem_permissao)

    def test_permissao_apenas_de_acesso_caixa_nao_configura_unidade(self):
        with self.assertRaises(ValidationError):
            self.configurar(administrador=self.admin_apenas_acesso)

    def test_configuracao_direta_da_unidade_e_historico_sao_protegidos(self):
        self.configurar()

        self.unidade.refresh_from_db()
        self.unidade.limite_dinheiro_fisico = Decimal("900.00")
        with self.assertRaises(ValidationError):
            self.unidade.save()

        historico = HistoricoConfiguracaoUnidade.objects.filter(
            unidade=self.unidade
        ).first()
        historico.motivo = "Tentativa de alteração"
        with self.assertRaises(ValidationError):
            historico.save()
        with self.assertRaises(ValidationError):
            historico.delete()

    def test_rejeita_configuracao_sem_alteracoes(self):
        self.configurar()

        with self.assertRaises(ValidationError):
            self.configurar()

    def test_falha_no_historico_reverte_configuracao(self):
        with patch(
            "apps.financeiro.services.HistoricoConfiguracaoUnidade.objects.create",
            side_effect=ValidationError("Falha simulada no histórico."),
        ):
            with self.assertRaises(ValidationError):
                self.configurar()

        self.unidade.refresh_from_db()

        self.assertIsNone(self.unidade.limite_dinheiro_fisico)
        self.assertIsNone(self.unidade.limite_comprovante_despesa)
        self.assertIsNone(
            self.unidade.prazo_prestacao_adiantamento_dias
        )
        self.assertEqual(
            HistoricoConfiguracaoUnidade.objects.filter(
                unidade=self.unidade
            ).count(),
            0,
        )


class GestaoUnidadeServiceTests(TestCase):

    def setUp(self):
        User = get_user_model()

        self.admin = User.objects.create_user(
            email="admin.unidade@teste.com",
            password="senha123",
            tipo="ADMIN",
        )
        self.admin_sem_permissao = User.objects.create_user(
            email="admin.sem.unidade@teste.com",
            password="senha123",
            tipo="ADMIN",
        )
        self.recepcionista = User.objects.create_user(
            email="recepcao.unidade@teste.com",
            password="senha123",
            tipo="RECEP",
        )

        permissoes = Permission.objects.filter(
            content_type__app_label="financeiro",
            content_type__model="unidade",
            codename__in=["add_unidade", "change_unidade"],
        )
        self.admin.user_permissions.add(*permissoes)

    def test_admin_cria_unidade_sem_configurar_limites_automaticamente(self):
        unidade = criar_unidade(
            administrador=self.admin,
            nome="Unidade Nova",
            codigo="NOVA-01",
            endereco="Rua Central",
            telefone="11999999999",
        )

        self.assertEqual(unidade.nome, "Unidade Nova")
        self.assertEqual(unidade.codigo, "NOVA-01")
        self.assertEqual(unidade.criado_por, self.admin)
        self.assertTrue(unidade.ativo)
        self.assertIsNone(unidade.limite_dinheiro_fisico)
        self.assertIsNone(unidade.limite_comprovante_despesa)
        self.assertIsNone(unidade.prazo_prestacao_adiantamento_dias)

    def test_criacao_exige_permissao_add_unidade(self):
        with self.assertRaises(ValidationError):
            criar_unidade(
                administrador=self.admin_sem_permissao,
                nome="Unidade Bloqueada",
            )

    def test_recepcionista_nao_pode_criar_unidade(self):
        with self.assertRaises(ValidationError):
            criar_unidade(
                administrador=self.recepcionista,
                nome="Unidade Bloqueada",
            )

    def test_edicao_altera_dados_cadastrais(self):
        unidade = criar_unidade(
            administrador=self.admin,
            nome="Unidade Original",
        )

        editada = editar_unidade(
            unidade_id=unidade.id,
            administrador=self.admin,
            nome="Unidade Atualizada",
            codigo="ATUAL-01",
        )

        self.assertEqual(editada.nome, "Unidade Atualizada")
        self.assertEqual(editada.codigo, "ATUAL-01")

    def test_edicao_exige_permissao_change_unidade(self):
        unidade = criar_unidade(
            administrador=self.admin,
            nome="Unidade Original",
        )

        with self.assertRaises(ValidationError):
            editar_unidade(
                unidade_id=unidade.id,
                administrador=self.admin_sem_permissao,
                nome="Tentativa",
            )

    def test_edicao_nao_altera_configuracoes_financeiras(self):
        unidade = criar_unidade(
            administrador=self.admin,
            nome="Unidade Original",
        )

        with self.assertRaises(TypeError):
            editar_unidade(
                unidade_id=unidade.id,
                administrador=self.admin,
                limite_dinheiro_fisico=Decimal("500.00"),
            )

    def test_desativacao_preserva_unidade_e_historico(self):
        unidade = criar_unidade(
            administrador=self.admin,
            nome="Unidade Para Desativar",
        )

        desativada = desativar_unidade(
            unidade_id=unidade.id,
            administrador=self.admin,
        )

        self.assertFalse(desativada.ativo)
        self.assertTrue(Unidade.objects.filter(pk=unidade.id).exists())

    def test_desativacao_exige_permissao_change_unidade(self):
        unidade = criar_unidade(
            administrador=self.admin,
            nome="Unidade Protegida",
        )

        with self.assertRaises(ValidationError):
            desativar_unidade(
                unidade_id=unidade.id,
                administrador=self.admin_sem_permissao,
            )

        unidade.refresh_from_db()
        self.assertTrue(unidade.ativo)

    def test_recepcionista_nao_pode_desativar_unidade(self):
        unidade = criar_unidade(
            administrador=self.admin,
            nome="Unidade Protegida",
        )

        with self.assertRaises(ValidationError):
            desativar_unidade(
                unidade_id=unidade.id,
                administrador=self.recepcionista,
            )

        unidade.refresh_from_db()
        self.assertTrue(unidade.ativo)

    def test_nao_permite_desativar_unidade_com_caixa_aberto(self):
        unidade = criar_unidade(
            administrador=self.admin,
            nome="Unidade Com Caixa",
        )

        unidade.limite_dinheiro_fisico = Decimal("1000.00")
        unidade.limite_comprovante_despesa = Decimal("200.00")
        unidade.prazo_prestacao_adiantamento_dias = 7
        unidade._configuracao_autorizada_por_servico = True
        unidade.save()

        permissao_caixa = Permission.objects.get(
            content_type__app_label="financeiro",
            content_type__model="acessocaixa",
            codename="change_acessocaixa",
        )
        self.admin.user_permissions.add(permissao_caixa)

        conceder_acesso_caixa(
            unidade_id=unidade.id,
            usuario_id=self.admin.id,
            administrador=self.admin,
        )
        abrir_caixa(
            unidade_id=unidade.id,
            usuario=self.admin,
            fundo_inicial=Decimal("150.00"),
            observacao="Caixa aberto para teste de desativação",
        )

        with self.assertRaises(ValidationError):
            desativar_unidade(
                unidade_id=unidade.id,
                administrador=self.admin,
            )

        unidade.refresh_from_db()
        self.assertTrue(unidade.ativo)


class DespesaServiceTests(TestCase):

    def setUp(self):
        from apps.financeiro.models import (
            Fornecedor,
            CategoriaDespesa,
            Despesa,
            HistoricoDespesa,
            RateioDespesa,
            ContaPagar,
            ParcelaPagar,
            HistoricoContaPagar,
            PagamentoPagar,
            EstornoPagamentoPagar,
        )
        from apps.financeiro.services import (
            criar_despesa,
            editar_despesa,
            confirmar_despesa,
            cancelar_despesa,
            gerar_conta_pagar,
            cancelar_conta_pagar,
            regularizar_parcelas_conta_pagar_cancelada,
            registrar_pagamento_pagar,
            estornar_pagamento_pagar,
        )

        self.Fornecedor = Fornecedor
        self.CategoriaDespesa = CategoriaDespesa
        self.Despesa = Despesa
        self.HistoricoDespesa = HistoricoDespesa
        self.RateioDespesa = RateioDespesa
        self.ContaPagar = ContaPagar
        self.ParcelaPagar = ParcelaPagar
        self.HistoricoContaPagar = HistoricoContaPagar
        self.PagamentoPagar = PagamentoPagar
        self.EstornoPagamentoPagar = EstornoPagamentoPagar

        self.criar_despesa = criar_despesa
        self.editar_despesa = editar_despesa
        self.confirmar_despesa = confirmar_despesa
        self.cancelar_despesa = cancelar_despesa
        self.gerar_conta_pagar = gerar_conta_pagar
        self.cancelar_conta_pagar = cancelar_conta_pagar
        self.regularizar_parcelas_conta_pagar_cancelada = (
            regularizar_parcelas_conta_pagar_cancelada
        )
        self.registrar_pagamento_pagar = registrar_pagamento_pagar
        self.estornar_pagamento_pagar = estornar_pagamento_pagar

        User = get_user_model()
        self.admin = User.objects.create_user(
            email="admin.despesas@teste.com",
            password="senha123",
            tipo="ADMIN",
        )

        permissoes = Permission.objects.filter(
            content_type__app_label="financeiro",
            codename__in=[
                "add_despesa",
                "change_despesa",
                "add_rateiodespesa",
                "change_rateiodespesa",
                "add_contapagar",
                "change_contapagar",
                "add_parcelapagar",
                "change_parcelapagar",
                "add_pagamentopagar",
                "add_estornopagamentopagar",
            ],
        )
        self.admin.user_permissions.add(*permissoes)

        self.fornecedor = Fornecedor.objects.create(
            tipo_pessoa="FISICA",
            documento="11111111111",
            nome="Fornecedor de Teste",
            criado_por=self.admin,
        )

        self.categoria = CategoriaDespesa.objects.create(
            nome="Material de escritório",
        )

        self.unidade1 = Unidade.objects.create(
            nome="Unidade Despesa 1",
            codigo="DESP-001",
            criado_por=self.admin,
        )
        self.unidade2 = Unidade.objects.create(
            nome="Unidade Despesa 2",
            codigo="DESP-002",
            criado_por=self.admin,
        )

        self.dados = {
            "usuario": self.admin,
            "fornecedor_id": self.fornecedor.id,
            "categoria_id": self.categoria.id,
            "descricao": "Compra de materiais",
            "valor_total": Decimal("300.00"),
            "data_emissao": date(2026, 12, 5),
            "data_vencimento": date(2027, 1, 5),
            "rateios": [
                {
                    "unidade_id": self.unidade1.id,
                    "valor": Decimal("180.00"),
                },
                {
                    "unidade_id": self.unidade2.id,
                    "valor": Decimal("120.00"),
                },
            ],
        }

    def test_criacao_com_rateio_entre_duas_unidades(self):
        despesa = self.criar_despesa(**self.dados)

        self.assertEqual(
            despesa.status,
            self.Despesa.Status.RASCUNHO,
        )
        self.assertEqual(despesa.rateios.count(), 2)
        self.assertEqual(
            despesa.rateios.aggregate(total=Sum("valor"))["total"],
            Decimal("300.00"),
        )
        self.assertTrue(
            despesa.historico.filter(
                tipo_evento="DESPESA_CRIADA",
                usuario=self.admin,
            ).exists()
        )

    def test_criacao_rejeita_rateio_diferente_do_total(self):
        dados = {
            **self.dados,
            "rateios": [
                {
                    "unidade_id": self.unidade1.id,
                    "valor": Decimal("100.00"),
                },
            ],
        }

        with self.assertRaises(ValidationError):
            self.criar_despesa(**dados)

        self.assertEqual(self.Despesa.objects.count(), 0)

    def test_edicao_de_rascunho_registra_historico(self):
        despesa = self.criar_despesa(**self.dados)

        editada = self.editar_despesa(
            despesa_id=despesa.id,
            usuario=self.admin,
            descricao="Compra de materiais odontológicos",
        )

        self.assertEqual(
            editada.descricao,
            "Compra de materiais odontológicos",
        )
        self.assertTrue(
            editada.historico.filter(
                tipo_evento="DESPESA_EDITADA",
                usuario=self.admin,
            ).exists()
        )

    def test_confirmacao_registra_historico(self):
        despesa = self.criar_despesa(**self.dados)

        confirmada = self.confirmar_despesa(
            despesa_id=despesa.id,
            usuario=self.admin,
        )

        self.assertEqual(
            confirmada.status,
            self.Despesa.Status.CONFIRMADA,
        )
        self.assertTrue(
            confirmada.historico.filter(
                tipo_evento="DESPESA_CONFIRMADA",
                usuario=self.admin,
            ).exists()
        )

    def test_cancelamento_exige_motivo(self):
        despesa = self.criar_despesa(**self.dados)

        with self.assertRaises(ValidationError):
            self.cancelar_despesa(
                despesa_id=despesa.id,
                usuario=self.admin,
                motivo="   ",
            )

        despesa.refresh_from_db()
        self.assertEqual(
            despesa.status,
            self.Despesa.Status.RASCUNHO,
        )

    def test_cancelamento_registra_motivo_e_preserva_historico(self):
        despesa = self.criar_despesa(**self.dados)

        cancelada = self.cancelar_despesa(
            despesa_id=despesa.id,
            usuario=self.admin,
            motivo="Lançamento realizado em duplicidade.",
        )

        self.assertEqual(
            cancelada.status,
            self.Despesa.Status.CANCELADA,
        )

        historico = cancelada.historico.get(
            tipo_evento="DESPESA_CANCELADA"
        )
        self.assertEqual(
            historico.motivo,
            "Lançamento realizado em duplicidade.",
        )
        self.assertEqual(historico.usuario, self.admin)

        with self.assertRaises(ValidationError):
            historico.delete()

    def test_bloqueia_criacao_direta_de_despesa(self):
        with self.assertRaises(ValidationError):
            self.Despesa.objects.create(
                fornecedor=self.fornecedor,
                categoria=self.categoria,
                descricao="Despesa direta",
                valor_total=Decimal("100.00"),
                data_emissao=date(2026, 12, 5),
                data_vencimento=date(2027, 1, 5),
                criado_por=self.admin,
            )

    def test_bloqueia_edicao_direta_de_despesa(self):
        despesa = self.criar_despesa(**self.dados)
        despesa.descricao = "Alteração não autorizada"

        with self.assertRaises(ValidationError):
            despesa.save()

    def test_bloqueia_exclusao_de_despesa(self):
        despesa = self.criar_despesa(**self.dados)

        with self.assertRaises(ValidationError):
            despesa.delete()

        self.assertTrue(
            self.Despesa.objects.filter(pk=despesa.pk).exists()
        )

    def test_bloqueia_alteracao_direta_de_rateio(self):
        despesa = self.criar_despesa(**self.dados)
        rateio = despesa.rateios.first()
        rateio.valor = Decimal("200.00")

        with self.assertRaises(ValidationError):
            rateio.save()

    def test_bloqueia_edicao_e_exclusao_de_historico(self):
        despesa = self.criar_despesa(**self.dados)
        historico = despesa.historico.first()
        historico.descricao = "Alteração não autorizada"

        with self.assertRaises(ValidationError):
            historico.save()

        with self.assertRaises(ValidationError):
            historico.delete()


    def test_falha_no_historico_reverte_criacao(self):
        with patch.object(
            self.HistoricoDespesa.objects,
            "create",
            side_effect=RuntimeError("Falha simulada no histórico"),
        ):
            with self.assertRaises(RuntimeError):
                self.criar_despesa(**self.dados)

        self.assertEqual(self.Despesa.objects.count(), 0)

    def test_falha_no_historico_reverte_edicao(self):
        despesa = self.criar_despesa(**self.dados)
        historicos_antes = despesa.historico.count()

        with patch.object(
            self.HistoricoDespesa.objects,
            "create",
            side_effect=RuntimeError("Falha simulada no histórico"),
        ):
            with self.assertRaises(RuntimeError):
                self.editar_despesa(
                    despesa_id=despesa.id,
                    usuario=self.admin,
                    descricao="Alteração que deve ser revertida",
                )

        despesa.refresh_from_db()
        self.assertEqual(despesa.descricao, self.dados["descricao"])
        self.assertEqual(despesa.historico.count(), historicos_antes)

    def test_falha_no_historico_reverte_confirmacao(self):
        despesa = self.criar_despesa(**self.dados)

        with patch.object(
            self.HistoricoDespesa.objects,
            "create",
            side_effect=RuntimeError("Falha simulada no histórico"),
        ):
            with self.assertRaises(RuntimeError):
                self.confirmar_despesa(
                    despesa_id=despesa.id,
                    usuario=self.admin,
                )

        despesa.refresh_from_db()
        self.assertEqual(despesa.status, self.Despesa.Status.RASCUNHO)

    def test_falha_no_historico_reverte_cancelamento(self):
        despesa = self.criar_despesa(**self.dados)

        with patch.object(
            self.HistoricoDespesa.objects,
            "create",
            side_effect=RuntimeError("Falha simulada no histórico"),
        ):
            with self.assertRaises(RuntimeError):
                self.cancelar_despesa(
                    despesa_id=despesa.id,
                    usuario=self.admin,
                    motivo="Cancelamento de teste",
                )

        despesa.refresh_from_db()
        self.assertEqual(despesa.status, self.Despesa.Status.RASCUNHO)
        self.assertFalse(
            despesa.historico.filter(tipo_evento="DESPESA_CANCELADA").exists()
        )

    def test_nao_permite_editar_despesa_confirmada(self):
        despesa = self._criar_despesa_confirmada()

        with self.assertRaises(ValidationError):
            self.editar_despesa(
                despesa_id=despesa.id,
                usuario=self.admin,
                descricao="Tentativa de alteração",
            )

        despesa.refresh_from_db()
        self.assertEqual(despesa.status, self.Despesa.Status.CONFIRMADA)

    def test_nao_permite_confirmar_despesa_cancelada(self):
        despesa = self.criar_despesa(**self.dados)
        self.cancelar_despesa(
            despesa_id=despesa.id,
            usuario=self.admin,
            motivo="Cancelamento de teste",
        )

        with self.assertRaises(ValidationError):
            self.confirmar_despesa(
                despesa_id=despesa.id,
                usuario=self.admin,
            )

        despesa.refresh_from_db()
        self.assertEqual(despesa.status, self.Despesa.Status.CANCELADA)

    def test_criacao_rejeita_unidade_inativa_no_rateio(self):
        self.unidade1.ativo = False
        self.unidade1.save(update_fields=["ativo"])

        with self.assertRaises(ValidationError):
            self.criar_despesa(**self.dados)

        self.assertEqual(self.Despesa.objects.count(), 0)

    def test_criacao_rejeita_unidade_duplicada_no_rateio(self):
        dados = {
            **self.dados,
            "rateios": [
                {"unidade_id": self.unidade1.id, "valor": Decimal("150.00")},
                {"unidade_id": self.unidade1.id, "valor": Decimal("150.00")},
            ],
        }

        with self.assertRaises(ValidationError):
            self.criar_despesa(**dados)

        self.assertEqual(self.Despesa.objects.count(), 0)

    def _criar_despesa_confirmada(self):
        despesa = self.criar_despesa(**self.dados)
        return self.confirmar_despesa(
            despesa_id=despesa.id,
            usuario=self.admin,
        )

    def _parcelas_validas(self):
        return [
            {
                "numero": 1,
                "valor": Decimal("100.00"),
                "data_vencimento": date(2027, 1, 5),
            },
            {
                "numero": 2,
                "valor": Decimal("200.00"),
                "data_vencimento": date(2027, 2, 5),
            },
        ]

    def _criar_conta_com_parcelas(self):
        despesa = self._criar_despesa_confirmada()
        conta = self.gerar_conta_pagar(
            despesa_id=despesa.id,
            parcelas=self._parcelas_validas(),
            usuario=self.admin,
        )
        parcelas = list(conta.parcelas.order_by("numero"))
        return conta, parcelas

    def _simular_inconsistencia_historica_parcelas_pendentes(self, conta):
        """Simula legado somente no banco isolado de testes."""
        from django.db.models import QuerySet

        evento = conta.historico.get(
            tipo_evento=self.HistoricoContaPagar.TipoEvento.CONTA_CANCELADA
        )
        dados = dict(evento.dados)
        depois = dict(dados["depois"])
        depois["parcelas"] = [
            {**item, "status": self.ParcelaPagar.Status.PENDENTE}
            for item in depois["parcelas"]
        ]
        dados["depois"] = depois

        QuerySet(model=self.ParcelaPagar).filter(conta=conta).update(
            status=self.ParcelaPagar.Status.PENDENTE
        )
        QuerySet(model=self.HistoricoContaPagar).filter(pk=evento.pk).update(
            dados=dados
        )
        evento.refresh_from_db()
        return evento

    def _registrar_pagamento_externo(self, parcela, valor):
        return self.registrar_pagamento_pagar(
            parcela_id=parcela.id,
            valor=Decimal(valor),
            forma_pagamento="PIX",
            origem="EXTERNO",
            usuario=self.admin,
        )

    def _estornar_pagamento_externo(self, pagamento, valor, motivo="Devolução ao fornecedor."):
        return self.estornar_pagamento_pagar(
            pagamento_id=pagamento.id,
            valor=Decimal(valor),
            motivo=motivo,
            origem_devolucao="EXTERNO",
            forma_devolucao="PIX",
            usuario=self.admin,
        )

    def test_gera_conta_pagar_com_parcelas_e_historico(self):
        despesa = self._criar_despesa_confirmada()
        conta = self.gerar_conta_pagar(
            despesa_id=despesa.id,
            parcelas=self._parcelas_validas(),
            usuario=self.admin,
        )

        self.assertEqual(conta.despesa_id, despesa.id)
        self.assertEqual(conta.valor_total, Decimal("300.00"))
        self.assertEqual(conta.status, self.ContaPagar.Status.PENDENTE)
        self.assertEqual(conta.parcelas.count(), 2)
        self.assertEqual(
            conta.parcelas.aggregate(total=Sum("valor"))["total"],
            Decimal("300.00"),
        )
        self.assertTrue(
            conta.historico.filter(
                tipo_evento="CONTA_CRIADA",
                usuario=self.admin,
            ).exists()
        )

    def test_impede_gerar_conta_para_despesa_nao_confirmada(self):
        despesa = self.criar_despesa(**self.dados)

        with self.assertRaises(ValidationError):
            self.gerar_conta_pagar(
                despesa_id=despesa.id,
                parcelas=self._parcelas_validas(),
                usuario=self.admin,
            )

        self.assertFalse(
            self.ContaPagar.objects.filter(despesa=despesa).exists()
        )

    def test_impede_gerar_segunda_conta_para_mesma_despesa(self):
        despesa = self._criar_despesa_confirmada()
        parcelas = self._parcelas_validas()

        self.gerar_conta_pagar(
            despesa_id=despesa.id,
            parcelas=parcelas,
            usuario=self.admin,
        )

        with self.assertRaises(ValidationError):
            self.gerar_conta_pagar(
                despesa_id=despesa.id,
                parcelas=parcelas,
                usuario=self.admin,
            )

        self.assertEqual(
            self.ContaPagar.objects.filter(despesa=despesa).count(),
            1,
        )

    def test_rejeita_parcelas_com_soma_diferente_do_total(self):
        despesa = self._criar_despesa_confirmada()
        parcelas = self._parcelas_validas()
        parcelas[1]["valor"] = Decimal("199.99")

        with self.assertRaises(ValidationError):
            self.gerar_conta_pagar(
                despesa_id=despesa.id,
                parcelas=parcelas,
                usuario=self.admin,
            )

        self.assertFalse(
            self.ContaPagar.objects.filter(despesa=despesa).exists()
        )

    def test_cancelamento_de_conta_pagar_registra_motivo_e_historico(self):
        despesa = self._criar_despesa_confirmada()
        conta = self.gerar_conta_pagar(
            despesa_id=despesa.id,
            parcelas=self._parcelas_validas(),
            usuario=self.admin,
        )

        cancelada = self.cancelar_conta_pagar(
            conta_id=conta.id,
            motivo="Obrigação lançada incorretamente.",
            usuario=self.admin,
        )

        self.assertEqual(
            cancelada.status,
            self.ContaPagar.Status.CANCELADA,
        )
        self.assertEqual(
            cancelada.motivo_cancelamento,
            "Obrigação lançada incorretamente.",
        )
        self.assertEqual(cancelada.cancelado_por, self.admin)
        self.assertIsNotNone(cancelada.cancelado_em)

        historico = cancelada.historico.get(
            tipo_evento="CONTA_CANCELADA"
        )
        self.assertEqual(
            historico.motivo,
            "Obrigação lançada incorretamente.",
        )
        self.assertEqual(historico.usuario, self.admin)

        parcelas_canceladas = list(
            cancelada.parcelas.order_by("numero")
        )
        self.assertEqual(len(parcelas_canceladas), 2)
        self.assertTrue(
            all(
                parcela.status == self.ParcelaPagar.Status.CANCELADA
                for parcela in parcelas_canceladas
            )
        )

        self.assertEqual(
            [
                parcela["status"]
                for parcela in historico.dados["antes"]["parcelas"]
            ],
            ["PENDENTE", "PENDENTE"],
        )
        self.assertEqual(
            [
                parcela["status"]
                for parcela in historico.dados["depois"]["parcelas"]
            ],
            ["CANCELADA", "CANCELADA"],
        )

    def test_regularizacao_historica_cancela_parcelas_e_preserva_evento_original(self):
        conta, _ = self._criar_conta_com_parcelas()
        self.cancelar_conta_pagar(
            conta_id=conta.id,
            motivo="Cancelamento histórico de teste.",
            usuario=self.admin,
        )
        evento_original = self._simular_inconsistencia_historica_parcelas_pendentes(
            conta
        )
        dados_originais = evento_original.dados.copy()

        regularizada = self.regularizar_parcelas_conta_pagar_cancelada(
            conta_id=conta.id,
            motivo="Regularização de inconsistência histórica comprovada.",
            usuario=self.admin,
        )

        self.assertEqual(regularizada.status, self.ContaPagar.Status.CANCELADA)
        self.assertTrue(all(
            p.status == self.ParcelaPagar.Status.CANCELADA
            for p in regularizada.parcelas.all()
        ))

        evento_original.refresh_from_db()
        self.assertEqual(evento_original.dados, dados_originais)

        evento_regularizacao = regularizada.historico.get(
            tipo_evento=self.HistoricoContaPagar.TipoEvento.PARCELAS_REGULARIZADAS
        )
        self.assertEqual(evento_regularizacao.usuario, self.admin)
        self.assertEqual(
            evento_regularizacao.dados["evento_cancelamento_original_id"],
            evento_original.pk,
        )
        self.assertEqual(
            [p["status"] for p in evento_regularizacao.dados["antes"]["parcelas"]],
            ["PENDENTE", "PENDENTE"],
        )
        self.assertEqual(
            [p["status"] for p in evento_regularizacao.dados["depois"]["parcelas"]],
            ["CANCELADA", "CANCELADA"],
        )

    def test_bloqueia_segunda_regularizacao_historica(self):
        conta, _ = self._criar_conta_com_parcelas()
        self.cancelar_conta_pagar(
            conta_id=conta.id,
            motivo="Cancelamento histórico de teste.",
            usuario=self.admin,
        )
        self._simular_inconsistencia_historica_parcelas_pendentes(conta)

        self.regularizar_parcelas_conta_pagar_cancelada(
            conta_id=conta.id,
            motivo="Primeira regularização.",
            usuario=self.admin,
        )
        with self.assertRaises(ValidationError):
            self.regularizar_parcelas_conta_pagar_cancelada(
                conta_id=conta.id,
                motivo="Tentativa repetida.",
                usuario=self.admin,
            )

        self.assertEqual(
            conta.historico.filter(
                tipo_evento=self.HistoricoContaPagar.TipoEvento.PARCELAS_REGULARIZADAS
            ).count(),
            1,
        )

    def test_bloqueia_regularizacao_com_pagamento_liquido_na_parcela(self):
        conta, parcelas = self._criar_conta_com_parcelas()
        self.cancelar_conta_pagar(
            conta_id=conta.id,
            motivo="Cancelamento histórico de teste.",
            usuario=self.admin,
        )
        self._simular_inconsistencia_historica_parcelas_pendentes(conta)

        with patch.object(
            self.ParcelaPagar,
            "valor_pago",
            new_callable=PropertyMock,
            return_value=Decimal("10.00"),
        ):
            with self.assertRaises(ValidationError):
                self.regularizar_parcelas_conta_pagar_cancelada(
                    conta_id=conta.id,
                    motivo="Tentativa com pagamento líquido.",
                    usuario=self.admin,
                )

        self.assertFalse(
            conta.historico.filter(
                tipo_evento=self.HistoricoContaPagar.TipoEvento.PARCELAS_REGULARIZADAS
            ).exists()
        )
        for parcela in parcelas:
            parcela.refresh_from_db()
            self.assertEqual(
                parcela.status,
                self.ParcelaPagar.Status.PENDENTE,
            )

    def test_bloqueia_regularizacao_de_conta_ativa(self):
        conta, parcelas = self._criar_conta_com_parcelas()

        with self.assertRaises(ValidationError):
            self.regularizar_parcelas_conta_pagar_cancelada(
                conta_id=conta.id,
                motivo="Tentativa indevida.",
                usuario=self.admin,
            )

        parcelas[0].refresh_from_db()
        self.assertEqual(
            parcelas[0].status,
            self.ParcelaPagar.Status.PENDENTE,
        )

    def test_bloqueia_edicao_direta_de_parcela_de_conta_cancelada(self):
        conta, parcelas = self._criar_conta_com_parcelas()
        self.cancelar_conta_pagar(
            conta_id=conta.id,
            motivo="Cancelamento de teste.",
            usuario=self.admin,
        )

        parcela = parcelas[0]
        parcela.refresh_from_db()
        parcela.status = self.ParcelaPagar.Status.PENDENTE
        parcela._alterada_por_servico = True

        with self.assertRaises(ValidationError):
            parcela.save()

    def test_bloqueia_cancelamento_direto_da_despesa_com_conta_ativa(self):
        despesa = self._criar_despesa_confirmada()
        self.gerar_conta_pagar(
            despesa_id=despesa.id,
            parcelas=self._parcelas_validas(),
            usuario=self.admin,
        )

        with self.assertRaises(ValidationError):
            self.cancelar_despesa(
                despesa_id=despesa.id,
                usuario=self.admin,
                motivo="Tentativa de cancelamento direto.",
            )

        despesa.refresh_from_db()
        self.assertEqual(
            despesa.status,
            self.Despesa.Status.CONFIRMADA,
        )


    def test_pagamento_parcial_atualiza_saldos_status_e_historico(self):
        conta, parcelas = self._criar_conta_com_parcelas()

        pagamento = self._registrar_pagamento_externo(
            parcelas[0],
            "40.00",
        )

        parcelas[0].refresh_from_db()
        conta.refresh_from_db()

        self.assertEqual(pagamento.valor, Decimal("40.00"))
        self.assertEqual(parcelas[0].valor_pago, Decimal("40.00"))
        self.assertEqual(parcelas[0].saldo_devedor, Decimal("60.00"))
        self.assertEqual(parcelas[0].status, self.ParcelaPagar.Status.PARCIAL)
        self.assertEqual(conta.valor_pago, Decimal("40.00"))
        self.assertEqual(conta.saldo_devedor, Decimal("260.00"))
        self.assertEqual(conta.status, self.ContaPagar.Status.PARCIAL)
        self.assertTrue(
            conta.historico.filter(
                tipo_evento="PAGAMENTO_REGISTRADO",
                usuario=self.admin,
            ).exists()
        )

    def test_pagamento_integral_de_todas_as_parcelas_quita_conta(self):
        conta, parcelas = self._criar_conta_com_parcelas()

        self._registrar_pagamento_externo(parcelas[0], "100.00")
        self._registrar_pagamento_externo(parcelas[1], "200.00")

        conta.refresh_from_db()
        for parcela in parcelas:
            parcela.refresh_from_db()
            self.assertEqual(parcela.status, self.ParcelaPagar.Status.PAGA)
            self.assertEqual(parcela.saldo_devedor, Decimal("0.00"))

        self.assertEqual(conta.valor_pago, Decimal("300.00"))
        self.assertEqual(conta.saldo_devedor, Decimal("0.00"))
        self.assertEqual(conta.status, self.ContaPagar.Status.PAGA)

    def test_bloqueia_pagamento_acima_do_saldo_da_parcela(self):
        conta, parcelas = self._criar_conta_com_parcelas()
        self._registrar_pagamento_externo(parcelas[0], "40.00")

        with self.assertRaises(ValidationError):
            self._registrar_pagamento_externo(parcelas[0], "60.01")

        self.assertEqual(self.PagamentoPagar.objects.count(), 1)
        parcelas[0].refresh_from_db()
        self.assertEqual(parcelas[0].saldo_devedor, Decimal("60.00"))

    def test_estorno_parcial_recalcula_saldo_e_status(self):
        conta, parcelas = self._criar_conta_com_parcelas()
        pagamento = self._registrar_pagamento_externo(
            parcelas[0],
            "80.00",
        )

        estorno = self._estornar_pagamento_externo(pagamento, "30.00")

        parcelas[0].refresh_from_db()
        conta.refresh_from_db()

        self.assertEqual(estorno.valor, Decimal("30.00"))
        self.assertEqual(parcelas[0].valor_pago, Decimal("50.00"))
        self.assertEqual(parcelas[0].saldo_devedor, Decimal("50.00"))
        self.assertEqual(parcelas[0].status, self.ParcelaPagar.Status.PARCIAL)
        self.assertEqual(conta.valor_pago, Decimal("50.00"))
        self.assertEqual(conta.status, self.ContaPagar.Status.PARCIAL)
        self.assertTrue(
            conta.historico.filter(
                tipo_evento="PAGAMENTO_ESTORNADO",
                usuario=self.admin,
            ).exists()
        )

    def test_estorno_integral_retorna_parcela_e_conta_para_pendente(self):
        conta, parcelas = self._criar_conta_com_parcelas()
        pagamento = self._registrar_pagamento_externo(
            parcelas[0],
            "100.00",
        )

        self._estornar_pagamento_externo(pagamento, "100.00")

        parcelas[0].refresh_from_db()
        conta.refresh_from_db()

        self.assertEqual(parcelas[0].valor_pago, Decimal("0.00"))
        self.assertEqual(parcelas[0].saldo_devedor, Decimal("100.00"))
        self.assertEqual(parcelas[0].status, self.ParcelaPagar.Status.PENDENTE)
        self.assertEqual(conta.valor_pago, Decimal("0.00"))
        self.assertEqual(conta.status, self.ContaPagar.Status.PENDENTE)

    def test_bloqueia_estorno_acima_do_valor_disponivel(self):
        conta, parcelas = self._criar_conta_com_parcelas()
        pagamento = self._registrar_pagamento_externo(
            parcelas[0],
            "50.00",
        )
        self._estornar_pagamento_externo(pagamento, "30.00")

        with self.assertRaises(ValidationError):
            self._estornar_pagamento_externo(pagamento, "20.01")

        self.assertEqual(self.EstornoPagamentoPagar.objects.count(), 1)

    def test_estorno_exige_motivo(self):
        conta, parcelas = self._criar_conta_com_parcelas()
        pagamento = self._registrar_pagamento_externo(
            parcelas[0],
            "50.00",
        )

        with self.assertRaises(ValidationError):
            self._estornar_pagamento_externo(
                pagamento,
                "10.00",
                motivo="   ",
            )

        self.assertEqual(self.EstornoPagamentoPagar.objects.count(), 0)



    def _preparar_notificacoes_despesas(self):
        from django.contrib.auth.models import Permission

        permissao = Permission.objects.get(
            content_type__app_label="financeiro",
            content_type__model="contapagar",
            codename="view_contapagar",
        )
        self.admin.user_permissions.add(permissao)

    def _executar_comando_vencimentos(self):
        from io import StringIO
        from unittest.mock import patch
        from django.core.management import call_command

        saida = StringIO()
        with patch(
            "apps.notificacoes.management.commands."
            "notificar_despesas_vencendo.timezone.localdate",
            return_value=date(2027, 1, 2),
        ):
            call_command(
                "notificar_despesas_vencendo",
                stdout=saida,
            )
        return saida.getvalue()

    def _criar_conta_com_vencimento_em_tres_dias(self):
        parcelas = [
            {
                "numero": 1,
                "valor": Decimal("300.00"),
                "data_vencimento": date(2027, 1, 5),
            },
        ]
        with patch.object(
            self,
            "_parcelas_validas",
            return_value=parcelas,
        ):
            conta, parcelas_criadas = self._criar_conta_com_parcelas()
        return conta, parcelas_criadas[0]

    def test_comando_notifica_parcela_com_vencimento_em_tres_dias(self):
        from apps.notificacoes.models import Notificacao

        self._preparar_notificacoes_despesas()
        conta, parcela = self._criar_conta_com_vencimento_em_tres_dias()

        saida = self._executar_comando_vencimentos()

        notificacao = Notificacao.objects.get(
            usuario=self.admin,
            referencia_tipo="ParcelaPagar",
            referencia_id=parcela.pk,
        )
        self.assertEqual(notificacao.tipo, Notificacao.Tipo.DESPESA)
        self.assertEqual(
            notificacao.chave_unica,
            f"DESPESA:PARCELA:{parcela.pk}:2027-01-05",
        )
        self.assertIn("Parcelas verificadas: 1", saida)
        self.assertIn("Parcelas com saldo: 1", saida)
        self.assertIn("Notificações criadas: 1", saida)

    def test_comando_notifica_parcela_com_pagamento_parcial(self):
        from apps.notificacoes.models import Notificacao

        self._preparar_notificacoes_despesas()
        conta, parcela = self._criar_conta_com_vencimento_em_tres_dias()

        self._registrar_pagamento_externo(parcela, "40.00")
        parcela.refresh_from_db()

        self.assertEqual(parcela.status, self.ParcelaPagar.Status.PARCIAL)
        self.assertEqual(parcela.saldo_devedor, Decimal("260.00"))

        self._executar_comando_vencimentos()

        self.assertEqual(
            Notificacao.objects.filter(
                usuario=self.admin,
                referencia_tipo="ParcelaPagar",
                referencia_id=parcela.pk,
                tipo=Notificacao.Tipo.DESPESA,
            ).count(),
            1,
        )

    def test_comando_nao_notifica_conta_cancelada(self):
        from django.db.models import QuerySet
        from apps.notificacoes.models import Notificacao

        self._preparar_notificacoes_despesas()
        conta, parcela = self._criar_conta_com_vencimento_em_tres_dias()

        # Simula os estados cancelados no banco isolado do teste.
        QuerySet(model=self.ParcelaPagar).filter(pk=parcela.pk).update(
            status=self.ParcelaPagar.Status.CANCELADA,
        )
        QuerySet(model=self.ContaPagar).filter(pk=conta.pk).update(
            status=self.ContaPagar.Status.CANCELADA,
        )

        saida = self._executar_comando_vencimentos()

        self.assertEqual(
            Notificacao.objects.filter(
                usuario=self.admin,
                referencia_tipo="ParcelaPagar",
                referencia_id=parcela.pk,
            ).count(),
            0,
        )
        self.assertIn("Parcelas verificadas: 0", saida)

    def test_comando_nao_notifica_parcela_integralmente_paga(self):
        from apps.notificacoes.models import Notificacao

        self._preparar_notificacoes_despesas()
        conta, parcela = self._criar_conta_com_vencimento_em_tres_dias()

        self._registrar_pagamento_externo(parcela, "300.00")
        parcela.refresh_from_db()

        self.assertEqual(parcela.status, self.ParcelaPagar.Status.PAGA)
        self.assertEqual(parcela.saldo_devedor, Decimal("0.00"))

        self._executar_comando_vencimentos()

        self.assertEqual(
            Notificacao.objects.filter(
                usuario=self.admin,
                referencia_tipo="ParcelaPagar",
                referencia_id=parcela.pk,
            ).count(),
            0,
        )

    def test_comando_nao_duplica_notificacao_em_execucoes_repetidas(self):
        from apps.notificacoes.models import Notificacao

        self._preparar_notificacoes_despesas()
        conta, parcela = self._criar_conta_com_vencimento_em_tres_dias()

        primeira_saida = self._executar_comando_vencimentos()
        segunda_saida = self._executar_comando_vencimentos()

        quantidade = Notificacao.objects.filter(
            usuario=self.admin,
            referencia_tipo="ParcelaPagar",
            referencia_id=parcela.pk,
            tipo=Notificacao.Tipo.DESPESA,
        ).count()

        self.assertEqual(quantidade, 1)
        self.assertIn("Notificações criadas: 1", primeira_saida)
        self.assertIn("Notificações criadas: 0", segunda_saida)


class DespesaAPITests(APITestCase):

    def setUp(self):
        from apps.financeiro.models import (
            Fornecedor,
            CategoriaDespesa,
        )

        User = get_user_model()
        self.usuarios = {
            tipo: User.objects.create_user(
                email=f"{tipo.lower()}@despesas-api-teste.com",
                password="senha123",
                tipo=tipo,
            )
            for tipo in [
                "ADMIN", "FINANCEIRO", "GERENTE",
                "RECEP", "DENTISTA", "AUXILIAR",
            ]
        }

        modelos = [
            "fornecedor",
            "categoriadespesa",
            "despesa",
            "rateiodespesa",
            "contapagar",
            "parcelapagar",
            "pagamentopagar",
            "estornopagamentopagar",
        ]

        permissoes = []
        for modelo in modelos:
            permissoes.extend(
                Permission.objects.filter(
                    content_type__app_label="financeiro",
                    content_type__model=modelo,
                    codename__in=[
                        f"view_{modelo}",
                        f"add_{modelo}",
                        f"change_{modelo}",
                    ],
                )
            )

        for modelo in modelos:
            permissoes_view = Permission.objects.filter(
                content_type__app_label="financeiro",
                content_type__model=modelo,
                codename=f"view_{modelo}",
            )
            self.usuarios["GERENTE"].user_permissions.add(
                *permissoes_view
            )

        self.usuarios["ADMIN"].user_permissions.add(*permissoes)
        self.usuarios["FINANCEIRO"].user_permissions.add(*permissoes)

        self.unidade1 = Unidade.objects.create(
            nome="Unidade API Despesa 1",
            codigo="API-DESP-001",
            criado_por=self.usuarios["ADMIN"],
        )
        self.unidade2 = Unidade.objects.create(
            nome="Unidade API Despesa 2",
            codigo="API-DESP-002",
            criado_por=self.usuarios["ADMIN"],
        )

        self.fornecedor = Fornecedor.objects.create(
            tipo_pessoa="FISICA",
            documento="11111111111",
            nome="Fornecedor API",
            criado_por=self.usuarios["ADMIN"],
        )
        self.categoria = CategoriaDespesa.objects.create(
            nome="Categoria API Despesa",
        )

        self.dados_despesa = {
            "fornecedor_id": self.fornecedor.id,
            "categoria_id": self.categoria.id,
            "descricao": "Compra de materiais pela API",
            "valor_total": "300.00",
            "data_emissao": "2026-12-05",
            "data_vencimento": "2027-01-05",
            "rateios": [
                {
                    "unidade_id": self.unidade1.id,
                    "valor": "180.00",
                },
                {
                    "unidade_id": self.unidade2.id,
                    "valor": "120.00",
                },
            ],
        }

    def autenticar(self, tipo):
        self.client.force_authenticate(
            user=self.usuarios[tipo]
        )

    def test_admin_cria_consulta_e_confirma_despesa(self):
        self.autenticar("ADMIN")

        resposta = self.client.post(
            "/api/despesas/",
            self.dados_despesa,
            format="json",
        )
        self.assertEqual(
            resposta.status_code,
            status.HTTP_201_CREATED,
            resposta.data,
        )
        self.assertEqual(resposta.data["status"], "RASCUNHO")
        self.assertEqual(len(resposta.data["rateios"]), 2)

        despesa_id = resposta.data["id"]

        consulta = self.client.get(
            f"/api/despesas/{despesa_id}/"
        )
        self.assertEqual(consulta.status_code, status.HTTP_200_OK)

        confirmacao = self.client.post(
            f"/api/despesas/{despesa_id}/confirmar/",
            {},
            format="json",
        )
        self.assertEqual(
            confirmacao.status_code,
            status.HTTP_200_OK,
            confirmacao.data,
        )
        self.assertEqual(confirmacao.data["status"], "CONFIRMADA")

        historico = self.client.get(
            f"/api/despesas/{despesa_id}/historico/"
        )
        self.assertEqual(historico.status_code, status.HTTP_200_OK)
        self.assertTrue(
            any(
                item["tipo_evento"] == "DESPESA_CONFIRMADA"
                for item in historico.data
            )
        )

    def test_cancelamento_exige_motivo_e_registra_historico(self):
        self.autenticar("FINANCEIRO")

        criacao = self.client.post(
            "/api/despesas/",
            self.dados_despesa,
            format="json",
        )
        self.assertEqual(
            criacao.status_code,
            status.HTTP_201_CREATED,
            criacao.data,
        )
        despesa_id = criacao.data["id"]

        sem_motivo = self.client.post(
            f"/api/despesas/{despesa_id}/cancelar/",
            {"motivo": "   "},
            format="json",
        )
        self.assertEqual(
            sem_motivo.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        cancelamento = self.client.post(
            f"/api/despesas/{despesa_id}/cancelar/",
            {"motivo": "Lançamento em duplicidade."},
            format="json",
        )
        self.assertEqual(
            cancelamento.status_code,
            status.HTTP_200_OK,
            cancelamento.data,
        )
        self.assertEqual(cancelamento.data["status"], "CANCELADA")

        historico = self.client.get(
            f"/api/despesas/{despesa_id}/historico/"
        )
        evento = next(
            item for item in historico.data
            if item["tipo_evento"] == "DESPESA_CANCELADA"
        )
        self.assertEqual(
            evento["motivo"],
            "Lançamento em duplicidade.",
        )

    def test_admin_e_financeiro_cadastram_fornecedor_e_categoria(self):
        self.autenticar("ADMIN")

        fornecedor = self.client.post(
            "/api/fornecedores/",
            {
                "tipo_pessoa": "FISICA",
                "documento": "22222222222",
                "nome": "Novo Fornecedor API",
            },
            format="json",
        )
        self.assertEqual(
            fornecedor.status_code,
            status.HTTP_201_CREATED,
            fornecedor.data,
        )

        categoria = self.client.post(
            "/api/categorias-despesa/",
            {"nome": "Nova Categoria API"},
            format="json",
        )
        self.assertEqual(
            categoria.status_code,
            status.HTTP_201_CREATED,
            categoria.data,
        )

        self.autenticar("FINANCEIRO")
        self.assertEqual(
            self.client.get("/api/fornecedores/").status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.get("/api/categorias-despesa/").status_code,
            status.HTTP_200_OK,
        )

    def test_admin_e_financeiro_cadastram_e_editam_categoria(self):
        for tipo in ["ADMIN", "FINANCEIRO"]:
            with self.subTest(perfil=tipo):
                self.autenticar(tipo)

                criacao = self.client.post(
                    "/api/categorias-despesa/",
                    {"nome": f"Categoria {tipo} API"},
                    format="json",
                )
                self.assertEqual(
                    criacao.status_code,
                    status.HTTP_201_CREATED,
                    criacao.data,
                )

                edicao = self.client.patch(
                    f"/api/categorias-despesa/{criacao.data['id']}/",
                    {"descricao": f"Descrição editada por {tipo}"},
                    format="json",
                )
                self.assertEqual(
                    edicao.status_code,
                    status.HTTP_200_OK,
                    edicao.data,
                )
                self.assertEqual(
                    edicao.data["descricao"],
                    f"Descrição editada por {tipo}",
                )

    def test_gerente_consulta_categoria_mas_nao_cadastra_ou_edita(self):
        self.autenticar("GERENTE")

        consulta = self.client.get("/api/categorias-despesa/")
        self.assertEqual(consulta.status_code, status.HTTP_200_OK)

        criacao = self.client.post(
            "/api/categorias-despesa/",
            {"nome": "Categoria Bloqueada GERENTE"},
            format="json",
        )
        self.assertEqual(
            criacao.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        edicao = self.client.patch(
            f"/api/categorias-despesa/{self.categoria.id}/",
            {"descricao": "Edição bloqueada"},
            format="json",
        )
        self.assertEqual(
            edicao.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_admin_e_financeiro_cadastram_e_editam_fornecedor(self):
        for tipo, documento in [
            ("ADMIN", "22222222222"),
            ("FINANCEIRO", "33333333333"),
        ]:
            with self.subTest(perfil=tipo):
                self.autenticar(tipo)
                criacao = self.client.post(
                    "/api/fornecedores/",
                    {
                        "tipo_pessoa": "FISICA",
                        "documento": documento,
                        "nome": f"Fornecedor {tipo} API",
                    },
                    format="json",
                )
                self.assertEqual(
                    criacao.status_code,
                    status.HTTP_201_CREATED,
                    criacao.data,
                )
                edicao = self.client.patch(
                    f"/api/fornecedores/{criacao.data['id']}/",
                    {"nome": f"Fornecedor {tipo} Editado"},
                    format="json",
                )
                self.assertEqual(
                    edicao.status_code,
                    status.HTTP_200_OK,
                    edicao.data,
                )

    def test_fornecedor_rejeita_documento_duplicado_no_cadastro_e_edicao(self):
        self.autenticar("ADMIN")

        primeiro = self.client.post(
            "/api/fornecedores/",
            {
                "tipo_pessoa": "FISICA",
                "documento": "55555555555",
                "nome": "Fornecedor Teste Primeiro",
            },
            format="json",
        )
        self.assertEqual(
            primeiro.status_code,
            status.HTTP_201_CREATED,
            primeiro.data,
        )

        duplicado = self.client.post(
            "/api/fornecedores/",
            {
                "tipo_pessoa": "FISICA",
                "documento": "555.555.555-55",
                "nome": "Fornecedor Teste Duplicado",
            },
            format="json",
        )
        self.assertEqual(
            duplicado.status_code,
            status.HTTP_400_BAD_REQUEST,
            duplicado.data,
        )
        self.assertIn("documento", duplicado.data)

        segundo = self.client.post(
            "/api/fornecedores/",
            {
                "tipo_pessoa": "FISICA",
                "documento": "66666666666",
                "nome": "Fornecedor Teste Segundo",
            },
            format="json",
        )
        self.assertEqual(
            segundo.status_code,
            status.HTTP_201_CREATED,
            segundo.data,
        )

        edicao = self.client.patch(
            f"/api/fornecedores/{segundo.data['id']}/",
            {"documento": "555.555.555-55"},
            format="json",
        )
        self.assertEqual(
            edicao.status_code,
            status.HTTP_400_BAD_REQUEST,
            edicao.data,
        )
        self.assertIn("documento", edicao.data)

    def test_gerente_consulta_fornecedor_mas_nao_cadastra_ou_edita(self):
        self.autenticar("GERENTE")

        consulta = self.client.get("/api/fornecedores/")
        self.assertEqual(consulta.status_code, status.HTTP_200_OK)

        criacao = self.client.post(
            "/api/fornecedores/",
            {
                "tipo_pessoa": "FISICA",
                "documento": "44444444444",
                "nome": "Fornecedor Bloqueado GERENTE",
            },
            format="json",
        )
        self.assertEqual(
            criacao.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        edicao = self.client.patch(
            f"/api/fornecedores/{self.fornecedor.id}/",
            {"nome": "Alteração Bloqueada GERENTE"},
            format="json",
        )
        self.assertEqual(
            edicao.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_gerente_tem_acesso_somente_de_consulta(self):
        self.autenticar("GERENTE")

        self.assertEqual(
            self.client.get("/api/despesas/").status_code,
            status.HTTP_200_OK,
        )
        resposta = self.client.post(
            "/api/despesas/",
            self.dados_despesa,
            format="json",
        )
        self.assertEqual(
            resposta.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_recepcao_dentista_e_auxiliar_nao_acessam_etapa3(self):
        endpoints = [
            "/api/fornecedores/",
            "/api/categorias-despesa/",
            "/api/despesas/",
        ]

        for tipo in ["RECEP", "DENTISTA", "AUXILIAR"]:
            self.autenticar(tipo)
            for endpoint in endpoints:
                with self.subTest(perfil=tipo, endpoint=endpoint):
                    resposta = self.client.get(endpoint)
                    self.assertEqual(
                        resposta.status_code,
                        status.HTTP_403_FORBIDDEN,
                    )

    def test_admin_gera_consulta_e_cancela_conta_pagar(self):
        self.autenticar("ADMIN")

        criacao = self.client.post(
            "/api/despesas/",
            self.dados_despesa,
            format="json",
        )
        self.assertEqual(
            criacao.status_code,
            status.HTTP_201_CREATED,
            criacao.data,
        )
        despesa_id = criacao.data["id"]

        confirmacao = self.client.post(
            f"/api/despesas/{despesa_id}/confirmar/",
            {},
            format="json",
        )
        self.assertEqual(
            confirmacao.status_code,
            status.HTTP_200_OK,
            confirmacao.data,
        )

        geracao = self.client.post(
            f"/api/despesas/{despesa_id}/gerar-conta-pagar/",
            {
                "parcelas": [
                    {
                        "numero": 1,
                        "valor": "150.00",
                        "data_vencimento": "2027-01-05",
                    },
                    {
                        "numero": 2,
                        "valor": "150.00",
                        "data_vencimento": "2027-02-05",
                    },
                ],
            },
            format="json",
        )
        self.assertEqual(
            geracao.status_code,
            status.HTTP_201_CREATED,
            geracao.data,
        )
        self.assertEqual(geracao.data["status"], "PENDENTE")
        self.assertEqual(len(geracao.data["parcelas"]), 2)

        conta_id = geracao.data["id"]

        lista = self.client.get("/api/contas-pagar/")
        self.assertEqual(lista.status_code, status.HTTP_200_OK)
        self.assertEqual(len(lista.data), 1)

        detalhe = self.client.get(
            f"/api/contas-pagar/{conta_id}/"
        )
        self.assertEqual(
            detalhe.status_code,
            status.HTTP_200_OK,
            detalhe.data,
        )
        self.assertEqual(len(detalhe.data["parcelas"]), 2)

        parcelas = self.client.get("/api/parcelas-pagar/")
        self.assertEqual(parcelas.status_code, status.HTTP_200_OK)
        self.assertEqual(len(parcelas.data), 2)

        sem_motivo = self.client.post(
            f"/api/contas-pagar/{conta_id}/cancelar/",
            {"motivo": "   "},
            format="json",
        )
        self.assertEqual(
            sem_motivo.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        cancelamento = self.client.post(
            f"/api/contas-pagar/{conta_id}/cancelar/",
            {"motivo": "Obrigação lançada incorretamente."},
            format="json",
        )
        self.assertEqual(
            cancelamento.status_code,
            status.HTTP_200_OK,
            cancelamento.data,
        )
        self.assertEqual(cancelamento.data["status"], "CANCELADA")

    def test_gerente_consulta_contas_mas_nao_gera_ou_cancela(self):
        self.autenticar("ADMIN")

        criacao = self.client.post(
            "/api/despesas/",
            self.dados_despesa,
            format="json",
        )
        self.assertEqual(
            criacao.status_code,
            status.HTTP_201_CREATED,
            criacao.data,
        )
        despesa_id = criacao.data["id"]

        confirmacao = self.client.post(
            f"/api/despesas/{despesa_id}/confirmar/",
            {},
            format="json",
        )
        self.assertEqual(
            confirmacao.status_code,
            status.HTTP_200_OK,
            confirmacao.data,
        )

        geracao = self.client.post(
            f"/api/despesas/{despesa_id}/gerar-conta-pagar/",
            {
                "parcelas": [{
                    "numero": 1,
                    "valor": "300.00",
                    "data_vencimento": "2027-01-05",
                }],
            },
            format="json",
        )
        self.assertEqual(
            geracao.status_code,
            status.HTTP_201_CREATED,
            geracao.data,
        )
        conta_id = geracao.data["id"]

        self.autenticar("GERENTE")

        self.assertEqual(
            self.client.get("/api/contas-pagar/").status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.get("/api/parcelas-pagar/").status_code,
            status.HTTP_200_OK,
        )

        gerar_negado = self.client.post(
            f"/api/despesas/{despesa_id}/gerar-conta-pagar/",
            {
                "parcelas": [{
                    "numero": 1,
                    "valor": "300.00",
                    "data_vencimento": "2027-01-05",
                }],
            },
            format="json",
        )
        self.assertEqual(
            gerar_negado.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        cancelar_negado = self.client.post(
            f"/api/contas-pagar/{conta_id}/cancelar/",
            {"motivo": "Teste de bloqueio."},
            format="json",
        )
        self.assertEqual(
            cancelar_negado.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_usuario_inativo_nao_acessa_despesas(self):
        usuario = self.usuarios["ADMIN"]
        usuario.is_active = False
        usuario.save(update_fields=["is_active"])
        self.client.force_authenticate(user=usuario)

        resposta = self.client.get("/api/despesas/")
        self.assertEqual(
            resposta.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_admin_registra_pagamento_externo_e_estorna_pela_api(self):
        self.autenticar("ADMIN")

        criacao = self.client.post(
            "/api/despesas/",
            self.dados_despesa,
            format="json",
        )
        self.assertEqual(criacao.status_code, status.HTTP_201_CREATED, criacao.data)

        despesa_id = criacao.data["id"]
        confirmacao = self.client.post(
            f"/api/despesas/{despesa_id}/confirmar/",
            {},
            format="json",
        )
        self.assertEqual(confirmacao.status_code, status.HTTP_200_OK, confirmacao.data)

        geracao = self.client.post(
            f"/api/despesas/{despesa_id}/gerar-conta-pagar/",
            {
                "parcelas": [{
                    "numero": 1,
                    "valor": "300.00",
                    "data_vencimento": "2027-01-05",
                }],
            },
            format="json",
        )
        self.assertEqual(geracao.status_code, status.HTTP_201_CREATED, geracao.data)

        conta_id = geracao.data["id"]
        parcela_id = geracao.data["parcelas"][0]["id"]

        pagamento = self.client.post(
            f"/api/contas-pagar/{conta_id}/registrar-pagamento/",
            {
                "parcela_id": parcela_id,
                "valor": "100.00",
                "forma_pagamento": "PIX",
                "origem": "EXTERNO",
                "referencia": "PIX-TESTE-API",
            },
            format="json",
        )
        self.assertEqual(
            pagamento.status_code,
            status.HTTP_201_CREATED,
            pagamento.data,
        )
        pagamento_id = pagamento.data["id"]

        detalhe = self.client.get(f"/api/contas-pagar/{conta_id}/")
        self.assertEqual(detalhe.status_code, status.HTTP_200_OK, detalhe.data)
        self.assertEqual(len(detalhe.data["parcelas"][0]["pagamentos"]), 1)

        estorno = self.client.post(
            f"/api/contas-pagar/{conta_id}/estornar-pagamento/",
            {
                "pagamento_id": pagamento_id,
                "valor": "100.00",
                "motivo": "Devolução ao fornecedor.",
                "origem_devolucao": "EXTERNO",
                "forma_devolucao": "PIX",
                "referencia": "DEV-PIX-TESTE",
            },
            format="json",
        )
        self.assertEqual(
            estorno.status_code,
            status.HTTP_201_CREATED,
            estorno.data,
        )

        detalhe_atualizado = self.client.get(
            f"/api/contas-pagar/{conta_id}/"
        )
        self.assertEqual(
            detalhe_atualizado.status_code,
            status.HTTP_200_OK,
            detalhe_atualizado.data,
        )
        pagamentos = detalhe_atualizado.data["parcelas"][0]["pagamentos"]
        self.assertEqual(len(pagamentos[0]["estornos"]), 1)
        self.assertEqual(
            pagamentos[0]["estornos"][0]["motivo"],
            "Devolução ao fornecedor.",
        )

    def test_gerente_nao_pode_registrar_pagamento_ou_estorno(self):
        self.autenticar("ADMIN")

        criacao = self.client.post(
            "/api/despesas/",
            self.dados_despesa,
            format="json",
        )
        self.assertEqual(criacao.status_code, status.HTTP_201_CREATED, criacao.data)

        despesa_id = criacao.data["id"]
        confirmacao = self.client.post(
            f"/api/despesas/{despesa_id}/confirmar/",
            {},
            format="json",
        )
        self.assertEqual(confirmacao.status_code, status.HTTP_200_OK, confirmacao.data)

        geracao = self.client.post(
            f"/api/despesas/{despesa_id}/gerar-conta-pagar/",
            {
                "parcelas": [{
                    "numero": 1,
                    "valor": "300.00",
                    "data_vencimento": "2027-01-05",
                }],
            },
            format="json",
        )
        self.assertEqual(geracao.status_code, status.HTTP_201_CREATED, geracao.data)

        conta_id = geracao.data["id"]
        parcela_id = geracao.data["parcelas"][0]["id"]

        self.autenticar("GERENTE")

        pagamento = self.client.post(
            f"/api/contas-pagar/{conta_id}/registrar-pagamento/",
            {
                "parcela_id": parcela_id,
                "valor": "100.00",
                "forma_pagamento": "PIX",
                "origem": "EXTERNO",
            },
            format="json",
        )
        self.assertEqual(
            pagamento.status_code,
            status.HTTP_403_FORBIDDEN,
            pagamento.data,
        )

        estorno = self.client.post(
            f"/api/contas-pagar/{conta_id}/estornar-pagamento/",
            {
                "pagamento_id": 1,
                "valor": "50.00",
                "motivo": "Teste de bloqueio.",
                "origem_devolucao": "EXTERNO",
                "forma_devolucao": "PIX",
            },
            format="json",
        )
        self.assertEqual(
            estorno.status_code,
            status.HTTP_403_FORBIDDEN,
            estorno.data,
        )


    def test_financeiro_executa_fluxo_completo_conta_pagar(self):
        self.autenticar("FINANCEIRO")

        criacao = self.client.post(
            "/api/despesas/",
            self.dados_despesa,
            format="json",
        )
        self.assertEqual(
            criacao.status_code,
            status.HTTP_201_CREATED,
            criacao.data,
        )

        despesa_id = criacao.data["id"]

        confirmacao = self.client.post(
            f"/api/despesas/{despesa_id}/confirmar/",
            {},
            format="json",
        )
        self.assertEqual(
            confirmacao.status_code,
            status.HTTP_200_OK,
            confirmacao.data,
        )

        geracao = self.client.post(
            f"/api/despesas/{despesa_id}/gerar-conta-pagar/",
            {
                "parcelas": [
                    {
                        "numero": 1,
                        "valor": "150.00",
                        "data_vencimento": "2027-01-05",
                    },
                    {
                        "numero": 2,
                        "valor": "150.00",
                        "data_vencimento": "2027-02-05",
                    },
                ],
            },
            format="json",
        )
        self.assertEqual(
            geracao.status_code,
            status.HTTP_201_CREATED,
            geracao.data,
        )
        self.assertEqual(geracao.data["status"], "PENDENTE")
        self.assertEqual(len(geracao.data["parcelas"]), 2)

        conta_id = geracao.data["id"]
        parcela_id = geracao.data["parcelas"][0]["id"]

        lista = self.client.get("/api/contas-pagar/")
        self.assertEqual(lista.status_code, status.HTTP_200_OK)
        self.assertEqual(len(lista.data), 1)

        detalhe = self.client.get(
            f"/api/contas-pagar/{conta_id}/"
        )
        self.assertEqual(
            detalhe.status_code,
            status.HTTP_200_OK,
            detalhe.data,
        )

        pagamento = self.client.post(
            f"/api/contas-pagar/{conta_id}/registrar-pagamento/",
            {
                "parcela_id": parcela_id,
                "valor": "100.00",
                "forma_pagamento": "PIX",
                "origem": "EXTERNO",
                "referencia": "PIX-FINANCEIRO-TESTE",
            },
            format="json",
        )
        self.assertEqual(
            pagamento.status_code,
            status.HTTP_201_CREATED,
            pagamento.data,
        )

        pagamento_id = pagamento.data["id"]

        estorno = self.client.post(
            f"/api/contas-pagar/{conta_id}/estornar-pagamento/",
            {
                "pagamento_id": pagamento_id,
                "valor": "100.00",
                "motivo": "Estorno de validação do perfil FINANCEIRO.",
                "origem_devolucao": "EXTERNO",
                "forma_devolucao": "PIX",
                "referencia": "DEV-FINANCEIRO-TESTE",
            },
            format="json",
        )
        self.assertEqual(
            estorno.status_code,
            status.HTTP_201_CREATED,
            estorno.data,
        )

        detalhe_atualizado = self.client.get(
            f"/api/contas-pagar/{conta_id}/"
        )
        self.assertEqual(
            detalhe_atualizado.status_code,
            status.HTTP_200_OK,
            detalhe_atualizado.data,
        )

        pagamentos = detalhe_atualizado.data["parcelas"][0]["pagamentos"]
        self.assertEqual(len(pagamentos), 1)
        self.assertEqual(len(pagamentos[0]["estornos"]), 1)
        self.assertEqual(
            pagamentos[0]["estornos"][0]["motivo"],
            "Estorno de validação do perfil FINANCEIRO.",
        )


class CartaoModelTests(TestCase):
    def setUp(self):
        self.unidade = Unidade.objects.create(nome="Unidade Cartão")
        self.operadora = OperadoraCartao.objects.create(
            nome="Operadora Teste"
        )
        self.maquininha = Maquininha.objects.create(
            unidade=self.unidade,
            operadora=self.operadora,
            identificacao="POS-001",
            apelido="Principal",
        )

    def criar_taxa(self, **kwargs):
        dados = {
            "maquininha": self.maquininha,
            "modalidade": TaxaCartao.Modalidade.CREDITO,
            "numero_parcelas": 1,
            "percentual": Decimal("2.5000"),
            "tarifa_fixa": Decimal("0.00"),
            "prazo_recebimento_dias": 30,
            "vigencia_inicio": date(2026, 1, 1),
        }
        dados.update(kwargs)
        return TaxaCartao.objects.create(**dados)

    def test_cria_operadora_e_maquininha(self):
        self.assertEqual(self.operadora.nome, "Operadora Teste")
        self.assertEqual(self.maquininha.identificacao, "POS-001")

    def test_debito_nao_permite_mais_de_uma_parcela(self):
        with self.assertRaises(ValidationError):
            self.criar_taxa(
                modalidade=TaxaCartao.Modalidade.DEBITO,
                numero_parcelas=2,
            )

    def test_percentual_nao_pode_ultrapassar_cem(self):
        with self.assertRaises(ValidationError):
            self.criar_taxa(percentual=Decimal("100.0001"))

    def test_antecipacao_exige_taxa_e_prazo_juntos(self):
        with self.assertRaises(ValidationError):
            self.criar_taxa(
                percentual_antecipacao=Decimal("1.5000")
            )

        with self.assertRaises(ValidationError):
            self.criar_taxa(prazo_antecipacao_dias=2)

    def test_nao_permite_vigencias_sobrepostas(self):
        self.criar_taxa()

        with self.assertRaises(ValidationError):
            self.criar_taxa(
                vigencia_inicio=date(2026, 1, 15)
            )

    def test_permite_vigencias_sequenciais(self):
        primeira = self.criar_taxa()
        primeira.vigencia_fim = date(2026, 1, 31)
        primeira.save()

        segunda = self.criar_taxa(
            vigencia_inicio=date(2026, 2, 1)
        )

        self.assertEqual(segunda.vigencia_inicio, date(2026, 2, 1))

    def test_condicoes_da_taxa_sao_immutable(self):
        taxa = self.criar_taxa()
        taxa.percentual = Decimal("3.0000")

        with self.assertRaises(ValidationError):
            taxa.save()

    def test_vigencia_encerrada_nao_pode_ser_alterada(self):
        taxa = self.criar_taxa()
        taxa.vigencia_fim = date(2026, 1, 31)
        taxa.save()

        taxa.vigencia_fim = date(2026, 2, 15)

        with self.assertRaises(ValidationError):
            taxa.save()


class RecebivelCartaoModelTests(TestCase):
    def setUp(self):
        self.paciente = Paciente.objects.create(
            nome_completo="Paciente Recebível",
            telefone="91988887777",
        )
        self.usuario = get_user_model().objects.create_user(
            email="recebivel@teste.com",
            password="senha123",
        )
        self.conta = ContaReceber.objects.create(
            paciente=self.paciente,
            descricao="Tratamento odontológico",
            valor_original=Decimal("200.00"),
            desconto=Decimal("0.00"),
            data_vencimento=date(2026, 12, 30),
        )
        self.unidade = Unidade.objects.create(nome="Unidade Recebível")
        self.operadora = OperadoraCartao.objects.create(
            nome="Operadora Recebível",
        )
        self.maquininha = Maquininha.objects.create(
            unidade=self.unidade,
            operadora=self.operadora,
            identificacao="POS-REC-001",
            apelido="Principal",
        )
        self.taxa = TaxaCartao.objects.create(
            maquininha=self.maquininha,
            modalidade=TaxaCartao.Modalidade.CREDITO,
            numero_parcelas=1,
            percentual=Decimal("2.5000"),
            tarifa_fixa=Decimal("0.00"),
            prazo_recebimento_dias=30,
            vigencia_inicio=date(2026, 1, 1),
        )
        self.pagamento = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("100.00"),
            forma_pagamento=Pagamento.FormaPagamento.CARTAO_CREDITO,
            registrado_por=self.usuario,
        )

    def criar_recebivel(self, **kwargs):
        dados = {
            "pagamento": self.pagamento,
            "maquininha": self.maquininha,
            "taxa_cartao": self.taxa,
            "numero_parcela": 1,
            "total_parcelas": 1,
            "valor_bruto": Decimal("100.00"),
            "percentual_taxa": Decimal("2.5000"),
            "tarifa_fixa_rateada": Decimal("0.00"),
            "valor_taxa": Decimal("2.50"),
            "valor_liquido_previsto": Decimal("97.50"),
            "prazo_recebimento_dias": 30,
            "data_prevista_recebimento": date(2027, 1, 7),
        }
        dados.update(kwargs)
        return RecebivelCartao.objects.create(**dados)

    def test_cria_recebivel_de_cartao(self):
        recebivel = self.criar_recebivel()

        self.assertEqual(recebivel.pagamento, self.pagamento)
        self.assertEqual(recebivel.valor_bruto, Decimal("100.00"))
        self.assertEqual(
            recebivel.status,
            RecebivelCartao.Status.PREVISTO,
        )

    def test_nao_permite_recebivel_de_pagamento_sem_cartao(self):
        pagamento_pix = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("50.00"),
            forma_pagamento=Pagamento.FormaPagamento.PIX,
            registrado_por=self.usuario,
        )

        with self.assertRaises(ValidationError):
            self.criar_recebivel(pagamento=pagamento_pix)

    def test_taxa_deve_pertencer_a_maquininha(self):
        outra_maquininha = Maquininha.objects.create(
            unidade=self.unidade,
            operadora=self.operadora,
            identificacao="POS-REC-002",
            apelido="Secundária",
        )

        with self.assertRaises(ValidationError):
            self.criar_recebivel(maquininha=outra_maquininha)

    def test_nao_permite_alteracao_direta(self):
        recebivel = self.criar_recebivel()
        recebivel.status = RecebivelCartao.Status.LIQUIDADO

        with self.assertRaises(ValidationError):
            recebivel.save()

    def test_nao_permite_excluir_recebivel(self):
        recebivel = self.criar_recebivel()

        with self.assertRaises(ValidationError):
            recebivel.delete()


class EstornoRecebivelCartaoServiceTests(TestCase):

    def setUp(self):
        self.paciente = Paciente.objects.create(
            nome_completo="Paciente Estorno Cartão",
            telefone="91977776666",
        )
        self.usuario = get_user_model().objects.create_user(
            email="estorno.cartao@teste.com",
            password="senha123",
            tipo="ADMIN",
        )
        self.conta = ContaReceber.objects.create(
            paciente=self.paciente,
            descricao="Tratamento com cartão",
            valor_original=Decimal("200.00"),
            data_vencimento=date(2026, 12, 30),
        )
        self.unidade = Unidade.objects.create(
            nome="Unidade Estorno Cartão",
        )
        self.operadora = OperadoraCartao.objects.create(
            nome="Operadora Estorno Cartão",
        )
        self.maquininha = Maquininha.objects.create(
            unidade=self.unidade,
            operadora=self.operadora,
            identificacao="POS-EST-001",
            apelido="Principal",
        )
        self.taxa = TaxaCartao.objects.create(
            maquininha=self.maquininha,
            modalidade=TaxaCartao.Modalidade.CREDITO,
            numero_parcelas=3,
            percentual=Decimal("2.5000"),
            tarifa_fixa=Decimal("0.00"),
            prazo_recebimento_dias=30,
            vigencia_inicio=date(2026, 1, 1),
        )
        self.pagamento = Pagamento.objects.create(
            conta=self.conta,
            valor=Decimal("100.00"),
            forma_pagamento=Pagamento.FormaPagamento.CARTAO_CREDITO,
            registrado_por=self.usuario,
        )

    def criar_recebivel(
        self,
        numero_parcela,
        valor_bruto,
        status=RecebivelCartao.Status.PREVISTO,
    ):
        return RecebivelCartao.objects.create(
            pagamento=self.pagamento,
            maquininha=self.maquininha,
            taxa_cartao=self.taxa,
            numero_parcela=numero_parcela,
            total_parcelas=3,
            valor_bruto=Decimal(valor_bruto),
            percentual_taxa=Decimal("2.5000"),
            tarifa_fixa_rateada=Decimal("0.00"),
            valor_taxa=(
                Decimal(valor_bruto) * Decimal("0.025")
            ).quantize(Decimal("0.01")),
            valor_liquido_previsto=(
                Decimal(valor_bruto)
                - (
                    Decimal(valor_bruto) * Decimal("0.025")
                ).quantize(Decimal("0.01"))
            ),
            prazo_recebimento_dias=30,
            data_prevista_recebimento=date(2027, 1, 7),
            status=status,
        )

    def registrar_estorno(self, valor):
        return registrar_estorno_pagamento(
            pagamento_id=self.pagamento.pk,
            valor=Decimal(valor),
            motivo="Teste de estorno de cartão",
            usuario=self.usuario,
        )

    def test_prioriza_previstos_da_ultima_parcela(self):
        self.criar_recebivel(1, "30.00")
        self.criar_recebivel(2, "30.00")
        self.criar_recebivel(3, "40.00")

        estorno = self.registrar_estorno("45.00")

        distribuicoes = list(
            EstornoRecebivelCartao.objects.filter(
                estorno=estorno
            ).order_by("recebivel__numero_parcela")
        )

        self.assertEqual(len(distribuicoes), 2)
        self.assertEqual(
            {
                item.recebivel.numero_parcela: item.valor_bruto
                for item in distribuicoes
            },
            {
                2: Decimal("5.00"),
                3: Decimal("40.00"),
            },
        )

    def test_usa_liquidados_depois_dos_previstos(self):
        previsto = self.criar_recebivel(3, "30.00")
        liquidado_1 = self.criar_recebivel(
            1, "40.00", RecebivelCartao.Status.LIQUIDADO
        )
        liquidado_2 = self.criar_recebivel(
            2, "30.00", RecebivelCartao.Status.LIQUIDADO
        )

        estorno = self.registrar_estorno("50.00")

        distribuicoes = list(
            EstornoRecebivelCartao.objects.filter(
                estorno=estorno
            ).select_related("recebivel")
        )

        por_recebivel = {
            item.recebivel_id: item
            for item in distribuicoes
        }

        self.assertEqual(
            por_recebivel[previsto.pk].valor_bruto,
            Decimal("30.00"),
        )
        self.assertEqual(
            por_recebivel[liquidado_2.pk].valor_bruto,
            Decimal("20.00"),
        )
        self.assertNotIn(liquidado_1.pk, por_recebivel)
        self.assertEqual(
            por_recebivel[liquidado_2.pk].status_recebivel_no_estorno,
            RecebivelCartao.Status.LIQUIDADO,
        )

        previsto.refresh_from_db()
        liquidado_2.refresh_from_db()

        self.assertEqual(
            previsto.status,
            RecebivelCartao.Status.PREVISTO,
        )
        self.assertEqual(
            liquidado_2.status,
            RecebivelCartao.Status.LIQUIDADO,
        )

    def test_estornos_sucessivos_respeitam_saldo_bruto(self):
        recebivel_1 = self.criar_recebivel(1, "30.00")
        recebivel_2 = self.criar_recebivel(2, "30.00")
        self.criar_recebivel(3, "40.00")

        self.registrar_estorno("40.00")
        segundo_estorno = self.registrar_estorno("20.00")

        distribuicao = EstornoRecebivelCartao.objects.get(
            estorno=segundo_estorno,
        )

        self.assertEqual(distribuicao.recebivel_id, recebivel_2.pk)
        self.assertEqual(
            distribuicao.valor_bruto,
            Decimal("20.00"),
        )

        total_recebivel_2 = (
            EstornoRecebivelCartao.objects.filter(
                recebivel=recebivel_2
            ).aggregate(total=Sum("valor_bruto"))["total"]
        )

        self.assertEqual(total_recebivel_2, Decimal("20.00"))

    def test_estorno_preserva_taxa_e_liquido_original_do_recebivel(self):
        recebivel = self.criar_recebivel(3, "100.00")

        taxa_original = recebivel.valor_taxa
        liquido_original = recebivel.valor_liquido_previsto

        estorno = self.registrar_estorno("40.00")

        recebivel.refresh_from_db()

        distribuicao = EstornoRecebivelCartao.objects.get(
            estorno=estorno,
            recebivel=recebivel,
        )

        self.assertEqual(distribuicao.valor_bruto, Decimal("40.00"))
        self.assertEqual(recebivel.valor_bruto, Decimal("100.00"))
        self.assertEqual(recebivel.valor_taxa, taxa_original)
        self.assertEqual(
            recebivel.valor_liquido_previsto,
            liquido_original,
        )

    def test_pagamento_legado_sem_recebiveis_continua_estornavel(self):
        estorno = self.registrar_estorno("20.00")

        self.assertEqual(estorno.valor, Decimal("20.00"))
        self.assertFalse(
            EstornoRecebivelCartao.objects.filter(
                estorno=estorno
            ).exists()
        )

        historico = HistoricoFinanceiro.objects.get(
            conta=self.conta,
            tipo_evento=HistoricoFinanceiro.TipoEvento.PAGAMENTO_ESTORNADO,
        )

        self.assertTrue(
            historico.dados["pagamento_cartao_legado_sem_recebiveis"]
        )

    def test_saldo_insuficiente_reverte_estorno_inteiro(self):
        self.criar_recebivel(1, "20.00")
        self.criar_recebivel(2, "30.00")

        with self.assertRaises(ValidationError):
            self.registrar_estorno("60.00")

        self.assertFalse(
            EstornoPagamento.objects.filter(
                pagamento=self.pagamento
            ).exists()
        )
        self.assertFalse(
            EstornoRecebivelCartao.objects.filter(
                recebivel__pagamento=self.pagamento
            ).exists()
        )


class CartaoAPITests(APITestCase):
    ENDPOINTS = [
        "/api/operadoras-cartao/",
        "/api/maquininhas/",
        "/api/taxas-cartao/",
    ]

    def setUp(self):
        User = get_user_model()
        self.usuarios = {
            tipo: User.objects.create_user(
                email=f"{tipo.lower()}@cartoes-api-teste.com",
                password="senha123",
                tipo=tipo,
            )
            for tipo in [
                "ADMIN", "FINANCEIRO", "GERENTE",
                "RECEP", "DENTISTA", "AUXILIAR",
            ]
        }

        modelos = ["operadoracartao", "maquininha", "taxacartao"]
        completas = []
        consulta = []

        for modelo in modelos:
            completas.extend(Permission.objects.filter(
                content_type__app_label="financeiro",
                content_type__model=modelo,
                codename__in=[
                    f"view_{modelo}",
                    f"add_{modelo}",
                    f"change_{modelo}",
                ],
            ))
            consulta.extend(Permission.objects.filter(
                content_type__app_label="financeiro",
                content_type__model=modelo,
                codename=f"view_{modelo}",
            ))

        for tipo in ["ADMIN", "FINANCEIRO"]:
            self.usuarios[tipo].user_permissions.add(*completas)

        self.usuarios["GERENTE"].user_permissions.add(*consulta)
        self.unidade = Unidade.objects.create(nome="Unidade API Cartões")

    def autenticar(self, tipo):
        self.client.force_authenticate(user=self.usuarios[tipo])

    def test_admin_e_financeiro_criam_e_alteram_cadastros(self):
        for tipo in ["ADMIN", "FINANCEIRO"]:
            with self.subTest(perfil=tipo):
                self.autenticar(tipo)
                sufixo = tipo.lower()

                operadora = self.client.post(
                    "/api/operadoras-cartao/",
                    {"nome": f"Operadora {sufixo}"},
                    format="json",
                )
                self.assertEqual(
                    operadora.status_code,
                    status.HTTP_201_CREATED,
                    operadora.data,
                )

                maquininha = self.client.post(
                    "/api/maquininhas/",
                    {
                        "unidade": self.unidade.id,
                        "operadora": operadora.data["id"],
                        "identificacao": f"POS-{sufixo}",
                        "apelido": "Terminal principal",
                    },
                    format="json",
                )
                self.assertEqual(
                    maquininha.status_code,
                    status.HTTP_201_CREATED,
                    maquininha.data,
                )

                taxa = self.client.post(
                    "/api/taxas-cartao/",
                    {
                        "maquininha": maquininha.data["id"],
                        "modalidade": "CREDITO",
                        "numero_parcelas": 1,
                        "percentual": "2.5000",
                        "tarifa_fixa": "0.00",
                        "prazo_recebimento_dias": 30,
                        "vigencia_inicio": "2026-01-01",
                    },
                    format="json",
                )
                self.assertEqual(
                    taxa.status_code,
                    status.HTTP_201_CREATED,
                    taxa.data,
                )

                alteracao = self.client.patch(
                    f"/api/maquininhas/{maquininha.data['id']}/",
                    {"apelido": "Terminal atualizado"},
                    format="json",
                )
                self.assertEqual(
                    alteracao.status_code,
                    status.HTTP_200_OK,
                    alteracao.data,
                )

                encerramento = self.client.patch(
                    f"/api/taxas-cartao/{taxa.data['id']}/",
                    {"vigencia_fim": "2026-12-08"},
                    format="json",
                )
                self.assertEqual(
                    encerramento.status_code,
                    status.HTTP_200_OK,
                    encerramento.data,
                )

    def test_gerente_consulta_mas_nao_cadastra_ou_altera(self):
        self.autenticar("GERENTE")

        for endpoint in self.ENDPOINTS:
            with self.subTest(endpoint=endpoint):
                resposta = self.client.get(endpoint)
                self.assertEqual(
                    resposta.status_code,
                    status.HTTP_200_OK,
                    getattr(resposta, "data", None),
                )

        cadastro_operadora = self.client.post(
            "/api/operadoras-cartao/",
            {"nome": "Operadora bloqueada"},
            format="json",
        )
        self.assertEqual(
            cadastro_operadora.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        operadora = OperadoraCartao.objects.create(
            nome="Operadora existente"
        )
        alteracao_operadora = self.client.patch(
            f"/api/operadoras-cartao/{operadora.id}/",
            {"nome": "Nome não autorizado"},
            format="json",
        )
        self.assertEqual(
            alteracao_operadora.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        cadastro_maquininha = self.client.post(
            "/api/maquininhas/",
            {
                "unidade": self.unidade.id,
                "operadora": operadora.id,
                "identificacao": "POS-GERENTE-NOVA",
                "apelido": "Cadastro não autorizado",
            },
            format="json",
        )
        self.assertEqual(
            cadastro_maquininha.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        maquininha = Maquininha.objects.create(
            unidade=self.unidade,
            operadora=operadora,
            identificacao="POS-GERENTE",
            apelido="Terminal existente",
        )
        alteracao_maquininha = self.client.patch(
            f"/api/maquininhas/{maquininha.id}/",
            {"apelido": "Alteração não autorizada"},
            format="json",
        )
        self.assertEqual(
            alteracao_maquininha.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        cadastro_taxa = self.client.post(
            "/api/taxas-cartao/",
            {
                "maquininha": maquininha.id,
                "modalidade": "CREDITO",
                "numero_parcelas": 1,
                "percentual": "2.5000",
                "tarifa_fixa": "0.00",
                "prazo_recebimento_dias": 30,
                "vigencia_inicio": "2027-01-01",
            },
            format="json",
        )
        self.assertEqual(
            cadastro_taxa.status_code,
            status.HTTP_403_FORBIDDEN,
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
        alteracao_taxa = self.client.patch(
            f"/api/taxas-cartao/{taxa.id}/",
            {"vigencia_fim": "2026-12-08"},
            format="json",
        )
        self.assertEqual(
            alteracao_taxa.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_recepcao_dentista_e_auxiliar_nao_acessam_cartoes(self):
        for tipo in ["RECEP", "DENTISTA", "AUXILIAR"]:
            self.autenticar(tipo)
            for endpoint in self.ENDPOINTS:
                with self.subTest(perfil=tipo, endpoint=endpoint):
                    resposta = self.client.get(endpoint)
                    self.assertEqual(
                        resposta.status_code,
                        status.HTTP_403_FORBIDDEN,
                    )

    def test_usuario_inativo_nao_acessa_endpoints_de_cartao(self):
        usuario = self.usuarios["ADMIN"]
        usuario.is_active = False
        usuario.save(update_fields=["is_active"])
        self.client.force_authenticate(user=usuario)

        for endpoint in self.ENDPOINTS:
            with self.subTest(endpoint=endpoint):
                resposta = self.client.get(endpoint)
                self.assertEqual(
                    resposta.status_code,
                    status.HTTP_403_FORBIDDEN,
                )


class GeracaoParcelasAPITests(APITestCase):

    def setUp(self):
        User = get_user_model()

        self.admin = User.objects.create_user(
            email="admin-geracao-parcelas@teste.com",
            password="senha123",
            tipo="ADMIN",
        )

        permissao = Permission.objects.get(
            content_type__app_label="financeiro",
            content_type__model="parcela",
            codename="add_parcela",
        )
        self.admin.user_permissions.add(permissao)

        self.paciente = Paciente.objects.create(
            nome_completo="Paciente Teste Geracao",
            telefone="91988887777",
        )

        self.conta = ContaReceber.objects.create(
            paciente=self.paciente,
            descricao="Conta para geração de parcelas",
            valor_original=Decimal("500.00"),
            data_vencimento=date(2027, 1, 31),
        )

        self.client.force_authenticate(user=self.admin)

    def test_gera_parcelas_com_valores_e_vencimentos_mensais(self):
        resposta = self.client.post(
            "/api/parcelas/gerar/",
            {
                "conta": self.conta.id,
                "quantidade": 3,
                "data_primeiro_vencimento": "2027-01-31",
            },
            format="json",
        )

        self.assertEqual(
            resposta.status_code,
            status.HTTP_201_CREATED,
            resposta.data,
        )
        self.assertEqual(resposta.data["quantidade_criada"], 3)

        parcelas = list(
            Parcela.objects.filter(conta=self.conta).order_by("numero")
        )

        self.assertEqual(
            [parcela.numero for parcela in parcelas],
            [1, 2, 3],
        )
        self.assertEqual(
            [parcela.valor for parcela in parcelas],
            [
                Decimal("166.67"),
                Decimal("166.67"),
                Decimal("166.66"),
            ],
        )
        self.assertEqual(
            [parcela.data_vencimento for parcela in parcelas],
            [
                date(2027, 1, 31),
                date(2027, 2, 28),
                date(2027, 3, 31),
            ],
        )
        self.assertEqual(
            sum((parcela.valor for parcela in parcelas), Decimal("0.00")),
            Decimal("500.00"),
        )
        self.assertEqual(
            HistoricoFinanceiro.objects.filter(
                conta=self.conta,
                tipo_evento=HistoricoFinanceiro.TipoEvento.PARCELA_CRIADA,
            ).count(),
            3,
        )

    def test_continua_numeracao_depois_de_parcela_existente(self):
        Parcela.objects.create(
            conta=self.conta,
            numero=2,
            valor=Decimal("100.00"),
            data_vencimento=date(2027, 1, 31),
        )

        resposta = self.client.post(
            "/api/parcelas/gerar/",
            {
                "conta": self.conta.id,
                "quantidade": 2,
                "data_primeiro_vencimento": "2027-02-28",
            },
            format="json",
        )

        self.assertEqual(
            resposta.status_code,
            status.HTTP_201_CREATED,
            resposta.data,
        )

        parcelas = list(
            Parcela.objects.filter(conta=self.conta).order_by("numero")
        )

        self.assertEqual(
            [parcela.numero for parcela in parcelas],
            [2, 3, 4],
        )
        self.assertEqual(
            [parcela.valor for parcela in parcelas],
            [
                Decimal("100.00"),
                Decimal("200.00"),
                Decimal("200.00"),
            ],
        )

    def test_nao_gera_parcelas_para_conta_cancelada(self):
        self.conta.status = "CANCELADO"
        self.conta.save()

        resposta = self.client.post(
            "/api/parcelas/gerar/",
            {
                "conta": self.conta.id,
                "quantidade": 2,
                "data_primeiro_vencimento": "2027-01-31",
            },
            format="json",
        )

        self.assertEqual(
            resposta.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertFalse(
            Parcela.objects.filter(conta=self.conta).exists()
        )

    def test_bloqueia_quantidade_maior_que_saldo_em_centavos(self):
        conta_pequena = ContaReceber.objects.create(
            paciente=self.paciente,
            descricao="Conta de dois centavos",
            valor_original=Decimal("0.02"),
            data_vencimento=date(2027, 1, 31),
        )

        resposta = self.client.post(
            "/api/parcelas/gerar/",
            {
                "conta": conta_pequena.id,
                "quantidade": 3,
                "data_primeiro_vencimento": "2027-01-31",
            },
            format="json",
        )

        self.assertEqual(
            resposta.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertFalse(
            Parcela.objects.filter(conta=conta_pequena).exists()
        )

    def test_recepcao_sem_permissao_nao_gera_parcelas(self):
        recepcao = get_user_model().objects.create_user(
            email="recepcao-geracao-parcelas@teste.com",
            password="senha123",
            tipo="RECEP",
        )
        self.client.force_authenticate(user=recepcao)

        resposta = self.client.post(
            "/api/parcelas/gerar/",
            {
                "conta": self.conta.id,
                "quantidade": 2,
                "data_primeiro_vencimento": "2027-01-31",
            },
            format="json",
        )

        self.assertEqual(
            resposta.status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertFalse(
            Parcela.objects.filter(conta=self.conta).exists()
        )
