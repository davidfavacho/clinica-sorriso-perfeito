
/* ============================================
   CLÍNICA SORRISO PERFEITO
   FAQ.JS - PESQUISA DE PERGUNTAS
============================================ */

document.addEventListener("DOMContentLoaded", () => {

    const searchInput = document.getElementById("faqSearch");
    const faqItems = document.querySelectorAll(".faq-item");
    const faqCategories = document.querySelectorAll(".faq-category");
    const noResults = document.getElementById("faqNoResults");

    if (!searchInput) return;

    searchInput.addEventListener("input", () => {

        const searchTerm = searchInput.value
            .trim()
            .toLocaleLowerCase("pt-BR");

        let visibleItems = 0;

        faqItems.forEach((item) => {

            const question = item
                .querySelector(".accordion-button")
                ?.textContent.toLocaleLowerCase("pt-BR") || "";

            const answer = item
                .querySelector(".accordion-body")
                ?.textContent.toLocaleLowerCase("pt-BR") || "";

            const matches =
                question.includes(searchTerm) ||
                answer.includes(searchTerm);

            item.hidden = !matches;

            if (matches) {
                visibleItems++;
            }

        });

        faqCategories.forEach((category) => {

            const hasVisibleItems = Array.from(
                category.querySelectorAll(".faq-item")
            ).some(item => !item.hidden);

            category.hidden = !hasVisibleItems;

        });

        noResults.hidden = visibleItems > 0;

    });

});
