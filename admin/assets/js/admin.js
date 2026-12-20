
/* ============================================
   CLÍNICA SORRISO PERFEITO
   ADMIN.JS - FUNCIONALIDADES ADMINISTRATIVAS
============================================ */


/* ============================================
   01. CAMINHO PRINCIPAL DO ADMINISTRADOR
============================================ */

function getAdminBasePath() {

    const pathSegments = window.location.pathname
        .split("/")
        .filter(Boolean);

    const adminIndex = pathSegments.lastIndexOf("admin");

    // Quando a URL contém a pasta admin
    if (adminIndex !== -1) {

        const baseSegments = pathSegments.slice(0, adminIndex + 1);

        return "/" + baseSegments.join("/") + "/";

    }

    // Alternativa para projetos servidos diretamente
    const pagesIndex = pathSegments.indexOf("pages");

    if (pagesIndex !== -1) {

        const baseSegments = pathSegments.slice(0, pagesIndex);

        return "/" + baseSegments.join("/") + "/";

    }

    // Fallback: diretório atual
    return window.location.pathname.substring(
        0,
        window.location.pathname.lastIndexOf("/") + 1
    );

}


const ADMIN_BASE_PATH = getAdminBasePath();


/* ============================================
   02. ROTAS DO SISTEMA
============================================ */

const ADMIN_ROUTES = {

    dashboard: "index.html",

    pacientes: "pages/pacientes/pacientes.html",

    profissionais: "pages/profissionais/dentistas.html",

    colaboradores: "pages/colaboradores/colaboradores.html",

    usuarios: "pages/configuracoes/usuarios.html",

    permissoes: "pages/configuracoes/permissoes.html",

    agenda: "pages/agenda/calendario.html",

    consultas: "pages/agenda/consultas.html",

    solicitacoes: "pages/agenda/solicitacoes.html",

    prontuarios: "pages/prontuarios/prontuarios.html",

    evolucao: "pages/prontuarios/evolucao.html",

    odontograma: "pages/prontuarios/odontograma.html",

    financeiro: "pages/financeiro/financeiro.html",

    caixa: "pages/financeiro/caixa.html",

    relatorios: "pages/relatorios/relatorios.html",

    configuracoes: "pages/configuracoes/configuracoes.html",
    "site-institucional": "pages/site-institucional/conteudos.html",

    logout: "login.html"

};


/* ============================================
   03. INICIALIZAÇÃO DO SISTEMA
============================================ */

document.addEventListener("DOMContentLoaded", async () => {

    console.log("Inicializando painel administrativo...");

    try {
        if (!window.AdminAuth || !window.AdminAuthReady) {
            throw new Error("Autorização da página não inicializada.");
        }

        const usuario = await window.AdminAuthReady;

        if (!usuario) {
            return;
        }

        console.log("Sessão autenticada:", usuario.tipo);

        await loadAdminComponents();

    } catch (erro) {
        console.error("Falha na inicialização do painel:", erro);

        alert(
            "Não foi possível validar sua sessão. " +
            "Verifique se o servidor Django está funcionando e atualize a página."
        );
    }

});


/* ============================================
   04. CARREGAMENTO DOS COMPONENTES
============================================ */

async function loadAdminComponents() {

    const components = [

        {
            name: "sidebar",
            selector: '[data-component="sidebar"]',
            path: "components/sidebar.html"
        },

        {
            name: "header",
            selector: '[data-component="header"]',
            path: "components/header.html"
        },

        {
            name: "footer",
            selector: '[data-component="footer"]',
            path: "components/footer.html"
        },

        {
            name: "modal",
            selector: '[data-component="modal"]',
            path: "components/modal.html"
        }

    ];


    const results = await Promise.allSettled(

        components.map(async (component) => {

            const container = document.querySelector(
                component.selector
            );

            if (!container) {

                console.warn(
                    `Container não encontrado: ${component.selector}`
                );

                return;

            }

            const componentURL = new URL(
                component.path,
                window.location.origin + ADMIN_BASE_PATH
            );

            const response = await fetch(componentURL);

            if (!response.ok) {

                throw new Error(
                    `Erro ao carregar ${component.name}: ${response.status}`
                );

            }

            const html = await response.text();

            container.innerHTML = html;

            console.log(
                `Componente carregado: ${component.name}`
            );

        })

    );


    results.forEach((result) => {

        if (result.status === "rejected") {

            console.error(
                "Falha no carregamento de componente:",
                result.reason
            );

        }

    });


    initializeAdmin();

}


/* ============================================
   05. INICIALIZAÇÃO DAS FUNCIONALIDADES
============================================ */

function initializeAdmin() {

    initializeUserIdentity();

    initializeRoleNavigation();

    initializeNavigation();

    initializeSidebar();

    initializeUserDropdown();

    initializeLogout();

    initializeModal();

    initializeFooter();

    initializeKeyboardEvents();

    console.log("Painel administrativo inicializado.");

}


/* ============================================
   05.1 IDENTIFICAÇÃO DO USUÁRIO
============================================ */

function initializeUserIdentity() {

    const usuario = window.AdminAuth?.obterUsuario();

    if (!usuario) {
        return;
    }

    const nome = usuario.nome || usuario.email || "Usuário";
    const perfil = usuario.tipo_display || usuario.tipo || "Usuário";

    const seletoresNome = [
        ".header-user-name",
        ".dropdown-user-info strong",
        ".sidebar-user .user-info strong"
    ];

    const seletoresPerfil = [
        ".header-user-role",
        ".dropdown-user-info span",
        ".sidebar-user .user-info span"
    ];

    seletoresNome.forEach((seletor) => {
        document.querySelectorAll(seletor).forEach((elemento) => {
            elemento.textContent = nome;
        });
    });

    seletoresPerfil.forEach((seletor) => {
        document.querySelectorAll(seletor).forEach((elemento) => {
            elemento.textContent = perfil;
        });
    });

    const toggle = document.getElementById("userMenuToggle");

    if (toggle) {
        toggle.setAttribute("aria-label", `Abrir menu de ${nome}`);
    }

}


/* ============================================
   05.2 CONTROLE VISUAL POR PERFIL
============================================ */

function initializeRoleNavigation() {

    const permissoesRotas = {
        dashboard: [],
        pacientes: ["pacientes.view_paciente"],
        profissionais: ["profissionais.view_profissional"],
        colaboradores: ["colaboradores.view_colaborador"],
        agenda: ["agenda.view_consulta"],
        "nova-consulta": ["agenda.add_consulta"],
        consultas: ["agenda.view_consulta"],
        solicitacoes: ["solicitacoes.view_solicitacaoagendamento"],
        prontuarios: ["prontuarios.view_prontuario"],
        evolucao: ["prontuarios.view_evolucaoclinica"],
        odontograma: ["odontograma.view_odontograma"],
        financeiro: [
            "financeiro.view_contareceber",
            "financeiro.view_pagamento",
            "financeiro.view_parcela",
            "financeiro.view_despesa",
            "financeiro.view_rateiodespesa",
            "financeiro.view_contapagar",
            "financeiro.view_parcelapagar",
            "financeiro.view_pagamentopagar",
            "financeiro.view_estornopagamentopagar"
        ],
        caixa: null,
        relatorios: null,
        configuracoes: null,
        "site-institucional": ["site_institucional.view_conteudoinstitucional"],
        usuarios: ["usuarios.gerenciar_usuarios"],
        permissoes: ["usuarios.gerenciar_usuarios"],
        logout: []
    };

    function ocultar(elemento) {
        elemento.hidden = true;
        elemento.setAttribute("aria-hidden", "true");
        elemento.style.setProperty("display", "none", "important");
    }

    const usuario = window.AdminAuth?.obterUsuario();
    const ehSuperusuario = usuario?.is_superuser === true;

    document.querySelectorAll("[data-route]").forEach((link) => {
        const rota = link.dataset.route;
        let autorizado = false;

        if (rota === "logout") {
            autorizado = Boolean(usuario);
        } else if (rota === "dashboard") {
            autorizado = ehSuperusuario ||
                window.AdminAuth?.possuiAlgumaPermissao(
                    Array.isArray(usuario?.permissoes) ? usuario.permissoes : []
                );
        } else if (
            rota === "relatorios" ||
            rota === "configuracoes"
        ) {
            autorizado = ehSuperusuario;
        } else if (
            Object.prototype.hasOwnProperty.call(permissoesRotas, rota)
        ) {
            const permissoes = permissoesRotas[rota];

            if (permissoes === null) {
                // Mantém temporariamente as regras existentes dos módulos
                // que não fazem parte desta etapa de revisão.
                autorizado = window.AdminAuth?.possuiPerfil(
                    ...(rota === "prontuarios" || rota === "odontograma"
                        ? ["ADMIN", "DENTISTA"]
                        : ["ADMIN", "RECEP"])
                );
            } else if (rota === "financeiro") {
                // O dashboard financeiro exige todas as permissões
                // de consulta verificadas também pelo backend.
                const permissoesUsuario = Array.isArray(usuario?.permissoes)
                    ? usuario.permissoes
                    : [];

                autorizado = permissoes.every(
                    permissao => permissoesUsuario.includes(permissao)
                );
            } else if (permissoes.length === 0) {
                autorizado = ehSuperusuario;
            } else if (
                rota === "prontuarios" ||
                rota === "evolucao" ||
                rota === "odontograma" ||
                rota === "solicitacoes"
            ) {
                const permissoesUsuario = Array.isArray(usuario?.permissoes)
                    ? usuario.permissoes
                    : [];

                autorizado = permissoes.some(
                    permissao => permissoesUsuario.includes(permissao)
                );
            } else {
                autorizado = window.AdminAuth?.possuiAlgumaPermissao(permissoes);
            }
        }

        if (!autorizado) {
            ocultar(link);

            const atalho = link.closest(".col-6");

            if (atalho && !atalho.querySelector(
                '[data-route]:not([hidden])'
            )) {
                ocultar(atalho);
            }
        }
    });

    document.querySelectorAll(".sidebar-section").forEach((secao) => {
        const linksVisiveis = secao.querySelectorAll(
            '.sidebar-link[data-route]:not([hidden])'
        );

        if (linksVisiveis.length === 0) {
            ocultar(secao);
        }
    });

    document.querySelectorAll("[data-permission-access]").forEach((elemento) => {
        const permissao = elemento.dataset.permissionAccess;

        if (!window.AdminAuth?.possuiPermissao(permissao)) {
            ocultar(elemento);
        } else {
            elemento.hidden = false;
            elemento.removeAttribute("aria-hidden");
            elemento.style.removeProperty("display");
        }
    });

    document.querySelectorAll("[data-role-access]").forEach((elemento) => {
        const perfis = elemento.dataset.roleAccess
            .split(",")
            .map((perfil) => perfil.trim())
            .filter(Boolean);

        if (!window.AdminAuth?.possuiPerfil(...perfis)) {
            ocultar(elemento);
        } else {
            elemento.hidden = false;
            elemento.removeAttribute("aria-hidden");
        }
    });
}

/* ============================================
   05.3 ENCERRAMENTO DA SESSÃO
============================================ */

function initializeLogout() {

    const botoesSair = document.querySelectorAll(
        '[data-route="logout"]'
    );

    botoesSair.forEach((botao) => {

        botao.addEventListener("click", async (evento) => {

            evento.preventDefault();

            if (botao.dataset.loading === "true") {
                return;
            }

            botao.dataset.loading = "true";
            botao.setAttribute("aria-disabled", "true");

            try {

                await window.AdminAuth.sair();

            } catch (erro) {

                console.error("Erro ao encerrar sessão:", erro);

                alert(
                    erro.message ||
                    "Não foi possível sair do sistema. Tente novamente."
                );

                delete botao.dataset.loading;
                botao.removeAttribute("aria-disabled");

            }

        });

    });

}


/* ============================================
   06. SISTEMA DE NAVEGAÇÃO
============================================ */

function initializeNavigation() {

    const currentPath = window.location.pathname;

    const sidebarLinks = document.querySelectorAll(
        ".sidebar-link[data-route]"
    );


    sidebarLinks.forEach((link) => {

        const routeName = link.dataset.route;

        const routeFile = ADMIN_ROUTES[routeName];


        if (!routeFile) {

            console.warn(
                `Rota não encontrada: ${routeName}`
            );

            return;

        }


        // Criar endereço real da página
        const routeURL = new URL(
            routeFile,
            window.location.origin + ADMIN_BASE_PATH
        );


        // Atualizar o endereço do link
        link.href = routeURL.pathname;


        // Identificar página atual
        const isCurrentPage =
            currentPath.replace(/\/$/, "") ===
            routeURL.pathname.replace(/\/$/, "");


        if (isCurrentPage) {

            link.classList.add("active");

            link.setAttribute("aria-current", "page");

        } else {

            link.classList.remove("active");

            link.removeAttribute("aria-current");

        }


        // Fechar menu mobile ao navegar
        link.addEventListener("click", () => {

            if (window.innerWidth <= 992) {

                window.AdminSidebar?.close();

            }

        });

    });

}


/* ============================================
   07. MENU LATERAL
============================================ */

function initializeSidebar() {

    const sidebar = document.getElementById("adminSidebar");

    const sidebarToggle = document.getElementById("sidebarToggle");

    const sidebarClose = document.getElementById("sidebarClose");

    const sidebarOverlay = document.getElementById("sidebarOverlay");


    if (!sidebar) {

        console.warn("Sidebar não encontrada.");

        return;

    }


    // ABRIR SIDEBAR
    function openSidebar() {

        sidebar.classList.add("active");

        sidebarOverlay?.classList.add("active");

        sidebarToggle?.setAttribute("aria-expanded", "true");

        document.body.style.overflow = "hidden";

    }


    // FECHAR SIDEBAR
    function closeSidebar() {

        sidebar.classList.remove("active");

        sidebarOverlay?.classList.remove("active");

        sidebarToggle?.setAttribute("aria-expanded", "false");

        document.body.style.overflow = "";

    }


    // EVENTO DO BOTÃO DE ABERTURA
    sidebarToggle?.addEventListener("click", () => {

        const isOpen = sidebar.classList.contains("active");

        if (isOpen) {

            closeSidebar();

        } else {

            openSidebar();

        }

    });


    // FECHAR PELO BOTÃO INTERNO
    sidebarClose?.addEventListener("click", closeSidebar);


    // FECHAR PELO FUNDO
    sidebarOverlay?.addEventListener("click", closeSidebar);


    // DISPONIBILIZAR CONTROLES
    window.AdminSidebar = {

        open: openSidebar,

        close: closeSidebar

    };

}


/* ============================================
   08. MENU DO ADMINISTRADOR
============================================ */

function initializeUserDropdown() {

    const userMenuToggle = document.getElementById("userMenuToggle");

    const userDropdown = document.getElementById("userDropdown");


    if (!userMenuToggle || !userDropdown) {

        console.warn("Menu do administrador não encontrado.");

        return;

    }


    // ABRIR E FECHAR
    function toggleDropdown() {

        const isOpen = userDropdown.classList.toggle("active");

        userMenuToggle.setAttribute(
            "aria-expanded",
            String(isOpen)
        );

    }


    // FECHAR
    function closeDropdown() {

        userDropdown.classList.remove("active");

        userMenuToggle.setAttribute("aria-expanded", "false");

    }


    userMenuToggle.addEventListener("click", (event) => {

        event.stopPropagation();

        toggleDropdown();

    });


    // FECHAR AO CLICAR FORA
    document.addEventListener("click", (event) => {

        if (
            !userDropdown.contains(event.target) &&
            !userMenuToggle.contains(event.target)
        ) {

            closeDropdown();

        }

    });


    // FECHAR AO CLICAR EM UMA OPÇÃO
    userDropdown.querySelectorAll("a").forEach((link) => {

        link.addEventListener("click", closeDropdown);

    });


    window.AdminUserMenu = {

        open: () => {

            userDropdown.classList.add("active");

            userMenuToggle.setAttribute("aria-expanded", "true");

        },

        close: closeDropdown

    };

}


/* ============================================
   09. SISTEMA DE MODAIS
============================================ */

function initializeModal() {

    const overlay = document.getElementById("adminModalOverlay");

    const modal = document.getElementById("adminModal");

    const modalTitle = document.getElementById("modalTitle");

    const modalDescription = document.getElementById("modalDescription");

    const modalIcon = document.getElementById("modalIcon");

    const modalBody = document.getElementById("modalBody");

    const modalFooter = document.getElementById("modalFooter");

    const modalClose = document.getElementById("modalClose");

    const modalCancel = document.getElementById("modalCancel");

    const modalConfirm = document.getElementById("modalConfirm");


    if (!overlay || !modal) {

        console.warn("Estrutura do modal não encontrada.");

        return;

    }


    let confirmCallback = null;


    // ABRIR MODAL
    function openModal(options = {}) {

        const {

            title = "Confirmação",

            description = "Deseja continuar com esta operação?",

            content = "Confirme a operação para continuar.",

            icon = "bi-info-circle",

            confirmText = "Confirmar",

            cancelText = "Cancelar",

            showCancel = true,

            showConfirm = true,

            onConfirm = null

        } = options;


        if (modalTitle) {

            modalTitle.textContent = title;

        }


        if (modalDescription) {

            modalDescription.textContent = description;

        }


        if (modalBody) {

            modalBody.innerHTML = content;

        }


        if (modalIcon) {

            modalIcon.replaceChildren();

            const iconElement = document.createElement("i");

            iconElement.className = `bi ${icon}`;

            modalIcon.appendChild(iconElement);

        }


        if (modalConfirm) {

            modalConfirm.textContent = confirmText;

            modalConfirm.hidden = !showConfirm;

        }


        if (modalCancel) {

            modalCancel.textContent = cancelText;

            modalCancel.hidden = !showCancel;

        }


        if (modalFooter) {

            modalFooter.hidden = !showCancel && !showConfirm;

        }


        confirmCallback = onConfirm;


        overlay.classList.add("active");

        overlay.setAttribute("aria-hidden", "false");

        document.body.style.overflow = "hidden";

        modalClose?.focus();

    }


    // FECHAR MODAL
    function closeModal() {

        overlay.classList.remove("active");

        overlay.setAttribute("aria-hidden", "true");

        document.body.style.overflow = "";

        confirmCallback = null;

    }


    modalClose?.addEventListener("click", closeModal);

    modalCancel?.addEventListener("click", closeModal);


    // CONFIRMAR OPERAÇÃO
    modalConfirm?.addEventListener("click", () => {

        if (typeof confirmCallback === "function") {

            const result = confirmCallback();

            if (result === false) {

                return;

            }

        }

        closeModal();

    });


    // FECHAR AO CLICAR NO FUNDO
    overlay.addEventListener("click", (event) => {

        if (event.target === overlay) {

            closeModal();

        }

    });


    window.AdminModal = {

        open: openModal,

        close: closeModal

    };

}


/* ============================================
   10. ANO AUTOMÁTICO DO RODAPÉ
============================================ */

function initializeFooter() {

    const currentYear = document.getElementById("currentYear");

    if (currentYear) {

        currentYear.textContent = new Date().getFullYear();

    }

}


/* ============================================
   11. EVENTOS DE TECLADO
============================================ */

function initializeKeyboardEvents() {

    document.addEventListener("keydown", (event) => {

        if (event.key === "Escape") {

            window.AdminModal?.close();

            window.AdminSidebar?.close();

            window.AdminUserMenu?.close();

        }

    });

}


/* ============================================
   12. FUNÇÕES AUXILIARES
============================================ */

// MENSAGEM DE SUCESSO
window.showAdminSuccess = function(message) {

    window.AdminModal?.open({

        title: "Operação realizada",

        description: "Tudo certo!",

        content: `<p>${message}</p>`,

        icon: "bi-check-circle"

    });

};


// MENSAGEM DE ERRO
window.showAdminError = function(message) {

    window.AdminModal?.open({

        title: "Ocorreu um erro",

        description: "Não foi possível concluir a operação.",

        content: `<p>${message}</p>`,

        icon: "bi-exclamation-triangle"

    });

};


// SOLICITAR CONFIRMAÇÃO
window.showAdminConfirmation = function(options = {}) {

    window.AdminModal?.open({

        title: options.title || "Confirmar operação",

        description: options.description || "Deseja realmente continuar?",

        content: options.content || "Esta operação poderá alterar os dados do sistema.",

        icon: options.icon || "bi-question-circle",

        confirmText: options.confirmText || "Confirmar",

        cancelText: options.cancelText || "Cancelar",

        onConfirm: options.onConfirm

    });

};
