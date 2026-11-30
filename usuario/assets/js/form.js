
/* ============================================
   CLÍNICA SORRISO PERFEITO
   FORM.JS - VALIDAÇÃO DE FORMULÁRIOS
============================================ */

document.addEventListener("DOMContentLoaded", () => {

    const forms = document.querySelectorAll("form[data-validate]");

    forms.forEach((form) => {

        form.addEventListener("submit", (event) => {
            if (form.id === "appointmentForm") return;


            event.preventDefault();

            // =================================
            // 1. VERIFICAR CAMPOS
            // =================================

            const fields = form.querySelectorAll(
                "input, select, textarea"
            );

            let formIsValid = true;

            fields.forEach((field) => {

                field.classList.remove("is-invalid");

                if (!field.checkValidity()) {

                    formIsValid = false;

                    field.classList.add("is-invalid");

                }

            });


            // =================================
            // 2. SE HOUVER ERROS
            // =================================

            if (!formIsValid) {

                const firstInvalid = form.querySelector(":invalid");

                if (firstInvalid) {
                    firstInvalid.focus();
                }

                showFeedback(
                    form,
                    "Verifique os campos destacados e tente novamente.",
                    "error"
                );

                return;

            }


            // =================================
            // 3. FORMULÁRIO VALIDADO
            // =================================

            const valor = (id) =>
                form.querySelector("#" + id)?.value.trim() || "";

            let mensagem = "";
            let confirmacao = "";

            if (form.id === "appointmentForm") {
                const data = valor("appointmentDate");
                const dataFormatada = data
                    ? new Date(data + "T00:00:00").toLocaleDateString("pt-BR")
                    : "";

                mensagem = [
                    "*SOLICITAÇÃO DE AGENDAMENTO*",
                    "",
                    "*Dados do paciente*",
                    "Nome: " + valor("patientName"),
                    "E-mail: " + valor("patientEmail"),
                    "Telefone: " + valor("patientPhone"),
                    "",
                    "*Dados da consulta*",
                    "Tratamento: " + valor("appointmentTreatment"),
                    "Profissional: " + (valor("appointmentProfessional") || "Sem preferência"),
                    "Data desejada: " + dataFormatada,
                    "Horário desejado: " + valor("appointmentTime"),
                    "Observações: " + (valor("appointmentReason") || "Não informado"),
                    "",
                    "Solicito a confirmação da disponibilidade deste horário."
                ].join("\n");

                confirmacao = "Mensagem de agendamento preparada! Envie pelo WhatsApp e aguarde a confirmação da clínica.";

            } else if (form.querySelector("#contactName")) {
                mensagem = [
                    "*NOVA MENSAGEM PELO SITE*",
                    "",
                    "*Dados do contato*",
                    "Nome: " + valor("contactName"),
                    "E-mail: " + valor("contactEmail"),
                    "Telefone: " + valor("contactPhone"),
                    "Assunto: " + valor("contactSubject"),
                    "",
                    "*Mensagem*",
                    valor("contactMessage")
                ].join("\n");

                confirmacao = "Mensagem de contato preparada! Toque em Enviar no WhatsApp para concluir.";

            } else {
                showFeedback(
                    form,
                    "Este formulário ainda não possui um canal de envio configurado.",
                    "error"
                );
                return;
            }

            const whatsappUrl =
                "https://wa.me/5591984334827?text=" +
                encodeURIComponent(mensagem);

            window.open(whatsappUrl, "_blank");

            showFeedback(form, confirmacao, "success");

        });


        // =====================================
        // 4. REMOVER ERRO AO CORRIGIR CAMPO
        // =====================================

        const fields = form.querySelectorAll(
            "input, select, textarea"
        );

        fields.forEach((field) => {

            field.addEventListener("input", () => {

                if (field.checkValidity()) {
                    field.classList.remove("is-invalid");
                }

            });

            field.addEventListener("change", () => {

                if (field.checkValidity()) {
                    field.classList.remove("is-invalid");
                }

            });

        });

    });


    // =========================================
    // 5. EXIBIR MENSAGEM AO USUÁRIO
    // =========================================

    function showFeedback(form, message, type) {

        const feedback = form.querySelector("[data-form-feedback]");

        if (!feedback) return;

        feedback.textContent = message;

        feedback.className = "form-feedback";

        feedback.classList.add(type);

        feedback.setAttribute("role", "status");

        feedback.setAttribute("aria-live", "polite");

    }

});
