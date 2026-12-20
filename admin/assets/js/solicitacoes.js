/* ============================================
   CLÍNICA SORRISO PERFEITO
   SOLICITACOES.JS
   Gerenciamento de solicitações via API Django
============================================ */

(() => {
    "use strict";

    document.addEventListener("DOMContentLoaded", async () => {
        const API = window.AdminAuth;

        const tableBody = document.getElementById("requestsTableBody");
        const searchInput = document.getElementById("searchInput");
        const dateFilter = document.getElementById("dateFilter");
        const statusFilter = document.getElementById("statusFilter");
        const saveStatusButton = document.getElementById("saveStatus");
        const statusSelect = document.getElementById("newStatus");

        const statusModalElement = document.getElementById("statusModal");
        const detailsModalElement = document.getElementById("detailsModal");
        const confirmModalElement = document.getElementById("confirmRequestModal");
        const confirmButton = document.getElementById("confirmRequestButton");
        const patientMode = document.getElementById("confirmPatientMode");
        const patientSelect = document.getElementById("confirmPatient");
        const professionalSelect = document.getElementById("confirmProfessional");
        const patientGroup = document.getElementById("confirmExistingPatientGroup");
        const newPatientInfo = document.getElementById("confirmNewPatientInfo");

        if (!API || !(await API.aguardarAutenticacao())) return;

        const usuario = API.obterUsuario();
        const permissoes = Array.isArray(usuario?.permissoes)
            ? usuario.permissoes
            : [];

        const superusuarioAutorizado = usuario?.is_superuser === true;
        const temPermissao = codigo =>
            superusuarioAutorizado || permissoes.includes(codigo);

        const perfilAutorizado = ["ADMIN", "RECEP"].includes(usuario?.tipo);
        const podeVisualizar =
            perfilAutorizado &&
            temPermissao("solicitacoes.view_solicitacaoagendamento");

        const podeAlterarStatus =
            perfilAutorizado &&
            temPermissao("solicitacoes.change_solicitacaoagendamento");

        const podeConfirmar =
            podeAlterarStatus &&
            temPermissao("agenda.add_consulta") &&
            (
                temPermissao("pacientes.view_paciente") ||
                temPermissao("pacientes.add_paciente")
            );

        const podeVerPacientes = temPermissao("pacientes.view_paciente");
        const podeCriarPacientes = temPermissao("pacientes.add_paciente");

        if (!podeVisualizar) {
            tableBody.innerHTML = `
                <tr>
                    <td colspan="6">
                        <div class="empty-state">
                            <i class="bi bi-shield-lock"></i>
                            <h3>Acesso não autorizado</h3>
                            <p>Seu usuário não possui permissão para visualizar solicitações.</p>
                        </div>
                    </td>
                </tr>
            `;
            return;
        }

        let solicitacoes = [];
        let solicitacaoSelecionadaId = null;

        const STATUS_LABELS = {
            PENDENTE: "Pendente",
            EM_CONTATO: "Em contato",
            CONFIRMADA: "Confirmada",
            RECUSADA: "Recusada"
        };

        const STATUS_TRANSITIONS = {
            PENDENTE: ["EM_CONTATO", "RECUSADA"],
            EM_CONTATO: ["RECUSADA"],
            CONFIRMADA: [],
            RECUSADA: []
        };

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

            const partes = String(data).split("-");
            if (partes.length !== 3) return "-";

            return `${partes[2]}/${partes[1]}/${partes[0]}`;
        }

        function formatarHorario(horario) {
            return String(horario || "").slice(0, 5) || "-";
        }

        function formatarDataHora(dataHora) {
            if (!dataHora) return "-";

            const data = new Date(dataHora);

            if (Number.isNaN(data.getTime())) return "-";

            return new Intl.DateTimeFormat("pt-BR", {
                dateStyle: "short",
                timeStyle: "short"
            }).format(data);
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

        function obterTransicoesPermitidas(status) {
            return STATUS_TRANSITIONS[status] || [];
        }

        function obterSolicitacao(id) {
            return solicitacoes.find(
                item => String(item.id) === String(id)
            );
        }

        function obterWhatsApp(telefone) {
            let numero = String(telefone || "").replace(/\D/g, "");

            if (!numero) return null;

            if (!numero.startsWith("55")) {
                numero = `55${numero}`;
            }

            return numero;
        }

        function mostrarErro(mensagem) {
            console.error(mensagem);
            window.alert(mensagem);
        }

        async function carregarSolicitacoes() {
            let pagina = 1;
            let resultados = [];

            while (true) {
                const resposta = await API.requisicaoAPI(
                    `/solicitacoes/?page=${pagina}`
                );

                if (Array.isArray(resposta)) {
                    resultados = resposta;
                    break;
                }

                resultados = resultados.concat(obterLista(resposta));

                if (!resposta?.next) break;

                pagina += 1;

                if (pagina > 100) {
                    throw new Error("A API retornou páginas demais.");
                }
            }

            solicitacoes = resultados;
        }

        function atualizarIndicadores() {
            document.getElementById("totalCount").textContent =
                solicitacoes.length;

            document.getElementById("pendingCount").textContent =
                solicitacoes.filter(item => item.status === "PENDENTE").length;

            document.getElementById("confirmedCount").textContent =
                solicitacoes.filter(item => item.status === "CONFIRMADA").length;

            document.getElementById("refusedCount").textContent =
                solicitacoes.filter(item => item.status === "RECUSADA").length;
        }

        function obterSolicitacoesFiltradas() {
            const busca = searchInput.value.trim().toLowerCase();

            return solicitacoes
                .filter(item => {
                    const nome = String(item.nome_completo || "").toLowerCase();
                    const email = String(item.email || "").toLowerCase();
                    const telefone = String(item.telefone || "").toLowerCase();

                    const correspondeBusca =
                        nome.includes(busca) ||
                        email.includes(busca) ||
                        telefone.includes(busca);

                    const correspondeData =
                        !dateFilter.value ||
                        item.data_desejada === dateFilter.value;

                    const correspondeStatus =
                        !statusFilter.value ||
                        item.status === statusFilter.value;

                    return correspondeBusca &&
                        correspondeData &&
                        correspondeStatus;
                })
                .sort((a, b) => {
                    const dataA = `${a.data_desejada || ""}T${a.horario_desejado || ""}`;
                    const dataB = `${b.data_desejada || ""}T${b.horario_desejado || ""}`;

                    return dataA.localeCompare(dataB);
                });
        }

        function renderizarTabela() {
            const filtradas = obterSolicitacoesFiltradas();

            atualizarIndicadores();

            if (!filtradas.length) {
                tableBody.innerHTML = `
                    <tr>
                        <td colspan="6">
                            <div class="empty-state">
                                <i class="bi bi-inbox"></i>
                                <h3>Nenhuma solicitação encontrada</h3>
                                <p>Não há pedidos correspondentes aos filtros selecionados.</p>
                            </div>
                        </td>
                    </tr>
                `;
            } else {
                tableBody.innerHTML = filtradas.map(item => {
                    const statusClasse = String(item.status || "").toLowerCase();
                    const transicoes = obterTransicoesPermitidas(item.status);
                    const telefone = obterWhatsApp(item.telefone);

                    return `
                        <tr>
                            <td>
                                <div class="request-person-cell">
                                    <div class="request-avatar">
                                        ${escapeHTML(obterIniciais(item.nome_completo))}
                                    </div>
                                    <div class="request-person">
                                        <strong>${escapeHTML(item.nome_completo)}</strong>
                                        <small>${escapeHTML(item.email)}</small>
                                    </div>
                                </div>
                            </td>

                            <td>${escapeHTML(item.tratamento || "-")}</td>

                            <td>
                                <div class="request-date">
                                    <strong>${escapeHTML(formatarDataBR(item.data_desejada))}</strong>
                                    <small>${escapeHTML(formatarHorario(item.horario_desejado))}</small>
                                </div>
                            </td>

                            <td>${escapeHTML(formatarDataHora(item.criado_em))}</td>

                            <td>
                                <span class="request-status ${escapeHTML(statusClasse)}">
                                    ${escapeHTML(item.status_display || nomeStatus(item.status))}
                                </span>
                            </td>

                            <td>
                                <div class="request-actions">
                                    <button class="request-action-btn"
                                            type="button"
                                            title="Visualizar detalhes"
                                            aria-label="Visualizar solicitação"
                                            data-action="view"
                                            data-id="${escapeHTML(item.id)}">
                                        <i class="bi bi-eye"></i>
                                    </button>

                                    ${telefone ? `
                                    <a class="request-action-btn"
                                       href="https://wa.me/${escapeHTML(telefone)}"
                                       target="_blank"
                                       rel="noopener noreferrer"
                                       title="Contato pelo WhatsApp"
                                       aria-label="Contato pelo WhatsApp">
                                        <i class="bi bi-whatsapp"></i>
                                    </a>
                                    ` : ""}

                                    ${podeConfirmar && ["PENDENTE", "EM_CONTATO"].includes(item.status) ? `
                                    <button class="request-action-btn"
                                            type="button"
                                            title="Confirmar e criar consulta"
                                            aria-label="Confirmar solicitação e criar consulta"
                                            data-action="confirm"
                                            data-id="${escapeHTML(item.id)}">
                                        <i class="bi bi-calendar-check"></i>
                                    </button>
                                    ` : ""}

                                    ${podeAlterarStatus && transicoes.length ? `
                                    <button class="request-action-btn"
                                            type="button"
                                            title="Atualizar status"
                                            aria-label="Atualizar status"
                                            data-action="status"
                                            data-id="${escapeHTML(item.id)}">
                                        <i class="bi bi-pencil-square"></i>
                                    </button>
                                    ` : ""}
                                </div>
                            </td>
                        </tr>
                    `;
                }).join("");
            }

            document.getElementById("resultsCount").textContent =
                `${filtradas.length} ${
                    filtradas.length === 1
                        ? "solicitação encontrada"
                        : "solicitações encontradas"
                }`;
        }

        function mostrarDetalhes(id) {
            const solicitacao = obterSolicitacao(id);

            if (!solicitacao) return;

            const informacoes = [
                ["bi-person", "Nome completo", solicitacao.nome_completo],
                ["bi-envelope", "E-mail", solicitacao.email],
                ["bi-telephone", "Telefone", solicitacao.telefone],
                ["bi-clipboard2-pulse", "Tratamento desejado", solicitacao.tratamento],
                ["bi-calendar", "Data desejada", formatarDataBR(solicitacao.data_desejada)],
                ["bi-clock", "Horário desejado", formatarHorario(solicitacao.horario_desejado)],
                ["bi-info-circle", "Status", solicitacao.status_display || nomeStatus(solicitacao.status)],
                ["bi-calendar-check", "Recebida em", formatarDataHora(solicitacao.criado_em)],
                ["bi-shield-check", "Consentimento de privacidade", solicitacao.consentimento ? "Aceito" : "Não informado"]
            ];

            document.getElementById("modalDetails").innerHTML = `
                ${informacoes.map(([icone, titulo, valor]) => `
                    <div class="modal-info-item">
                        <i class="bi ${icone}"></i>
                        <div>
                            <strong>${escapeHTML(titulo)}</strong>
                            <span>${escapeHTML(valor || "-")}</span>
                        </div>
                    </div>
                `).join("")}

                <div class="modal-info-item full-width">
                    <i class="bi bi-chat-left-text"></i>
                    <div class="w-100">
                        <strong>Observações</strong>
                        <div class="request-modal-note">${escapeHTML(solicitacao.observacoes || "Nenhuma observação informada.")}</div>
                    </div>
                </div>
            `;

            const numero = obterWhatsApp(solicitacao.telefone);
            const whatsappLink = document.getElementById("whatsappLink");

            if (numero) {
                whatsappLink.href = `https://wa.me/${numero}`;
                whatsappLink.classList.remove("disabled");
                whatsappLink.removeAttribute("aria-disabled");
            } else {
                whatsappLink.href = "#";
                whatsappLink.classList.add("disabled");
                whatsappLink.setAttribute("aria-disabled", "true");
            }

            bootstrap.Modal.getOrCreateInstance(detailsModalElement).show();
        }

        function abrirModalStatus(id) {
            if (!podeAlterarStatus) return;

            const solicitacao = obterSolicitacao(id);

            if (!solicitacao) return;

            const transicoes = obterTransicoesPermitidas(solicitacao.status);

            if (!transicoes.length) return;

            solicitacaoSelecionadaId = solicitacao.id;

            document.getElementById("statusRequestName").textContent =
                `Solicitante: ${solicitacao.nome_completo}`;

            statusSelect.innerHTML = "";

            const opcaoAtual = document.createElement("option");
            opcaoAtual.value = solicitacao.status;
            opcaoAtual.textContent = `Status atual: ${nomeStatus(solicitacao.status)}`;
            statusSelect.appendChild(opcaoAtual);

            transicoes.forEach(status => {
                const option = document.createElement("option");
                option.value = status;
                option.textContent = nomeStatus(status);
                statusSelect.appendChild(option);
            });

            statusSelect.value = solicitacao.status;
            saveStatusButton.disabled = false;
            saveStatusButton.textContent = "Salvar alteração";

            bootstrap.Modal.getOrCreateInstance(statusModalElement).show();
        }

        async function carregarColecao(endpoint) {
            let pagina = 1;
            let resultados = [];

            while (true) {
                const resposta = await API.requisicaoAPI(
                    `${endpoint}?page=${pagina}`
                );

                if (Array.isArray(resposta)) {
                    return resultados.concat(resposta);
                }

                resultados = resultados.concat(obterLista(resposta));
                if (!resposta?.next) return resultados;

                pagina += 1;
                if (pagina > 100) {
                    throw new Error("A API retornou páginas demais.");
                }
            }
        }

        function preencherSelect(elemento, itens, textoVazio, rotulo) {
            elemento.replaceChildren();

            const inicial = document.createElement("option");
            inicial.value = "";
            inicial.textContent = textoVazio;
            elemento.appendChild(inicial);

            itens.forEach(item => {
                const opcao = document.createElement("option");
                opcao.value = item.id;
                opcao.textContent = rotulo(item);
                elemento.appendChild(opcao);
            });
        }

        function atualizarModoPaciente() {
            const modo = patientMode.value;
            const usarExistente = modo === "existing";

            patientGroup.classList.toggle("d-none", !usarExistente);
            newPatientInfo.classList.toggle("d-none", usarExistente);
        }

        async function abrirModalConfirmacao(id) {
            if (!podeConfirmar) return;

            const solicitacao = obterSolicitacao(id);
            if (!solicitacao || !["PENDENTE", "EM_CONTATO"].includes(solicitacao.status)) return;

            solicitacaoSelecionadaId = solicitacao.id;
            document.getElementById("confirmRequestName").textContent =
                `Solicitante: ${solicitacao.nome_completo}`;

            document.getElementById("confirmDate").value =
                solicitacao.data_desejada || "";
            document.getElementById("confirmStart").value =
                formatarHorario(solicitacao.horario_desejado) === "-"
                    ? ""
                    : formatarHorario(solicitacao.horario_desejado);
            document.getElementById("confirmEnd").value = "";
            document.getElementById("confirmProcedure").value =
                solicitacao.tratamento || "";
            document.getElementById("confirmObservations").value =
                solicitacao.observacoes || "";

            patientMode.replaceChildren();

            if (podeVerPacientes) {
                const existente = document.createElement("option");
                existente.value = "existing";
                existente.textContent = "Selecionar paciente cadastrado";
                patientMode.appendChild(existente);
            }

            if (podeCriarPacientes) {
                const novo = document.createElement("option");
                novo.value = "new";
                novo.textContent = "Cadastrar novo paciente com os dados da solicitação";
                patientMode.appendChild(novo);
            }

            if (!patientMode.options.length) {
                mostrarErro("Seu usuário não possui permissão para consultar ou cadastrar pacientes.");
                return;
            }

            patientMode.value = podeVerPacientes ? "existing" : "new";
            atualizarModoPaciente();

            confirmButton.disabled = true;
            confirmButton.textContent = "Carregando cadastros...";

            let cadastrosCarregados = false;

            try {
                const tarefas = [
                    carregarColecao("/consultas/profissionais/")
                ];

                if (podeVerPacientes) {
                    tarefas.push(carregarColecao("/pacientes/"));
                }

                const resultados = await Promise.all(tarefas);
                const profissionais = resultados[0].filter(item => item.ativo === true);

                preencherSelect(
                    professionalSelect,
                    profissionais,
                    profissionais.length ? "Selecione o profissional" : "Nenhum profissional ativo disponível",
                    item => `${item.nome_completo} — ${item.cro || "CRO não informado"}`
                );

                if (podeVerPacientes) {
                    const pacientes = resultados[1].filter(item => item.ativo === true);

                    preencherSelect(
                        patientSelect,
                        pacientes,
                        pacientes.length ? "Selecione o paciente" : "Nenhum paciente ativo disponível",
                        item => `${item.nome_completo} — ${item.telefone || "Sem telefone"}`
                    );

                    if (!pacientes.length) {
                        throw new Error("Não há pacientes ativos disponíveis para selecionar.");
                    }
                } else {
                    preencherSelect(patientSelect, [], "Consulta de pacientes não permitida", item => item.nome_completo);
                }

                if (!profissionais.length) {
                    throw new Error("Não há profissionais ativos disponíveis para selecionar.");
                }

                cadastrosCarregados = true;
                bootstrap.Modal.getOrCreateInstance(confirmModalElement).show();

            } catch (erro) {
                mostrarErro(formatarErro(erro));
            } finally {
                confirmButton.disabled = !cadastrosCarregados;
                confirmButton.textContent = cadastrosCarregados
                    ? "Confirmar e criar consulta"
                    : "Não foi possível carregar os cadastros";
            }
        }

        async function confirmarSolicitacao() {
            if (!podeConfirmar) return;

            const solicitacao = obterSolicitacao(solicitacaoSelecionadaId);
            if (!solicitacao || !["PENDENTE", "EM_CONTATO"].includes(solicitacao.status)) return;

            const modo = patientMode.value;
            const dados = {
                profissional: professionalSelect.value,
                data: document.getElementById("confirmDate").value,
                horario_inicio: document.getElementById("confirmStart").value,
                horario_fim: document.getElementById("confirmEnd").value,
                procedimento: document.getElementById("confirmProcedure").value.trim(),
                observacoes: document.getElementById("confirmObservations").value.trim()
            };

            if (modo === "existing") {
                if (!patientSelect.value) {
                    mostrarErro("Selecione um paciente cadastrado.");
                    return;
                }
                dados.paciente_id = Number(patientSelect.value);
            } else {
                dados.criar_paciente = true;
            }

            if (
                !dados.profissional ||
                !dados.data ||
                !dados.horario_inicio ||
                !dados.horario_fim ||
                !dados.procedimento
            ) {
                mostrarErro("Preencha profissional, data, horários e procedimento.");
                return;
            }

            if (dados.horario_fim <= dados.horario_inicio) {
                mostrarErro("O horário de término deve ser posterior ao início.");
                return;
            }

            confirmButton.disabled = true;
            confirmButton.textContent = "Confirmando...";

            try {
                await API.requisicaoAPI(
                    `/solicitacoes/${solicitacao.id}/confirmar/`,
                    {
                        method: "POST",
                        body: dados
                    }
                );

                bootstrap.Modal.getOrCreateInstance(confirmModalElement).hide();
                await carregarSolicitacoes();
                renderizarTabela();
                window.alert("Solicitação confirmada e consulta criada na agenda.");

            } catch (erro) {
                mostrarErro(formatarErro(erro));
            } finally {
                confirmButton.disabled = false;
                confirmButton.textContent = "Confirmar e criar consulta";
            }
        }

        async function salvarStatus() {
            if (!podeAlterarStatus) return;

            const solicitacao = obterSolicitacao(solicitacaoSelecionadaId);

            if (!solicitacao) return;

            const novoStatus = statusSelect.value;

            if (novoStatus === solicitacao.status) {
                bootstrap.Modal.getOrCreateInstance(statusModalElement).hide();
                return;
            }

            if (!obterTransicoesPermitidas(solicitacao.status).includes(novoStatus)) {
                mostrarErro("Essa transição de status não é permitida.");
                return;
            }

            saveStatusButton.disabled = true;

            try {
                await API.requisicaoAPI(
                    `/solicitacoes/${solicitacao.id}/`,
                    {
                        method: "PATCH",
                        body: { status: novoStatus }
                    }
                );

                bootstrap.Modal.getOrCreateInstance(statusModalElement).hide();

                await carregarSolicitacoes();
                renderizarTabela();

            } catch (erro) {
                mostrarErro(formatarErro(erro));
            } finally {
                saveStatusButton.disabled = false;
            }
        }

        tableBody.addEventListener("click", event => {
            const button = event.target.closest("button[data-action]");
            if (!button) return;

            const { action, id } = button.dataset;

            if (action === "view") mostrarDetalhes(id);
            if (action === "status") abrirModalStatus(id);
            if (action === "confirm") abrirModalConfirmacao(id);
        });

        saveStatusButton.addEventListener("click", salvarStatus);
        confirmButton.addEventListener("click", confirmarSolicitacao);
        patientMode.addEventListener("change", atualizarModoPaciente);

        searchInput.addEventListener("input", renderizarTabela);
        dateFilter.addEventListener("change", renderizarTabela);
        statusFilter.addEventListener("change", renderizarTabela);

        document.getElementById("clearFilters").addEventListener("click", () => {
            searchInput.value = "";
            dateFilter.value = "";
            statusFilter.value = "";
            renderizarTabela();
        });

        tableBody.innerHTML = `
            <tr>
                <td colspan="6" class="text-center py-4">
                    Carregando solicitações...
                </td>
            </tr>
        `;

        try {
            await carregarSolicitacoes();
            renderizarTabela();

        } catch (erro) {
            console.error("Erro ao carregar solicitações:", erro);

            tableBody.innerHTML = `
                <tr>
                    <td colspan="6">
                        <div class="empty-state">
                            <i class="bi bi-exclamation-triangle"></i>
                            <h3>Não foi possível carregar as solicitações</h3>
                            <p>Verifique sua conexão e suas permissões de acesso.</p>
                        </div>
                    </td>
                </tr>
            `;

            mostrarErro(formatarErro(erro));
        }
    });
})();
