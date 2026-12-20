/* ============================================
   CLÍNICA SORRISO PERFEITO
   CALENDAR.JS - AGENDA INTEGRADA À API
============================================ */

(() => {
    "use strict";

    document.addEventListener("DOMContentLoaded", async () => {
        const API = window.AdminAuth;

        if (!API || !(await API.aguardarAutenticacao())) {
            return;
        }

        const calendarTitle = document.getElementById("calendarTitle");
        const calendarContent = document.getElementById("calendarContent");
        const previousPeriod = document.getElementById("previousPeriod");
        const nextPeriod = document.getElementById("nextPeriod");
        const todayButton = document.getElementById("todayButton");
        const professionalFilter = document.getElementById("professionalFilter");
        const statusFilter = document.getElementById("statusFilter");

        const modalElement = document.getElementById("appointmentModal");
        const detailsElement = document.getElementById("appointmentDetails");

        const usuario = API.obterUsuario();
        const ehDentista = usuario?.tipo === "DENTISTA";
        const podeCadastrar = !ehDentista && API.possuiPermissao("agenda.add_consulta");
        const podeAlterarStatus = ehDentista
            ? API.possuiPermissaoExplicita("agenda.change_consulta")
            : API.possuiPermissao("agenda.change_consulta");
        const podeEditar = API.possuiPermissao("agenda.change_consulta") && !ehDentista;
        const podeCancelar = API.possuiPermissao("agenda.add_cancelamentoconsulta") && !ehDentista;

        let appointments = [];
        let professionals = [];
        let currentDate = new Date();
        let currentView = "month";

        const STATUS = {
            AGENDADA: "Agendada",
            CONFIRMADA: "Confirmada",
            EM_ANDAMENTO: "Em andamento",
            CONCLUIDA: "Concluída",
            CANCELADA: "Cancelada",
            FALTOU: "Faltou"
        };

        const TRANSICOES = {
            AGENDADA: ["CONFIRMADA", "CANCELADA", "FALTOU"],
            CONFIRMADA: ["EM_ANDAMENTO", "CANCELADA", "FALTOU"],
            EM_ANDAMENTO: ["CONCLUIDA", "FALTOU"],
            CONCLUIDA: [],
            CANCELADA: [],
            FALTOU: []
        };

        const STATUS_ATIVOS = [
            "AGENDADA",
            "CONFIRMADA",
            "EM_ANDAMENTO"
        ];

        const STATUS_CANCELAVEIS = [
            "AGENDADA",
            "CONFIRMADA"
        ];

        function escapar(valor) {
            return String(valor ?? "").replace(/[&<>"']/g, caractere => ({
                "&": "&amp;",
                "<": "&lt;",
                ">": "&gt;",
                '"': "&quot;",
                "'": "&#39;"
            })[caractere]);
        }

        function formatDate(date) {
            const ano = date.getFullYear();
            const mes = String(date.getMonth() + 1).padStart(2, "0");
            const dia = String(date.getDate()).padStart(2, "0");

            return `${ano}-${mes}-${dia}`;
        }

        function formatarData(data) {
            if (!data) return "Não informada";

            const [ano, mes, dia] = data.split("-");
            return `${dia}/${mes}/${ano}`;
        }

        function normalizarHora(hora) {
            return String(hora || "").slice(0, 5);
        }

        function classeStatus(status) {
            return String(status || "").toLowerCase();
        }

        function getStatusLabel(status) {
            return STATUS[status] || status || "Não informado";
        }

        function obterConsultasFiltradas() {
            return appointments.filter(consulta => {
                const profissionalOk =
                    !professionalFilter.value ||
                    String(consulta.profissional) === professionalFilter.value;

                const statusOk =
                    !statusFilter.value ||
                    consulta.status === statusFilter.value;

                return profissionalOk && statusOk;
            });
        }

        function obterConsultasDoDia(date) {
            const data = formatDate(date);

            return obterConsultasFiltradas()
                .filter(consulta => consulta.data === data)
                .sort((a, b) =>
                    normalizarHora(a.horario_inicio)
                        .localeCompare(normalizarHora(b.horario_inicio))
                );
        }

        function atualizarIndicadores() {
            const mes = currentDate.getMonth();
            const ano = currentDate.getFullYear();

            const consultasMes = appointments.filter(consulta => {
                const [anoConsulta, mesConsulta] = consulta.data
                    .split("-")
                    .map(Number);

                return mesConsulta - 1 === mes && anoConsulta === ano;
            });

            document.getElementById("totalAppointments").textContent =
                consultasMes.length;

            document.getElementById("confirmedAppointments").textContent =
                consultasMes.filter(c => c.status === "CONFIRMADA").length;

            document.getElementById("pendingAppointments").textContent =
                consultasMes.filter(c => c.status === "AGENDADA").length;

            document.getElementById("completedAppointments").textContent =
                consultasMes.filter(c => c.status === "CONCLUIDA").length;
        }

        function formatMonth(date) {
            return date.toLocaleDateString("pt-BR", {
                month: "long",
                year: "numeric"
            });
        }

        function formatShortDate(date) {
            return date.toLocaleDateString("pt-BR", {
                day: "2-digit",
                month: "2-digit"
            });
        }

        async function carregarConsultas() {
            const todas = [];
            let pagina = 1;

            while (pagina <= 100) {
                const resposta = await API.requisicaoAPI(
                    `/consultas/?page=${pagina}`
                );

                if (Array.isArray(resposta)) {
                    todas.push(...resposta);
                    break;
                }

                if (!resposta || !Array.isArray(resposta.results)) {
                    throw new Error("Formato inesperado na resposta de consultas.");
                }

                todas.push(...resposta.results);

                if (!resposta.next || resposta.results.length === 0) {
                    break;
                }

                pagina++;
            }

            appointments = todas;
        }

        async function carregarProfissionais() {
            if (ehDentista) return;

            try {
                const resposta = await API.requisicaoAPI("/consultas/profissionais/");
                const lista = Array.isArray(resposta)
                    ? resposta
                    : (resposta.results || []);

                professionals = lista.filter(item => item.ativo);
            } catch (erro) {
                if (erro?.status !== 403) {
                    throw erro;
                }

                console.warn(
                    "Sem permissão para listar profissionais. O calendário continuará disponível."
                );

                professionals = [];
            }

            professionalFilter.innerHTML =
                '<option value="">Todos os profissionais</option>';

            professionals.forEach(profissional => {
                const option = document.createElement("option");
                option.value = profissional.id;
                option.textContent = profissional.nome_completo;
                professionalFilter.appendChild(option);
            });
        }

        function mostrarMensagem(mensagem, tipo = "info") {
            let alerta = document.getElementById("calendarAlert");

            if (!alerta) {
                alerta = document.createElement("div");
                alerta.id = "calendarAlert";
                alerta.className = "alert small mt-3";
                calendarContent.before(alerta);
            }

            alerta.className = `alert alert-${tipo} small mt-3`;
            alerta.textContent = mensagem;
        }

        function limparMensagem() {
            document.getElementById("calendarAlert")?.remove();
        }

        function renderEmpty(message) {
            calendarContent.innerHTML = `
                <div class="text-center py-5">
                    <i class="bi bi-calendar-x fs-1 text-secondary"></i>
                    <p class="mt-3 text-secondary">${escapar(message)}</p>
                </div>
            `;
        }

        function abrirDetalhes(id) {
            const consulta = appointments.find(item => item.id === id);
            if (!consulta) return;

            const inicio = normalizarHora(consulta.horario_inicio);
            const fim = normalizarHora(consulta.horario_fim);

            detailsElement.innerHTML = `
                <div>
                    <i class="bi bi-person"></i>
                    <span><strong>Paciente:</strong> ${escapar(consulta.paciente_nome)}</span>
                </div>
                <div>
                    <i class="bi bi-person-badge"></i>
                    <span><strong>Profissional:</strong> ${escapar(consulta.profissional_nome)}</span>
                </div>
                <div>
                    <i class="bi bi-clipboard2-pulse"></i>
                    <span><strong>Procedimento:</strong> ${escapar(consulta.procedimento)}</span>
                </div>
                <div>
                    <i class="bi bi-calendar"></i>
                    <span><strong>Data:</strong> ${formatarData(consulta.data)}</span>
                </div>
                <div>
                    <i class="bi bi-clock"></i>
                    <span><strong>Horário:</strong> ${inicio} às ${fim}</span>
                </div>
                <div>
                    <i class="bi bi-info-circle"></i>
                    <span><strong>Status:</strong> ${getStatusLabel(consulta.status)}</span>
                </div>
                ${consulta.observacoes ? `
                    <div>
                        <i class="bi bi-card-text"></i>
                        <span><strong>Observações:</strong> ${escapar(consulta.observacoes)}</span>
                    </div>
                ` : ""}
            `;

            const footer = modalElement.querySelector(".modal-footer");

            footer.innerHTML = `
                <button type="button" class="btn btn-light" data-bs-dismiss="modal">
                    Fechar
                </button>
            `;

            const transicoes = (TRANSICOES[consulta.status] || [])
                .filter(status => status !== "CANCELADA");

            if (transicoes.length && podeAlterarStatus) {
                const grupo = document.createElement("div");
                grupo.className = "d-flex gap-2 align-items-center flex-wrap me-auto";

                const select = document.createElement("select");
                select.className = "form-select form-select-sm";
                select.style.maxWidth = "180px";

                select.innerHTML = '<option value="">Alterar status...</option>';

                transicoes.forEach(status => {
                    const option = document.createElement("option");
                    option.value = status;
                    option.textContent = getStatusLabel(status);
                    select.appendChild(option);
                });

                const salvar = document.createElement("button");
                salvar.type = "button";
                salvar.className = "btn btn-success btn-sm";
                salvar.textContent = "Salvar status";

                salvar.addEventListener("click", async () => {
                    if (!select.value) {
                        mostrarMensagem("Selecione um novo status.", "warning");
                        return;
                    }

                    salvar.disabled = true;

                    try {
                        await API.requisicaoAPI(`/consultas/${id}/`, {
                            method: "PATCH",
                            body: { status: select.value }
                        });

                        await atualizarAgenda();
                        bootstrap.Modal.getInstance(modalElement)?.hide();
                        mostrarMensagem("Status atualizado com sucesso.", "success");
                    } catch (erro) {
                        mostrarMensagem(erro.message, "danger");
                        salvar.disabled = false;
                    }
                });

                grupo.append(select, salvar);
                footer.prepend(grupo);
            }

            if (podeEditar && STATUS_ATIVOS.includes(consulta.status)) {
                const editar = document.createElement("a");
                editar.href = `cadastrar.html?id=${consulta.id}`;
                editar.className = "btn btn-primary btn-sm";
                editar.innerHTML = '<i class="bi bi-pencil me-1"></i> Editar consulta';
                footer.appendChild(editar);
            }

            if (podeCancelar && STATUS_CANCELAVEIS.includes(consulta.status)) {
                const cancelar = document.createElement("button");
                cancelar.type = "button";
                cancelar.className = "btn btn-outline-danger btn-sm";
                cancelar.textContent = "Cancelar consulta";

                cancelar.addEventListener("click", async () => {
                    const motivo = prompt("Informe o motivo do cancelamento:");

                    if (motivo === null) return;

                    if (!motivo.trim()) {
                        mostrarMensagem("O motivo do cancelamento é obrigatório.", "warning");
                        return;
                    }

                    cancelar.disabled = true;

                    try {
                        await API.requisicaoAPI(`/consultas/${id}/`, {
                            method: "DELETE",
                            body: { motivo: motivo.trim() }
                        });

                        await atualizarAgenda();
                        bootstrap.Modal.getInstance(modalElement)?.hide();
                        mostrarMensagem("Consulta cancelada com sucesso.", "success");
                    } catch (erro) {
                        mostrarMensagem(erro.message, "danger");
                        cancelar.disabled = false;
                    }
                });

                footer.appendChild(cancelar);
            }

            bootstrap.Modal.getOrCreateInstance(modalElement).show();
        }

        function vincularEventos() {
            calendarContent.querySelectorAll("[data-appointment]").forEach(element => {
                element.addEventListener("click", event => {
                    event.stopPropagation();
                    abrirDetalhes(Number(element.dataset.appointment));
                });
            });
        }

        function renderMonth() {
            calendarTitle.textContent = formatMonth(currentDate);

            const ano = currentDate.getFullYear();
            const mes = currentDate.getMonth();

            const primeiroDia = new Date(ano, mes, 1);
            const ultimoDia = new Date(ano, mes + 1, 0);
            const inicioSemana = primeiroDia.getDay();
            const diasMes = ultimoDia.getDate();
            const ultimoDiaAnterior = new Date(ano, mes, 0).getDate();

            const diasSemana = ["Dom", "Seg", "Ter", "Qua", "Qui", "Sex", "Sáb"];

            let html = '<div class="calendar-month">';

            diasSemana.forEach(dia => {
                html += `<div class="calendar-weekday">${dia}</div>`;
            });

            const totalCelulas = Math.ceil((inicioSemana + diasMes) / 7) * 7;

            for (let i = 0; i < totalCelulas; i++) {
                let data;
                let numero;
                let outroMes = false;

                if (i < inicioSemana) {
                    numero = ultimoDiaAnterior - inicioSemana + i + 1;
                    data = new Date(ano, mes - 1, numero);
                    outroMes = true;
                } else if (i >= inicioSemana + diasMes) {
                    numero = i - inicioSemana - diasMes + 1;
                    data = new Date(ano, mes + 1, numero);
                    outroMes = true;
                } else {
                    numero = i - inicioSemana + 1;
                    data = new Date(ano, mes, numero);
                }

                const dataFormatada = formatDate(data);
                const hoje = dataFormatada === formatDate(new Date()) ? "today" : "";
                const classeOutroMes = outroMes ? "other-month" : "";
                const consultasDia = obterConsultasDoDia(data);

                html += `
                    <div class="calendar-day ${hoje} ${classeOutroMes}"
                         data-date="${dataFormatada}">
                        <div class="day-number">${numero}</div>
                `;

                consultasDia.slice(0, 3).forEach(consulta => {
                    html += `
                        <div class="calendar-event ${classeStatus(consulta.status)}"
                             data-appointment="${consulta.id}"
                             title="${escapar(consulta.paciente_nome)} - ${normalizarHora(consulta.horario_inicio)}">
                            ${normalizarHora(consulta.horario_inicio)}
                            ${escapar(consulta.paciente_nome)}
                        </div>
                    `;
                });

                if (consultasDia.length > 3) {
                    html += `<div class="calendar-more">+${consultasDia.length - 3} consultas</div>`;
                }

                html += "</div>";
            }

            html += "</div>";
            calendarContent.innerHTML = html;

            calendarContent.querySelectorAll(".calendar-day").forEach(day => {
                day.addEventListener("click", () => {
                    const [anoDia, mesDia, numeroDia] = day.dataset.date
                        .split("-")
                        .map(Number);

                    currentDate = new Date(anoDia, mesDia - 1, numeroDia);
                    currentView = "day";
                    atualizarBotoesVisualizacao();
                    renderCalendar();
                });
            });

            vincularEventos();
        }

        function renderWeek() {
            const inicio = new Date(currentDate);
            inicio.setDate(inicio.getDate() - inicio.getDay());

            const fim = new Date(inicio);
            fim.setDate(inicio.getDate() + 6);

            calendarTitle.textContent =
                `${formatShortDate(inicio)} - ${formatShortDate(fim)}`;

            const diasSemana = ["Dom", "Seg", "Ter", "Qua", "Qui", "Sex", "Sáb"];

            let html = '<div class="calendar-week">';
            html += '<div class="week-column"><div class="week-header">Hora</div>';

            for (let hora = 8; hora <= 18; hora++) {
                html += `<div class="week-time">${String(hora).padStart(2, "0")}:00</div>`;
            }

            html += "</div>";

            for (let dia = 0; dia < 7; dia++) {
                const data = new Date(inicio);
                data.setDate(inicio.getDate() + dia);

                html += `
                    <div class="week-column">
                        <div class="week-header">
                            ${diasSemana[dia]}
                            <strong>${data.getDate()}</strong>
                        </div>
                `;

                for (let hora = 8; hora <= 18; hora++) {
                    const consultas = obterConsultasDoDia(data).filter(consulta =>
                        Number(normalizarHora(consulta.horario_inicio).slice(0, 2)) === hora
                    );

                    html += '<div class="week-slot">';

                    consultas.forEach(consulta => {
                        html += `
                            <div class="week-event ${classeStatus(consulta.status)}"
                                 data-appointment="${consulta.id}">
                                <strong>${normalizarHora(consulta.horario_inicio)}</strong><br>
                                ${escapar(consulta.paciente_nome)}
                            </div>
                        `;
                    });

                    html += "</div>";
                }

                html += "</div>";
            }

            html += "</div>";
            calendarContent.innerHTML = html;
            vincularEventos();
        }

        function renderDay() {
            calendarTitle.textContent = currentDate.toLocaleDateString("pt-BR", {
                weekday: "long",
                day: "2-digit",
                month: "long",
                year: "numeric"
            });

            let html = '<div class="calendar-day-view">';

            for (let hora = 8; hora <= 18; hora++) {
                const consultas = obterConsultasDoDia(currentDate).filter(consulta =>
                    Number(normalizarHora(consulta.horario_inicio).slice(0, 2)) === hora
                );

                html += `
                    <div class="day-view-row">
                        <div class="day-view-time">${String(hora).padStart(2, "0")}:00</div>
                        <div class="day-view-content">
                `;

                if (!consultas.length) {
                    html += '<div class="empty-slot"></div>';
                } else {
                    consultas.forEach(consulta => {
                        html += `
                            <div class="day-view-event ${classeStatus(consulta.status)}"
                                 data-appointment="${consulta.id}">
                                <strong>${escapar(consulta.paciente_nome)}</strong><br>
                                ${escapar(consulta.profissional_nome)}
                                <br>
                                ${normalizarHora(consulta.horario_inicio)}
                                às ${normalizarHora(consulta.horario_fim)}
                                <br>
                                <small>${getStatusLabel(consulta.status)}</small>
                            </div>
                        `;
                    });
                }

                html += "</div></div>";
            }

            html += "</div>";
            calendarContent.innerHTML = html;
            vincularEventos();
        }

        function atualizarBotoesVisualizacao() {
            document.querySelectorAll("[data-view]").forEach(button => {
                button.classList.toggle(
                    "active",
                    button.dataset.view === currentView
                );
            });
        }

        function renderCalendar() {
            atualizarIndicadores();

            if (currentView === "month") renderMonth();
            if (currentView === "week") renderWeek();
            if (currentView === "day") renderDay();
        }

        async function atualizarAgenda() {
            await carregarConsultas();
            limparMensagem();
            renderCalendar();
        }

        previousPeriod.addEventListener("click", () => {
            if (currentView === "month") {
                currentDate.setDate(1);
                currentDate.setMonth(currentDate.getMonth() - 1);
            } else if (currentView === "week") {
                currentDate.setDate(currentDate.getDate() - 7);
            } else {
                currentDate.setDate(currentDate.getDate() - 1);
            }

            renderCalendar();
        });

        nextPeriod.addEventListener("click", () => {
            if (currentView === "month") {
                currentDate.setDate(1);
                currentDate.setMonth(currentDate.getMonth() + 1);
            } else if (currentView === "week") {
                currentDate.setDate(currentDate.getDate() + 7);
            } else {
                currentDate.setDate(currentDate.getDate() + 1);
            }

            renderCalendar();
        });

        todayButton.addEventListener("click", () => {
            currentDate = new Date();
            renderCalendar();
        });

        document.querySelectorAll("[data-view]").forEach(button => {
            button.addEventListener("click", () => {
                currentView = button.dataset.view;
                atualizarBotoesVisualizacao();
                renderCalendar();
            });
        });

        professionalFilter.addEventListener("change", renderCalendar);
        statusFilter.addEventListener("change", renderCalendar);

        professionalFilter.hidden = ehDentista;

        const botaoNovaConsulta = document.querySelector(
            '.agenda-heading a[href="cadastrar.html"]'
        );

        if (botaoNovaConsulta && !podeCadastrar) {
            botaoNovaConsulta.hidden = true;
            botaoNovaConsulta.style.setProperty("display", "none", "important");
        }

        try {
            await carregarProfissionais();
            await atualizarAgenda();
        } catch (erro) {
            console.error("Erro ao carregar agenda:", erro);
            renderEmpty("Não foi possível carregar as consultas. Verifique sua conexão com o servidor.");
            mostrarMensagem(erro.message, "danger");
        }
    });
})();
