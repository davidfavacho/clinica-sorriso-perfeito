
from django.test import TestCase
from unittest.mock import patch
from django.core.exceptions import ValidationError

from apps.pacientes.models import Paciente
from apps.profissionais.models import Profissional
from apps.prontuarios.models import Prontuario, EvolucaoClinica

from apps.odontograma.models import (
    Odontograma,
    Dente,
    FaceDentaria,
    RegistroOdontologico,
    ProcedimentoOdontologico,
    HistoricoProcedimentoOdontologico,
    HistoricoOdontograma,
)
from datetime import date, time

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.urls import reverse

from rest_framework.test import APITestCase, APIClient

from apps.agenda.models import Consulta


class OdontogramaModelTests(TestCase):

    def setUp(self):

        self.paciente = Paciente.objects.create(
            nome_completo="Paciente de Teste",
            telefone="91988887777"
        )

        self.prontuario = Prontuario.objects.create(
            paciente=self.paciente
        )

        self.profissional = Profissional.objects.create(
            nome_completo="Dentista de Teste",
            cro="CRO-TESTE-100",
            telefone="91999990000",
            email="dentista.odontograma@teste.com"
        )

        self.odontograma = Odontograma.objects.create(
            prontuario=self.prontuario
        )

        # Reutiliza o catálogo FDI carregado pela migração 0002.
        self.dente = Dente.objects.get(
            codigo_fdi="11"
        )

        self.dente_posterior = Dente.objects.get(
            codigo_fdi="16"
        )

        self.face = FaceDentaria.objects.get(
            dente=self.dente,
            nome="INCISAL"
        )

    def criar_registro(self):

        return RegistroOdontologico.objects.create(
            odontograma=self.odontograma,
            dente=self.dente,
            face=self.face,
            profissional=self.profissional,
            tipo="CARIE",
            descricao="Cárie identificada durante avaliação."
        )

    def criar_procedimento(self):

        return ProcedimentoOdontologico.objects.create(
            odontograma=self.odontograma,
            dente=self.dente,
            profissional=self.profissional,
            descricao="Restauração dentária"
        )

    def test_criar_odontograma_vinculado_ao_prontuario(self):

        self.assertEqual(
            self.odontograma.prontuario,
            self.prontuario
        )

        self.assertEqual(
            self.odontograma.prontuario.paciente,
            self.paciente
        )

    def test_prontuario_nao_pode_ter_dois_odontogramas(self):

        with self.assertRaises(ValidationError):
            Odontograma.objects.create(
                prontuario=self.prontuario
            )

    def test_criar_dente_permanente_valido(self):

        dente = Dente.objects.get(
            codigo_fdi="21"
        )

        self.assertEqual(
            dente.codigo_fdi,
            "21"
        )

        self.assertEqual(
            dente.denticao,
            "PERMANENTE"
        )

    def test_criar_dente_deciduo_valido(self):

        dente = Dente.objects.get(
            codigo_fdi="51"
        )

        self.assertEqual(
            dente.denticao,
            "DECIDUO"
        )

        self.assertEqual(
            dente.codigo_fdi,
            "51"
        )

    def test_rejeitar_codigo_fdi_permanente_invalido(self):

        with self.assertRaises(ValidationError):
            Dente.objects.create(
                codigo_fdi="19",
                nome="Dente inválido",
                denticao="PERMANENTE",
                posicao=9
            )

    def test_rejeitar_codigo_fdi_deciduo_invalido(self):

        with self.assertRaises(ValidationError):
            Dente.objects.create(
                codigo_fdi="56",
                nome="Dente decíduo inválido",
                denticao="DECIDUO",
                posicao=6
            )

    def test_rejeitar_posicao_diferente_do_codigo_fdi(self):

        with self.assertRaises(ValidationError):
            Dente.objects.create(
                codigo_fdi="11",
                nome="Incisivo central",
                denticao="PERMANENTE",
                posicao=2
            )

    def test_impedir_alteracao_de_dente_utilizado(self):

        self.criar_registro()

        self.dente.nome = "Nome alterado"

        with self.assertRaises(ValidationError):
            self.dente.save()

    def test_permitir_desativar_dente_utilizado(self):

        self.criar_registro()

        self.dente.ativo = False
        self.dente.save()

        self.dente.refresh_from_db()

        self.assertFalse(self.dente.ativo)

    def test_criar_face_dentaria_valida(self):

        face = FaceDentaria.objects.get(
            dente=self.dente_posterior,
            nome="OCLUSAL"
        )

        self.assertEqual(
            face.nome,
            "OCLUSAL"
        )

    def test_rejeitar_face_oclusao_em_dente_anterior(self):

        with self.assertRaises(ValidationError):
            FaceDentaria.objects.create(
                dente=self.dente,
                nome="OCLUSAL"
            )

    def test_rejeitar_face_lingual_em_dente_superior(self):

        with self.assertRaises(ValidationError):
            FaceDentaria.objects.create(
                dente=self.dente,
                nome="LINGUAL"
            )

    def test_impedir_alteracao_de_face_utilizada(self):

        self.criar_registro()

        self.face.nome = "VESTIBULAR"

        with self.assertRaises(ValidationError):
            self.face.save()

    def test_registro_clinico_nao_pode_ser_alterado(self):

        registro = self.criar_registro()

        registro.descricao = "Descrição alterada"

        with self.assertRaises(ValidationError):
            registro.save()

    def test_registro_clinico_nao_pode_ser_excluido(self):

        registro = self.criar_registro()

        with self.assertRaises(ValidationError):
            registro.delete()

        self.assertTrue(
            RegistroOdontologico.objects.filter(
                pk=registro.pk
            ).exists()
        )

    def test_criar_procedimento_gera_historico_inicial(self):

        procedimento = self.criar_procedimento()

        historicos = HistoricoProcedimentoOdontologico.objects.filter(
            procedimento=procedimento
        )

        self.assertEqual(
            historicos.count(),
            1
        )

        historico = historicos.first()

        self.assertEqual(
            historico.status_anterior,
            ""
        )

        self.assertEqual(
            historico.status_novo,
            "PLANEJADO"
        )

        self.assertIsNone(historico.registrado_por)

    def test_procedimento_preserva_historico_das_transicoes(self):

        procedimento = self.criar_procedimento()

        procedimento.mudar_status(
            "EM_ANDAMENTO",
            self.profissional,
            "Início do tratamento."
        )

        procedimento.mudar_status(
            "CONCLUIDO",
            self.profissional,
            "Tratamento finalizado."
        )

        procedimento.refresh_from_db()

        historicos = procedimento.historico.order_by("id")

        self.assertEqual(
            procedimento.status,
            "CONCLUIDO"
        )

        self.assertIsNotNone(
            procedimento.realizado_em
        )

        self.assertEqual(
            historicos.count(),
            3
        )

        self.assertEqual(
            historicos.last().status_novo,
            "CONCLUIDO"
        )

    def test_impedir_transicao_de_status_invalida(self):

        procedimento = self.criar_procedimento()

        with self.assertRaises(ValidationError):
            procedimento.mudar_status(
                "CONCLUIDO",
                self.profissional
            )

        procedimento.refresh_from_db()

        self.assertEqual(
            procedimento.status,
            "PLANEJADO"
        )

        self.assertEqual(
            procedimento.historico.count(),
            1
        )

    def test_impedir_alteracao_direta_de_procedimento(self):

        procedimento = self.criar_procedimento()

        procedimento.descricao = "Procedimento alterado"

        with self.assertRaises(ValidationError):
            procedimento.save()

    def test_procedimento_nao_pode_ser_excluido(self):

        procedimento = self.criar_procedimento()

        with self.assertRaises(ValidationError):
            procedimento.delete()

        self.assertTrue(
            ProcedimentoOdontologico.objects.filter(
                pk=procedimento.pk
            ).exists()
        )

    def test_profissional_inativo_nao_pode_alterar_status(self):

        procedimento = self.criar_procedimento()

        self.profissional.ativo = False
        self.profissional.save()

        with self.assertRaises(ValidationError):
            procedimento.mudar_status(
                "EM_ANDAMENTO",
                self.profissional
            )

        procedimento.refresh_from_db()

        self.assertEqual(
            procedimento.status,
            "PLANEJADO"
        )

Usuario = get_user_model()


class OdontogramaAPITests(APITestCase):

    def setUp(self):

        self.admin = Usuario.objects.create_user(
            email="admin.odontograma@teste.com",
            password="senha123",
            tipo="ADMIN"
        )

        self.dentista = Usuario.objects.create_user(
            email="dentista.odontograma@teste.com",
            password="senha123",
            tipo="DENTISTA"
        )

        self.outro_dentista = Usuario.objects.create_user(
            email="outro.odontograma@teste.com",
            password="senha123",
            tipo="DENTISTA"
        )

        self.recepcionista = Usuario.objects.create_user(
            email="recepcao.odontograma@teste.com",
            password="senha123",
            tipo="RECEP"
        )

        self.auxiliar = Usuario.objects.create_user(
            email="auxiliar.odontograma@teste.com",
            password="senha123",
            tipo="AUXILIAR"
        )

        # Permissões clínicas individuais utilizadas nos testes.
        permissoes_admin = Permission.objects.filter(
            content_type__app_label="odontograma",
            codename__in=[
                "view_odontograma",
                "view_registroodontologico",
                "view_procedimentoodontologico",
            ],
        )
        self.admin.user_permissions.add(*permissoes_admin)

        permissoes_dentista = Permission.objects.filter(
            content_type__app_label="odontograma",
            codename__in=[
                "view_odontograma",
                "add_odontograma",
                "change_odontograma",
                "view_registroodontologico",
                "add_registroodontologico",
                "view_procedimentoodontologico",
                "add_procedimentoodontologico",
                "change_procedimentoodontologico",
            ],
        )
        self.dentista.user_permissions.add(*permissoes_dentista)
        self.outro_dentista.user_permissions.add(*permissoes_dentista)

        self.profissional = Profissional.objects.create(
            usuario=self.dentista,
            nome_completo="Dentista Principal",
            cro="CRO-ODONTO-100",
            telefone="91999990000",
            email="dentista.odontograma@teste.com"
        )

        self.outro_profissional = Profissional.objects.create(
            usuario=self.outro_dentista,
            nome_completo="Outro Dentista",
            cro="CRO-ODONTO-200",
            telefone="91999991111",
            email="outro.odontograma@teste.com"
        )

        self.paciente = Paciente.objects.create(
            nome_completo="Paciente Principal",
            telefone="91988887777"
        )

        self.prontuario = Prontuario.objects.create(
            paciente=self.paciente
        )

        self.consulta = Consulta.objects.create(
            paciente=self.paciente,
            profissional=self.profissional,
            data=date(2026, 11, 24),
            horario_inicio=time(9, 0),
            horario_fim=time(10, 0),
            procedimento="Avaliação odontológica",
            status="CONCLUIDA",
        )

        self.evolucao = EvolucaoClinica.objects.create(
            prontuario=self.prontuario,
            consulta=self.consulta,
            profissional=self.profissional,
            queixa_principal="Avaliação odontológica.",
            diagnostico="Avaliação clínica.",
            procedimento_realizado="Exame odontológico.",
            evolucao="Paciente atendido e avaliado clinicamente.",
        )

        self.odontograma = Odontograma.objects.create(
            prontuario=self.prontuario
        )

        # Paciente atendido por outro dentista.

        self.outro_paciente = Paciente.objects.create(
            nome_completo="Paciente de Outro Dentista",
            telefone="91977776666"
        )

        self.outro_prontuario = Prontuario.objects.create(
            paciente=self.outro_paciente
        )

        self.outra_consulta = Consulta.objects.create(
            paciente=self.outro_paciente,
            profissional=self.outro_profissional,
            data=date(2026, 11, 25),
            horario_inicio=time(10, 0),
            horario_fim=time(11, 0),
            procedimento="Consulta odontológica",
            status="CONCLUIDA",
        )

        self.evolucao_outro = EvolucaoClinica.objects.create(
            prontuario=self.outro_prontuario,
            consulta=self.outra_consulta,
            profissional=self.outro_profissional,
            queixa_principal="Avaliação odontológica.",
            diagnostico="Avaliação clínica.",
            procedimento_realizado="Exame odontológico.",
            evolucao="Paciente atendido pelo outro dentista.",
        )

        self.outro_odontograma = Odontograma.objects.create(
            prontuario=self.outro_prontuario
        )

        # Catálogo FDI existente.

        self.dente = Dente.objects.get(
            codigo_fdi="11"
        )

        self.face = FaceDentaria.objects.get(
            dente=self.dente,
            nome="INCISAL"
        )

        self.client = APIClient()

    def autenticar(self, usuario):
        self.client.force_authenticate(user=usuario)

    def test_save_nao_permite_alteracao_direta_das_observacoes(self):

        self.odontograma.observacoes = "Alteração direta"

        with self.assertRaises(ValidationError):
            self.odontograma.save()

        self.odontograma.refresh_from_db()

        self.assertEqual(self.odontograma.observacoes, "")
        self.assertEqual(
            HistoricoOdontograma.objects.filter(
                odontograma=self.odontograma
            ).count(),
            0
        )

    def test_servico_atualiza_observacoes_e_registra_historico(self):

        from apps.odontograma.services import (
            atualizar_observacoes_odontograma,
        )

        odontograma = atualizar_observacoes_odontograma(
            odontograma_id=self.odontograma.pk,
            observacoes="Atualização pelo serviço",
            profissional=self.profissional,
            usuario=self.dentista
        )

        historico = HistoricoOdontograma.objects.get(
            odontograma=self.odontograma
        )

        self.assertEqual(
            odontograma.observacoes,
            "Atualização pelo serviço"
        )
        self.assertEqual(historico.observacoes_anteriores, "")
        self.assertEqual(
            historico.observacoes_novas,
            "Atualização pelo serviço"
        )
        self.assertEqual(historico.profissional, self.profissional)
        self.assertEqual(historico.usuario, self.dentista)

    def test_falha_no_historico_reverte_atualizacao(self):

        from apps.odontograma.services import (
            atualizar_observacoes_odontograma,
        )

        with patch(
            "apps.odontograma.services.HistoricoOdontograma.objects.create",
            side_effect=ValidationError("Falha simulada no histórico.")
        ):
            with self.assertRaises(ValidationError):
                atualizar_observacoes_odontograma(
                    odontograma_id=self.odontograma.pk,
                    observacoes="Não deve ser persistida",
                    profissional=self.profissional,
                    usuario=self.dentista
                )

        self.odontograma.refresh_from_db()

        self.assertEqual(self.odontograma.observacoes, "")
        self.assertEqual(
            HistoricoOdontograma.objects.filter(
                odontograma=self.odontograma
            ).count(),
            0
        )

    # ========================================================
    # ACESSO AOS ODONTOGRAMAS
    # ========================================================

    def test_administrador_pode_listar_odontogramas(self):

        self.autenticar(self.admin)

        response = self.client.get(
            reverse("odontograma-list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 2)

    def test_dentista_pode_consultar_odontograma_atendido(self):

        self.autenticar(self.dentista)

        response = self.client.get(
            reverse(
                "odontograma-detail",
                args=[self.odontograma.id]
            )
        )

        self.assertEqual(response.status_code, 200)

    def test_dentista_nao_acessa_odontograma_de_outro(self):

        self.autenticar(self.dentista)

        response = self.client.get(
            reverse(
                "odontograma-detail",
                args=[self.outro_odontograma.id]
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_dentista_visualiza_somente_seus_odontogramas(self):

        self.autenticar(self.dentista)

        response = self.client.get(
            reverse("odontograma-list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)

        self.assertEqual(
            response.data[0]["id"],
            self.odontograma.id
        )

    def test_outro_dentista_visualiza_somente_seus_odontogramas(self):

        self.autenticar(self.outro_dentista)

        response = self.client.get(
            reverse("odontograma-list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)

        self.assertEqual(
            response.data[0]["id"],
            self.outro_odontograma.id
        )

    def test_recepcionista_nao_acessa_odontogramas(self):

        self.autenticar(self.recepcionista)

        response = self.client.get(
            reverse("odontograma-list")
        )

        self.assertEqual(response.status_code, 403)

    def test_auxiliar_nao_acessa_odontogramas(self):

        self.autenticar(self.auxiliar)

        response = self.client.get(
            reverse("odontograma-list")
        )

        self.assertEqual(response.status_code, 403)

    def test_dentista_nao_pode_transferir_odontograma(self):

        self.autenticar(self.dentista)

        response = self.client.patch(
            reverse(
                "odontograma-detail",
                args=[self.odontograma.id]
            ),
            {
                "prontuario": self.outro_prontuario.id
            },
            format="json"
        )

        self.assertEqual(response.status_code, 400)

        self.odontograma.refresh_from_db()

        self.assertEqual(
            self.odontograma.prontuario_id,
            self.prontuario.id
        )

    # ========================================================
    # CATÁLOGO FDI
    # ========================================================

    def test_dentista_pode_consultar_catalogo_fdi(self):

        self.autenticar(self.dentista)

        response = self.client.get(
            reverse("dente-list")
        )

        self.assertEqual(response.status_code, 200)

    def test_dentista_com_profissional_inativo_pode_consultar_catalogo_fdi(self):

        self.profissional.ativo = False
        self.profissional.save()

        self.autenticar(self.dentista)

        resposta_dentes = self.client.get(
            reverse("dente-list")
        )
        resposta_faces = self.client.get(
            reverse("face-dentaria-list")
        )

        self.assertEqual(resposta_dentes.status_code, 200)
        self.assertEqual(resposta_faces.status_code, 200)

    def test_recepcionista_nao_pode_consultar_catalogo_fdi(self):

        self.autenticar(self.recepcionista)

        response = self.client.get(
            reverse("dente-list")
        )

        self.assertEqual(response.status_code, 403)

    # ========================================================
    # REGISTROS CLÍNICOS
    # ========================================================

    def test_dentista_pode_criar_registro_odontologico(self):

        self.autenticar(self.dentista)

        response = self.client.post(
            reverse("registro-odontologico-list"),
            {
                "odontograma": self.odontograma.id,
                "dente": self.dente.id,
                "face": self.face.id,
                "tipo": "CARIE",
                "descricao": "Cárie identificada.",
                "registrado_por": self.admin.id
            },
            format="json"
        )

        self.assertEqual(response.status_code, 201)

        registro = RegistroOdontologico.objects.get(
            pk=response.data["id"]
        )

        self.assertEqual(
            registro.profissional_id,
            self.profissional.id
        )

        self.assertEqual(
            registro.registrado_por_id,
            self.dentista.id
        )

        self.assertEqual(
            response.data["registrado_por_email"],
            self.dentista.email
        )

    def test_dentista_nao_pode_registrar_em_odontograma_de_outro(self):

        self.autenticar(self.dentista)

        response = self.client.post(
            reverse("registro-odontologico-list"),
            {
                "odontograma": self.outro_odontograma.id,
                "dente": self.dente.id,
                "face": self.face.id,
                "tipo": "CARIE",
                "descricao": "Tentativa não autorizada."
            },
            format="json"
        )

        self.assertEqual(response.status_code, 403)

    def test_dentista_nao_pode_escolher_outro_profissional(self):

        self.autenticar(self.dentista)

        response = self.client.post(
            reverse("registro-odontologico-list"),
            {
                "odontograma": self.odontograma.id,
                "dente": self.dente.id,
                "face": self.face.id,
                "profissional": self.outro_profissional.id,
                "tipo": "CARIE",
                "descricao": "Teste de autoria."
            },
            format="json"
        )

        self.assertEqual(response.status_code, 201)

        registro = RegistroOdontologico.objects.get(
            pk=response.data["id"]
        )

        self.assertEqual(
            registro.profissional_id,
            self.profissional.id
        )

        self.assertNotEqual(
            registro.profissional_id,
            self.outro_profissional.id
        )

    def test_admin_pode_criar_registro_escolhendo_dentista_ativo(self):

        self.autenticar(self.admin)
        quantidade_anterior = RegistroOdontologico.objects.count()

        response = self.client.post(
            reverse("registro-odontologico-list"),
            {
                "odontograma": self.odontograma.id,
                "dente": self.dente.id,
                "face": self.face.id,
                "profissional": self.outro_profissional.id,
                "tipo": "CARIE",
                "descricao": "Tentativa de registro pelo administrador."
            },
            format="json"
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            RegistroOdontologico.objects.count(),
            quantidade_anterior
        )
    def test_admin_nao_pode_criar_registro_com_dentista_inativo(self):

        self.outro_profissional.ativo = False
        self.outro_profissional.save()

        self.autenticar(self.admin)

        quantidade_anterior = RegistroOdontologico.objects.count()

        response = self.client.post(
            reverse("registro-odontologico-list"),
            {
                "odontograma": self.odontograma.id,
                "dente": self.dente.id,
                "face": self.face.id,
                "profissional": self.outro_profissional.id,
                "tipo": "CARIE",
                "descricao": "Tentativa com profissional inativo."
            },
            format="json"
        )

        self.assertEqual(response.status_code, 403)

        self.assertEqual(
            RegistroOdontologico.objects.count(),
            quantidade_anterior
        )

    # ========================================================
    # PROCEDIMENTOS
    # ========================================================

    def test_dentista_pode_criar_procedimento(self):

        self.autenticar(self.dentista)

        response = self.client.post(
            reverse("procedimento-odontologico-list"),
            {
                "odontograma": self.odontograma.id,
                "dente": self.dente.id,
                "descricao": "Restauração dentária",
                "observacoes": "Procedimento de teste.",
                "registrado_por": self.admin.id
            },
            format="json"
        )

        self.assertEqual(response.status_code, 201)

        procedimento = ProcedimentoOdontologico.objects.get(
            pk=response.data["id"]
        )

        self.assertEqual(
            procedimento.profissional_id,
            self.profissional.id
        )

        self.assertEqual(
            procedimento.status,
            "PLANEJADO"
        )

        self.assertEqual(
            procedimento.historico.count(),
            1
        )

        self.assertEqual(
            procedimento.registrado_por_id,
            self.dentista.id
        )

        historico_inicial = procedimento.historico.first()

        self.assertEqual(
            historico_inicial.registrado_por_id,
            self.dentista.id
        )

        self.assertEqual(
            response.data["registrado_por_email"],
            self.dentista.email
        )

    def test_dentista_nao_pode_criar_procedimento_para_outro(self):

        self.autenticar(self.dentista)

        response = self.client.post(
            reverse("procedimento-odontologico-list"),
            {
                "odontograma": self.outro_odontograma.id,
                "dente": self.dente.id,
                "descricao": "Procedimento não autorizado."
            },
            format="json"
        )

        self.assertEqual(response.status_code, 403)

    def test_dentista_nao_pode_escolher_profissional_do_procedimento(self):

        self.autenticar(self.dentista)

        response = self.client.post(
            reverse("procedimento-odontologico-list"),
            {
                "odontograma": self.odontograma.id,
                "dente": self.dente.id,
                "profissional": self.outro_profissional.id,
                "descricao": "Restauração dentária"
            },
            format="json"
        )

        self.assertEqual(response.status_code, 201)

        procedimento = ProcedimentoOdontologico.objects.get(
            pk=response.data["id"]
        )

        self.assertEqual(
            procedimento.profissional_id,
            self.profissional.id
        )

    def test_admin_pode_criar_procedimento_escolhendo_dentista_ativo(self):

        self.autenticar(self.admin)
        quantidade_anterior = ProcedimentoOdontologico.objects.count()

        response = self.client.post(
            reverse("procedimento-odontologico-list"),
            {
                "odontograma": self.odontograma.id,
                "dente": self.dente.id,
                "profissional": self.outro_profissional.id,
                "descricao": "Tentativa de procedimento pelo administrador."
            },
            format="json"
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            ProcedimentoOdontologico.objects.count(),
            quantidade_anterior
        )
    def test_admin_nao_pode_criar_procedimento_com_dentista_inativo(self):

        self.outro_profissional.ativo = False
        self.outro_profissional.save()

        self.autenticar(self.admin)

        quantidade_anterior = ProcedimentoOdontologico.objects.count()

        response = self.client.post(
            reverse("procedimento-odontologico-list"),
            {
                "odontograma": self.odontograma.id,
                "dente": self.dente.id,
                "profissional": self.outro_profissional.id,
                "descricao": "Procedimento com profissional inativo."
            },
            format="json"
        )

        self.assertEqual(response.status_code, 403)

        self.assertEqual(
            ProcedimentoOdontologico.objects.count(),
            quantidade_anterior
        )

    def test_admin_pode_alterar_status_com_profissional_ativo(self):

        procedimento = ProcedimentoOdontologico.objects.create(
            odontograma=self.odontograma,
            dente=self.dente,
            profissional=self.profissional,
            descricao="Restauração dentária"
        )

        self.autenticar(self.admin)
        quantidade_historicos = procedimento.historico.count()

        response = self.client.post(
            reverse(
                "procedimento-odontologico-alterar-status",
                args=[procedimento.id]
            ),
            {
                "status": "EM_ANDAMENTO",
                "profissional": self.outro_profissional.id,
                "observacao": "Tentativa de alteração pelo administrador."
            },
            format="json"
        )

        self.assertEqual(response.status_code, 403)
        procedimento.refresh_from_db()
        self.assertEqual(procedimento.status, "PLANEJADO")
        self.assertEqual(
            procedimento.historico.count(),
            quantidade_historicos
        )
    def test_admin_nao_pode_alterar_status_com_profissional_inativo(self):

        procedimento = ProcedimentoOdontologico.objects.create(
            odontograma=self.odontograma,
            dente=self.dente,
            profissional=self.profissional,
            descricao="Restauração dentária"
        )

        self.outro_profissional.ativo = False
        self.outro_profissional.save()

        self.autenticar(self.admin)

        quantidade_historicos = procedimento.historico.count()

        response = self.client.post(
            reverse(
                "procedimento-odontologico-alterar-status",
                args=[procedimento.id]
            ),
            {
                "status": "EM_ANDAMENTO",
                "profissional": self.outro_profissional.id,
                "observacao": "Tentativa com profissional inativo."
            },
            format="json"
        )

        self.assertEqual(response.status_code, 403)

        procedimento.refresh_from_db()

        self.assertEqual(
            procedimento.status,
            "PLANEJADO"
        )

        self.assertEqual(
            procedimento.historico.count(),
            quantidade_historicos
        )

    def test_dentista_pode_alterar_status_do_proprio_procedimento(self):

        procedimento = ProcedimentoOdontologico.objects.create(
            odontograma=self.odontograma,
            dente=self.dente,
            profissional=self.profissional,
            descricao="Restauração dentária"
        )

        self.autenticar(self.dentista)

        response = self.client.post(
            reverse(
                "procedimento-odontologico-alterar-status",
                args=[procedimento.id]
            ),
            {
                "status": "EM_ANDAMENTO",
                "observacao": "Início do tratamento."
            },
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        procedimento.refresh_from_db()

        self.assertEqual(
            procedimento.status,
            "EM_ANDAMENTO"
        )

        self.assertEqual(
            procedimento.historico.count(),
            2
        )

        historico_atualizacao = procedimento.historico.order_by(
            "-id"
        ).first()

        self.assertEqual(
            historico_atualizacao.registrado_por_id,
            self.dentista.id
        )

        self.assertEqual(
            historico_atualizacao.status_novo,
            "EM_ANDAMENTO"
        )

    def test_dentista_nao_altera_status_de_procedimento_de_outro(self):

        procedimento = ProcedimentoOdontologico.objects.create(
            odontograma=self.outro_odontograma,
            dente=self.dente,
            profissional=self.outro_profissional,
            descricao="Procedimento de outro dentista"
        )

        self.autenticar(self.dentista)

        response = self.client.post(
            reverse(
                "procedimento-odontologico-alterar-status",
                args=[procedimento.id]
            ),
            {
                "status": "EM_ANDAMENTO",
                "observacao": "Tentativa não autorizada."
            },
            format="json"
        )

        self.assertEqual(response.status_code, 404)

        procedimento.refresh_from_db()

        self.assertEqual(
            procedimento.status,
            "PLANEJADO"
        )

    def test_recepcionista_nao_acessa_registros_odontologicos(self):

        self.autenticar(self.recepcionista)

        response = self.client.get(
            reverse("registro-odontologico-list")
        )

        self.assertEqual(response.status_code, 403)

    def test_auxiliar_nao_acessa_procedimentos_odontologicos(self):

        self.autenticar(self.auxiliar)

        response = self.client.get(
            reverse("procedimento-odontologico-list")
        )

        self.assertEqual(response.status_code, 403)

    def test_criacao_pela_api_registra_historico(self):

        self.autenticar(self.dentista)

        paciente = Paciente.objects.create(
            nome_completo="Paciente Novo Histórico",
            telefone="91966665555"
        )
        prontuario = Prontuario.objects.create(
            paciente=paciente
        )

        consulta = Consulta.objects.create(
            paciente=paciente,
            profissional=self.profissional,
            data=date(2026, 11, 26),
            horario_inicio=time(14, 0),
            horario_fim=time(15, 0),
            procedimento="Avaliação odontológica",
            status="CONCLUIDA",
        )

        EvolucaoClinica.objects.create(
            prontuario=prontuario,
            consulta=consulta,
            profissional=self.profissional,
            queixa_principal="Avaliação inicial.",
            diagnostico="Avaliação clínica.",
            procedimento_realizado="Exame odontológico.",
            evolucao="Paciente atendido e avaliado clinicamente.",
        )

        response = self.client.post(
            reverse("odontograma-list"),
            {
                "prontuario": prontuario.id,
                "observacoes": "Primeira avaliação"
            },
            format="json"
        )

        self.assertEqual(response.status_code, 201)

        historico = HistoricoOdontograma.objects.get(
            odontograma_id=response.data["id"]
        )

        self.assertEqual(historico.acao, "CRIACAO")
        self.assertEqual(historico.usuario, self.dentista)
        self.assertEqual(historico.profissional, self.profissional)
        self.assertEqual(historico.observacoes_anteriores, "")
        self.assertEqual(
            historico.observacoes_novas,
            "Primeira avaliação"
        )

    def test_novo_historico_exige_profissional(self):

        with self.assertRaises(ValidationError):
            HistoricoOdontograma.objects.create(
                odontograma=self.odontograma,
                usuario=self.dentista,
                observacoes_anteriores="",
                observacoes_novas="Sem profissional",
                acao="CRIACAO"
            )

    def test_novo_historico_rejeita_profissional_inativo(self):

        self.profissional.ativo = False
        self.profissional.save()

        with self.assertRaises(ValidationError):
            HistoricoOdontograma.objects.create(
                odontograma=self.odontograma,
                profissional=self.profissional,
                usuario=self.dentista,
                observacoes_anteriores="",
                observacoes_novas="Profissional inativo",
                acao="CRIACAO"
            )

    def test_historico_legado_sem_profissional_permanece_consultavel(self):

        HistoricoOdontograma.objects.bulk_create([
            HistoricoOdontograma(
                odontograma=self.odontograma,
                profissional=None,
                usuario=self.admin,
                observacoes_anteriores="",
                observacoes_novas="Histórico legado",
                acao="CRIACAO"
            )
        ])

        historico = HistoricoOdontograma.objects.get(
            odontograma=self.odontograma
        )

        self.assertIsNone(historico.profissional)

    def test_alteracao_registra_valores_anteriores_e_novos(self):

        self.autenticar(self.dentista)

        Odontograma.objects.filter(
            pk=self.odontograma.pk
        ).update(observacoes="Observação inicial")

        self.odontograma.refresh_from_db()

        response = self.client.patch(
            reverse(
                "odontograma-detail",
                args=[self.odontograma.id]
            ),
            {"observacoes": "Observação atualizada"},
            format="json"
        )

        self.assertEqual(response.status_code, 200)

        historico = HistoricoOdontograma.objects.get(
            odontograma=self.odontograma
        )

        self.assertEqual(historico.acao, "ALTERACAO")
        self.assertEqual(historico.usuario, self.dentista)
        self.assertEqual(historico.profissional, self.profissional)
        self.assertEqual(
            historico.observacoes_anteriores,
            "Observação inicial"
        )
        self.assertEqual(
            historico.observacoes_novas,
            "Observação atualizada"
        )

    def test_alteracoes_sucessivas_preservam_todos_os_historicos(self):

        self.autenticar(self.dentista)

        Odontograma.objects.filter(
            pk=self.odontograma.pk
        ).update(observacoes="Avaliação inicial")

        self.odontograma.refresh_from_db()

        url = reverse(
            "odontograma-detail",
            args=[self.odontograma.id]
        )

        primeira = self.client.patch(
            url,
            {"observacoes": "Primeira alteração"},
            format="json"
        )

        segunda = self.client.patch(
            url,
            {"observacoes": "Segunda alteração"},
            format="json"
        )

        self.assertEqual(primeira.status_code, 200)
        self.assertEqual(segunda.status_code, 200)

        historicos = list(
            HistoricoOdontograma.objects
            .filter(odontograma=self.odontograma)
            .order_by("id")
        )

        self.assertEqual(len(historicos), 2)
        self.assertEqual(
            historicos[0].observacoes_anteriores,
            "Avaliação inicial"
        )
        self.assertEqual(
            historicos[0].observacoes_novas,
            "Primeira alteração"
        )
        self.assertEqual(
            historicos[1].observacoes_anteriores,
            "Primeira alteração"
        )
        self.assertEqual(
            historicos[1].observacoes_novas,
            "Segunda alteração"
        )

    def test_dentista_visualiza_somente_historico_de_seus_pacientes(self):

        historico_proprio = HistoricoOdontograma.objects.create(
            odontograma=self.odontograma,
            profissional=self.profissional,
            usuario=self.admin,
            observacoes_anteriores="",
            observacoes_novas="Histórico próprio",
            acao="CRIACAO"
        )

        HistoricoOdontograma.objects.create(
            odontograma=self.outro_odontograma,
            profissional=self.outro_profissional,
            usuario=self.admin,
            observacoes_anteriores="",
            observacoes_novas="Histórico de outro paciente",
            acao="CRIACAO"
        )

        self.autenticar(self.dentista)

        response = self.client.get(
            reverse("historico-odontograma-list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]["id"],
            historico_proprio.id
        )

    def test_dentista_visualiza_detalhe_de_historico_proprio(self):

        historico = HistoricoOdontograma.objects.create(
            odontograma=self.odontograma,
            profissional=self.profissional,
            usuario=self.admin,
            observacoes_anteriores="",
            observacoes_novas="Histórico autorizado",
            acao="CRIACAO"
        )

        self.autenticar(self.dentista)

        response = self.client.get(
            reverse(
                "historico-odontograma-detail",
                args=[historico.id]
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["id"], historico.id)

    def test_dentista_nao_visualiza_detalhe_de_historico_de_outro(self):

        historico = HistoricoOdontograma.objects.create(
            odontograma=self.outro_odontograma,
            profissional=self.outro_profissional,
            usuario=self.admin,
            observacoes_anteriores="",
            observacoes_novas="Histórico não autorizado",
            acao="CRIACAO"
        )

        self.autenticar(self.dentista)

        response = self.client.get(
            reverse(
                "historico-odontograma-detail",
                args=[historico.id]
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_recepcionista_e_auxiliar_nao_acessam_historico(self):

        url = reverse("historico-odontograma-list")

        for usuario in [self.recepcionista, self.auxiliar]:
            self.autenticar(usuario)
            response = self.client.get(url)
            self.assertEqual(response.status_code, 403)

    def test_historico_nao_permite_criacao_ou_alteracao_pela_api(self):

        historico = HistoricoOdontograma.objects.create(
            odontograma=self.odontograma,
            profissional=self.profissional,
            usuario=self.admin,
            observacoes_anteriores="",
            observacoes_novas="Registro protegido",
            acao="CRIACAO"
        )

        self.autenticar(self.admin)

        response_post = self.client.post(
            reverse("historico-odontograma-list"),
            {
                "odontograma": self.odontograma.id,
                "observacoes_novas": "Tentativa de alteração",
                "acao": "ALTERACAO"
            },
            format="json"
        )

        response_patch = self.client.patch(
            reverse(
                "historico-odontograma-detail",
                args=[historico.id]
            ),
            {"observacoes_novas": "Tentativa de alteração"},
            format="json"
        )

        self.assertEqual(response_post.status_code, 403)
        self.assertEqual(response_patch.status_code, 403)

        historico.refresh_from_db()

        self.assertEqual(
            historico.observacoes_novas,
            "Registro protegido"
        )


    def test_dentista_inativo_nao_pode_consultar_dados_clinicos(self):

        self.profissional.ativo = False
        self.profissional.save()

        self.autenticar(self.dentista)

        rotas = [
            "odontograma-list",
            "registro-odontologico-list",
            "procedimento-odontologico-list",
            "historico-procedimento-list",
            "historico-odontograma-list",
        ]

        for rota in rotas:
            with self.subTest(rota=rota):
                response = self.client.get(reverse(rota))
                self.assertEqual(response.status_code, 403)

    def test_dentista_inativo_nao_pode_criar_ou_alterar_dados_clinicos(self):

        self.profissional.ativo = False
        self.profissional.save()

        self.autenticar(self.dentista)

        response_patch = self.client.patch(
            reverse("odontograma-detail", args=[self.odontograma.id]),
            {"observacoes": "Tentativa de alteração"},
            format="json"
        )

        response_registro = self.client.post(
            reverse("registro-odontologico-list"),
            {
                "odontograma": self.odontograma.id,
                "dente": self.dente.id,
                "face": self.face.id,
                "tipo": "CARIE",
                "descricao": "Tentativa de registro."
            },
            format="json"
        )

        response_procedimento = self.client.post(
            reverse("procedimento-odontologico-list"),
            {
                "odontograma": self.odontograma.id,
                "dente": self.dente.id,
                "descricao": "Tentativa de procedimento."
            },
            format="json"
        )

        self.assertEqual(response_patch.status_code, 403)
        self.assertEqual(response_registro.status_code, 403)
        self.assertEqual(response_procedimento.status_code, 403)

        self.odontograma.refresh_from_db()

        self.assertEqual(self.odontograma.observacoes, "")
        self.assertEqual(
            RegistroOdontologico.objects.filter(
                odontograma=self.odontograma
            ).count(),
            0
        )
        self.assertEqual(
            ProcedimentoOdontologico.objects.filter(
                odontograma=self.odontograma
            ).count(),
            0
        )

    def test_consulta_concluida_sem_evolucao_nao_libera_odontograma(self):

        paciente = Paciente.objects.create(
            nome_completo="Paciente sem evolução",
            telefone="91980000111",
        )
        prontuario = Prontuario.objects.create(
            paciente=paciente,
        )
        Consulta.objects.create(
            paciente=paciente,
            profissional=self.profissional,
            data=date(2026, 11, 27),
            horario_inicio=time(9, 0),
            horario_fim=time(10, 0),
            procedimento="Consulta sem evolução",
            status="CONCLUIDA",
        )
        odontograma = Odontograma.objects.create(
            prontuario=prontuario,
        )

        self.autenticar(self.dentista)

        response = self.client.get(
            reverse("odontograma-detail", args=[odontograma.pk])
        )

        self.assertEqual(response.status_code, 404)

    def test_evolucao_de_consulta_cancelada_nao_libera_odontograma(self):

        paciente = Paciente.objects.create(
            nome_completo="Paciente consulta cancelada",
            telefone="91980000112",
        )
        prontuario = Prontuario.objects.create(
            paciente=paciente,
        )
        consulta = Consulta.objects.create(
            paciente=paciente,
            profissional=self.profissional,
            data=date(2026, 11, 28),
            horario_inicio=time(9, 0),
            horario_fim=time(10, 0),
            procedimento="Consulta cancelada",
            status="CANCELADA",
        )
        EvolucaoClinica.objects.create(
            prontuario=prontuario,
            consulta=consulta,
            profissional=self.profissional,
            queixa_principal="Avaliação.",
            diagnostico="Avaliação clínica.",
            procedimento_realizado="Exame.",
            evolucao="Registro que não deve conceder acesso.",
        )
        odontograma = Odontograma.objects.create(
            prontuario=prontuario,
        )

        self.autenticar(self.dentista)

        response = self.client.get(
            reverse("odontograma-detail", args=[odontograma.pk])
        )

        self.assertEqual(response.status_code, 404)
