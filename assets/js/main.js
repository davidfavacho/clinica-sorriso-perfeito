
/* ============================================
   CLÍNICA SORRISO PERFEITO
   MAIN.JS - FUNCIONALIDADES GERAIS
============================================ */

document.addEventListener("DOMContentLoaded", () => {

    // =========================================
    // 1. ANO AUTOMÁTICO DO RODAPÉ
    // =========================================

    const yearElements = document.querySelectorAll("[data-current-year]");

    yearElements.forEach((element) => {
        element.textContent = new Date().getFullYear();
    });


    // =========================================
    // 2. ANIMAÇÕES AO ROLAR A PÁGINA
    // =========================================

    const revealElements = document.querySelectorAll(
        ".reveal, .reveal-left, .reveal-right, .reveal-zoom"
    );

    if ("IntersectionObserver" in window) {

        const observer = new IntersectionObserver((entries, observer) => {

            entries.forEach((entry) => {

                if (entry.isIntersecting) {

                    entry.target.classList.add("active");

                    observer.unobserve(entry.target);
                }

            });

        }, {
            threshold: 0.15
        });

        revealElements.forEach((element) => {
            observer.observe(element);
        });

    } else {

        // Caso o navegador não suporte IntersectionObserver
        revealElements.forEach((element) => {
            element.classList.add("active");
        });

    }


    // =========================================
    // 3. BOTÃO VOLTAR AO TOPO
    // =========================================

    const backToTop = document.querySelector(".back-to-top");

    if (backToTop) {

        const updateBackToTop = () => {

            if (window.scrollY > 400) {
                backToTop.classList.add("show");
            } else {
                backToTop.classList.remove("show");
            }

        };

        window.addEventListener("scroll", updateBackToTop, {
            passive: true
        });

        updateBackToTop();

        backToTop.addEventListener("click", () => {

            window.scrollTo({
                top: 0,
                behavior: "smooth"
            });

        });

    }

});
