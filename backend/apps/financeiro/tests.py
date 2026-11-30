
from decimal import Decimal
from unittest.mock import patch
from datetime import date, time

from django.test import TestCase
from django.db.models import Sum
from django.core.exceptions import ValidationError
from django.db.models.deletion import ProtectedError
from django.contrib.auth import get_user_model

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
)

from apps.financeiro.services import (
    registrar_estorno_pagamento,
    registrar_cancelamento_conta,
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
            password="senha123"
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


class CancelamentoContaServiceTests(TestCase):

    def setUp(self):
        self.paciente = Paciente.objects.create(
            nome_completo="Paciente Cancelamento",
            telefone="91977776666"
        )

        self.usuario = get_user_model().objects.create_user(
            email="cancelamento@teste.com",
            password="senha123"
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

    def test_admin_e_recepcao_podem_consultar_financeiro(self):
        for tipo in ["ADMIN", "RECEP"]:
            self.client.force_authenticate(
                user=self.usuarios[tipo]
            )

            for endpoint in self.endpoints_financeiros:
                with self.subTest(perfil=tipo, endpoint=endpoint):
                    resposta = self.client.get(endpoint)

                    self.assertEqual(
                        resposta.status_code,
                        status.HTTP_200_OK
                    )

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

    def test_admin_e_recepcao_podem_estornar_pagamento(self):
        for tipo in ["ADMIN", "RECEP"]:
            pagamento = Pagamento.objects.create(
                conta=self.conta,
                valor=Decimal("50.00"),
                forma_pagamento="PIX",
                registrado_por=self.usuarios[tipo]
            )

            self.client.force_authenticate(
                user=self.usuarios[tipo]
            )

            resposta = self.client.post(
                f"/api/pagamentos/{pagamento.id}/estornar/",
                {
                    "valor": "20.00",
                    "motivo": "Estorno de teste autorizado"
                },
                format="json"
            )

            with self.subTest(perfil=tipo):
                self.assertEqual(
                    resposta.status_code,
                    status.HTTP_201_CREATED
                )

                estorno = EstornoPagamento.objects.get(
                    id=resposta.data["id"]
                )

                self.assertEqual(estorno.registrado_por, self.usuarios[tipo])
                self.assertEqual(estorno.motivo, "Estorno de teste autorizado")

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

    def test_admin_e_recepcao_podem_cancelar_conta(self):
        for tipo in ["ADMIN", "RECEP"]:
            conta = ContaReceber.objects.create(
                paciente=self.paciente,
                descricao=f"Conta para cancelamento {tipo}",
                valor_original=Decimal("300.00"),
                data_vencimento=date(2026, 12, 15)
            )

            self.client.force_authenticate(
                user=self.usuarios[tipo]
            )

            resposta = self.client.post(
                f"/api/contas-receber/{conta.id}/cancelar/",
                {
                    "motivo": "Cancelamento solicitado pelo paciente"
                },
                format="json"
            )

            with self.subTest(perfil=tipo):
                self.assertEqual(
                    resposta.status_code,
                    status.HTTP_201_CREATED
                )

                cancelamento = CancelamentoConta.objects.get(
                    conta=conta
                )

                self.assertEqual(
                    cancelamento.cancelado_por,
                    self.usuarios[tipo]
                )
                self.assertEqual(
                    cancelamento.motivo,
                    "Cancelamento solicitado pelo paciente"
                )

                conta.refresh_from_db()
                self.assertEqual(conta.status, "CANCELADO")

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
