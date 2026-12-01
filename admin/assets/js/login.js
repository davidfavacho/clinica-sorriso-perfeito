document.addEventListener("DOMContentLoaded", () => {
    const API_URL = window.location.port === "5500" ? `${window.location.protocol}//${window.location.hostname}:8000/api` : "/api";

    const form = document.getElementById("loginForm");
    const emailInput = document.getElementById("email");
    const passwordInput = document.getElementById("password");
    const rememberInput = document.getElementById("remember");
    const csrfInput = document.getElementById("csrfToken");

    const loginButton = document.getElementById("loginButton");
    const loginButtonText = document.getElementById("loginButtonText");
    const loginButtonIcon = document.getElementById("loginButtonIcon");

    const togglePassword = document.getElementById("togglePassword");
    const togglePasswordIcon = document.getElementById("togglePasswordIcon");

    const loginMessage = document.getElementById("loginMessage");
    const loginMessageText = document.getElementById("loginMessageText");

    const emailError = document.getElementById("emailError");
    const passwordError = document.getElementById("passwordError");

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

    function obterCSRF() {
        const token = obterCookie("csrftoken");

        if (token && csrfInput) {
            csrfInput.value = token;
        }

        return token;
    }

    async function inicializarCSRF() {
        const resposta = await fetch(`${API_URL}/auth/csrf/`, {
            method: "GET",
            credentials: "include",
            headers: {
                "Accept": "application/json"
            }
        });

        if (!resposta.ok || !obterCSRF()) {
            throw new Error("Não foi possível inicializar a proteção de segurança.");
        }
    }

    function exibirMensagem(mensagem, tipo = "erro") {
        if (!loginMessage || !loginMessageText) {
            alert(mensagem);
            return;
        }

        loginMessageText.textContent = mensagem;
        loginMessage.hidden = false;
        loginMessage.classList.remove("success", "error", "show");
        loginMessage.classList.add(tipo, "show");
    }

    function limparMensagens() {
        if (loginMessage) {
            loginMessage.classList.remove("show", "success", "error");
            loginMessage.hidden = true;
        }

        if (emailError) emailError.textContent = "";
        if (passwordError) passwordError.textContent = "";

        emailInput?.removeAttribute("aria-invalid");
        passwordInput?.removeAttribute("aria-invalid");
    }

    function definirCarregamento(ativo) {
        if (!loginButton) return;

        loginButton.disabled = ativo;
        loginButton.setAttribute("aria-busy", String(ativo));

        if (loginButtonText) {
            loginButtonText.textContent = ativo
                ? "Autenticando..."
                : "Entrar no sistema";
        }

        if (loginButtonIcon) {
            loginButtonIcon.className = ativo
                ? "bi bi-arrow-repeat"
                : "bi bi-arrow-right";
        }
    }

    function redirecionar(usuario) {
        // A autorização real continua sendo feita pelo backend.
        // Este redirecionamento apenas leva ao painel administrativo.
        window.location.replace("index.html");
    }

    async function verificarSessao() {
        const resposta = await fetch(`${API_URL}/auth/me/`, {
            method: "GET",
            credentials: "include",
            headers: {
                "Accept": "application/json"
            }
        });

        if (resposta.ok) {
            const dados = await resposta.json();
            redirecionar(dados.usuario);
        }
    }

    togglePassword?.addEventListener("click", () => {
        const mostrar = passwordInput.type === "password";

        passwordInput.type = mostrar ? "text" : "password";
        togglePassword.setAttribute("aria-pressed", String(mostrar));
        togglePassword.setAttribute(
            "aria-label",
            mostrar ? "Ocultar senha" : "Mostrar senha"
        );

        if (togglePasswordIcon) {
            togglePasswordIcon.className = mostrar
                ? "bi bi-eye-slash"
                : "bi bi-eye";
        }
    });

    emailInput?.addEventListener("input", () => {
        if (emailError) emailError.textContent = "";
        emailInput.removeAttribute("aria-invalid");
    });

    passwordInput?.addEventListener("input", () => {
        if (passwordError) passwordError.textContent = "";
        passwordInput.removeAttribute("aria-invalid");
    });

    form?.addEventListener("submit", async (evento) => {
        evento.preventDefault();
        limparMensagens();

        const email = emailInput.value.trim();
        const password = passwordInput.value;

        let valido = true;

        if (!email) {
            if (emailError) emailError.textContent = "Informe seu e-mail.";
            emailInput.setAttribute("aria-invalid", "true");
            valido = false;
        }

        if (!password) {
            if (passwordError) passwordError.textContent = "Informe sua senha.";
            passwordInput.setAttribute("aria-invalid", "true");
            valido = false;
        }

        if (!valido) return;

        definirCarregamento(true);

        try {
            const csrfToken = obterCSRF() || (await inicializarCSRF(), obterCSRF());

            if (!csrfToken) {
                throw new Error("Não foi possível validar a segurança da requisição.");
            }

            const resposta = await fetch(`${API_URL}/auth/login/`, {
                method: "POST",
                credentials: "include",
                headers: {
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "X-CSRFToken": csrfToken
                },
                body: JSON.stringify({
                    email,
                    password,
                    remember: rememberInput.checked
                })
            });

            const dados = await resposta.json().catch(() => ({}));

            if (!resposta.ok) {
                if (resposta.status === 401) {
                    exibirMensagem("E-mail ou senha inválidos.");
                } else if (resposta.status === 403) {
                    exibirMensagem("Acesso não autorizado. Atualize a página e tente novamente.");
                } else {
                    exibirMensagem(dados.detail || "Não foi possível realizar o login.");
                }

                return;
            }

            exibirMensagem("Login realizado. Redirecionando...", "success");

            window.setTimeout(() => {
                redirecionar(dados.usuario);
            }, 400);

        } catch (erro) {
            console.error("Erro de autenticação:", erro);

            exibirMensagem(
                "Não foi possível conectar ao servidor. Verifique se o Django está em execução na porta 8000."
            );
        } finally {
            definirCarregamento(false);
        }
    });

    async function iniciar() {
        definirCarregamento(true);

        try {
            await inicializarCSRF();
            await verificarSessao();
        } catch (erro) {
            console.error("Falha ao inicializar autenticação:", erro);
            exibirMensagem(
                "Não foi possível conectar ao servidor. Inicie o Django e atualize a página."
            );
        } finally {
            definirCarregamento(false);
        }
    }

    iniciar();
});
