/* ============================================
   CLÍNICA SORRISO PERFEITO
   AUTH.JS - AUTENTICAÇÃO E SESSÃO
============================================ */

(() => {
    "use strict";

    const API_URL = window.API_URL;

    const TIPOS_USUARIO = Object.freeze({
        ADMIN: "ADMIN",
        RECEP: "RECEP",
        DENTISTA: "DENTISTA",
        AUXILIAR: "AUXILIAR"
    });

    let usuarioAtual = null;
    let verificacaoEmAndamento = null;

    function obterCookie(nome) {
        const cookies = document.cookie
            ? document.cookie.split(";")
            : [];

        for (const cookie of cookies) {
            const item = cookie.trim();

            if (item.startsWith(`${nome}=`)) {
                return decodeURIComponent(
                    item.substring(nome.length + 1)
                );
            }
        }

        return null;
    }

    async function obterCSRF() {
        let token = obterCookie("csrftoken");

        if (token) {
            return token;
        }

        const resposta = await fetch(`${API_URL}/auth/csrf/`, {
            method: "GET",
            credentials: "include",
            headers: {
                "Accept": "application/json"
            }
        });

        if (!resposta.ok) {
            throw new Error("Não foi possível inicializar a proteção CSRF.");
        }

        token = obterCookie("csrftoken");

        if (!token) {
            throw new Error("Token CSRF não encontrado.");
        }

        return token;
    }

    async function requisicaoAPI(endpoint, opcoes = {}) {
        const metodo = (opcoes.method || "GET").toUpperCase();
        const headers = {
            "Accept": "application/json",
            ...(opcoes.headers || {})
        };

        const configuracao = {
            ...opcoes,
            method: metodo,
            credentials: "include",
            headers
        };

        if (["POST", "PUT", "PATCH", "DELETE"].includes(metodo)) {
            headers["X-CSRFToken"] = await obterCSRF();
        }

        if (
            configuracao.body !== undefined &&
            configuracao.body !== null &&
            typeof configuracao.body !== "string" &&
            !(configuracao.body instanceof FormData)
        ) {
            configuracao.body = JSON.stringify(configuracao.body);
            headers["Content-Type"] = headers["Content-Type"] || "application/json";
        }

        const resposta = await fetch(`${API_URL}/${endpoint.replace(/^\/+/, "")}`, configuracao);

        if (resposta.status === 204) {
            return null;
        }

        const tipoConteudo = resposta.headers.get("content-type") || "";
        const dados = tipoConteudo.includes("application/json")
            ? await resposta.json()
            : await resposta.text();

        if (!resposta.ok) {
            const mensagem = typeof dados === "object" && dados !== null
                ? dados.detail || dados.message || JSON.stringify(dados)
                : dados;

            const erro = new Error(
                mensagem || `Erro na API: HTTP ${resposta.status}`
            );

            erro.status = resposta.status;
            erro.dados = dados;

            throw erro;
        }

        return dados;
    }

    async function verificarSessao() {
        if (usuarioAtual) {
            return usuarioAtual;
        }

        if (verificacaoEmAndamento) {
            return verificacaoEmAndamento;
        }

        verificacaoEmAndamento = (async () => {
            const resposta = await fetch(`${API_URL}/auth/me/`, {
                method: "GET",
                credentials: "include",
                headers: {
                    "Accept": "application/json"
                },
                cache: "no-store"
            });

            if (resposta.status === 401) {
                usuarioAtual = null;

                const caminhoLogin = new URL(
                    "login.html",
                    window.location.origin + obterAdminBasePath()
                );

                window.location.replace(caminhoLogin.href);

                return null;
            }

            if (!resposta.ok) {
                throw new Error(
                    `Falha ao verificar sessão: HTTP ${resposta.status}`
                );
            }

            const dados = await resposta.json();

            if (!dados.usuario) {
                throw new Error("Dados do usuário não encontrados.");
            }

            usuarioAtual = dados.usuario;

            return usuarioAtual;
        })();

        try {
            return await verificacaoEmAndamento;
        } finally {
            verificacaoEmAndamento = null;
        }
    }

    function obterAdminBasePath() {
        const segmentos = window.location.pathname
            .split("/")
            .filter(Boolean);

        const indiceAdmin = segmentos.lastIndexOf("admin");

        if (indiceAdmin !== -1) {
            return "/" + segmentos.slice(0, indiceAdmin + 1).join("/") + "/";
        }

        return "/admin/";
    }

    async function aguardarAutenticacao() {
        try {
            const usuario = window.AdminAuthReady
                ? await window.AdminAuthReady
                : await verificarSessao();

            return Boolean(usuario);
        } catch (erro) {
            console.error("Não foi possível validar a autenticação:", erro);
            return false;
        }
    }

    function obterUsuario() {
        return usuarioAtual;
    }

    function possuiPerfil(...perfis) {
        if (!usuarioAtual) {
            return false;
        }

        if (usuarioAtual.is_superuser) {
            return true;
        }

        return perfis.includes(usuarioAtual.tipo);
    }

    function possuiPermissao(codename) {
        if (!usuarioAtual || typeof codename !== "string") {
            return false;
        }

        if (usuarioAtual.is_superuser) {
            return true;
        }

        const permissoes = Array.isArray(usuarioAtual.permissoes)
            ? usuarioAtual.permissoes
            : [];

        return permissoes.includes(codename);
    }

    function possuiPermissaoExplicita(codename) {
        if (!usuarioAtual || typeof codename !== "string") {
            return false;
        }

        const permissoes = Array.isArray(usuarioAtual.permissoes)
            ? usuarioAtual.permissoes
            : [];

        return permissoes.includes(codename);
    }

    function possuiAlgumaPermissao(codenames) {
        if (!Array.isArray(codenames) || !codenames.length) {
            return false;
        }

        return codenames.some(codename => possuiPermissao(codename));
    }

    function ehAdministrador() {
        return possuiPerfil(TIPOS_USUARIO.ADMIN);
    }

    async function sair() {
        const csrfToken = await obterCSRF();

        const resposta = await fetch(`${API_URL}/auth/logout/`, {
            method: "POST",
            credentials: "include",
            headers: {
                "Accept": "application/json",
                "Content-Type": "application/json",
                "X-CSRFToken": csrfToken
            },
            body: JSON.stringify({})
        });

        if (!resposta.ok) {
            const dados = await resposta.json().catch(() => ({}));

            throw new Error(
                dados.detail || "Não foi possível encerrar a sessão."
            );
        }

        usuarioAtual = null;

        window.location.replace(
            new URL(
                "login.html",
                window.location.origin + obterAdminBasePath()
            ).href
        );
    }

    function obterNomeCompleto(usuario = usuarioAtual) {
        if (!usuario) {
            return "";
        }

        return usuario.nome || usuario.email || "Usuário";
    }

    window.AdminAuth = Object.freeze({
        TIPOS_USUARIO,
        requisicaoAPI,
        verificarSessao,
        aguardarAutenticacao,
        obterUsuario,
        obterNomeCompleto,
        possuiPerfil,
        possuiPermissao,
        possuiPermissaoExplicita,
        possuiAlgumaPermissao,
        ehAdministrador,
        sair
    });
})();
