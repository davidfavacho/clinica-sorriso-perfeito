from django.test import TestCase

from apps.colaboradores.models import Colaborador
from apps.profissionais.models import Profissional

from .models import Usuario, HistoricoPermissaoUsuario
from .services import conceder_permissoes_iniciais


class PermissoesIniciaisTests(TestCase):

    def setUp(self):
        self.ator = Usuario.objects.create_user(
            email="ator.permissoes@clinica.com",
            password="SenhaSegura123!",
            tipo=Usuario.TipoUsuario.ADMINISTRADOR,
        )

    def criar_usuario_perfil(self, perfil, tipo, cargo=None):
        usuario = Usuario.objects.create_user(
            email=f"{perfil.lower()}@clinica.com",
            password="SenhaSegura123!",
            tipo=tipo,
        )

        if perfil == "DENTISTA":
            Profissional.objects.create(
                usuario=usuario,
                nome_completo="Dentista de Teste",
                cro="CRO-MATRIZ-001",
                especialidade="CLINICO_GERAL",
                telefone="(91) 99999-0001",
                email="dentista.matriz@clinica.com",
                ativo=True,
            )

        elif cargo:
            departamento = (
                Colaborador.Departamento.FINANCEIRO
                if cargo == Colaborador.Cargo.FINANCEIRO
                else Colaborador.Departamento.ATENDIMENTO
            )

            Colaborador.objects.create(
                usuario=usuario,
                nome_completo=f"Colaborador {perfil}",
                cargo=cargo,
                departamento=departamento,
                ativo=True,
            )

        return usuario

    def test_nove_perfis_recebem_quantidade_aprovada_de_permissoes(self):
        perfis = [
            ("ADMIN", Usuario.TipoUsuario.ADMINISTRADOR, None, 80),
            ("DENTISTA", Usuario.TipoUsuario.DENTISTA, None, 17),
            ("RECEP", Usuario.TipoUsuario.RECEPCIONISTA,
             Colaborador.Cargo.RECEPCIONISTA, 16),
            ("ASB", Usuario.TipoUsuario.AUXILIAR,
             Colaborador.Cargo.ASB, 1),
            ("TSB", Usuario.TipoUsuario.AUXILIAR,
             Colaborador.Cargo.TSB, 1),
            ("AUXILIAR_ADMIN", Usuario.TipoUsuario.AUXILIAR,
             Colaborador.Cargo.AUXILIAR_ADMIN, 6),
            ("GERENTE", Usuario.TipoUsuario.AUXILIAR,
             Colaborador.Cargo.GERENTE, 29),
            ("FINANCEIRO", Usuario.TipoUsuario.AUXILIAR,
             Colaborador.Cargo.FINANCEIRO, 46),
            ("SERVICOS_GERAIS", Usuario.TipoUsuario.AUXILIAR,
             Colaborador.Cargo.SERVICOS_GERAIS, 0),
        ]

        for perfil, tipo, cargo, quantidade_esperada in perfis:
            with self.subTest(perfil=perfil):
                usuario = self.criar_usuario_perfil(
                    perfil,
                    tipo,
                    cargo,
                )

                total = conceder_permissoes_iniciais(
                    ator=self.ator,
                    usuario=usuario,
                )

                permissoes = usuario.user_permissions.all()
                historico = HistoricoPermissaoUsuario.objects.filter(
                    usuario_afetado=usuario
                )

                self.assertEqual(total, quantidade_esperada)
                self.assertEqual(permissoes.count(), quantidade_esperada)
                self.assertEqual(historico.count(), quantidade_esperada)

                self.assertFalse(
                    permissoes.filter(
                        content_type__app_label="usuarios",
                        codename="gerenciar_usuarios",
                    ).exists()
                )

                for registro in historico:
                    self.assertEqual(registro.alterado_por, self.ator)
                    self.assertFalse(registro.permissao_anterior)
                    self.assertTrue(registro.permissao_nova)

                if perfil in ("ASB", "TSB"):
                    self.assertEqual(
                        set(permissoes.values_list(
                            "content_type__app_label",
                            "content_type__model",
                            "codename",
                        )),
                        {("agenda", "consulta", "view_consulta")},
                    )

                if perfil == "DENTISTA":
                    self.assertFalse(
                        permissoes.filter(
                            content_type__app_label="agenda",
                            codename="add_cancelamentoconsulta",
                        ).exists()
                    )
                    self.assertFalse(
                        permissoes.filter(
                            content_type__app_label="agenda",
                            codename="add_consulta",
                        ).exists()
                    )

                if perfil == "SERVICOS_GERAIS":
                    self.assertEqual(permissoes.count(), 0)

    def test_matriz_inicial_nao_concede_permissoes_do_site(self):
        usuario = self.criar_usuario_perfil(
            "RECEP",
            Usuario.TipoUsuario.RECEPCIONISTA,
            Colaborador.Cargo.RECEPCIONISTA,
        )

        conceder_permissoes_iniciais(
            ator=self.ator,
            usuario=usuario,
        )

        self.assertFalse(
            usuario.user_permissions.filter(
                content_type__app_label="site_institucional",
            ).exists()
        )

    def test_concessao_repetida_nao_duplica_permissoes_ou_historico(self):
        usuario = self.criar_usuario_perfil(
            "RECEP",
            Usuario.TipoUsuario.RECEPCIONISTA,
            Colaborador.Cargo.RECEPCIONISTA,
        )

        primeira_concessao = conceder_permissoes_iniciais(
            ator=self.ator,
            usuario=usuario,
        )

        quantidade_historico = HistoricoPermissaoUsuario.objects.filter(
            usuario_afetado=usuario
        ).count()

        segunda_concessao = conceder_permissoes_iniciais(
            ator=self.ator,
            usuario=usuario,
        )

        self.assertEqual(primeira_concessao, 16)
        self.assertEqual(segunda_concessao, 0)
        self.assertEqual(usuario.user_permissions.count(), 16)
        self.assertEqual(
            HistoricoPermissaoUsuario.objects.filter(
                usuario_afetado=usuario
            ).count(),
            quantidade_historico,
        )

    def test_codigos_exatos_concedidos_a_cada_perfil(self):
        paciente = {
            ("pacientes", "paciente", "view_paciente"),
            ("pacientes", "paciente", "add_paciente"),
            ("pacientes", "paciente", "change_paciente"),
        }
        agenda_basica = {
            ("agenda", "consulta", "view_consulta"),
            ("agenda", "consulta", "add_consulta"),
            ("agenda", "consulta", "change_consulta"),
        }
        cancelamento = {
            ("agenda", "cancelamentoconsulta", "add_cancelamentoconsulta"),
        }
        solicitacoes = {
            ("solicitacoes", "solicitacaoagendamento", "view_solicitacaoagendamento"),
            ("solicitacoes", "solicitacaoagendamento", "change_solicitacaoagendamento"),
        }
        prontuario_leitura = {
            ("prontuarios", "prontuario", "view_prontuario"),
            ("prontuarios", "evolucaoclinica", "view_evolucaoclinica"),
        }
        evolucao_criacao = {
            ("prontuarios", "evolucaoclinica", "add_evolucaoclinica"),
        }
        odontograma_leitura = {
            ("odontograma", "odontograma", "view_odontograma"),
            ("odontograma", "registroodontologico", "view_registroodontologico"),
            ("odontograma", "procedimentoodontologico", "view_procedimentoodontologico"),
        }
        odontograma_dentista = (
            odontograma_leitura
            | {
                ("odontograma", "odontograma", "add_odontograma"),
                ("odontograma", "odontograma", "change_odontograma"),
                ("odontograma", "registroodontologico", "add_registroodontologico"),
                ("odontograma", "procedimentoodontologico", "add_procedimentoodontologico"),
                ("odontograma", "procedimentoodontologico", "change_procedimentoodontologico"),
            }
        )
        financeiro = {
            ("financeiro", "movimentacaocaixa", "view_movimentacaocaixa"),
            ("financeiro", "contareceber", "view_contareceber"),
            ("financeiro", "contareceber", "add_contareceber"),
            ("financeiro", "contareceber", "change_contareceber"),
            ("financeiro", "pagamento", "view_pagamento"),
            ("financeiro", "pagamento", "add_pagamento"),
            ("financeiro", "parcela", "view_parcela"),
            ("financeiro", "alocacaopagamento", "view_alocacaopagamento"),
            ("financeiro", "alocacaopagamento", "add_alocacaopagamento"),
            ("financeiro", "procedimento", "view_procedimento"),
            ("financeiro", "procedimento", "add_procedimento"),
            ("financeiro", "procedimento", "change_procedimento"),
        }
        profissionais = {
            ("profissionais", "profissional", "view_profissional"),
            ("profissionais", "profissional", "add_profissional"),
            ("profissionais", "profissional", "change_profissional"),
            ("profissionais", "disponibilidadeprofissional", "view_disponibilidadeprofissional"),
            ("profissionais", "disponibilidadeprofissional", "add_disponibilidadeprofissional"),
            ("profissionais", "disponibilidadeprofissional", "change_disponibilidadeprofissional"),
        }
        colaboradores = {
            ("colaboradores", "colaborador", "view_colaborador"),
            ("colaboradores", "colaborador", "add_colaborador"),
            ("colaboradores", "colaborador", "change_colaborador"),
        }

        esperadas = {
            "ADMIN": (
                paciente | agenda_basica | cancelamento | solicitacoes
                | prontuario_leitura | odontograma_leitura
| {("documentacao_clinica", "arquivoclinico", "view_arquivoclinico")}
                | financeiro | profissionais | colaboradores
                | {
                    ("financeiro", "unidade", "view_unidade"),
                    ("financeiro", "unidade", "add_unidade"),
                    ("financeiro", "unidade", "change_unidade"),
                    ("odontograma", "procedimentoodontologico", "relatorio_procedimentoodontologico"),
                    ("financeiro", "acessocaixa", "view_acessocaixa"),
                    ("financeiro", "acessocaixa", "add_acessocaixa"),
                    ("financeiro", "acessocaixa", "change_acessocaixa"),
                    ("financeiro", "parcela", "add_parcela"),
                    ("financeiro", "parcela", "change_parcela"),
                    ("financeiro", "pagamento", "change_pagamento"),
                    ("usuarios", "usuario", "view_usuario"),
                    ("financeiro", "fornecedor", "view_fornecedor"),
                    ("financeiro", "fornecedor", "add_fornecedor"),
                    ("financeiro", "fornecedor", "change_fornecedor"),
                    ("financeiro", "categoriadespesa", "view_categoriadespesa"),
                    ("financeiro", "categoriadespesa", "add_categoriadespesa"),
                    ("financeiro", "categoriadespesa", "change_categoriadespesa"),
                    ("financeiro", "despesa", "view_despesa"),
                    ("financeiro", "despesa", "add_despesa"),
                    ("financeiro", "despesa", "change_despesa"),
                    ("financeiro", "rateiodespesa", "view_rateiodespesa"),
                    ("financeiro", "rateiodespesa", "add_rateiodespesa"),
                    ("financeiro", "rateiodespesa", "change_rateiodespesa"),
                    ("financeiro", "contapagar", "view_contapagar"),
                    ("financeiro", "contapagar", "add_contapagar"),
                    ("financeiro", "contapagar", "change_contapagar"),
                    ("financeiro", "parcelapagar", "view_parcelapagar"),
                    ("financeiro", "parcelapagar", "add_parcelapagar"),
                    ("financeiro", "parcelapagar", "change_parcelapagar"),
                    ("financeiro", "pagamentopagar", "view_pagamentopagar"),
                    ("financeiro", "pagamentopagar", "add_pagamentopagar"),
                    ("financeiro", "estornopagamentopagar", "view_estornopagamentopagar"),
                    ("financeiro", "estornopagamentopagar", "add_estornopagamentopagar"),
                    ("financeiro", "recebivelcartao", "view_recebivelcartao"),
                    ("financeiro", "estornorecebivelcartao", "view_estornorecebivelcartao"),
                    ("financeiro", "operadoracartao", "view_operadoracartao"),
                    ("financeiro", "operadoracartao", "add_operadoracartao"),
                    ("financeiro", "operadoracartao", "change_operadoracartao"),
                    ("financeiro", "maquininha", "view_maquininha"),
                    ("financeiro", "maquininha", "add_maquininha"),
                    ("financeiro", "maquininha", "change_maquininha"),
                    ("financeiro", "taxacartao", "view_taxacartao"),
                    ("financeiro", "taxacartao", "add_taxacartao"),
                    ("financeiro", "taxacartao", "change_taxacartao"),
                }
            ),
            "DENTISTA": (
                {("pacientes", "paciente", "view_paciente"),
                 ("agenda", "consulta", "view_consulta"),
                 ("agenda", "consulta", "change_consulta")}
                | prontuario_leitura | evolucao_criacao
                | odontograma_dentista
| {
    ("documentacao_clinica", "arquivoclinico", "view_arquivoclinico"),
    ("documentacao_clinica", "arquivoclinico", "add_arquivoclinico"),
    ("documentacao_clinica", "arquivoclinico", "change_arquivoclinico"),
}
            ),
            "RECEP": (
                paciente | agenda_basica | cancelamento | solicitacoes
                | {
                    ("financeiro", "procedimento", "view_procedimento"),
                    ("financeiro", "contareceber", "view_contareceber"),
                    ("financeiro", "alocacaopagamento", "view_alocacaopagamento"),
                    ("financeiro", "alocacaopagamento", "add_alocacaopagamento"),
                    ("financeiro", "pagamento", "add_pagamento"),
                    ("financeiro", "parcela", "view_parcela"),
                    ("financeiro", "pagamento", "view_pagamento"),
                }
            ),
            "ASB": {("agenda", "consulta", "view_consulta")},
            "TSB": {("agenda", "consulta", "view_consulta")},
            "AUXILIAR_ADMIN": paciente | agenda_basica,
            "GERENTE": (
                paciente | agenda_basica | cancelamento
                | {
                    ("profissionais", "profissional", "view_profissional"),
                    ("colaboradores", "colaborador", "view_colaborador"),
                    ("financeiro", "movimentacaocaixa", "view_movimentacaocaixa"),
                    ("odontograma", "procedimentoodontologico", "relatorio_procedimentoodontologico"),
                    ("financeiro", "contareceber", "view_contareceber"),
                    ("financeiro", "pagamento", "view_pagamento"),
                    ("financeiro", "parcela", "view_parcela"),
                    ("financeiro", "alocacaopagamento", "view_alocacaopagamento"),
                    ("financeiro", "procedimento", "view_procedimento"),
                    ("financeiro", "fornecedor", "view_fornecedor"),
                    ("financeiro", "categoriadespesa", "view_categoriadespesa"),
                    ("financeiro", "despesa", "view_despesa"),
                    ("financeiro", "contapagar", "view_contapagar"),
                    ("financeiro", "parcelapagar", "view_parcelapagar"),
                    ("financeiro", "rateiodespesa", "view_rateiodespesa"),
                    ("financeiro", "pagamentopagar", "view_pagamentopagar"),
                    ("financeiro", "estornopagamentopagar", "view_estornopagamentopagar"),
                    ("financeiro", "recebivelcartao", "view_recebivelcartao"),
                    ("financeiro", "estornorecebivelcartao", "view_estornorecebivelcartao"),
                    ("financeiro", "operadoracartao", "view_operadoracartao"),
                    ("financeiro", "maquininha", "view_maquininha"),
                    ("financeiro", "taxacartao", "view_taxacartao"),
                }
            ),
            "FINANCEIRO": (
                {("pacientes", "paciente", "view_paciente")} | financeiro
                | {
                    ("financeiro", "fornecedor", "view_fornecedor"),
                    ("financeiro", "fornecedor", "add_fornecedor"),
                    ("financeiro", "fornecedor", "change_fornecedor"),
                    ("financeiro", "categoriadespesa", "view_categoriadespesa"),
                    ("financeiro", "categoriadespesa", "add_categoriadespesa"),
                    ("financeiro", "categoriadespesa", "change_categoriadespesa"),
                    ("financeiro", "despesa", "view_despesa"),
                    ("financeiro", "despesa", "add_despesa"),
                    ("financeiro", "despesa", "change_despesa"),
                    ("financeiro", "rateiodespesa", "view_rateiodespesa"),
                    ("financeiro", "rateiodespesa", "add_rateiodespesa"),
                    ("financeiro", "rateiodespesa", "change_rateiodespesa"),
                    ("financeiro", "contapagar", "view_contapagar"),
                    ("financeiro", "contapagar", "add_contapagar"),
                    ("financeiro", "contapagar", "change_contapagar"),
                    ("financeiro", "parcelapagar", "view_parcelapagar"),
                    ("financeiro", "parcelapagar", "add_parcelapagar"),
                    ("financeiro", "parcelapagar", "change_parcelapagar"),
                    ("financeiro", "pagamentopagar", "view_pagamentopagar"),
                    ("financeiro", "pagamentopagar", "add_pagamentopagar"),
                    ("financeiro", "estornopagamentopagar", "view_estornopagamentopagar"),
                    ("financeiro", "estornopagamentopagar", "add_estornopagamentopagar"),
                    ("financeiro", "recebivelcartao", "view_recebivelcartao"),
                    ("financeiro", "estornorecebivelcartao", "view_estornorecebivelcartao"),
                    ("financeiro", "operadoracartao", "view_operadoracartao"),
                    ("financeiro", "operadoracartao", "add_operadoracartao"),
                    ("financeiro", "operadoracartao", "change_operadoracartao"),
                    ("financeiro", "maquininha", "view_maquininha"),
                    ("financeiro", "maquininha", "add_maquininha"),
                    ("financeiro", "maquininha", "change_maquininha"),
                    ("financeiro", "taxacartao", "view_taxacartao"),
                    ("financeiro", "taxacartao", "add_taxacartao"),
                    ("financeiro", "taxacartao", "change_taxacartao"),
                }
            ),
            "SERVICOS_GERAIS": set(),
        }

        perfis = [
            ("ADMIN", Usuario.TipoUsuario.ADMINISTRADOR, None),
            ("DENTISTA", Usuario.TipoUsuario.DENTISTA, None),
            ("RECEP", Usuario.TipoUsuario.RECEPCIONISTA,
             Colaborador.Cargo.RECEPCIONISTA),
            ("ASB", Usuario.TipoUsuario.AUXILIAR, Colaborador.Cargo.ASB),
            ("TSB", Usuario.TipoUsuario.AUXILIAR, Colaborador.Cargo.TSB),
            ("AUXILIAR_ADMIN", Usuario.TipoUsuario.AUXILIAR,
             Colaborador.Cargo.AUXILIAR_ADMIN),
            ("GERENTE", Usuario.TipoUsuario.AUXILIAR, Colaborador.Cargo.GERENTE),
            ("FINANCEIRO", Usuario.TipoUsuario.AUXILIAR,
             Colaborador.Cargo.FINANCEIRO),
            ("SERVICOS_GERAIS", Usuario.TipoUsuario.AUXILIAR,
             Colaborador.Cargo.SERVICOS_GERAIS),
        ]

        for perfil, tipo, cargo in perfis:
            with self.subTest(perfil=perfil):
                usuario = self.criar_usuario_perfil(perfil, tipo, cargo)

                conceder_permissoes_iniciais(
                    ator=self.ator,
                    usuario=usuario,
                )

                recebidas = set(
                    usuario.user_permissions.values_list(
                        "content_type__app_label",
                        "content_type__model",
                        "codename",
                    )
                )

                self.assertSetEqual(recebidas, esperadas[perfil])
