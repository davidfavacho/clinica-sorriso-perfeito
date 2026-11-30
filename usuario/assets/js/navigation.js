
/* ============================================
   CLÍNICA SORRISO PERFEITO
   NAVIGATION.JS - MENU E NAVEGAÇÃO
============================================ */

document.addEventListener("componentsLoaded", () => {


    // =========================================
    // 1. FECHAR MENU MOBILE APÓS CLICAR
    // =========================================

    const navbarCollapse = document.querySelector(".navbar-collapse");

    const navLinks = document.querySelectorAll(
        ".navbar-collapse .nav-link"
    );

    navLinks.forEach((link) => {

        link.addEventListener("click", () => {

            if (
                navbarCollapse &&
                navbarCollapse.classList.contains("show") &&
                window.bootstrap
            ) {

                const collapseInstance =
                    window.bootstrap.Collapse.getOrCreateInstance(
                        navbarCollapse
                    );

                collapseInstance.hide();

            }

        });

    });


    // =========================================
    // 2. IDENTIFICAR PÁGINA ATUAL
    // =========================================

    const currentPath = window.location.pathname;

    const currentPage = currentPath.endsWith("/")
        ? "index.html"
        : currentPath.split("/").pop();

    navLinks.forEach((link) => {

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
    // 3. ROLAGEM SUAVE PARA ÂNCORAS
    // =========================================

    const internalLinks = document.querySelectorAll(
        'a[href^="#"]'
    );

    internalLinks.forEach((link) => {

        link.addEventListener("click", (event) => {

            const targetId = link.getAttribute("href");

            if (!targetId || targetId === "#") return;

            const target = document.querySelector(targetId);

            if (!target) return;

            event.preventDefault();

            target.scrollIntoView({

                behavior: window.matchMedia(
                    "(prefers-reduced-motion: reduce)"
                ).matches ? "auto" : "smooth",

                block: "start"

            });

        });

    });


});
