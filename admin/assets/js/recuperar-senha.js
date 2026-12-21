document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    const API_URL = window.API_URL;

    const form = document.getElementById("recoveryForm");
    const emailInput = document.getElementById("email");
    const emailError = document.getElementById("emailError");

    const message = document.getElementById("recoveryMessage");
    const messageText = document.getElementById("recoveryMessageText");
    const messageIcon = document.getElementById("recoveryMessageIcon");

    const button = document.getElementById("recoveryButton");
    const buttonText = document.getElementById("recoveryButtonText");
    const buttonIcon = document.getElementById("recoveryButtonIcon");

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

        const token = obterCookie("csrftoken");

        if (!resposta.ok || !token) {
            throw new Error("Não foi possível inicializar a proteção CSRF.");
        }

        return token;
    }

    function exibirMensagem(texto, tipo = "info") {
        messageText.textContent = texto;
        message.hidden = false;
        message.classList.remove("success", "error", "show");
        message.classList.add(tipo, "show");

        messageIcon.className = tipo === "success"
            ? "bi bi-check-circle"
            : tipo === "error"
                ? "bi bi-exclamation-circle"
                : "bi bi-info-circle";
    }

    function definirCarregamento(ativo) {
        button.disabled = ativo;
        button.setAttribute("aria-busy", String(ativo));

        buttonText.textContent = ativo
            ? "Enviando..."
            : "Enviar instruções";

        buttonIcon.className = ativo
            ? "bi bi-arrow-repeat"
            : "bi bi-arrow-right";
    }

    emailInput.addEventListener("input", () => {
        emailError.textContent = "";
        emailInput.removeAttribute("aria-invalid");
    });

    form.addEventListener("submit", async (evento) => {
        evento.preventDefault();

        message.hidden = true;
        message.classList.remove("show", "success", "error");
        emailError.textContent = "";
        emailInput.removeAttribute("aria-invalid");

        const email = emailInput.value.trim();

        if (!email) {
            emailError.textContent = "Informe seu e-mail.";
            emailInput.setAttribute("aria-invalid", "true");
            emailInput.focus();
            return;
        }

        if (!emailInput.validity.valid) {
            emailError.textContent = "Informe um endereço de e-mail válido.";
            emailInput.setAttribute("aria-invalid", "true");
            emailInput.focus();
            return;
        }

        definirCarregamento(true);

        try {
            const csrfToken = await inicializarCSRF();

            const resposta = await fetch(
                `${API_URL}/auth/password-reset/request/`,
                {
                    method: "POST",
                    credentials: "include",
                    headers: {
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                        "X-CSRFToken": csrfToken
                    },
                    body: JSON.stringify({ email })
                }
            );

            if (!resposta.ok) {
                throw new Error("Não foi possível processar a solicitação.");
            }

            exibirMensagem(
                "Se o e-mail informado estiver cadastrado e a conta estiver ativa, você receberá as instruções para redefinir sua senha. Verifique também o lixo eletrônico.",
                "success"
            );

            form.reset();

        } catch (erro) {
            console.error("Erro ao solicitar recuperação de senha:", erro);

            exibirMensagem(
                "Não foi possível processar sua solicitação agora. Tente novamente mais tarde.",
                "error"
            );
        } finally {
            definirCarregamento(false);
        }
    });
});
