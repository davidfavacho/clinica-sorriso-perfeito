/* ============================================
   CLÍNICA SORRISO PERFEITO
   AUTH-GUARD.JS - AUTENTICAÇÃO E AUTORIZAÇÃO
============================================ */

(() => {
    "use strict";

    document.documentElement.classList.add("auth-pending");

    const estilo = document.createElement("style");

    estilo.textContent = `
        html.auth-pending body {
            visibility: hidden !important;
        }

        html.auth-failed body,
        html.auth-denied body {
            visibility: visible !important;
        }

        .auth-error-screen {
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
            padding: 24px;
            font-family: Arial, sans-serif;
            color: #1e293b;
            background: #f8fafc;
            text-align: center;
        }

        .auth-error-screen h1 {
            font-size: 22px;
            margin-bottom: 12px;
        }

        .auth-error-screen p {
            color: #64748b;
            line-height: 1.6;
        }

        .auth-error-screen button,
        .auth-error-screen a {
            display: inline-block;
            padding: 12px 20px;
            border: 0;
            border-radius: 8px;
            background: #2563eb;
            color: white;
            text-decoration: none;
            cursor: pointer;
        }
    `;

    document.head.appendChild(estilo);

    const PERMISSOES_PAGINAS = Object.freeze({
        "index.html": ["ADMIN", "RECEP", "DENTISTA", "AUXILIAR"],

        "pages/pacientes/pacientes.html": [
            "ADMIN", "RECEP", "DENTISTA"
        ],
        "pages/pacientes/visualizar.html": [
            "ADMIN", "RECEP", "DENTISTA"
        ],
        "pages/pacientes/cadastrar.html": [
            "ADMIN", "RECEP"
        ],

        "pages/profissionais/dentistas.html": [
            "ADMIN", "RECEP", "DENTISTA", "AUXILIAR"
        ],
        "pages/profissionais/especialidades.html": [
            "ADMIN", "RECEP", "DENTISTA", "AUXILIAR"
        ],
        "pages/profissionais/cadastrar.html": [
            "ADMIN"
        ],

        "pages/colaboradores/colaboradores.html": [
            "ADMIN", "RECEP", "DENTISTA", "AUXILIAR"
        ],
        "pages/colaboradores/cadastrar.html": [
            "ADMIN"
        ],

        "pages/agenda/cadastrar.html": [
            "ADMIN", "RECEP"
        ],
        "pages/agenda/calendario.html": [
            "ADMIN", "RECEP", "DENTISTA", "AUXILIAR"
        ],
        "pages/agenda/consultas.html": [
            "ADMIN", "RECEP", "DENTISTA", "AUXILIAR"
        ],
        "pages/agenda/solicitacoes.html": [
            "ADMIN", "RECEP"
        ],

        "pages/prontuarios/prontuarios.html": [
            "ADMIN", "DENTISTA"
        ],
        "pages/prontuarios/odontograma.html": [
            "ADMIN", "DENTISTA"
        ],
        "pages/prontuarios/evolucao.html": [
            "ADMIN", "DENTISTA"
        ],
        "pages/prontuarios/anamnese.html": [
            "ADMIN", "DENTISTA"
        ],

        "pages/financeiro/financeiro.html": [
            "ADMIN", "RECEP"
        ],
        "pages/financeiro/caixa.html": [
            "ADMIN", "RECEP"
        ],
        "pages/financeiro/pagamentos.html": [
            "ADMIN", "RECEP"
        ],
        "pages/financeiro/contas-receber.html": [
            "ADMIN", "RECEP"
        ],
        "pages/relatorios/relatorios.html": [
            "ADMIN"
        ],

        "pages/configuracoes/configuracoes.html": [
            "ADMIN"
        ],
        "pages/configuracoes/permissoes.html": [
            "ADMIN"
        ],
        "pages/configuracoes/usuarios.html": [
            "ADMIN"
        ]
    });

    function obterCaminhoAdmin() {
        const segmentos = window.location.pathname
            .split("/")
            .filter(Boolean);

        const indiceAdmin = segmentos.lastIndexOf("admin");

        if (indiceAdmin === -1) {
            return null;
        }

        return {
            basePath: "/" + segmentos.slice(0, indiceAdmin + 1).join("/") + "/",
            pagina: segmentos.slice(indiceAdmin + 1).join("/") || "index.html"
        };
    }

    function mostrarErro() {
        const renderizar = () => {
            document.body.innerHTML = `
                <main class="auth-error-screen">
                    <section>
                        <h1>Não foi possível validar sua sessão</h1>
                        <p>
                            O sistema não conseguiu confirmar sua autenticação.
                            Verifique sua conexão e se o servidor está funcionando.
                        </p>
                        <button type="button" onclick="window.location.reload()">
                            Tentar novamente
                        </button>
                    </section>
                </main>
            `;
        };

        document.documentElement.classList.remove("auth-pending");
        document.documentElement.classList.add("auth-failed");

        if (document.readyState === "loading") {
            document.addEventListener("DOMContentLoaded", renderizar, {
                once: true
            });
        } else {
            renderizar();
        }
    }

    function mostrarAcessoNegado(basePath) {
        const renderizar = () => {
            document.body.innerHTML = `
                <main class="auth-error-screen">
                    <section>
                        <h1>Acesso não autorizado</h1>
                        <p>
                            Seu perfil de usuário não possui permissão
                            para acessar esta página.
                        </p>
                        <a href="${basePath}index.html">
                            Voltar ao painel
                        </a>
                    </section>
                </main>
            `;
        };

        document.documentElement.classList.remove("auth-pending");
        document.documentElement.classList.add("auth-denied");

        if (document.readyState === "loading") {
            document.addEventListener("DOMContentLoaded", renderizar, {
                once: true
            });
        } else {
            renderizar();
        }
    }

    async function protegerPagina() {
        try {
            if (!window.AdminAuth) {
                throw new Error("Módulo de autenticação não encontrado.");
            }

            const usuario = await window.AdminAuth.verificarSessao();

            if (!usuario) {
                return false;
            }

            const contexto = obterCaminhoAdmin();

            if (!contexto) {
                mostrarAcessoNegado("/admin/");
                return false;
            }

            const permissoesIndividuaisPaginas = {
                "pages/configuracoes/usuarios.html": "usuarios.gerenciar_usuarios",
                "pages/configuracoes/permissoes.html": "usuarios.gerenciar_usuarios",
                "pages/configuracoes/configuracoes.html": "configuracoes.visualizar_configuracoes_clinica",
                "pages/site-institucional/conteudos.html": "site_institucional.view_conteudoinstitucional",

                "pages/pacientes/pacientes.html": "pacientes.view_paciente",
                "pages/pacientes/visualizar.html": "pacientes.view_paciente",
                "pages/pacientes/cadastrar.html":
                    new URLSearchParams(window.location.search).has("id")
                        ? "pacientes.change_paciente"
                        : "pacientes.add_paciente",

                "pages/profissionais/dentistas.html": "profissionais.view_profissional",
                "pages/profissionais/especialidades.html": "profissionais.view_profissional",
                "pages/profissionais/cadastrar.html":
                    new URLSearchParams(window.location.search).has("id")
                        ? "profissionais.change_profissional"
                        : "profissionais.add_profissional",

                "pages/colaboradores/colaboradores.html": "colaboradores.view_colaborador",
                "pages/colaboradores/cadastrar.html":
                    new URLSearchParams(window.location.search).has("id")
                        ? "colaboradores.change_colaborador"
                        : "colaboradores.add_colaborador",

                "pages/agenda/calendario.html": "agenda.view_consulta",
                "pages/agenda/consultas.html": "agenda.view_consulta",
                "pages/agenda/solicitacoes.html": "solicitacoes.view_solicitacaoagendamento",
                "pages/agenda/cadastrar.html":
                    new URLSearchParams(window.location.search).has("id")
                        ? "agenda.change_consulta"
                        : "agenda.add_consulta",

                "pages/prontuarios/prontuarios.html": "prontuarios.view_prontuario",
                "pages/prontuarios/anamnese.html": "prontuarios.view_prontuario",
                "pages/prontuarios/evolucao.html": "prontuarios.view_evolucaoclinica",
                "pages/prontuarios/odontograma.html": "odontograma.view_odontograma",

                "pages/financeiro/financeiro.html": [
                    "financeiro.view_contareceber",
                    "financeiro.view_pagamento",
                    "financeiro.view_parcela",
                    "financeiro.view_despesa",
                    "financeiro.view_rateiodespesa",
                    "financeiro.view_contapagar",
                    "financeiro.view_parcelapagar",
                    "financeiro.view_pagamentopagar",
                    "financeiro.view_estornopagamentopagar"
                ],
                "pages/financeiro/pagamentos.html": "financeiro.view_pagamento",

                "pages/financeiro/fornecedores.html": "financeiro.view_fornecedor",
                "pages/financeiro/cartoes.html": "financeiro.view_operadoracartao",
                "pages/financeiro/categorias.html": "financeiro.view_categoriadespesa",
                "pages/financeiro/unidades.html": "financeiro.view_unidade",
                "pages/financeiro/despesas.html": "financeiro.view_despesa",
                "pages/financeiro/contas-receber.html": "financeiro.view_contareceber",

                "pages/financeiro/contas-pagar.html": "financeiro.view_contapagar"
            };

            const permissaoIndividual =
                permissoesIndividuaisPaginas[contexto.pagina];

            const ehSuperusuario = usuario.is_superuser === true;

            if (contexto.pagina === "index.html") {
                const permissoes = Array.isArray(usuario.permissoes)
                    ? usuario.permissoes
                    : [];

                if (!ehSuperusuario && permissoes.length === 0) {
                    mostrarAcessoNegado(contexto.basePath);
                    return false;
                }
            } else if (
                contexto.pagina === "pages/relatorios/relatorios.html"
            ) {
                if (!ehSuperusuario) {
                    mostrarAcessoNegado(contexto.basePath);
                    return false;
                }
            } else if (permissaoIndividual) {
                const permissoesUsuario = Array.isArray(usuario.permissoes)
                    ? usuario.permissoes
                    : [];

                const paginaClinica = contexto.pagina.startsWith(
                    "pages/prontuarios/"
                );
                const paginaSolicitacoes = contexto.pagina ===
                    "pages/agenda/solicitacoes.html";

                const autorizado = Array.isArray(permissaoIndividual)
                    ? permissaoIndividual.every(permissao =>
                        permissoesUsuario.includes(permissao)
                    )
                    : (
                        paginaClinica || paginaSolicitacoes
                            ? permissoesUsuario.includes(permissaoIndividual)
                            : window.AdminAuth.possuiPermissao(permissaoIndividual)
                    );

                if (!autorizado) {
                    mostrarAcessoNegado(contexto.basePath);
                    return false;
                }
            } else {
                const perfisPermitidos = PERMISSOES_PAGINAS[contexto.pagina];

                if (
                    !perfisPermitidos ||
                    !window.AdminAuth.possuiPerfil(...perfisPermitidos)
                ) {
                    mostrarAcessoNegado(contexto.basePath);
                    return false;
                }
            }

            document.documentElement.classList.remove("auth-pending");

            return usuario;

        } catch (erro) {
            console.error("Falha na proteção da página:", erro);
            mostrarErro();
            return false;
        }
    }

    window.AdminAuthReady = protegerPagina();
})();
