from django.test import TestCase

from apps.colaboradores.models import Colaborador
from apps.profissionais.models import Profissional

from .models import Usuario
from .vinculos import (
    VinculoInvalido,
    vincular_colaborador,
    vincular_dentista,
)


class ServicoVinculosTests(TestCase):

    def criar_usuario(self, email, tipo):
        return Usuario.objects.create_user(
            email=email,
            password="SenhaSegura123!",
            first_name="Pessoa",
            last_name="Teste",
            tipo=tipo,
        )

    def criar_dentista(self, nome="Dentista Teste", usuario=None, ativo=True):
        return Profissional.objects.create(
            usuario=usuario,
            nome_completo=nome,
            cro=f"CRO-{nome}",
            telefone="(91) 99999-0000",
            email=f"{nome.lower().replace(' ', '.')}@clinica.com",
            ativo=ativo,
        )

    def criar_colaborador(
        self,
        nome="Colaborador Teste",
        cargo=Colaborador.Cargo.ASB,
        usuario=None,
        ativo=True,
    ):
        return Colaborador.objects.create(
            usuario=usuario,
            nome_completo=nome,
            cargo=cargo,
            departamento=Colaborador.Departamento.CLINICO,
            ativo=ativo,
        )

    # =====================================================
    # VÍNCULOS DE DENTISTAS
    # =====================================================

    def test_vincular_dentista_com_conta_compativel(self):
        usuario = self.criar_usuario(
            "dentista@clinica.com",
            Usuario.TipoUsuario.DENTISTA,
        )
        dentista = self.criar_dentista()

        resultado = vincular_dentista(
            usuario_id=usuario.pk,
            profissional_id=dentista.pk,
        )

        dentista.refresh_from_db()

        self.assertTrue(resultado)
        self.assertEqual(dentista.usuario_id, usuario.pk)

    def test_repetir_vinculo_do_mesmo_dentista_nao_duplica(self):
        usuario = self.criar_usuario(
            "dentista.repetido@clinica.com",
            Usuario.TipoUsuario.DENTISTA,
        )
        dentista = self.criar_dentista()

        primeira = vincular_dentista(
            usuario_id=usuario.pk,
            profissional_id=dentista.pk,
        )
        segunda = vincular_dentista(
            usuario_id=usuario.pk,
            profissional_id=dentista.pk,
        )

        self.assertTrue(primeira)
        self.assertFalse(segunda)

    def test_nao_vincular_dentista_a_conta_de_outro_tipo(self):
        usuario = self.criar_usuario(
            "recepcao.dentista@clinica.com",
            Usuario.TipoUsuario.RECEPCIONISTA,
        )
        dentista = self.criar_dentista()

        with self.assertRaises(VinculoInvalido):
            vincular_dentista(
                usuario_id=usuario.pk,
                profissional_id=dentista.pk,
            )

    def test_nao_vincular_dentista_inativo(self):
        usuario = self.criar_usuario(
            "dentista.inativo@clinica.com",
            Usuario.TipoUsuario.DENTISTA,
        )
        dentista = self.criar_dentista(ativo=False)

        with self.assertRaises(VinculoInvalido):
            vincular_dentista(
                usuario_id=usuario.pk,
                profissional_id=dentista.pk,
            )

    def test_nao_vincular_dentista_ja_associado_a_outra_conta(self):
        outra_conta = self.criar_usuario(
            "dentista.existente@clinica.com",
            Usuario.TipoUsuario.DENTISTA,
        )
        nova_conta = self.criar_usuario(
            "dentista.nova@clinica.com",
            Usuario.TipoUsuario.DENTISTA,
        )
        dentista = self.criar_dentista(usuario=outra_conta)

        with self.assertRaises(VinculoInvalido):
            vincular_dentista(
                usuario_id=nova_conta.pk,
                profissional_id=dentista.pk,
            )

    def test_nao_vincular_conta_a_dois_dentistas(self):
        usuario = self.criar_usuario(
            "dentista.duplo@clinica.com",
            Usuario.TipoUsuario.DENTISTA,
        )
        primeiro = self.criar_dentista(nome="Dentista Primeiro")
        segundo = self.criar_dentista(nome="Dentista Segundo")

        vincular_dentista(
            usuario_id=usuario.pk,
            profissional_id=primeiro.pk,
        )

        with self.assertRaises(VinculoInvalido):
            vincular_dentista(
                usuario_id=usuario.pk,
                profissional_id=segundo.pk,
            )

    # =====================================================
    # VÍNCULOS DE COLABORADORES
    # =====================================================

    def test_vincular_recepcionista_a_cargo_recepcionista(self):
        usuario = self.criar_usuario(
            "recepcionista@clinica.com",
            Usuario.TipoUsuario.RECEPCIONISTA,
        )
        colaborador = self.criar_colaborador(
            cargo=Colaborador.Cargo.RECEPCIONISTA,
        )

        resultado = vincular_colaborador(
            usuario_id=usuario.pk,
            colaborador_id=colaborador.pk,
        )

        colaborador.refresh_from_db()

        self.assertTrue(resultado)
        self.assertEqual(colaborador.usuario_id, usuario.pk)

    def test_vincular_auxiliar_a_outro_cargo(self):
        usuario = self.criar_usuario(
            "auxiliar@clinica.com",
            Usuario.TipoUsuario.AUXILIAR,
        )
        colaborador = self.criar_colaborador(
            cargo=Colaborador.Cargo.ASB,
        )

        resultado = vincular_colaborador(
            usuario_id=usuario.pk,
            colaborador_id=colaborador.pk,
        )

        colaborador.refresh_from_db()

        self.assertTrue(resultado)
        self.assertEqual(colaborador.usuario_id, usuario.pk)

    def test_repetir_vinculo_do_mesmo_colaborador_nao_duplica(self):
        usuario = self.criar_usuario(
            "colaborador.repetido@clinica.com",
            Usuario.TipoUsuario.AUXILIAR,
        )
        colaborador = self.criar_colaborador()

        primeira = vincular_colaborador(
            usuario_id=usuario.pk,
            colaborador_id=colaborador.pk,
        )
        segunda = vincular_colaborador(
            usuario_id=usuario.pk,
            colaborador_id=colaborador.pk,
        )

        self.assertTrue(primeira)
        self.assertFalse(segunda)

    def test_nao_vincular_recepcionista_a_cargo_diferente(self):
        usuario = self.criar_usuario(
            "recepcionista.incompativel@clinica.com",
            Usuario.TipoUsuario.RECEPCIONISTA,
        )
        colaborador = self.criar_colaborador(
            cargo=Colaborador.Cargo.ASB,
        )

        with self.assertRaises(VinculoInvalido):
            vincular_colaborador(
                usuario_id=usuario.pk,
                colaborador_id=colaborador.pk,
            )

    def test_nao_vincular_auxiliar_a_cargo_recepcionista(self):
        usuario = self.criar_usuario(
            "auxiliar.incompativel@clinica.com",
            Usuario.TipoUsuario.AUXILIAR,
        )
        colaborador = self.criar_colaborador(
            cargo=Colaborador.Cargo.RECEPCIONISTA,
        )

        with self.assertRaises(VinculoInvalido):
            vincular_colaborador(
                usuario_id=usuario.pk,
                colaborador_id=colaborador.pk,
            )

    def test_nao_vincular_colaborador_inativo(self):
        usuario = self.criar_usuario(
            "colaborador.inativo@clinica.com",
            Usuario.TipoUsuario.AUXILIAR,
        )
        colaborador = self.criar_colaborador(ativo=False)

        with self.assertRaises(VinculoInvalido):
            vincular_colaborador(
                usuario_id=usuario.pk,
                colaborador_id=colaborador.pk,
            )

    def test_nao_vincular_colaborador_ja_associado_a_outra_conta(self):
        outra_conta = self.criar_usuario(
            "colaborador.existente@clinica.com",
            Usuario.TipoUsuario.AUXILIAR,
        )
        nova_conta = self.criar_usuario(
            "colaborador.nova@clinica.com",
            Usuario.TipoUsuario.AUXILIAR,
        )
        colaborador = self.criar_colaborador(usuario=outra_conta)

        with self.assertRaises(VinculoInvalido):
            vincular_colaborador(
                usuario_id=nova_conta.pk,
                colaborador_id=colaborador.pk,
            )

    def test_nao_vincular_conta_a_dois_colaboradores(self):
        usuario = self.criar_usuario(
            "colaborador.duplo@clinica.com",
            Usuario.TipoUsuario.AUXILIAR,
        )
        primeiro = self.criar_colaborador(nome="Colaborador Primeiro")
        segundo = self.criar_colaborador(nome="Colaborador Segundo")

        vincular_colaborador(
            usuario_id=usuario.pk,
            colaborador_id=primeiro.pk,
        )

        with self.assertRaises(VinculoInvalido):
            vincular_colaborador(
                usuario_id=usuario.pk,
                colaborador_id=segundo.pk,
            )

    # =====================================================
    # INTEGRIDADE ENTRE OS DOIS TIPOS DE CADASTRO
    # =====================================================

    def test_conta_nao_pode_ser_vinculada_a_dentista_e_colaborador(self):
        usuario = self.criar_usuario(
            "conta.cruzada@clinica.com",
            Usuario.TipoUsuario.DENTISTA,
        )
        dentista = self.criar_dentista()
        colaborador = self.criar_colaborador(
            usuario=usuario,
        )

        with self.assertRaises(VinculoInvalido):
            vincular_dentista(
                usuario_id=usuario.pk,
                profissional_id=dentista.pk,
            )

    def test_conta_vinculada_a_dentista_nao_pode_receber_colaborador(self):
        usuario = self.criar_usuario(
            "dentista.sem.colaborador@clinica.com",
            Usuario.TipoUsuario.DENTISTA,
        )
        dentista = self.criar_dentista()
        colaborador = self.criar_colaborador(
            cargo=Colaborador.Cargo.ASB,
        )

        vincular_dentista(
            usuario_id=usuario.pk,
            profissional_id=dentista.pk,
        )

        with self.assertRaises(VinculoInvalido):
            vincular_colaborador(
                usuario_id=usuario.pk,
                colaborador_id=colaborador.pk,
            )

    # =====================================================
    # REGISTROS INEXISTENTES
    # =====================================================

    def test_nao_vincular_usuario_inexistente(self):
        dentista = self.criar_dentista()

        with self.assertRaises(VinculoInvalido):
            vincular_dentista(
                usuario_id=999999,
                profissional_id=dentista.pk,
            )

    def test_nao_vincular_dentista_inexistente(self):
        usuario = self.criar_usuario(
            "dentista.sem.cadastro@clinica.com",
            Usuario.TipoUsuario.DENTISTA,
        )

        with self.assertRaises(VinculoInvalido):
            vincular_dentista(
                usuario_id=usuario.pk,
                profissional_id=999999,
            )

    def test_nao_vincular_colaborador_inexistente(self):
        usuario = self.criar_usuario(
            "colaborador.sem.cadastro@clinica.com",
            Usuario.TipoUsuario.AUXILIAR,
        )

        with self.assertRaises(VinculoInvalido):
            vincular_colaborador(
                usuario_id=usuario.pk,
                colaborador_id=999999,
            )
