document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    const API_URL = window.API_URL;

    const form = document.getElementById("resetForm");
    const passwordInput = document.getElementById("newPassword");
    const confirmInput = document.getElementById("confirmPassword");

    const passwordError = document.getElementById("newPasswordError");
    const confirmError = document.getElementById("confirmPasswordError");

    const message = document.getElementById("resetMessage");
    const messageText = document.getElementById("resetMessageText");
    const messageIcon = document.getElementById("resetMessageIcon");

    const button = document.getElementById("resetButton");
    const buttonText = document.getElementById("resetButtonText");
    const buttonIcon = document.getElementById("resetButtonIcon");

    const uid = new URLSearchParams(window.location.search).get("uid") || "";
    const token = new URLSearchParams(window.location.search).get("token") || "";

    let concluido = false;
    const CHAVE_SUCESSO = "clinica_recuperacao_senha_concluida";

    function exibirMensagem(texto, tipo = "info") {
        messageText.textContent = texto;
        message.hidden = false;
        message.classList.remove("success", "error", "warning");
        message.classList.add(tipo);

        messageIcon.className = tipo === "success"
            ? "bi bi-check-circle"
            : tipo === "error"
                ? "bi bi-exclamation-circle"
                : "bi bi-info-circle";
    }

    function definirCamposHabilitados(habilitado) {
        passwordInput.disabled = !habilitado;
        confirmInput.disabled = !habilitado;

        document.querySelectorAll("[data-password-target]").forEach((controle) => {
            controle.disabled = !habilitado;
        });

        button.disabled = !habilitado;
    }

    function definirCarregamento(ativo) {
        button.disabled = ativo || concluido;
        button.setAttribute("aria-busy", String(ativo));

        buttonText.textContent = ativo
            ? "Salvando..."
            : concluido
                ? "Senha redefinida"
                : "Salvar nova senha";

        buttonIcon.className = ativo
            ? "bi bi-arrow-repeat"
            : concluido
                ? "bi bi-check-circle"
                : "bi bi-shield-check";
    }

    function limparErros() {
        passwordError.textContent = "";
        confirmError.textContent = "";

        passwordInput.removeAttribute("aria-invalid");
        confirmInput.removeAttribute("aria-invalid");
    }

    function obterCookie(nome) {
        const cookies = document.cookie ? document.cookie.split(";") : [];

        for (const cookie of cookies) {
            const item = cookie.trim();

            if (item.startsWith(`${nome}=`)) {
                return decodeURIComponent(item.substring(nome.length + 1));
            }
        }

        return null;
    }

    async function inicializarCSRF() {
        const resposta = await fetch(`${API_URL}/auth/csrf/`, {
            method: "GET",
            credentials: "include",
            headers: { "Accept": "application/json" }
        });

        const csrfToken = obterCookie("csrftoken");

        if (!resposta.ok || !csrfToken) {
            throw new Error("Não foi possível inicializar a proteção CSRF.");
        }

        return csrfToken;
    }

    async function lerResposta(resposta) {
        try {
            return await resposta.json();
        } catch {
            return {};
        }
    }

    function extrairErrosSenha(dados) {
        if (Array.isArray(dados.detail)) {
            return dados.detail.join(" ");
        }

        if (typeof dados.detail === "string") {
            return dados.detail;
        }

        return "Não foi possível redefinir a senha. Verifique os dados informados.";
    }

    document.querySelectorAll("[data-password-target]").forEach((controle) => {
        controle.addEventListener("click", () => {
            const alvo = document.getElementById(
                controle.dataset.passwordTarget
            );

            if (!alvo) return;

            const mostrar = alvo.type === "password";
            alvo.type = mostrar ? "text" : "password";

            controle.setAttribute("aria-pressed", String(mostrar));
            controle.setAttribute(
                "aria-label",
                mostrar ? "Ocultar senha" : "Mostrar senha"
            );

            controle.querySelector("i").className = mostrar
                ? "bi bi-eye-slash"
                : "bi bi-eye";
        });
    });

    passwordInput.addEventListener("input", () => {
        passwordError.textContent = "";
        passwordInput.removeAttribute("aria-invalid");

        if (confirmInput.value && confirmInput.value !== passwordInput.value) {
            confirmError.textContent = "As senhas não coincidem.";
            confirmInput.setAttribute("aria-invalid", "true");
        } else {
            confirmError.textContent = "";
            confirmInput.removeAttribute("aria-invalid");
        }
    });

    confirmInput.addEventListener("input", () => {
        confirmError.textContent = "";

        if (confirmInput.value !== passwordInput.value) {
            confirmError.textContent = "As senhas não coincidem.";
            confirmInput.setAttribute("aria-invalid", "true");
        } else {
            confirmInput.removeAttribute("aria-invalid");
        }
    });

    if (!API_URL) {
        exibirMensagem(
            "Não foi possível identificar o endereço do serviço. Recarregue a página.",
            "error"
        );
        return;
    }

    if (!uid || !token) {
        if (sessionStorage.getItem(CHAVE_SUCESSO) === "1") {
            concluido = true;
            definirCamposHabilitados(false);
            definirCarregamento(false);

            exibirMensagem(
                "Sua senha foi redefinida com sucesso. Você já pode entrar com sua nova senha.",
                "success"
            );

            const voltar = document.querySelector(".recovery-back");
            voltar.addEventListener("click", () => {
                sessionStorage.removeItem(CHAVE_SUCESSO);
            });

            return;
        }

        exibirMensagem(
            "Link inválido ou incompleto. Solicite uma nova recuperação de senha.",
            "error"
        );
        return;
    }

    // Um novo link válido inicia um novo processo de recuperação.
    sessionStorage.removeItem(CHAVE_SUCESSO);

    definirCamposHabilitados(true);

    form.addEventListener("submit", async (evento) => {
        evento.preventDefault();

        if (concluido) return;

        limparErros();
        message.hidden = true;

        const novaSenha = passwordInput.value;
        const confirmacao = confirmInput.value;

        if (!novaSenha) {
            passwordError.textContent = "Informe sua nova senha.";
            passwordInput.setAttribute("aria-invalid", "true");
            passwordInput.focus();
            return;
        }

        if (!confirmacao) {
            confirmError.textContent = "Confirme sua nova senha.";
            confirmInput.setAttribute("aria-invalid", "true");
            confirmInput.focus();
            return;
        }

        if (novaSenha !== confirmacao) {
            confirmError.textContent = "As senhas não coincidem.";
            confirmInput.setAttribute("aria-invalid", "true");
            confirmInput.focus();
            return;
        }

        definirCarregamento(true);

        try {
            const csrfToken = await inicializarCSRF();

            const resposta = await fetch(
                `${API_URL}/auth/password-reset/confirm/`,
                {
                    method: "POST",
                    credentials: "include",
                    headers: {
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                        "X-CSRFToken": csrfToken
                    },
                    body: JSON.stringify({
                        uid,
                        token,
                        new_password: novaSenha,
                        confirm_password: confirmacao
                    })
                }
            );

            const dados = await lerResposta(resposta);

            if (!resposta.ok) {
                const textoErro = extrairErrosSenha(dados);

                if (
                    textoErro.toLowerCase().includes("link inválido") ||
                    textoErro.toLowerCase().includes("link invalido") ||
                    textoErro.toLowerCase().includes("expirado")
                ) {
                    definirCamposHabilitados(false);
                    exibirMensagem(textoErro, "error");
                    return;
                }

                if (Array.isArray(dados.detail)) {
                    passwordError.textContent = textoErro;
                    passwordInput.setAttribute("aria-invalid", "true");
                    passwordInput.focus();
                } else {
                    exibirMensagem(textoErro, "error");
                }

                return;
            }

            concluido = true;
            sessionStorage.setItem(CHAVE_SUCESSO, "1");

            definirCamposHabilitados(false);
            definirCarregamento(false);

            form.reset();

            exibirMensagem(
                "Sua senha foi redefinida com sucesso. Você já pode entrar com sua nova senha.",
                "success"
            );

            // Remove o token da barra de endereço após a utilização.
            window.history.replaceState(
                {},
                document.title,
                window.location.pathname
            );

            const voltar = document.querySelector(".recovery-back");
            voltar.setAttribute("aria-label", "Voltar ao login");

        } catch (erro) {
            console.error("Erro ao redefinir senha:", erro);

            exibirMensagem(
                "Não foi possível concluir a redefinição agora. Verifique sua conexão e tente novamente.",
                "error"
            );
        } finally {
            if (!concluido) {
                definirCarregamento(false);
            }
        }
    });
});
