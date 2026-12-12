/* ============================================
   CLÍNICA SORRISO PERFEITO
   CONFIG.JS - CONFIGURAÇÕES GLOBAIS
============================================ */

(() => {
    "use strict";

    const portasDesenvolvimento = ["5500", "5501", "5502"];

    window.API_URL = portasDesenvolvimento.includes(window.location.port)
        ? `${window.location.protocol}//${window.location.hostname}:8000/api`
        : "/api";
})();
