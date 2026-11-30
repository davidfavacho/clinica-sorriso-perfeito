
/* ============================================
   CLÍNICA SORRISO PERFEITO
   COMPONENTS.JS - COMPONENTES COMPARTILHADOS
============================================ */

document.addEventListener("DOMContentLoaded", async () => {

    // =========================================
    // 1. IDENTIFICAR DIRETÓRIO ATUAL
    // =========================================

    const isInsidePages = window.location.pathname
        .split("/")
        .includes("pages");

    const basePath = isInsidePages ? "../" : "";


    // =========================================
    // 2. FUNÇÃO PARA CARREGAR COMPONENTES
    // =========================================

    async function loadComponent(selector, file) {

        const element = document.querySelector(selector);

        if (!element) return;

        try {

            const response = await fetch(basePath + file);

            if (!response.ok) {
                throw new Error(
                    `Erro ${response.status} ao carregar ${basePath + file}`
                );
            }

            element.innerHTML = await response.text();

        } catch (error) {

            console.error(
                "Erro ao carregar componente:",
                error
            );

        }

    }


    // =========================================
    // 3. CARREGAR CABEÇALHO E RODAPÉ
    // =========================================

    await Promise.all([

        loadComponent("#site-header", "components/header.html"),

        loadComponent("#site-footer", "components/footer.html")

    ]);


    // =========================================
    // 4. CORRIGIR CAMINHOS DOS LINKS
    // =========================================

    document.querySelectorAll("[data-href]").forEach(element => {

        element.setAttribute(
            "href",
            basePath + element.dataset.href
        );

    });


    // =========================================
    // 5. CORRIGIR CAMINHOS DAS IMAGENS
    // =========================================

    document.querySelectorAll("[data-src]").forEach(element => {

        element.setAttribute(
            "src",
            basePath + element.dataset.src
        );

    });


    // =========================================
    // 6. ATUALIZAR ANO AUTOMATICAMENTE
    // =========================================

    document.querySelectorAll(
        "[data-current-year], #currentYear"
    ).forEach(element => {

        element.textContent = new Date().getFullYear();

    });


    // =========================================
    // 7. IDENTIFICAR PÁGINA ATUAL
    // =========================================

    const currentPath = window.location.pathname;

    const currentPage = currentPath.endsWith("/")
        ? "index.html"
        : currentPath.split("/").pop();


    document.querySelectorAll(
        "#site-header .nav-link"
    ).forEach(link => {

        const linkPath = new URL(
            link.href,
            window.location.href
        ).pathname;

        const linkPage = linkPath.endsWith("/")
            ? "index.html"
            : linkPath.split("/").pop();

        if (linkPage === currentPage) {

            link.classList.add("active");

            link.setAttribute("aria-current", "page");

        } else {

            link.classList.remove("active");

            link.removeAttribute("aria-current");

        }

    });


    // =========================================
    // 8. AVISAR QUE OS COMPONENTES FORAM CARREGADOS
    // =========================================

    document.dispatchEvent(
        new Event("componentsLoaded")
    );

});
