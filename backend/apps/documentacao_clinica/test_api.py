from datetime import date, time
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.urls import reverse

from rest_framework.test import APITestCase, APIClient

from apps.pacientes.models import Paciente
from apps.profissionais.models import Profissional
from apps.agenda.models import Consulta
from apps.prontuarios.models import Prontuario, EvolucaoClinica

from apps.documentacao_clinica.models import (
    ArquivoClinico,
    HistoricoArquivoClinico,
)
from apps.documentacao_clinica.services import (
    excluir_arquivo_clinico,
    registrar_historico,
    restaurar_arquivo_clinico,
)


Usuario = get_user_model()


class ArquivoClinicoAPITests(APITestCase):

    def setUp(self):
        self.admin = Usuario.objects.create_user(
            email="admin.galeria@teste.com",
            password="senha123",
            tipo="ADMIN",
        )

        self.superadmin = Usuario.objects.create_user(
            email="superadmin.galeria@teste.com",
            password="senha123",
            tipo="ADMIN",
        )
        self.superadmin.is_superuser = True
        self.superadmin.is_staff = True
        self.superadmin.save(update_fields=["is_superuser", "is_staff"])

        self.dentista = Usuario.objects.create_user(
            email="dentista.galeria@teste.com",
            password="senha123",
            tipo="DENTISTA",
        )

        self.outro_dentista = Usuario.objects.create_user(
            email="outro.galeria@teste.com",
            password="senha123",
            tipo="DENTISTA",
        )

        self.sem_vinculo = Usuario.objects.create_user(
            email="semvinculo.galeria@teste.com",
            password="senha123",
            tipo="DENTISTA",
        )

        self.recepcionista = Usuario.objects.create_user(
            email="recepcao.galeria@teste.com",
            password="senha123",
            tipo="RECEP",
        )

        self.permissao_view = Permission.objects.get(
            content_type__app_label="documentacao_clinica",
            content_type__model="arquivoclinico",
            codename="view_arquivoclinico",
        )

        self.admin.user_permissions.add(self.permissao_view)
        self.dentista.user_permissions.add(self.permissao_view)
        self.outro_dentista.user_permissions.add(self.permissao_view)
        self.sem_vinculo.user_permissions.add(self.permissao_view)

        self.profissional = Profissional.objects.create(
            nome_completo="Dentista Principal",
            cro="CRO-GAL-100",
            telefone="91999990000",
            email="dentista.galeria@teste.com",
            usuario=self.dentista,
        )

        self.outro_profissional = Profissional.objects.create(
            nome_completo="Outro Dentista",
            cro="CRO-GAL-200",
            telefone="91999991111",
            email="outro.galeria@teste.com",
            usuario=self.outro_dentista,
        )

        self.profissional_sem_vinculo = Profissional.objects.create(
            nome_completo="Dentista Sem Vínculo",
            cro="CRO-GAL-300",
            telefone="91999992222",
            email="semvinculo.galeria@teste.com",
            usuario=self.sem_vinculo,
        )

        self.paciente = Paciente.objects.create(
            nome_completo="Paciente da Galeria",
            telefone="91988887777",
        )

        self.outro_paciente = Paciente.objects.create(
            nome_completo="Paciente de Outro Atendimento",
            telefone="91988886666",
        )

        self.consulta = self.criar_consulta(
            self.paciente,
            self.profissional,
            24,
        )

        self.prontuario = Prontuario.objects.create(
            paciente=self.paciente,
        )

        self.evolucao = EvolucaoClinica.objects.create(
            prontuario=self.prontuario,
            consulta=self.consulta,
            profissional=self.profissional,
            queixa_principal="Dor de dente.",
            diagnostico="Cárie dentária.",
            procedimento_realizado="Avaliação clínica.",
            evolucao="Paciente avaliado.",
        )

        self.arquivo = self.criar_arquivo(
            self.prontuario,
            "foto-antes.jpg",
        )

        self.arquivo_outro_paciente = self.criar_arquivo(
            Prontuario.objects.create(paciente=self.outro_paciente),
            "radiografia.jpg",
        )

        self.client = APIClient()
        self.url = reverse("arquivo-clinico-list")

    def criar_consulta(self, paciente, profissional, dia):
        return Consulta.objects.create(
            paciente=paciente,
            profissional=profissional,
            data=date(2026, 11, dia),
            horario_inicio=time(9, 0),
            horario_fim=time(10, 0),
            procedimento="Avaliação odontológica",
            status="CONCLUIDA",
        )

    def criar_arquivo(self, prontuario, nome):
        return ArquivoClinico.objects.create(
            prontuario=prontuario,
            profissional=self.profissional,
            enviado_por=self.dentista,
            categoria=ArquivoClinico.Categoria.FOTO_ANTES,
            data_documento=date(2026, 11, 24),
            nome_original=nome,
            storage_key=f"testes/{nome}",
            mime_type="image/jpeg",
            tamanho_bytes=1024,
            checksum_sha256="a" * 64,
            status=ArquivoClinico.Status.ATIVO,
        )

    def autenticar(self, usuario):
        self.client.force_authenticate(user=usuario)

    def test_admin_com_permissao_pode_listar_arquivos(self):
        self.autenticar(self.admin)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 2)

    def test_superusuario_admin_pode_listar_metadados(self):
        self.autenticar(self.superadmin)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 2)

    def test_superusuario_admin_nao_pode_enviar_arquivos(self):
        self.autenticar(self.superadmin)

        response = self.client.post(self.url, {})

        self.assertEqual(response.status_code, 403)

    def test_dentista_com_consulta_pode_listar_arquivo_do_paciente(self):
        self.autenticar(self.dentista)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]["id"],
            self.arquivo.id,
        )

    def test_dentista_sem_vinculo_nao_lista_arquivo_do_paciente(self):
        self.autenticar(self.sem_vinculo)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)

    def test_outro_dentista_com_consulta_sem_evolucao_nao_ve_arquivo(self):
        self.criar_consulta(
            self.paciente,
            self.outro_profissional,
            25,
        )
        self.autenticar(self.outro_dentista)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)

    def test_outro_dentista_com_evolucao_valida_pode_ver_arquivo(self):
        consulta = self.criar_consulta(
            self.paciente,
            self.outro_profissional,
            25,
        )
        EvolucaoClinica.objects.create(
            prontuario=self.prontuario,
            consulta=consulta,
            profissional=self.outro_profissional,
            queixa_principal="Sensibilidade dentária.",
            diagnostico="Sensibilidade dentinária.",
            procedimento_realizado="Avaliação clínica.",
            evolucao="Paciente avaliado pelo segundo profissional.",
        )

        self.autenticar(self.outro_dentista)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["id"], self.arquivo.id)

    def test_consulta_cancelada_nao_estabelece_vinculo_para_arquivo(self):
        self.consulta.status = "CANCELADA"
        self.consulta.save(update_fields=["status"])

        self.autenticar(self.dentista)

        resposta_lista = self.client.get(self.url)
        resposta_detalhe = self.client.get(
            reverse("arquivo-clinico-detail", args=[self.arquivo.id])
        )

        self.assertEqual(resposta_lista.status_code, 200)
        self.assertEqual(len(resposta_lista.data), 0)
        self.assertEqual(resposta_detalhe.status_code, 404)

    def test_consulta_faltou_nao_estabelece_vinculo_para_arquivo(self):
        self.consulta.status = "FALTOU"
        self.consulta.save(update_fields=["status"])

        self.autenticar(self.dentista)

        resposta_lista = self.client.get(self.url)
        resposta_detalhe = self.client.get(
            reverse("arquivo-clinico-detail", args=[self.arquivo.id])
        )

        self.assertEqual(resposta_lista.status_code, 200)
        self.assertEqual(len(resposta_lista.data), 0)
        self.assertEqual(resposta_detalhe.status_code, 404)

    def test_arquivo_de_paciente_sem_vinculo_nao_e_listado(self):
        self.autenticar(self.dentista)

        response = self.client.get(
            self.url,
            {"prontuario": self.arquivo_outro_paciente.prontuario_id},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)

    def test_dentista_nao_consegue_recuperar_arquivo_fora_do_escopo(self):
        self.autenticar(self.dentista)

        response = self.client.get(
            reverse(
                "arquivo-clinico-detail",
                args=[self.arquivo_outro_paciente.id],
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_arquivo_em_quarentena_nao_e_listado(self):
        arquivo = self.criar_arquivo(
            self.prontuario,
            "suspeito.jpg",
        )
        arquivo.status = ArquivoClinico.Status.QUARENTENA
        arquivo.save()

        self.autenticar(self.admin)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        ids = [item["id"] for item in response.data]
        self.assertNotIn(arquivo.id, ids)

    def test_arquivo_excluido_logicamente_nao_e_listado(self):
        arquivo = self.criar_arquivo(
            self.prontuario,
            "excluido.jpg",
        )
        arquivo.status = ArquivoClinico.Status.EXCLUIDO
        arquivo.save()

        self.autenticar(self.admin)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        ids = [item["id"] for item in response.data]
        self.assertNotIn(arquivo.id, ids)

    def test_usuario_sem_permissao_nao_pode_listar(self):
        usuario = Usuario.objects.create_user(
            email="sempermissao.galeria@teste.com",
            password="senha123",
            tipo="ADMIN",
        )
        self.autenticar(usuario)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

    def test_recepcionista_nao_pode_listar(self):
        self.autenticar(self.recepcionista)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

    def test_filtro_prontuario_invalido_retorna_erro(self):
        self.autenticar(self.admin)

        response = self.client.get(
            self.url,
            {"prontuario": "invalido"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("prontuario", response.data)


    def test_filtro_categoria_valida_retorna_arquivos(self):
        self.arquivo_outro_paciente.categoria = ArquivoClinico.Categoria.RADIOGRAFIA
        self.arquivo_outro_paciente.save()

        self.autenticar(self.admin)
        response = self.client.get(
            self.url,
            {"categoria": "RADIOGRAFIA"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]["id"],
            self.arquivo_outro_paciente.id,
        )

    def test_filtro_categoria_invalida_retorna_erro(self):
        self.autenticar(self.admin)

        response = self.client.get(
            self.url,
            {"categoria": "CATEGORIA_INEXISTENTE"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("categoria", response.data)

    def test_filtro_por_intervalo_de_datas(self):
        arquivo_antigo = self.criar_arquivo(
            self.prontuario,
            "foto-antiga.jpg",
        )
        arquivo_antigo.data_documento = date(2026, 11, 20)
        arquivo_antigo.save()

        self.autenticar(self.admin)
        response = self.client.get(
            self.url,
            {
                "prontuario": str(self.prontuario.id),
                "data_inicio": "2026-11-23",
                "data_fim": "2026-11-25",
            },
        )

        self.assertEqual(response.status_code, 200)
        ids = [item["id"] for item in response.data]
        self.assertIn(self.arquivo.id, ids)
        self.assertNotIn(arquivo_antigo.id, ids)

    def test_filtro_data_inicial_invalida_retorna_erro(self):
        self.autenticar(self.admin)

        response = self.client.get(
            self.url,
            {"data_inicio": "data-invalida"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("data_inicio", response.data)

    def test_filtro_data_final_invalida_retorna_erro(self):
        self.autenticar(self.admin)

        response = self.client.get(
            self.url,
            {"data_fim": "2026-99-99"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("data_fim", response.data)

    def test_intervalo_de_datas_invertido_retorna_erro(self):
        self.autenticar(self.admin)

        response = self.client.get(
            self.url,
            {
                "data_inicio": "2026-11-30",
                "data_fim": "2026-11-01",
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("data_fim", response.data)

    def test_combinacao_de_prontuario_categoria_e_datas(self):
        outro_arquivo = self.criar_arquivo(
            self.prontuario,
            "radiografia-posterior.jpg",
        )
        outro_arquivo.categoria = ArquivoClinico.Categoria.RADIOGRAFIA
        outro_arquivo.data_documento = date(2026, 11, 25)
        outro_arquivo.save()

        self.autenticar(self.admin)
        response = self.client.get(
            self.url,
            {
                "prontuario": str(self.prontuario.id),
                "categoria": "FOTO_ANTES",
                "data_inicio": "2026-11-24",
                "data_fim": "2026-11-24",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["id"], self.arquivo.id)

    def test_usuario_nao_autenticado_nao_pode_listar(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

    def test_dentista_sem_profissional_ativo_nao_pode_listar(self):
        self.profissional.ativo = False
        self.profissional.save()

        self.autenticar(self.dentista)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

    def test_api_bloqueia_operacoes_de_escrita(self):
        self.autenticar(self.admin)

        resposta_post = self.client.post(self.url, {})
        resposta_put = self.client.put(
            reverse("arquivo-clinico-detail", args=[self.arquivo.id]),
            {},
        )
        resposta_patch = self.client.patch(
            reverse("arquivo-clinico-detail", args=[self.arquivo.id]),
            {"descricao": "Alteração não permitida"},
        )
        resposta_delete = self.client.delete(
            reverse("arquivo-clinico-detail", args=[self.arquivo.id])
        )

        self.assertEqual(resposta_post.status_code, 403)
        self.assertEqual(resposta_put.status_code, 403)
        self.assertEqual(resposta_patch.status_code, 403)
        self.assertEqual(resposta_delete.status_code, 403)

    def test_serializer_nao_expoe_chave_de_armazenamento(self):
        self.autenticar(self.admin)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        resultado = response.data[0]

        self.assertNotIn("storage_key", resultado)
        self.assertNotIn("checksum_sha256", resultado)

    def obter_permissao_especial(self, codename, nome):
        content_type = ContentType.objects.get_for_model(
            ArquivoClinico
        )
        permissao, _ = Permission.objects.get_or_create(
            content_type=content_type,
            codename=codename,
            defaults={"name": nome},
        )
        return permissao

    def test_exclusao_exige_permissao_individual(self):
        with self.assertRaises(PermissionDenied):
            excluir_arquivo_clinico(
                arquivo_id=self.arquivo.pk,
                usuario=self.admin,
            )

        self.arquivo.refresh_from_db()
        self.assertEqual(
            self.arquivo.status,
            ArquivoClinico.Status.ATIVO,
        )
        self.assertEqual(
            HistoricoArquivoClinico.objects.count(),
            0,
        )

    def test_superusuario_sem_permissao_explicita_nao_exclui(self):
        with self.assertRaises(PermissionDenied):
            excluir_arquivo_clinico(
                arquivo_id=self.arquivo.pk,
                usuario=self.superadmin,
            )

        self.arquivo.refresh_from_db()
        self.assertEqual(
            self.arquivo.status,
            ArquivoClinico.Status.ATIVO,
        )

    def test_usuario_inativado_no_banco_perde_autorizacao(self):
        permissao = self.obter_permissao_especial(
            "excluir_arquivoclinico",
            "Pode excluir logicamente arquivos clínicos",
        )
        self.admin.user_permissions.add(permissao)

        # Mantém o objeto Python aparentemente ativo, mas inativa
        # o registro diretamente no banco.
        Usuario.objects.filter(pk=self.admin.pk).update(
            is_active=False
        )

        with self.assertRaises(PermissionDenied):
            excluir_arquivo_clinico(
                arquivo_id=self.arquivo.pk,
                usuario=self.admin,
            )

        self.arquivo.refresh_from_db()
        self.assertEqual(
            self.arquivo.status,
            ArquivoClinico.Status.ATIVO,
        )

    def test_exclusao_registra_historico_na_mesma_operacao(self):
        permissao = self.obter_permissao_especial(
            "excluir_arquivoclinico",
            "Pode excluir logicamente arquivos clínicos",
        )
        self.admin.user_permissions.add(permissao)

        resultado = excluir_arquivo_clinico(
            arquivo_id=self.arquivo.pk,
            usuario=self.admin,
            descricao="Exclusão solicitada para teste.",
        )

        self.assertEqual(
            resultado.status,
            ArquivoClinico.Status.EXCLUIDO,
        )
        self.assertIsNotNone(resultado.excluido_em)
        self.assertEqual(resultado.excluido_por_id, self.admin.pk)

        evento = HistoricoArquivoClinico.objects.get(
            arquivo=self.arquivo,
        )
        self.assertEqual(
            evento.tipo_evento,
            HistoricoArquivoClinico.TipoEvento.EXCLUSAO,
        )
        self.assertEqual(evento.usuario_id, self.admin.pk)

    def test_falha_no_historico_desfaz_exclusao(self):
        permissao = self.obter_permissao_especial(
            "excluir_arquivoclinico",
            "Pode excluir logicamente arquivos clínicos",
        )
        self.admin.user_permissions.add(permissao)

        with patch(
            "apps.documentacao_clinica.services.registrar_historico",
            side_effect=RuntimeError("Falha simulada no histórico"),
        ):
            with self.assertRaises(RuntimeError):
                excluir_arquivo_clinico(
                    arquivo_id=self.arquivo.pk,
                    usuario=self.admin,
                )

        self.arquivo.refresh_from_db()
        self.assertEqual(
            self.arquivo.status,
            ArquivoClinico.Status.ATIVO,
        )
        self.assertIsNone(self.arquivo.excluido_em)
        self.assertIsNone(self.arquivo.excluido_por_id)
        self.assertEqual(
            HistoricoArquivoClinico.objects.count(),
            0,
        )

    def test_restauracao_exige_permissao_individual(self):
        self.arquivo.status = ArquivoClinico.Status.EXCLUIDO
        self.arquivo.excluido_em = self.arquivo.criado_em
        self.arquivo.excluido_por = self.admin
        self.arquivo.save()

        with self.assertRaises(PermissionDenied):
            restaurar_arquivo_clinico(
                arquivo_id=self.arquivo.pk,
                usuario=self.admin,
            )

        self.arquivo.refresh_from_db()
        self.assertEqual(
            self.arquivo.status,
            ArquivoClinico.Status.EXCLUIDO,
        )

    def test_restauracao_registra_historico(self):
        permissao_excluir = self.obter_permissao_especial(
            "excluir_arquivoclinico",
            "Pode excluir logicamente arquivos clínicos",
        )
        permissao_restaurar = self.obter_permissao_especial(
            "restaurar_arquivoclinico",
            "Pode restaurar arquivos clínicos excluídos",
        )
        self.admin.user_permissions.add(
            permissao_excluir,
            permissao_restaurar,
        )

        excluir_arquivo_clinico(
            arquivo_id=self.arquivo.pk,
            usuario=self.admin,
        )

        resultado = restaurar_arquivo_clinico(
            arquivo_id=self.arquivo.pk,
            usuario=self.admin,
            descricao="Restauração para teste.",
        )

        self.assertEqual(
            resultado.status,
            ArquivoClinico.Status.ATIVO,
        )
        self.assertIsNone(resultado.excluido_em)
        self.assertIsNone(resultado.excluido_por_id)

        eventos = list(
            HistoricoArquivoClinico.objects
            .filter(arquivo=self.arquivo)
            .order_by("id")
            .values_list("tipo_evento", flat=True)
        )
        self.assertEqual(
            eventos,
            [
                HistoricoArquivoClinico.TipoEvento.EXCLUSAO,
                HistoricoArquivoClinico.TipoEvento.RESTAURACAO,
            ],
        )

    def test_falha_no_historico_desfaz_restauracao(self):
        permissao_excluir = self.obter_permissao_especial(
            "excluir_arquivoclinico",
            "Pode excluir logicamente arquivos clínicos",
        )
        permissao_restaurar = self.obter_permissao_especial(
            "restaurar_arquivoclinico",
            "Pode restaurar arquivos clínicos excluídos",
        )
        self.admin.user_permissions.add(
            permissao_excluir,
            permissao_restaurar,
        )

        excluir_arquivo_clinico(
            arquivo_id=self.arquivo.pk,
            usuario=self.admin,
        )

        quantidade_antes = HistoricoArquivoClinico.objects.count()

        with patch(
            "apps.documentacao_clinica.services.registrar_historico",
            side_effect=RuntimeError("Falha simulada no histórico"),
        ):
            with self.assertRaises(RuntimeError):
                restaurar_arquivo_clinico(
                    arquivo_id=self.arquivo.pk,
                    usuario=self.admin,
                )

        self.arquivo.refresh_from_db()
        self.assertEqual(
            self.arquivo.status,
            ArquivoClinico.Status.EXCLUIDO,
        )
        self.assertIsNotNone(self.arquivo.excluido_em)
        self.assertEqual(
            HistoricoArquivoClinico.objects.count(),
            quantidade_antes,
        )

    def test_servico_bloqueia_dentista_sem_vinculo_na_exclusao(self):
        permissao = self.obter_permissao_especial(
            "excluir_arquivoclinico",
            "Pode excluir logicamente arquivos clínicos",
        )
        self.dentista.user_permissions.add(permissao)

        with self.assertRaises(PermissionDenied):
            excluir_arquivo_clinico(
                arquivo_id=self.arquivo_outro_paciente.pk,
                usuario=self.dentista,
            )

        self.arquivo_outro_paciente.refresh_from_db()
        self.assertEqual(
            self.arquivo_outro_paciente.status,
            ArquivoClinico.Status.ATIVO,
        )
        self.assertFalse(
            HistoricoArquivoClinico.objects.filter(
                arquivo=self.arquivo_outro_paciente,
            ).exists()
        )

    def test_servico_bloqueia_dentista_sem_vinculo_na_restauracao(self):
        permissao = self.obter_permissao_especial(
            "restaurar_arquivoclinico",
            "Pode restaurar arquivos clínicos excluídos",
        )
        self.dentista.user_permissions.add(permissao)

        arquivo = self.arquivo_outro_paciente
        arquivo.status = ArquivoClinico.Status.EXCLUIDO
        arquivo.excluido_em = arquivo.criado_em
        arquivo.excluido_por = self.admin
        arquivo.save()

        with self.assertRaises(PermissionDenied):
            restaurar_arquivo_clinico(
                arquivo_id=arquivo.pk,
                usuario=self.dentista,
            )

        arquivo.refresh_from_db()
        self.assertEqual(
            arquivo.status,
            ArquivoClinico.Status.EXCLUIDO,
        )
        self.assertIsNotNone(arquivo.excluido_em)


    def test_evento_de_historico_nao_pode_ser_alterado_ou_excluido(self):
        evento = registrar_historico(
            arquivo=self.arquivo,
            usuario=self.admin,
            tipo_evento=HistoricoArquivoClinico.TipoEvento.VISUALIZACAO,
            descricao="Visualização registrada para teste.",
        )

        evento.descricao = "Tentativa de adulteração."

        with self.assertRaises(ValidationError):
            evento.save()

        with self.assertRaises(ValidationError):
            evento.delete()

        self.assertTrue(
            HistoricoArquivoClinico.objects.filter(
                pk=evento.pk,
                descricao="Visualização registrada para teste.",
            ).exists()
        )

    def conceder_permissao_especial_api(self, usuario, codename, nome):
        permissao = self.obter_permissao_especial(codename, nome)
        usuario.user_permissions.add(permissao)
        return permissao

    def test_api_consulta_historico_autorizado(self):
        self.conceder_permissao_especial_api(
            self.admin,
            "visualizar_historico_arquivoclinico",
            "Pode visualizar histórico de arquivos clínicos",
        )
        registrar_historico(
            arquivo=self.arquivo,
            usuario=self.admin,
            tipo_evento=HistoricoArquivoClinico.TipoEvento.VISUALIZACAO,
            descricao="Consulta de histórico pela API.",
        )
        self.autenticar(self.admin)

        response = self.client.get(
            reverse("arquivo-clinico-historico", args=[self.arquivo.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]["descricao"],
            "Consulta de histórico pela API.",
        )
        self.assertNotIn("storage_key", response.data[0])
        self.assertNotIn("checksum_sha256", response.data[0])

    def test_api_bloqueia_historico_sem_permissao(self):
        self.autenticar(self.admin)

        response = self.client.get(
            reverse("arquivo-clinico-historico", args=[self.arquivo.pk])
        )

        self.assertEqual(response.status_code, 403)

    def test_api_historico_disponivel_apos_exclusao(self):
        self.conceder_permissao_especial_api(
            self.admin,
            "excluir_arquivoclinico",
            "Pode excluir logicamente arquivos clínicos",
        )
        self.conceder_permissao_especial_api(
            self.admin,
            "visualizar_historico_arquivoclinico",
            "Pode visualizar histórico de arquivos clínicos",
        )

        self.autenticar(self.admin)
        excluir = self.client.post(
            reverse("arquivo-clinico-excluir", args=[self.arquivo.pk]),
            {"descricao": "Exclusão para consultar histórico."},
            format="json",
        )
        self.assertEqual(excluir.status_code, 200)

        historico = self.client.get(
            reverse("arquivo-clinico-historico", args=[self.arquivo.pk])
        )

        self.assertEqual(historico.status_code, 200)
        self.assertEqual(len(historico.data), 1)
        self.assertEqual(
            historico.data[0]["tipo_evento"],
            HistoricoArquivoClinico.TipoEvento.EXCLUSAO,
        )

    def test_ciclo_completo_arquivo_pela_api(self):
        self.conceder_permissao_especial_api(
            self.admin,
            "excluir_arquivoclinico",
            "Pode excluir logicamente arquivos clínicos",
        )
        self.conceder_permissao_especial_api(
            self.admin,
            "restaurar_arquivoclinico",
            "Pode restaurar arquivos clínicos excluídos",
        )
        self.conceder_permissao_especial_api(
            self.admin,
            "visualizar_historico_arquivoclinico",
            "Pode visualizar histórico de arquivos clínicos",
        )

        self.autenticar(self.admin)
        arquivo_id = self.arquivo.pk

        # 1. O arquivo começa na listagem ativa.
        ativos_antes = self.client.get(self.url)
        self.assertEqual(ativos_antes.status_code, 200)
        self.assertIn(
            arquivo_id,
            [item["id"] for item in ativos_antes.data],
        )

        # 2. Excluir pela API.
        exclusao = self.client.post(
            reverse("arquivo-clinico-excluir", args=[arquivo_id]),
            {"descricao": "Exclusão do ciclo integrado."},
            format="json",
        )
        self.assertEqual(exclusao.status_code, 200)

        self.arquivo.refresh_from_db()
        self.assertEqual(
            self.arquivo.status,
            ArquivoClinico.Status.EXCLUIDO,
        )
        self.assertIsNotNone(self.arquivo.excluido_em)

        # 3. O arquivo não deve aparecer na listagem ativa.
        ativos_depois = self.client.get(self.url)
        self.assertEqual(ativos_depois.status_code, 200)
        self.assertNotIn(
            arquivo_id,
            [item["id"] for item in ativos_depois.data],
        )

        # 4. O arquivo deve aparecer na lixeira.
        excluidos = self.client.get(
            reverse("arquivo-clinico-excluidos")
        )
        self.assertEqual(excluidos.status_code, 200)
        self.assertIn(
            arquivo_id,
            [item["id"] for item in excluidos.data],
        )

        # 5. Consultar o histórico da exclusão.
        historico_exclusao = self.client.get(
            reverse("arquivo-clinico-historico", args=[arquivo_id])
        )
        self.assertEqual(historico_exclusao.status_code, 200)
        self.assertIn(
            HistoricoArquivoClinico.TipoEvento.EXCLUSAO,
            [item["tipo_evento"] for item in historico_exclusao.data],
        )

        # 6. Restaurar pela API.
        restauracao = self.client.post(
            reverse("arquivo-clinico-restaurar", args=[arquivo_id]),
            {"descricao": "Restauração do ciclo integrado."},
            format="json",
        )
        self.assertEqual(restauracao.status_code, 200)

        self.arquivo.refresh_from_db()
        self.assertEqual(
            self.arquivo.status,
            ArquivoClinico.Status.ATIVO,
        )
        self.assertIsNone(self.arquivo.excluido_em)
        self.assertIsNone(self.arquivo.excluido_por_id)

        # 7. O arquivo deve voltar à listagem ativa.
        ativos_restaurados = self.client.get(self.url)
        self.assertEqual(ativos_restaurados.status_code, 200)
        self.assertIn(
            arquivo_id,
            [item["id"] for item in ativos_restaurados.data],
        )

        # 8. O arquivo deve desaparecer da lixeira.
        excluidos_depois = self.client.get(
            reverse("arquivo-clinico-excluidos")
        )
        self.assertEqual(excluidos_depois.status_code, 200)
        self.assertNotIn(
            arquivo_id,
            [item["id"] for item in excluidos_depois.data],
        )

        # 9. O histórico deve preservar os dois eventos.
        historico_final = self.client.get(
            reverse("arquivo-clinico-historico", args=[arquivo_id])
        )
        self.assertEqual(historico_final.status_code, 200)

        eventos = [
            item["tipo_evento"]
            for item in historico_final.data
        ]
        self.assertCountEqual(
            eventos,
            [
                HistoricoArquivoClinico.TipoEvento.EXCLUSAO,
                HistoricoArquivoClinico.TipoEvento.RESTAURACAO,
            ],
        )

    def test_api_exclui_arquivo_e_registra_auditoria(self):
        self.conceder_permissao_especial_api(
            self.admin,
            "excluir_arquivoclinico",
            "Pode excluir logicamente arquivos clínicos",
        )
        self.autenticar(self.admin)

        response = self.client.post(
            reverse("arquivo-clinico-excluir", args=[self.arquivo.pk]),
            {"descricao": "Exclusão via API."},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.arquivo.refresh_from_db()
        self.assertEqual(
            self.arquivo.status,
            ArquivoClinico.Status.EXCLUIDO,
        )
        self.assertIsNotNone(self.arquivo.excluido_em)
        self.assertTrue(
            HistoricoArquivoClinico.objects.filter(
                arquivo=self.arquivo,
                tipo_evento=HistoricoArquivoClinico.TipoEvento.EXCLUSAO,
                descricao="Exclusão via API.",
            ).exists()
        )

    def test_api_bloqueia_exclusao_sem_permissao(self):
        self.autenticar(self.admin)

        response = self.client.post(
            reverse("arquivo-clinico-excluir", args=[self.arquivo.pk]),
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.arquivo.refresh_from_db()
        self.assertEqual(
            self.arquivo.status,
            ArquivoClinico.Status.ATIVO,
        )

    def test_api_restauracao_autorizada(self):
        self.conceder_permissao_especial_api(
            self.admin,
            "excluir_arquivoclinico",
            "Pode excluir logicamente arquivos clínicos",
        )
        self.conceder_permissao_especial_api(
            self.admin,
            "restaurar_arquivoclinico",
            "Pode restaurar arquivos clínicos excluídos",
        )
        excluir_arquivo_clinico(
            arquivo_id=self.arquivo.pk,
            usuario=self.admin,
        )
        self.autenticar(self.admin)

        response = self.client.post(
            reverse("arquivo-clinico-restaurar", args=[self.arquivo.pk]),
            {"descricao": "Restauração via API."},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.arquivo.refresh_from_db()
        self.assertEqual(
            self.arquivo.status,
            ArquivoClinico.Status.ATIVO,
        )
        self.assertIsNone(self.arquivo.excluido_em)
        self.assertIsNone(self.arquivo.excluido_por_id)
        self.assertTrue(
            HistoricoArquivoClinico.objects.filter(
                arquivo=self.arquivo,
                tipo_evento=HistoricoArquivoClinico.TipoEvento.RESTAURACAO,
                descricao="Restauração via API.",
            ).exists()
        )

    def test_api_dentista_nao_exclui_arquivo_fora_do_escopo(self):
        self.conceder_permissao_especial_api(
            self.dentista,
            "excluir_arquivoclinico",
            "Pode excluir logicamente arquivos clínicos",
        )
        self.autenticar(self.dentista)

        response = self.client.post(
            reverse(
                "arquivo-clinico-excluir",
                args=[self.arquivo_outro_paciente.pk],
            ),
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 404)
        self.arquivo_outro_paciente.refresh_from_db()
        self.assertEqual(
            self.arquivo_outro_paciente.status,
            ArquivoClinico.Status.ATIVO,
        )

    def test_api_superusuario_sem_permissao_especial_e_bloqueado(self):
        self.autenticar(self.superadmin)

        response = self.client.post(
            reverse("arquivo-clinico-excluir", args=[self.arquivo.pk]),
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.arquivo.refresh_from_db()
        self.assertEqual(
            self.arquivo.status,
            ArquivoClinico.Status.ATIVO,
        )

    def preparar_arquivo_excluido(self, arquivo=None):
        arquivo = arquivo or self.arquivo

        self.conceder_permissao_especial_api(
            self.admin,
            "excluir_arquivoclinico",
            "Pode excluir logicamente arquivos clínicos",
        )
        excluir_arquivo_clinico(
            arquivo_id=arquivo.pk,
            usuario=self.admin,
        )
        return arquivo

    def test_api_lista_arquivos_excluidos_autorizado(self):
        self.conceder_permissao_especial_api(
            self.admin,
            "restaurar_arquivoclinico",
            "Pode restaurar arquivos clínicos excluídos",
        )
        self.preparar_arquivo_excluido()

        self.autenticar(self.admin)
        response = self.client.get(
            reverse("arquivo-clinico-excluidos")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["id"], self.arquivo.pk)
        self.assertEqual(
            response.data[0]["status"],
            ArquivoClinico.Status.EXCLUIDO,
        )
        self.assertNotIn("storage_key", response.data[0])
        self.assertNotIn("checksum_sha256", response.data[0])

    def test_api_lista_excluidos_bloqueada_sem_permissao(self):
        self.preparar_arquivo_excluido()
        self.autenticar(self.admin)

        response = self.client.get(
            reverse("arquivo-clinico-excluidos")
        )

        self.assertEqual(response.status_code, 403)

    def test_api_superusuario_sem_permissao_nao_lista_excluidos(self):
        self.preparar_arquivo_excluido()
        self.autenticar(self.superadmin)

        response = self.client.get(
            reverse("arquivo-clinico-excluidos")
        )

        self.assertEqual(response.status_code, 403)

    def test_api_dentista_lista_excluidos_dentro_do_escopo(self):
        self.conceder_permissao_especial_api(
            self.dentista,
            "excluir_arquivoclinico",
            "Pode excluir logicamente arquivos clínicos",
        )
        self.conceder_permissao_especial_api(
            self.dentista,
            "restaurar_arquivoclinico",
            "Pode restaurar arquivos clínicos excluídos",
        )

        excluir_arquivo_clinico(
            arquivo_id=self.arquivo.pk,
            usuario=self.dentista,
        )

        self.autenticar(self.dentista)
        response = self.client.get(
            reverse("arquivo-clinico-excluidos")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [item["id"] for item in response.data],
            [self.arquivo.pk],
        )

    def test_api_dentista_nao_lista_excluidos_fora_do_escopo(self):
        self.conceder_permissao_especial_api(
            self.admin,
            "excluir_arquivoclinico",
            "Pode excluir logicamente arquivos clínicos",
        )
        self.conceder_permissao_especial_api(
            self.dentista,
            "restaurar_arquivoclinico",
            "Pode restaurar arquivos clínicos excluídos",
        )

        excluir_arquivo_clinico(
            arquivo_id=self.arquivo_outro_paciente.pk,
            usuario=self.admin,
        )

        self.autenticar(self.dentista)
        response = self.client.get(
            reverse("arquivo-clinico-excluidos")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])

    def test_api_lista_excluidos_aplica_filtros(self):
        self.conceder_permissao_especial_api(
            self.admin,
            "restaurar_arquivoclinico",
            "Pode restaurar arquivos clínicos excluídos",
        )
        self.preparar_arquivo_excluido()

        self.autenticar(self.admin)

        url = reverse("arquivo-clinico-excluidos")
        response = self.client.get(
            url,
            {
                "prontuario": self.prontuario.pk,
                "categoria": ArquivoClinico.Categoria.FOTO_ANTES,
                "data_inicio": "2026-11-01",
                "data_fim": "2026-11-30",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)

        invalido = self.client.get(
            url,
            {"prontuario": "invalido"},
        )
        self.assertEqual(invalido.status_code, 400)

        periodo_invalido = self.client.get(
            url,
            {
                "data_inicio": "2026-11-30",
                "data_fim": "2026-11-01",
            },
        )
        self.assertEqual(periodo_invalido.status_code, 400)

    def test_api_nao_lista_arquivo_com_status_inconsistente(self):
        self.conceder_permissao_especial_api(
            self.admin,
            "restaurar_arquivoclinico",
            "Pode restaurar arquivos clínicos excluídos",
        )

        self.arquivo.status = ArquivoClinico.Status.EXCLUIDO
        self.arquivo.excluido_em = None
        self.arquivo.save(update_fields=["status", "excluido_em"])

        self.autenticar(self.admin)
        response = self.client.get(
            reverse("arquivo-clinico-excluidos")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])
