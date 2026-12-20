/* ============================================
   CLÍNICA SORRISO PERFEITO
   CONSULTATIONS.JS
   Listagem e gerenciamento via API Django REST
============================================ */

(() => {
    "use strict";

    document.addEventListener("DOMContentLoaded", async () => {
        const API = window.AdminAuth;

        if (!API || !(await API.aguardarAutenticacao())) return;

        const usuario = API.obterUsuario();
        const ehDentista = usuario?.tipo === "DENTISTA";
        const podeAlterarStatus = ehDentista
            ? API.possuiPermissaoExplicita("agenda.change_consulta")
            : API.possuiPermissao("agenda.change_consulta");
        const podeCancelar = API.possuiPermissao("agenda.add_cancelamentoconsulta") && !ehDentista;

        const tableBody = document.getElementById("consultationsTableBody");
        const searchInput = document.getElementById("searchInput");
        const dateFilter = document.getElementById("dateFilter");
        const professionalFilter = document.getElementById("professionalFilter");
        const statusFilter = document.getElementById("statusFilter");
        const saveStatusButton = document.getElementById("saveStatus");

        const statusSelect = document.getElementById("newStatus");
        const statusModalElement = document.getElementById("statusModal");
        const detailsModalElement = document.getElementById("detailsModal");

        let consultations = [];
        let professionals = [];
        let selectedConsultationId = null;

        const STATUS_LABELS = {
            AGENDADA: "Agendada",
            CONFIRMADA: "Confirmada",
            EM_ANDAMENTO: "Em andamento",
            CONCLUIDA: "Concluída",
            CANCELADA: "Cancelada",
            FALTOU: "Não compareceu"
        };

        const STATUS_TRANSITIONS = {
            AGENDADA: ["CONFIRMADA", "CANCELADA", "FALTOU"],
            CONFIRMADA: ["EM_ANDAMENTO", "CANCELADA", "FALTOU"],
            EM_ANDAMENTO: ["CONCLUIDA", "FALTOU"],
            CONCLUIDA: [],
            CANCELADA: [],
            FALTOU: []
        };

        function obterTransicoesPermitidas(status) {
            const transicoes = STATUS_TRANSITIONS[status] || [];
            return transicoes.filter(item => item !== "CANCELADA");
        }

        function obterLista(resposta) {
            if (Array.isArray(resposta)) return resposta;
            if (Array.isArray(resposta?.results)) return resposta.results;
            return [];
        }

        function escapeHTML(value) {
            return String(value ?? "").replace(/[&<>"']/g, character => ({
                "&": "&amp;",
                "<": "&lt;",
                ">": "&gt;",
                '"': "&quot;",
                "'": "&#39;"
            })[character]);
        }

        function formatarErro(erro) {
            const dados = erro?.dados;

            if (typeof dados === "string") return dados;

            if (dados && typeof dados === "object") {
                return Object.entries(dados)
                    .map(([campo, mensagens]) => {
                        const texto = Array.isArray(mensagens)
                            ? mensagens.join(" ")
                            : String(mensagens);

                        return `${campo}: ${texto}`;
                    })
                    .join(" | ");
            }

            return erro?.message || "Não foi possível concluir a operação.";
        }

        function nomeStatus(status) {
            return STATUS_LABELS[status] || status || "Não informado";
        }

        function formatarDataBR(data) {
            if (!data) return "-";

            const partes = data.split("-");
            if (partes.length !== 3) return "-";

            return `${partes[2]}/${partes[1]}/${partes[0]}`;
        }

        function obterIniciais(nome) {
            return String(nome || "")
                .trim()
                .split(/\s+/)
                .slice(0, 2)
                .map(parte => parte.charAt(0))
                .join("")
                .toUpperCase();
        }

        function obterProfissional(id) {
            return professionals.find(
                profissional => String(profissional.id) === String(id)
            );
        }

        function obterEspecialidade(consulta) {
            const profissional = obterProfissional(consulta.profissional);

            return profissional?.especialidade_display
                || profissional?.especialidade
                || "-";
        }

        function normalizarConsulta(consulta) {
            return {
                ...consulta,
                paciente_nome: consulta.paciente_nome || `Paciente ${consulta.paciente}`,
                profissional_nome: consulta.profissional_nome || `Profissional ${consulta.profissional}`,
                horario_inicio: String(consulta.horario_inicio || "").slice(0, 5),
                horario_fim: String(consulta.horario_fim || "").slice(0, 5),
                especialidade: obterEspecialidade(consulta)
            };
        }

        function mostrarErro(mensagem) {
            console.error(mensagem);
            alert(mensagem);
        }

        async function carregarProfissionais() {
            try {
                const resposta = await API.requisicaoAPI("/consultas/profissionais/");
                professionals = obterLista(resposta);
            } catch (erro) {
                if (erro?.status !== 403) {
                    throw erro;
                }

                console.warn(
                    "Sem permissão para listar profissionais. A agenda continuará disponível."
                );

                professionals = [];
            }

            professionalFilter.innerHTML =
                '<option value="">Todos os profissionais</option>';

            professionals.forEach(profissional => {
                const option = document.createElement("option");
                option.value = String(profissional.id);
                option.textContent = profissional.nome_completo
                    || `Profissional ${profissional.id}`;

                professionalFilter.appendChild(option);
            });
        }

        async function carregarConsultas() {
            let pagina = 1;
            let resultados = [];

            while (true) {
                const resposta = await API.requisicaoAPI(
                    `/consultas/?page=${pagina}`
                );

                if (Array.isArray(resposta)) {
                    resultados = resposta;
                    break;
                }

                resultados = resultados.concat(obterLista(resposta));

                if (!resposta?.next) break;

                pagina += 1;

                if (pagina > 100) {
                    throw new Error("A consulta retornou páginas demais.");
                }
            }

            consultations = resultados.map(normalizarConsulta);
        }

        function atualizarIndicadores() {
            document.getElementById("totalCount").textContent =
                consultations.length;

            document.getElementById("pendingCount").textContent =
                consultations.filter(item => item.status === "AGENDADA").length;

            document.getElementById("completedCount").textContent =
                consultations.filter(item => item.status === "CONCLUIDA").length;

            document.getElementById("cancelledCount").textContent =
                consultations.filter(item => item.status === "CANCELADA").length;
        }

        function obterConsultasFiltradas() {
            const busca = searchInput.value.trim().toLowerCase();

            return consultations
                .filter(item => {
                    const paciente = String(item.paciente_nome || "").toLowerCase();
                    const profissional = String(item.profissional_nome || "").toLowerCase();

                    const correspondeBusca =
                        paciente.includes(busca) || profissional.includes(busca);

                    const correspondeData =
                        !dateFilter.value || item.data === dateFilter.value;

                    const correspondeProfissional =
                        !professionalFilter.value
                        || String(item.profissional) === professionalFilter.value;

                    const correspondeStatus =
                        !statusFilter.value || item.status === statusFilter.value;

                    return correspondeBusca
                        && correspondeData
                        && correspondeProfissional
                        && correspondeStatus;
                })
                .sort((a, b) => {
                    const dataA = `${a.data}T${a.horario_inicio}`;
                    const dataB = `${b.data}T${b.horario_inicio}`;

                    return dataA.localeCompare(dataB);
                });
        }

        function renderizarTabela() {
            const filtradas = obterConsultasFiltradas();

            atualizarIndicadores();

            if (!filtradas.length) {
                tableBody.innerHTML = `
                    <tr>
                        <td colspan="6">
                            <div class="empty-state">
                                <i class="bi bi-calendar-x"></i>
                                <h3>Nenhuma consulta encontrada</h3>
                                <p>Altere os filtros ou cadastre um novo agendamento.</p>
                            </div>
                        </td>
                    </tr>
                `;
            } else {
                tableBody.innerHTML = filtradas.map(item => {
                    const statusClasse = String(item.status || "")
                        .toLowerCase();

                    return `
                        <tr>
                            <td>
                                <div class="patient-cell">
                                    <div class="patient-avatar">
                                        ${escapeHTML(obterIniciais(item.paciente_nome))}
                                    </div>
                                    <div>
                                        <strong>${escapeHTML(item.paciente_nome)}</strong>
                                        <small>Consulta #${escapeHTML(item.id)}</small>
                                    </div>
                                </div>
                            </td>

                            <td>
                                <div class="professional-cell">
                                    <strong>${escapeHTML(item.profissional_nome)}</strong>
                                    <small>Profissional responsável</small>
                                </div>
                            </td>

                            <td>
                                <div class="appointment-date">
                                    <strong>${escapeHTML(formatarDataBR(item.data))}</strong>
                                    <small>${escapeHTML(item.horario_inicio)}</small>
                                </div>
                            </td>

                            <td>${escapeHTML(item.especialidade)}</td>

                            <td>
                                <span class="status-badge ${escapeHTML(statusClasse)}">
                                    ${escapeHTML(nomeStatus(item.status))}
                                </span>
                            </td>

                            <td>
                                <div class="action-buttons">
                                    <button class="action-btn"
                                            type="button"
                                            title="Visualizar"
                                            data-action="view"
                                            data-id="${escapeHTML(item.id)}">
                                        <i class="bi bi-eye"></i>
                                    </button>

                                    ${podeAlterarStatus && obterTransicoesPermitidas(item.status).length > 0 ? `
                                    <button class="action-btn"
                                            type="button"
                                            title="Alterar status"
                                            data-action="status"
                                            data-id="${escapeHTML(item.id)}">
                                        <i class="bi bi-pencil-square"></i>
                                    </button>
                                    ` : ""}

                                    ${podeCancelar && ["AGENDADA", "CONFIRMADA"].includes(item.status) ? `
                                    <button class="action-btn text-danger"
                                            type="button"
                                            title="Cancelar consulta"
                                            data-action="cancel"
                                            data-id="${escapeHTML(item.id)}">
                                        <i class="bi bi-x-circle"></i>
                                    </button>
                                    ` : ""}
                                </div>
                            </td>
                        </tr>
                    `;
                }).join("");
            }

            document.getElementById("resultsCount").textContent =
                `${filtradas.length} ${filtradas.length === 1
                    ? "consulta encontrada"
                    : "consultas encontradas"}`;
        }

        function mostrarDetalhes(id) {
            const consulta = consultations.find(
                item => String(item.id) === String(id)
            );

            if (!consulta) return;

            const informacoes = [
                ["bi-person", "Paciente", consulta.paciente_nome],
                ["bi-person-badge", "Profissional", consulta.profissional_nome],
                ["bi-clipboard2-pulse", "Especialidade", consulta.especialidade],
                ["bi-calendar", "Data", formatarDataBR(consulta.data)],
                ["bi-clock", "Horário", `${consulta.horario_inicio} às ${consulta.horario_fim}`],
                ["bi-clipboard-check", "Procedimento", consulta.procedimento],
                ["bi-info-circle", "Status", nomeStatus(consulta.status)],
                ["bi-chat-left-text", "Observações", consulta.observacoes || "Nenhuma observação"]
            ];

            document.getElementById("modalDetails").innerHTML =
                informacoes.map(([icone, titulo, valor]) => `
                    <div class="modal-info-item">
                        <i class="bi ${icone}"></i>
                        <div>
                            <strong>${escapeHTML(titulo)}</strong>
                            <span>${escapeHTML(valor)}</span>
                        </div>
                    </div>
                `).join("");

            bootstrap.Modal.getOrCreateInstance(detailsModalElement).show();
        }

        function abrirModalStatus(id) {
            if (!podeAlterarStatus) return;

            const consulta = consultations.find(
                item => String(item.id) === String(id)
            );

            if (!consulta) return;

            selectedConsultationId = consulta.id;

            const transicoes = obterTransicoesPermitidas(consulta.status);

            statusSelect.innerHTML = "";

            const opcaoAtual = document.createElement("option");
            opcaoAtual.value = consulta.status;
            opcaoAtual.textContent = `Status atual: ${nomeStatus(consulta.status)}`;
            statusSelect.appendChild(opcaoAtual);

            transicoes.forEach(status => {
                const option = document.createElement("option");
                option.value = status;
                option.textContent = nomeStatus(status);
                statusSelect.appendChild(option);
            });

            statusSelect.value = consulta.status;

            saveStatusButton.disabled = transicoes.length === 0;
            saveStatusButton.textContent = transicoes.length
                ? "Salvar alteração"
                : "Nenhuma alteração disponível";

            bootstrap.Modal.getOrCreateInstance(statusModalElement).show();
        }

        async function salvarStatus() {
            if (!podeAlterarStatus) return;

            const consulta = consultations.find(
                item => String(item.id) === String(selectedConsultationId)
            );

            if (!consulta) return;

            const novoStatus = statusSelect.value;

            if (novoStatus === consulta.status) {
                bootstrap.Modal.getOrCreateInstance(statusModalElement).hide();
                return;
            }

            if (!obterTransicoesPermitidas(consulta.status).includes(novoStatus)) {
                mostrarErro("Essa transição de status não é permitida.");
                return;
            }

            saveStatusButton.disabled = true;

            try {
                await API.requisicaoAPI(
                    `/consultas/${consulta.id}/`,
                    {
                        method: "PATCH",
                        body: { status: novoStatus }
                    }
                );

                bootstrap.Modal.getOrCreateInstance(statusModalElement).hide();
                await carregarConsultas();
                renderizarTabela();

            } catch (erro) {
                mostrarErro(formatarErro(erro));
            } finally {
                saveStatusButton.disabled = false;
            }
        }

        async function cancelarConsulta(id) {
            if (!podeCancelar) return;

            const consulta = consultations.find(
                item => String(item.id) === String(id)
            );

            if (!consulta || !["AGENDADA", "CONFIRMADA"].includes(consulta.status)) {
                return;
            }

            const motivo = window.prompt("Informe o motivo do cancelamento:");

            if (motivo === null) return;

            if (!motivo.trim()) {
                mostrarErro("O motivo do cancelamento é obrigatório.");
                return;
            }

            try {
                await API.requisicaoAPI(
                    `/consultas/${consulta.id}/`,
                    {
                        method: "DELETE",
                        body: { motivo: motivo.trim() }
                    }
                );

                await carregarConsultas();
                renderizarTabela();

            } catch (erro) {
                mostrarErro(formatarErro(erro));
            }
        }

        tableBody.addEventListener("click", event => {
            const button = event.target.closest("[data-action]");
            if (!button) return;

            const { action, id } = button.dataset;

            if (action === "view") mostrarDetalhes(id);
            if (action === "status") abrirModalStatus(id);
            if (action === "cancel") cancelarConsulta(id);
        });

        saveStatusButton.addEventListener("click", salvarStatus);

        searchInput.addEventListener("input", renderizarTabela);
        dateFilter.addEventListener("change", renderizarTabela);
        professionalFilter.addEventListener("change", renderizarTabela);
        statusFilter.addEventListener("change", renderizarTabela);

        document.getElementById("clearFilters").addEventListener("click", () => {
            searchInput.value = "";
            dateFilter.value = "";
            professionalFilter.value = "";
            statusFilter.value = "";

            renderizarTabela();
        });

        statusFilter.innerHTML = `
            <option value="">Todos os status</option>
            <option value="AGENDADA">Agendadas</option>
            <option value="CONFIRMADA">Confirmadas</option>
            <option value="EM_ANDAMENTO">Em andamento</option>
            <option value="CONCLUIDA">Concluídas</option>
            <option value="CANCELADA">Canceladas</option>
            <option value="FALTOU">Não compareceu</option>
        `;

        tableBody.innerHTML = `
            <tr>
                <td colspan="6" class="text-center py-4">
                    Carregando consultas...
                </td>
            </tr>
        `;

        try {
            await Promise.all([
                carregarProfissionais(),
                carregarConsultas()
            ]);

            consultations = consultations.map(normalizarConsulta);
            renderizarTabela();

        } catch (erro) {
            console.error("Erro ao carregar consultas:", erro);

            tableBody.innerHTML = `
                <tr>
                    <td colspan="6" class="text-center text-danger py-4">
                        Não foi possível carregar as consultas.
                        Verifique sua conexão e suas permissões.
                    </td>
                </tr>
            `;

            mostrarErro(formatarErro(erro));
        }
    });
})();
