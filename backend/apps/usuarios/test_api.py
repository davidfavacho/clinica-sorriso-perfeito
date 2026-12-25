from rest_framework.test import APITestCase, APIClient

from apps.colaboradores.models import Colaborador
from apps.profissionais.models import Profissional

from .models import Usuario


class GerenciamentoUsuariosAPITests(APITestCase):

    def setUp(self):
        from django.contrib.auth.models import Permission

        self.admin = Usuario.objects.create_user(
            email="admin@clinica.com",
            password="SenhaSegura123!",
            first_name="Admin",
            last_name="Clínica",
            tipo="ADMIN",
        )

        self.recepcionista = Usuario.objects.create_user(
            email="recepcao@clinica.com",
            password="SenhaSegura123!",
            first_name="Maria",
            last_name="Recepção",
            tipo="RECEP",
        )

        self.colaborador = Colaborador.objects.create(
            nome_completo="Maria Recepcionista",
            cargo=Colaborador.Cargo.RECEPCIONISTA,
            departamento=Colaborador.Departamento.ATENDIMENTO,
            ativo=True,
        )

        self.dentista = Profissional.objects.create(
            nome_completo="Dentista de Teste",
            cro="CRO-TESTE-API-001",
            especialidade="CLINICO_GERAL",
            telefone="(91) 99999-0000",
            email="dentista.teste.api@clinica.com",
            ativo=True,
        )

        permissao_gerenciar = Permission.objects.get(
            content_type__app_label="usuarios",
            content_type__model="usuario",
            codename="gerenciar_usuarios",
        )
        self.admin.user_permissions.add(permissao_gerenciar)

        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)

    def test_administrador_pode_listar_usuarios(self):
        resposta = self.client.get("/api/usuarios/")
        self.assertEqual(resposta.status_code, 200)

    def test_usuario_comum_nao_pode_listar_usuarios(self):
        self.client.force_authenticate(user=self.recepcionista)
        resposta = self.client.get("/api/usuarios/")
        self.assertEqual(resposta.status_code, 403)

    def test_admin_sem_permissao_direta_nao_pode_listar_usuarios(self):
        admin_sem_permissao = Usuario.objects.create_user(
            email="admin.sem.permissao.crud@clinica.com",
            password="SenhaSegura123!",
            tipo="ADMIN",
        )
        self.client.force_authenticate(user=admin_sem_permissao)

        resposta = self.client.get("/api/usuarios/")

        self.assertEqual(resposta.status_code, 403)

    def test_usuario_inativo_com_permissao_nao_pode_listar_usuarios(self):
        usuario_inativo = Usuario.objects.create_user(
            email="admin.inativo@clinica.com",
            password="SenhaSegura123!",
            tipo="ADMIN",
            is_active=False,
        )
        permissao = self.admin.user_permissions.get(
            content_type__app_label="usuarios",
            content_type__model="usuario",
            codename="gerenciar_usuarios",
        )
        usuario_inativo.user_permissions.add(permissao)
        self.client.force_authenticate(user=usuario_inativo)

        resposta = self.client.get("/api/usuarios/")

        self.assertEqual(resposta.status_code, 403)

    def test_usuario_nao_autenticado_nao_pode_listar_usuarios(self):
        self.client.force_authenticate(user=None)
        resposta = self.client.get("/api/usuarios/")
        self.assertEqual(resposta.status_code, 403)

    def test_administrador_pode_criar_usuario(self):
        resposta = self.client.post(
            "/api/usuarios/",
            {
                "email": "novo@clinica.com",
                "first_name": "Novo",
                "last_name": "Colaborador",
                "tipo": "RECEP",
                "senha": "SenhaNova#2026",
                "colaborador_id": self.colaborador.pk,
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 201)

        usuario = Usuario.objects.get(email="novo@clinica.com")
        self.assertTrue(usuario.check_password("SenhaNova#2026"))
        self.assertFalse(usuario.is_staff)
        self.assertFalse(usuario.is_superuser)

        self.colaborador.refresh_from_db()
        self.assertEqual(self.colaborador.usuario_id, usuario.pk)

    def test_nao_pode_criar_usuario_com_privilegios_administrativos(self):
        resposta = self.client.post(
            "/api/usuarios/",
            {
                "email": "tentativa.superusuario@clinica.com",
                "first_name": "Tentativa",
                "last_name": "Superusuário",
                "tipo": "RECEP",
                "senha": "SenhaNova#2026",
                "colaborador_id": self.colaborador.pk,
                "is_superuser": True,
                "is_staff": True,
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 201, resposta.data)

        usuario = Usuario.objects.get(
            email="tentativa.superusuario@clinica.com"
        )

        self.assertFalse(usuario.is_superuser)
        self.assertFalse(usuario.is_staff)

    def test_nao_cria_conta_de_recepcionista_sem_vinculo(self):
        resposta = self.client.post(
            "/api/usuarios/",
            {
                "email": "sem.vinculo@clinica.com",
                "first_name": "Sem",
                "last_name": "Vínculo",
                "tipo": "RECEP",
                "senha": "SenhaNova#2026",
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertFalse(
            Usuario.objects.filter(email="sem.vinculo@clinica.com").exists()
        )

    def test_administrador_pode_criar_conta_de_dentista_com_vinculo(self):
        resposta = self.client.post(
            "/api/usuarios/",
            {
                "email": "novo.dentista@clinica.com",
                "first_name": "Novo",
                "last_name": "Dentista",
                "tipo": "DENTISTA",
                "senha": "SenhaNova#2026",
                "profissional_id": self.dentista.pk,
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 201, resposta.data)

        usuario = Usuario.objects.get(email="novo.dentista@clinica.com")
        self.dentista.refresh_from_db()
        self.assertEqual(self.dentista.usuario_id, usuario.pk)

    def test_falha_no_vinculo_nao_cria_conta(self):
        colaborador_inativo = Colaborador.objects.create(
            nome_completo="Colaborador Inativo",
            cargo=Colaborador.Cargo.RECEPCIONISTA,
            departamento=Colaborador.Departamento.ATENDIMENTO,
            ativo=False,
        )

        resposta = self.client.post(
            "/api/usuarios/",
            {
                "email": "vinculo.invalido@clinica.com",
                "first_name": "Vínculo",
                "last_name": "Inválido",
                "tipo": "RECEP",
                "senha": "SenhaNova#2026",
                "colaborador_id": colaborador_inativo.pk,
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertFalse(
            Usuario.objects.filter(email="vinculo.invalido@clinica.com").exists()
        )
        colaborador_inativo.refresh_from_db()
        self.assertIsNone(colaborador_inativo.usuario_id)

    def test_administrador_comum_nao_pode_criar_outro_admin(self):
        resposta = self.client.post(
            "/api/usuarios/",
            {
                "email": "outroadmin@clinica.com",
                "first_name": "Outro",
                "last_name": "Admin",
                "tipo": "ADMIN",
                "senha": "SenhaNova#2026",
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertFalse(
            Usuario.objects.filter(
                email="outroadmin@clinica.com"
            ).exists()
        )

    def test_administrador_pode_editar_usuario(self):
        resposta = self.client.patch(
            f"/api/usuarios/{self.recepcionista.id}/",
            {"telefone": "(91) 99999-9999"},
            format="json",
        )

        self.assertEqual(resposta.status_code, 200)

        self.recepcionista.refresh_from_db()
        self.assertEqual(
            self.recepcionista.telefone,
            "(91) 99999-9999",
        )

    def test_nao_pode_promover_usuario_com_campos_administrativos(self):
        resposta = self.client.patch(
            f"/api/usuarios/{self.recepcionista.pk}/",
            {
                "is_superuser": True,
                "is_staff": True,
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 200, resposta.data)

        self.recepcionista.refresh_from_db()

        self.assertFalse(self.recepcionista.is_superuser)
        self.assertFalse(self.recepcionista.is_staff)

    def test_administrador_pode_alterar_senha(self):
        resposta = self.client.patch(
            f"/api/usuarios/{self.recepcionista.id}/",
            {"senha": "OutraSenha#2026"},
            format="json",
        )

        self.assertEqual(resposta.status_code, 200)

        self.recepcionista.refresh_from_db()
        self.assertTrue(
            self.recepcionista.check_password("OutraSenha#2026")
        )

    def test_administrador_pode_desativar_usuario(self):
        resposta = self.client.patch(
            f"/api/usuarios/{self.recepcionista.id}/",
            {"is_active": False},
            format="json",
        )

        self.assertEqual(resposta.status_code, 200)

        self.recepcionista.refresh_from_db()
        self.assertFalse(self.recepcionista.is_active)


    def _criar_superusuario_para_teste(self):
        return Usuario.objects.create_superuser(
            email="superusuario.protegido@clinica.com",
            password="SenhaSuper123!",
            first_name="Super",
            last_name="Usuário",
            tipo="ADMIN",
        )

    def test_admin_comum_nao_pode_editar_dados_de_superusuario(self):
        superusuario = self._criar_superusuario_para_teste()

        resposta = self.client.patch(
            f"/api/usuarios/{superusuario.pk}/",
            {"first_name": "Alterado"},
            format="json",
        )

        self.assertEqual(resposta.status_code, 403)
        superusuario.refresh_from_db()
        self.assertEqual(superusuario.first_name, "Super")

    def test_admin_comum_nao_pode_alterar_senha_de_superusuario(self):
        superusuario = self._criar_superusuario_para_teste()

        resposta = self.client.patch(
            f"/api/usuarios/{superusuario.pk}/",
            {"senha": "NovaSenhaSuper123!"},
            format="json",
        )

        self.assertEqual(resposta.status_code, 403)
        superusuario.refresh_from_db()
        self.assertTrue(superusuario.check_password("SenhaSuper123!"))

    def test_admin_comum_nao_pode_desativar_superusuario(self):
        superusuario = self._criar_superusuario_para_teste()

        resposta = self.client.patch(
            f"/api/usuarios/{superusuario.pk}/",
            {"is_active": False},
            format="json",
        )

        self.assertEqual(resposta.status_code, 403)
        superusuario.refresh_from_db()
        self.assertTrue(superusuario.is_active)

    def test_admin_comum_nao_pode_desativar_a_propria_conta(self):
        resposta = self.client.patch(
            f"/api/usuarios/{self.admin.pk}/",
            {"is_active": False},
            format="json",
        )

        self.assertEqual(resposta.status_code, 403)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)


    def test_cadastros_disponiveis_retorna_apenas_dentistas_ativos_sem_vinculo(self):
        Profissional.objects.create(
            nome_completo="Dentista Inativo",
            cro="CRO-INATIVO-001",
            especialidade="CLINICO_GERAL",
            telefone="(91) 90000-0001",
            email="dentista.inativo@clinica.com",
            ativo=False,
        )

        usuario = Usuario.objects.create_user(
            email="dentista.vinculado@clinica.com",
            password="SenhaSegura123!",
            tipo=Usuario.TipoUsuario.DENTISTA,
        )
        Profissional.objects.create(
            nome_completo="Dentista Vinculado",
            cro="CRO-VINCULADO-001",
            especialidade="CLINICO_GERAL",
            telefone="(91) 90000-0002",
            email="dentista.vinculado@clinica.com",
            usuario=usuario,
        )

        resposta = self.client.get(
            "/api/usuarios/cadastros-disponiveis/?tipo=DENTISTA"
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual([item["id"] for item in resposta.data], [self.dentista.pk])
        self.assertEqual(
            set(resposta.data[0].keys()),
            {"id", "nome_completo", "email", "telefone",
             "especialidade", "especialidade_display"},
        )

    def test_cadastros_disponiveis_retorna_apenas_recepcionistas_ativos_sem_vinculo(self):
        Colaborador.objects.create(
            nome_completo="Recepcionista Inativa",
            cargo=Colaborador.Cargo.RECEPCIONISTA,
            departamento=Colaborador.Departamento.ATENDIMENTO,
            ativo=False,
        )
        Colaborador.objects.create(
            nome_completo="Recepcionista Vinculada",
            cargo=Colaborador.Cargo.RECEPCIONISTA,
            departamento=Colaborador.Departamento.ATENDIMENTO,
            usuario=self.recepcionista,
            ativo=True,
        )
        Colaborador.objects.create(
            nome_completo="Auxiliar não recepcionista",
            cargo=Colaborador.Cargo.ASB,
            departamento=Colaborador.Departamento.CLINICO,
            ativo=True,
        )

        resposta = self.client.get(
            "/api/usuarios/cadastros-disponiveis/?tipo=RECEP"
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual([item["id"] for item in resposta.data], [self.colaborador.pk])
        self.assertEqual(
            set(resposta.data[0].keys()),
            {"id", "nome_completo", "email", "telefone", "cargo", "cargo_display"},
        )

    def test_cadastros_disponiveis_retorna_os_seis_cargos_de_auxiliar(self):
        cargos = [
            Colaborador.Cargo.ASB,
            Colaborador.Cargo.TSB,
            Colaborador.Cargo.AUXILIAR_ADMIN,
            Colaborador.Cargo.GERENTE,
            Colaborador.Cargo.FINANCEIRO,
            Colaborador.Cargo.SERVICOS_GERAIS,
        ]
        ids_criados = []

        for indice, cargo in enumerate(cargos, start=1):
            colaborador = Colaborador.objects.create(
                nome_completo=f"Colaborador Auxiliar {indice}",
                cargo=cargo,
                departamento=Colaborador.Departamento.ADMINISTRATIVO,
                ativo=True,
            )
            ids_criados.append(colaborador.pk)

        Colaborador.objects.create(
            nome_completo="Auxiliar Inativo",
            cargo=Colaborador.Cargo.ASB,
            departamento=Colaborador.Departamento.CLINICO,
            ativo=False,
        )

        resposta = self.client.get(
            "/api/usuarios/cadastros-disponiveis/?tipo=AUXILIAR"
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            {item["id"] for item in resposta.data},
            set(ids_criados),
        )
        self.assertEqual(len(resposta.data), 6)
        self.assertNotIn(
            self.colaborador.pk,
            {item["id"] for item in resposta.data},
        )

    def test_cadastros_disponiveis_rejeita_tipo_ausente_ou_invalido(self):
        resposta_invalida = self.client.get(
            "/api/usuarios/cadastros-disponiveis/?tipo=INVALIDO"
        )
        resposta_ausente = self.client.get(
            "/api/usuarios/cadastros-disponiveis/"
        )

        self.assertEqual(resposta_invalida.status_code, 400)
        self.assertEqual(resposta_ausente.status_code, 400)

    def test_cadastros_disponiveis_exige_usuario_autorizado(self):
        self.client.force_authenticate(user=self.recepcionista)
        resposta_usuario_comum = self.client.get(
            "/api/usuarios/cadastros-disponiveis/?tipo=RECEP"
        )

        self.client.force_authenticate(user=None)
        resposta_anonima = self.client.get(
            "/api/usuarios/cadastros-disponiveis/?tipo=RECEP"
        )

        self.assertEqual(resposta_usuario_comum.status_code, 403)
        self.assertEqual(resposta_anonima.status_code, 403)


    def test_edicao_comum_preserva_conta_antiga_sem_vinculo(self):
        resposta = self.client.patch(
            f"/api/usuarios/{self.recepcionista.pk}/",
            {"telefone": "(91) 98888-1111"},
            format="json",
        )

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(resposta.data["vinculo"], [])

        self.recepcionista.refresh_from_db()
        self.assertFalse(
            Colaborador.objects.filter(usuario=self.recepcionista).exists()
        )
        self.assertFalse(
            Profissional.objects.filter(usuario=self.recepcionista).exists()
        )

    def test_pode_trocar_vinculo_de_recepcionista(self):
        self.colaborador.usuario = self.recepcionista
        self.colaborador.save(update_fields=["usuario", "atualizado_em"])

        novo_colaborador = Colaborador.objects.create(
            nome_completo="Nova Recepcionista",
            cargo=Colaborador.Cargo.RECEPCIONISTA,
            departamento=Colaborador.Departamento.ATENDIMENTO,
            ativo=True,
        )

        resposta = self.client.patch(
            f"/api/usuarios/{self.recepcionista.pk}/",
            {"colaborador_id": novo_colaborador.pk},
            format="json",
        )

        self.assertEqual(resposta.status_code, 200, resposta.data)

        self.colaborador.refresh_from_db()
        novo_colaborador.refresh_from_db()

        self.assertIsNone(self.colaborador.usuario_id)
        self.assertEqual(novo_colaborador.usuario_id, self.recepcionista.pk)
        self.assertEqual(
            resposta.data["vinculo"],
            [{
                "tipo": "COLABORADOR",
                "id": novo_colaborador.pk,
                "nome": "Nova Recepcionista",
                "cargo": "RECEPCIONISTA",
                "cargo_display": "Recepcionista",
            }],
        )

    def test_troca_para_colaborador_inativo_preserva_vinculo_anterior(self):
        self.colaborador.usuario = self.recepcionista
        self.colaborador.save(update_fields=["usuario", "atualizado_em"])

        colaborador_inativo = Colaborador.objects.create(
            nome_completo="Recepcionista Inativa",
            cargo=Colaborador.Cargo.RECEPCIONISTA,
            departamento=Colaborador.Departamento.ATENDIMENTO,
            ativo=False,
        )

        resposta = self.client.patch(
            f"/api/usuarios/{self.recepcionista.pk}/",
            {"colaborador_id": colaborador_inativo.pk},
            format="json",
        )

        self.assertEqual(resposta.status_code, 400)

        self.recepcionista.refresh_from_db()
        self.colaborador.refresh_from_db()
        colaborador_inativo.refresh_from_db()

        self.assertEqual(self.recepcionista.tipo, Usuario.TipoUsuario.RECEPCIONISTA)
        self.assertEqual(self.colaborador.usuario_id, self.recepcionista.pk)
        self.assertIsNone(colaborador_inativo.usuario_id)

    def test_mudar_para_dentista_exige_novo_vinculo(self):
        self.colaborador.usuario = self.recepcionista
        self.colaborador.save(update_fields=["usuario", "atualizado_em"])

        resposta = self.client.patch(
            f"/api/usuarios/{self.recepcionista.pk}/",
            {"tipo": Usuario.TipoUsuario.DENTISTA},
            format="json",
        )

        self.assertEqual(resposta.status_code, 400)

        self.recepcionista.refresh_from_db()
        self.colaborador.refresh_from_db()

        self.assertEqual(self.recepcionista.tipo, Usuario.TipoUsuario.RECEPCIONISTA)
        self.assertEqual(self.colaborador.usuario_id, self.recepcionista.pk)
        self.assertIsNone(self.dentista.usuario_id)

    def test_pode_mudar_de_recepcionista_para_dentista_com_vinculo(self):
        self.colaborador.usuario = self.recepcionista
        self.colaborador.save(update_fields=["usuario", "atualizado_em"])

        resposta = self.client.patch(
            f"/api/usuarios/{self.recepcionista.pk}/",
            {
                "tipo": Usuario.TipoUsuario.DENTISTA,
                "profissional_id": self.dentista.pk,
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 200, resposta.data)

        self.recepcionista.refresh_from_db()
        self.colaborador.refresh_from_db()
        self.dentista.refresh_from_db()

        self.assertEqual(self.recepcionista.tipo, Usuario.TipoUsuario.DENTISTA)
        self.assertIsNone(self.colaborador.usuario_id)
        self.assertEqual(self.dentista.usuario_id, self.recepcionista.pk)

    def test_superusuario_pode_mudar_conta_para_admin_e_liberar_vinculo(self):
        self.colaborador.usuario = self.recepcionista
        self.colaborador.save(update_fields=["usuario", "atualizado_em"])

        superusuario = Usuario.objects.create_user(
            email="superusuario.troca@clinica.com",
            password="SenhaSegura123!",
            first_name="Super",
            last_name="Usuário",
            tipo=Usuario.TipoUsuario.ADMINISTRADOR,
        )
        superusuario.is_superuser = True
        superusuario.save(update_fields=["is_superuser"])

        self.client.force_authenticate(user=superusuario)

        resposta = self.client.patch(
            f"/api/usuarios/{self.recepcionista.pk}/",
            {"tipo": Usuario.TipoUsuario.ADMINISTRADOR},
            format="json",
        )

        self.assertEqual(resposta.status_code, 200, resposta.data)

        self.recepcionista.refresh_from_db()
        self.colaborador.refresh_from_db()

        self.assertEqual(
            self.recepcionista.tipo,
            Usuario.TipoUsuario.ADMINISTRADOR,
        )
        self.assertIsNone(self.colaborador.usuario_id)
        self.assertEqual(resposta.data["vinculo"], [])


class PermissoesIndividuaisAPITests(APITestCase):

    def setUp(self):
        from django.contrib.auth.models import Permission

        self.admin = Usuario.objects.create_user(
            email="gestor.permissoes@clinica.com",
            password="SenhaSegura123!",
            first_name="Gestor",
            tipo="ADMIN",
        )

        self.admin_sem_permissao = Usuario.objects.create_user(
            email="admin.sem.permissao@clinica.com",
            password="SenhaSegura123!",
            tipo="ADMIN",
        )

        self.recepcionista = Usuario.objects.create_user(
            email="recepcao.permissoes@clinica.com",
            password="SenhaSegura123!",
            tipo="RECEP",
        )

        self.alvo = Usuario.objects.create_user(
            email="alvo.permissoes@clinica.com",
            password="SenhaSegura123!",
            tipo="AUXILIAR",
        )

        self.superusuario = Usuario.objects.create_superuser(
            email="super.permissoes@clinica.com",
            password="SenhaSegura123!",
        )

        self.permissao_gerenciar = Permission.objects.get(
            content_type__app_label="usuarios",
            content_type__model="usuario",
            codename="gerenciar_usuarios",
        )

        self.permissao_paciente = Permission.objects.get(
            content_type__app_label="pacientes",
            content_type__model="paciente",
            codename="view_paciente",
        )

        self.permissao_exclusao = Permission.objects.get(
            content_type__app_label="pacientes",
            content_type__model="paciente",
            codename="delete_paciente",
        )

        self.admin.user_permissions.add(
            self.permissao_gerenciar
        )

        self.client.force_authenticate(user=self.admin)

    def test_gestor_pode_consultar_catalogo(self):
        resposta = self.client.get(
            "/api/usuarios/permissoes/catalogo/"
        )

        self.assertEqual(resposta.status_code, 200)

        codenames = {
            item["codename"]
            for item in resposta.data
        }

        self.assertIn("view_paciente", codenames)
        self.assertIn("gerenciar_usuarios", codenames)
        self.assertNotIn("delete_paciente", codenames)

    def test_catalogo_identifica_permissao_especial(self):
        resposta = self.client.get(
            "/api/usuarios/permissoes/catalogo/"
        )

        especial = next(
            item for item in resposta.data
            if item["codename"] == "gerenciar_usuarios"
        )

        self.assertTrue(especial["especial"])
        self.assertFalse(especial["concedivel"])

    def test_gestor_pode_consultar_permissoes_do_usuario(self):
        resposta = self.client.get(
            f"/api/usuarios/{self.alvo.pk}/permissoes/"
        )

        self.assertEqual(resposta.status_code, 200)

        paciente = next(
            item for item in resposta.data
            if item["codename"] == "view_paciente"
        )

        self.assertFalse(paciente["concedida"])

    def test_gestor_pode_conceder_permissao(self):
        resposta = self.client.post(
            f"/api/usuarios/{self.alvo.pk}/permissoes/",
            {
                "permission_id": self.permissao_paciente.pk,
                "acao": "conceder",
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertTrue(resposta.data["concedida"])
        self.assertTrue(resposta.data["alterada"])

        self.alvo.refresh_from_db()

        self.assertTrue(
            self.alvo.user_permissions.filter(
                pk=self.permissao_paciente.pk
            ).exists()
        )

    def test_gestor_pode_revogar_permissao(self):
        self.alvo.user_permissions.add(
            self.permissao_paciente
        )

        resposta = self.client.post(
            f"/api/usuarios/{self.alvo.pk}/permissoes/",
            {
                "permission_id": self.permissao_paciente.pk,
                "acao": "revogar",
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertFalse(resposta.data["concedida"])
        self.assertTrue(resposta.data["alterada"])

    def test_operacao_repetida_nao_duplica_historico(self):
        url = f"/api/usuarios/{self.alvo.pk}/permissoes/"
        dados = {
            "permission_id": self.permissao_paciente.pk,
            "acao": "conceder",
        }

        primeira = self.client.post(
            url, dados, format="json"
        )
        segunda = self.client.post(
            url, dados, format="json"
        )

        self.assertEqual(primeira.status_code, 200)
        self.assertEqual(segunda.status_code, 200)
        self.assertTrue(primeira.data["alterada"])
        self.assertFalse(segunda.data["alterada"])

        self.assertEqual(
            self.alvo.historico_permissoes_recebidas.count(),
            1,
        )

    def test_gestor_pode_consultar_historico(self):
        self.client.post(
            f"/api/usuarios/{self.alvo.pk}/permissoes/",
            {
                "permission_id": self.permissao_paciente.pk,
                "acao": "conceder",
            },
            format="json",
        )

        resposta = self.client.get(
            f"/api/usuarios/{self.alvo.pk}/historico-permissoes/"
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(len(resposta.data), 1)
        self.assertEqual(
            resposta.data[0]["permissao"]["codename"],
            "view_paciente",
        )

    def test_admin_pode_conceder_permissoes_comuns_clinicas_pela_api(self):
        from django.contrib.auth.models import Permission

        permissoes = [
            ("prontuarios", "prontuario", "view_prontuario"),
            ("odontograma", "odontograma", "view_odontograma"),
        ]

        for app, modelo, codename in permissoes:
            with self.subTest(permissao=codename):
                permissao = Permission.objects.get(
                    content_type__app_label=app,
                    content_type__model=modelo,
                    codename=codename,
                )

                resposta = self.client.post(
                    f"/api/usuarios/{self.alvo.pk}/permissoes/",
                    {
                        "permission_id": permissao.pk,
                        "acao": "conceder",
                    },
                    format="json",
                )

                self.assertEqual(resposta.status_code, 200, resposta.data)
                self.assertTrue(
                    self.alvo.user_permissions.filter(pk=permissao.pk).exists()
                )

    def test_admin_pode_revogar_permissoes_comuns_clinicas_pela_api(self):
        from django.contrib.auth.models import Permission

        permissoes = [
            ("prontuarios", "prontuario", "view_prontuario"),
            ("odontograma", "odontograma", "view_odontograma"),
        ]

        for app, modelo, codename in permissoes:
            with self.subTest(permissao=codename):
                permissao = Permission.objects.get(
                    content_type__app_label=app,
                    content_type__model=modelo,
                    codename=codename,
                )
                self.alvo.user_permissions.add(permissao)

                resposta = self.client.post(
                    f"/api/usuarios/{self.alvo.pk}/permissoes/",
                    {
                        "permission_id": permissao.pk,
                        "acao": "revogar",
                    },
                    format="json",
                )

                self.assertEqual(resposta.status_code, 200, resposta.data)
                self.assertFalse(
                    self.alvo.user_permissions.filter(pk=permissao.pk).exists()
                )

    def test_admin_nao_pode_conceder_ou_revogar_documentacao_clinica_pela_api(self):
        from django.contrib.auth.models import Permission

        permissao = Permission.objects.get(
            content_type__app_label="documentacao_clinica",
            content_type__model="arquivoclinico",
            codename="view_arquivoclinico",
        )

        resposta_conceder = self.client.post(
            f"/api/usuarios/{self.alvo.pk}/permissoes/",
            {
                "permission_id": permissao.pk,
                "acao": "conceder",
            },
            format="json",
        )

        self.assertEqual(resposta_conceder.status_code, 403)
        self.assertFalse(
            self.alvo.user_permissions.filter(pk=permissao.pk).exists()
        )

        self.alvo.user_permissions.add(permissao)

        resposta_revogar = self.client.post(
            f"/api/usuarios/{self.alvo.pk}/permissoes/",
            {
                "permission_id": permissao.pk,
                "acao": "revogar",
            },
            format="json",
        )

        self.assertEqual(resposta_revogar.status_code, 403)
        self.assertTrue(
            self.alvo.user_permissions.filter(pk=permissao.pk).exists()
        )

    def test_catalogo_marca_permissoes_clinicas_como_concediveis_segundo_regra(self):
        resposta = self.client.get(
            "/api/usuarios/permissoes/catalogo/"
        )

        self.assertEqual(resposta.status_code, 200)

        itens = {
            (item["app_label"], item["codename"]): item
            for item in resposta.data
        }

        comuns_liberadas = [
            item for item in resposta.data
            if item["app_label"] in {"prontuarios", "odontograma"}
            and not item["especial"]
        ]
        documentacao = [
            item for item in resposta.data
            if item["app_label"] == "documentacao_clinica"
        ]

        self.assertTrue(comuns_liberadas)
        self.assertTrue(all(item["concedivel"] for item in comuns_liberadas))
        self.assertTrue(documentacao)
        self.assertTrue(all(not item["concedivel"] for item in documentacao))

    def test_superusuario_pode_conceder_permissoes_clinicas_pela_api(self):
        self.client.force_authenticate(user=self.superusuario)

        resposta = self.client.get(
            "/api/usuarios/permissoes/catalogo/"
        )

        self.assertEqual(resposta.status_code, 200)

        clinicas = [
            item for item in resposta.data
            if item["app_label"] in {"prontuarios", "odontograma", "documentacao_clinica"}
        ]

        self.assertTrue(clinicas)
        self.assertTrue(
            all(item["concedivel"] for item in clinicas)
        )

    def test_catalogo_permissoes_especiais_documentacao_clinica(self):
        codenames = (
            "visualizar_historico_arquivoclinico",
            "excluir_arquivoclinico",
            "restaurar_arquivoclinico",
        )

        resposta = self.client.get(
            "/api/usuarios/permissoes/catalogo/"
        )

        self.assertEqual(resposta.status_code, 200)

        itens = {
            item["codename"]: item
            for item in resposta.data
        }

        for codename in codenames:
            with self.subTest(permissao=codename):
                self.assertIn(codename, itens)
                self.assertTrue(itens[codename]["especial"])
                self.assertFalse(itens[codename]["concedivel"])

        self.client.force_authenticate(user=self.superusuario)

        resposta = self.client.get(
            "/api/usuarios/permissoes/catalogo/"
        )

        self.assertEqual(resposta.status_code, 200)

        itens = {
            item["codename"]: item
            for item in resposta.data
        }

        for codename in codenames:
            with self.subTest(superusuario=True, permissao=codename):
                self.assertTrue(itens[codename]["especial"])
                self.assertTrue(itens[codename]["concedivel"])

    def test_admin_nao_pode_conceder_ou_revogar_permissoes_especiais_clinicas(self):
        from django.contrib.auth.models import Permission

        codenames = (
            "visualizar_historico_arquivoclinico",
            "excluir_arquivoclinico",
            "restaurar_arquivoclinico",
        )

        for codename in codenames:
            with self.subTest(permissao=codename):
                permissao = Permission.objects.get(
                    content_type__app_label="documentacao_clinica",
                    content_type__model="arquivoclinico",
                    codename=codename,
                )

                resposta_conceder = self.client.post(
                    f"/api/usuarios/{self.alvo.pk}/permissoes/",
                    {
                        "permission_id": permissao.pk,
                        "acao": "conceder",
                    },
                    format="json",
                )

                self.assertEqual(resposta_conceder.status_code, 403)
                self.assertFalse(
                    self.alvo.user_permissions.filter(
                        pk=permissao.pk
                    ).exists()
                )

                self.alvo.user_permissions.add(permissao)

                resposta_revogar = self.client.post(
                    f"/api/usuarios/{self.alvo.pk}/permissoes/",
                    {
                        "permission_id": permissao.pk,
                        "acao": "revogar",
                    },
                    format="json",
                )

                self.assertEqual(resposta_revogar.status_code, 403)
                self.assertTrue(
                    self.alvo.user_permissions.filter(
                        pk=permissao.pk
                    ).exists()
                )

    def test_superusuario_pode_conceder_e_revogar_permissoes_especiais_clinicas(self):
        from django.contrib.auth.models import Permission

        codenames = (
            "visualizar_historico_arquivoclinico",
            "excluir_arquivoclinico",
            "restaurar_arquivoclinico",
        )

        self.client.force_authenticate(user=self.superusuario)

        for codename in codenames:
            with self.subTest(permissao=codename):
                permissao = Permission.objects.get(
                    content_type__app_label="documentacao_clinica",
                    content_type__model="arquivoclinico",
                    codename=codename,
                )

                resposta_conceder = self.client.post(
                    f"/api/usuarios/{self.alvo.pk}/permissoes/",
                    {
                        "permission_id": permissao.pk,
                        "acao": "conceder",
                    },
                    format="json",
                )

                self.assertEqual(
                    resposta_conceder.status_code,
                    200,
                    resposta_conceder.data,
                )
                self.assertTrue(resposta_conceder.data["concedida"])
                self.assertTrue(resposta_conceder.data["alterada"])

                self.alvo.refresh_from_db()
                self.assertTrue(
                    self.alvo.user_permissions.filter(
                        pk=permissao.pk
                    ).exists()
                )

                resposta_revogar = self.client.post(
                    f"/api/usuarios/{self.alvo.pk}/permissoes/",
                    {
                        "permission_id": permissao.pk,
                        "acao": "revogar",
                    },
                    format="json",
                )

                self.assertEqual(
                    resposta_revogar.status_code,
                    200,
                    resposta_revogar.data,
                )
                self.assertFalse(resposta_revogar.data["concedida"])
                self.assertTrue(resposta_revogar.data["alterada"])

                self.alvo.refresh_from_db()
                self.assertFalse(
                    self.alvo.user_permissions.filter(
                        pk=permissao.pk
                    ).exists()
                )

                historico = self.alvo.historico_permissoes_recebidas.filter(
                    permissao=permissao
                )

                self.assertEqual(historico.count(), 2)
                self.assertEqual(
                    list(
                        historico.order_by("id").values_list(
                            "permissao_anterior",
                            "permissao_nova",
                        )
                    ),
                    [(False, True), (True, False)],
                )

    def test_catalogo_permissoes_site_institucional_sao_concediveis(self):
        codenames = (
            "view_conteudoinstitucional",
            "add_conteudoinstitucional",
            "change_conteudoinstitucional",
            "view_historicoconteudoinstitucional",
            "publicar_conteudo",
            "arquivar_conteudo",
        )

        resposta = self.client.get(
            "/api/usuarios/permissoes/catalogo/"
        )

        self.assertEqual(resposta.status_code, 200)

        itens = {
            item["codename"]: item
            for item in resposta.data
            if item["app_label"] == "site_institucional"
        }

        for codename in codenames:
            with self.subTest(permissao=codename):
                self.assertIn(codename, itens)
                self.assertFalse(itens[codename]["especial"])
                self.assertTrue(itens[codename]["concedivel"])

    def test_gestor_pode_conceder_e_revogar_permissoes_do_site(self):
        from django.contrib.auth.models import Permission

        permissoes = (
            "view_conteudoinstitucional",
            "add_conteudoinstitucional",
            "change_conteudoinstitucional",
            "view_historicoconteudoinstitucional",
            "publicar_conteudo",
            "arquivar_conteudo",
        )

        for codename in permissoes:
            with self.subTest(permissao=codename):
                permissao = Permission.objects.get(
                    content_type__app_label="site_institucional",
                    codename=codename,
                )

                resposta_conceder = self.client.post(
                    f"/api/usuarios/{self.alvo.pk}/permissoes/",
                    {
                        "permission_id": permissao.pk,
                        "acao": "conceder",
                    },
                    format="json",
                )

                self.assertEqual(
                    resposta_conceder.status_code,
                    200,
                    resposta_conceder.data,
                )
                self.assertTrue(resposta_conceder.data["concedida"])
                self.assertTrue(resposta_conceder.data["alterada"])
                self.assertTrue(
                    self.alvo.user_permissions.filter(
                        pk=permissao.pk
                    ).exists()
                )

                resposta_revogar = self.client.post(
                    f"/api/usuarios/{self.alvo.pk}/permissoes/",
                    {
                        "permission_id": permissao.pk,
                        "acao": "revogar",
                    },
                    format="json",
                )

                self.assertEqual(
                    resposta_revogar.status_code,
                    200,
                    resposta_revogar.data,
                )
                self.assertFalse(resposta_revogar.data["concedida"])
                self.assertTrue(resposta_revogar.data["alterada"])
                self.assertFalse(
                    self.alvo.user_permissions.filter(
                        pk=permissao.pk
                    ).exists()
                )

                historico = self.alvo.historico_permissoes_recebidas.filter(
                    permissao=permissao
                )
                self.assertEqual(historico.count(), 2)

    def test_admin_sem_permissao_nao_acessa_catalogo(self):
        self.client.force_authenticate(
            user=self.admin_sem_permissao
        )

        resposta = self.client.get(
            "/api/usuarios/permissoes/catalogo/"
        )

        self.assertEqual(resposta.status_code, 403)

    def test_recepcionista_nao_acessa_permissoes(self):
        self.client.force_authenticate(
            user=self.recepcionista
        )

        resposta = self.client.get(
            f"/api/usuarios/{self.alvo.pk}/permissoes/"
        )

        self.assertEqual(resposta.status_code, 403)

    def test_usuario_anonimo_nao_acessa_catalogo(self):
        self.client.force_authenticate(user=None)

        resposta = self.client.get(
            "/api/usuarios/permissoes/catalogo/"
        )

        self.assertEqual(resposta.status_code, 403)

    def test_admin_nao_pode_conceder_gerenciar_usuarios(self):
        resposta = self.client.post(
            f"/api/usuarios/{self.alvo.pk}/permissoes/",
            {
                "permission_id": self.permissao_gerenciar.pk,
                "acao": "conceder",
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 403)

        self.assertFalse(
            self.alvo.user_permissions.filter(
                pk=self.permissao_gerenciar.pk
            ).exists()
        )

    def test_superusuario_pode_conceder_gerenciar_usuarios(self):
        self.client.force_authenticate(
            user=self.superusuario
        )

        resposta = self.client.post(
            f"/api/usuarios/{self.alvo.pk}/permissoes/",
            {
                "permission_id": self.permissao_gerenciar.pk,
                "acao": "conceder",
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertTrue(resposta.data["concedida"])

    def test_admin_nao_pode_alterar_permissoes_de_superusuario(self):
        resposta = self.client.get(
            f"/api/usuarios/{self.superusuario.pk}/permissoes/"
        )

        self.assertEqual(resposta.status_code, 403)

    def test_permissao_fora_do_catalogo_e_rejeitada(self):
        resposta = self.client.post(
            f"/api/usuarios/{self.alvo.pk}/permissoes/",
            {
                "permission_id": self.permissao_exclusao.pk,
                "acao": "conceder",
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 403)

    def test_permissao_inexistente_retorna_400(self):
        resposta = self.client.post(
            f"/api/usuarios/{self.alvo.pk}/permissoes/",
            {
                "permission_id": 999999,
                "acao": "conceder",
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 400)

    def test_usuario_inexistente_retorna_404(self):
        resposta = self.client.get(
            "/api/usuarios/999999/permissoes/"
        )

        self.assertEqual(resposta.status_code, 404)

    def test_acao_invalida_retorna_400(self):
        resposta = self.client.post(
            f"/api/usuarios/{self.alvo.pk}/permissoes/",
            {
                "permission_id": self.permissao_paciente.pk,
                "acao": "excluir",
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 400)
