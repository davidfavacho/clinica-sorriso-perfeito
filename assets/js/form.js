
/* ============================================
   CLÍNICA SORRISO PERFEITO
   FORM.JS - VALIDAÇÃO DE FORMULÁRIOS
============================================ */

document.addEventListener("DOMContentLoaded", () => {

    const forms = document.querySelectorAll("form[data-validate]");

    forms.forEach((form) => {

        form.addEventListener("submit", (event) => {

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

            showFeedback(
                form,
                "Os dados foram validados! O formulário ainda precisa ser conectado a um serviço de envio para recebermos sua mensagem.",
                "success"
            );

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
