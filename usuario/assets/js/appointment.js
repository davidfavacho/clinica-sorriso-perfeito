/* ============================================
   CLÍNICA SORRISO PERFEITO
   APPOINTMENT.JS - SOLICITAÇÃO PÚBLICA
============================================ */

// Endereço do backend no ambiente local de desenvolvimento.
const API_BASE_URL = ["5500", "5501", "5502"].includes(window.location.port)
    ? `${window.location.protocol}//${window.location.hostname}:8000/api`
    : "/api";

document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("appointmentForm");
    if (!form) return;

    const feedback = form.querySelector("[data-form-feedback]");
    const submitButton = form.querySelector('button[type="submit"]');

    function showFeedback(message, type) {
        if (!feedback) return;
        feedback.textContent = message;
        feedback.className = "form-feedback mt-3 " + type;
        feedback.setAttribute("role", "status");
        feedback.setAttribute("aria-live", "polite");
    }

    function getCookie(name) {
        const prefix = name + "=";
        const cookie = document.cookie
            .split("; ")
            .find((item) => item.startsWith(prefix));

        return cookie ? decodeURIComponent(cookie.slice(prefix.length)) : "";
    }

    function getValue(id) {
        return form.querySelector("#" + id)?.value.trim() || "";
    }

    function formatApiError(data) {
        if (typeof data?.detail === "string") return data.detail;

        if (data && typeof data === "object") {
            const messages = Object.entries(data).flatMap(([field, errors]) => {
                const label = {
                    nome_completo: "Nome",
                    email: "E-mail",
                    telefone: "Telefone",
                    tratamento: "Tratamento",
                    data_desejada: "Data desejada",
                    horario_desejado: "Horário",
                    observacoes: "Observações",
                    consentimento: "Privacidade"
                }[field] || field;

                return (Array.isArray(errors) ? errors : [errors])
                    .map((error) => label + ": " + String(error));
            });

            if (messages.length) return messages.join(" ");
        }

        return "Não foi possível enviar sua solicitação. Tente novamente.";
    }

    form.addEventListener("submit", async (event) => {
        event.preventDefault();

        if (!form.checkValidity()) {
            form.reportValidity();
            showFeedback(
                "Verifique os campos obrigatórios antes de continuar.",
                "error"
            );
            return;
        }

        if (form.dataset.submitting === "true") return;

        const payload = {
            nome_completo: getValue("patientName"),
            email: getValue("patientEmail"),
            telefone: getValue("patientPhone"),
            tratamento: getValue("appointmentTreatment"),
            data_desejada: getValue("appointmentDate"),
            horario_desejado: getValue("appointmentTime"),
            observacoes: getValue("appointmentReason"),
            consentimento: Boolean(form.querySelector("#appointmentPrivacy")?.checked)
        };

        form.dataset.submitting = "true";
        if (submitButton) submitButton.disabled = true;
        showFeedback("Enviando sua solicitação...", "info");

        try {
            const csrfResponse = await fetch(API_BASE_URL + "/auth/csrf/", {
                method: "GET",
                credentials: "include",
                headers: { "Accept": "application/json" }
            });

            if (!csrfResponse.ok) {
                throw new Error("Não foi possível iniciar a proteção de segurança. Tente novamente.");
            }

            const csrfToken = getCookie("csrftoken");
            if (!csrfToken) {
                throw new Error("Não foi possível validar a segurança do envio. Atualize a página e tente novamente.");
            }

            const response = await fetch(API_BASE_URL + "/solicitacoes/", {
                method: "POST",
                credentials: "include",
                headers: {
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "X-CSRFToken": csrfToken
                },
                body: JSON.stringify(payload)
            });

            let data = {};
            try {
                data = await response.json();
            } catch (_) {
                // Mantém a mensagem genérica caso a resposta não seja JSON.
            }

            if (!response.ok) {
                throw new Error(formatApiError(data));
            }

            form.reset();
            showFeedback(
                data.detail || "Solicitação enviada! Nossa equipe entrará em contato para confirmar a disponibilidade.",
                "success"
            );
        } catch (error) {
            showFeedback(
                error.message || "Erro de conexão. Verifique sua internet e tente novamente.",
                "error"
            );
        } finally {
            form.dataset.submitting = "false";
            if (submitButton) submitButton.disabled = false;
        }
    });
});
