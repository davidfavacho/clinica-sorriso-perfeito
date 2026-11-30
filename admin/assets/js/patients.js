/* ============================================
   PACIENTES - INTEGRAÇÃO COM API DJANGO
============================================ */

document.addEventListener("DOMContentLoaded", async () => {
    const auth = window.AdminAuth;

    if (!auth || !(await auth.aguardarAutenticacao())) {
        return;
    }

    const podeGerenciar = auth.possuiPermissao("pacientes.change_paciente");

    const elementos = {
        tabela: document.getElementById("patientsTableBody"),
        vazio: document.getElementById("patientsEmpty"),
        pesquisa: document.getElementById("patientSearch"),
        situacao: document.getElementById("patientStatusFilter"),
        limpar: document.getElementById("resetPatientFilters"),
        exportar: document.getElementById("exportPatients"),
        paginacao: document.getElementById("paginationInfo"),
        total: document.getElementById("totalPatients"),
        ativos: document.getElementById("activePatients"),
        inativos: document.getElementById("inactivePatients"),
        novos: document.getElementById("newPatients")
    };

    let pacientes = [];
    let pacientesFiltrados = [];

    function escapar(valor) {
        return String(valor ?? "").replace(/[&<>"']/g, caractere => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#039;"
        })[caractere]);
    }

    function normalizar(valor) {
        return String(valor ?? "")
            .normalize("NFD")
            .replace(/[\u0300-\u036f]/g, "")
            .toLowerCase()
            .trim();
    }

    function somenteNumeros(valor) {
        return String(valor ?? "").replace(/\D/g, "");
    }

    function formatarData(valor) {
        if (!valor) return "—";

        const data = new Date(valor);

        if (Number.isNaN(data.getTime())) return "—";

        return data.toLocaleDateString("pt-BR");
    }

    function formatarCPF(valor) {
        const cpf = somenteNumeros(valor);

        if (cpf.length !== 11) return valor || "—";

        return cpf.replace(
            /(\d{3})(\d{3})(\d{3})(\d{2})/,
            "$1.$2.$3-$4"
        );
    }

    function formatarTelefone(valor) {
        const numero = somenteNumeros(valor);

        if (numero.length === 11) {
            return numero.replace(
                /^(\d{2})(\d{5})(\d{4})$/,
                "($1) $2-$3"
            );
        }

        if (numero.length === 10) {
            return numero.replace(
                /^(\d{2})(\d{4})(\d{4})$/,
                "($1) $2-$3"
            );
        }

        return valor || "—";
    }

    function iniciais(nome) {
        return String(nome || "Paciente")
            .trim()
            .split(/\s+/)
            .slice(0, 2)
            .map(parte => parte.charAt(0).toUpperCase())
            .join("");
    }

    function exibirErro(mensagem) {
        console.error("Pacientes:", mensagem);

        if (elementos.tabela) {
            elementos.tabela.innerHTML = `
                <tr>
                    <td colspan="6" class="text-center py-4">
                        Não foi possível carregar os pacientes.
                        <br>
                        <small>${escapar(mensagem)}</small>
                    </td>
                </tr>
            `;
        }

        elementos.vazio.style.display = "none";
        elementos.paginacao.textContent = "Falha ao carregar dados";
    }

    function atualizarIndicadores() {
        const total = pacientes.length;
        const ativos = pacientes.filter(p => p.ativo !== false).length;
        const inativos = pacientes.filter(p => p.ativo === false).length;

        const agora = new Date();

        const novos = pacientes.filter(p => {
            if (!p.criado_em) return false;

            const data = new Date(p.criado_em);

            return data.getMonth() === agora.getMonth() &&
                   data.getFullYear() === agora.getFullYear();
        }).length;

        elementos.total.textContent = total;
        elementos.ativos.textContent = ativos;
        elementos.inativos.textContent = inativos;

        // O serializer do dentista não fornece criado_em.
        elementos.novos.textContent =
            pacientes.some(p => p.criado_em) ? novos : "—";
    }

    function renderizarPacientes(lista) {
        elementos.tabela.replaceChildren();

        if (!lista.length) {
            elementos.vazio.style.display = "block";
            elementos.paginacao.textContent = "Nenhum paciente encontrado";
            return;
        }

        elementos.vazio.style.display = "none";

        const fragmento = document.createDocumentFragment();

        lista.forEach(paciente => {
            const nome = escapar(paciente.nome_completo || "Paciente sem nome");
            const email = escapar(paciente.email || "E-mail não informado");
            const cpf = escapar(formatarCPF(paciente.cpf));
            const telefone = escapar(formatarTelefone(paciente.telefone));
            const cadastro = escapar(formatarData(paciente.criado_em));
            const ativo = paciente.ativo !== false;
            const status = ativo ? "Ativo" : "Inativo";
            const id = encodeURIComponent(paciente.id);

            const linha = document.createElement("tr");

            linha.dataset.name = paciente.nome_completo || "";
            linha.dataset.cpf = somenteNumeros(paciente.cpf);
            linha.dataset.phone = somenteNumeros(paciente.telefone);
            linha.dataset.status = ativo ? "ativo" : "inativo";

            const acoesEdicao = podeGerenciar
                ? `
                    <a href="./cadastrar.html?id=${id}"
                       class="patient-action-btn"
                       title="Editar paciente"
                       aria-label="Editar ${nome}">
                        <i class="bi bi-pencil"></i>
                    </a>
                `
                : "";

            const acaoExclusao = podeGerenciar
                ? `
                    <button type="button"
                            class="patient-action-btn delete"
                            data-delete-id="${escapar(paciente.id)}"
                            data-delete-name="${nome}"
                            title="Desativar paciente"
                            aria-label="Desativar ${nome}">
                        <i class="bi bi-trash"></i>
                    </button>
                `
                : "";

            linha.innerHTML = `
                <td>
                    <div class="patient-profile">
                        <div class="patient-avatar">${escapar(iniciais(paciente.nome_completo))}</div>
                        <div class="patient-profile-info">
                            <strong>${nome}</strong>
                            <span>${email}</span>
                        </div>
                    </div>
                </td>
                <td>${cpf}</td>
                <td>${telefone}</td>
                <td>${cadastro}</td>
                <td>
                    <span class="patient-status ${ativo ? "status-active" : "status-inactive"}">
                        ${status}
                    </span>
                </td>
                <td>
                    <div class="patient-actions">
                        <a href="./visualizar.html?id=${id}"
                           class="patient-action-btn"
                           title="Visualizar paciente"
                           aria-label="Visualizar ${nome}">
                            <i class="bi bi-eye"></i>
                        </a>
                        ${acoesEdicao}
                        ${acaoExclusao}
                    </div>
                </td>
            `;

            fragmento.appendChild(linha);
        });

        elementos.tabela.appendChild(fragmento);

        elementos.paginacao.textContent =
            `Exibindo ${lista.length} de ${pacientes.length} pacientes`;
    }

    function aplicarFiltros() {
        const termo = normalizar(elementos.pesquisa.value);
        const numeros = somenteNumeros(termo);
        const situacao = elementos.situacao.value;

        pacientesFiltrados = pacientes.filter(paciente => {
            const nome = normalizar(paciente.nome_completo);
            const cpf = somenteNumeros(paciente.cpf);
            const telefone = somenteNumeros(paciente.telefone);

            const correspondeTexto =
                !termo ||
                nome.includes(termo) ||
                (numeros && cpf.includes(numeros)) ||
                (numeros && telefone.includes(numeros));

            const status = paciente.ativo === false ? "inativo" : "ativo";
            const correspondeStatus = !situacao || status === situacao;

            return correspondeTexto && correspondeStatus;
        });

        renderizarPacientes(pacientesFiltrados);
    }

    async function carregarPacientes() {
        elementos.paginacao.textContent = "Carregando pacientes...";

        try {
            const resposta = await auth.requisicaoAPI("/pacientes/");

            pacientes = Array.isArray(resposta)
                ? resposta
                : Array.isArray(resposta?.results)
                    ? resposta.results
                    : [];

            atualizarIndicadores();
            aplicarFiltros();

        } catch (erro) {
            exibirErro(erro.message || "Erro de comunicação com a API.");
        }
    }

    async function excluirPaciente(id, nome) {
        const confirmar = async () => {
            try {
                await auth.requisicaoAPI(`/pacientes/${encodeURIComponent(id)}/`, {
                    method: "DELETE"
                });

                await carregarPacientes();

            } catch (erro) {
                alert(
                    erro.message ||
                    "Não foi possível desativar o paciente."
                );
            }
        };

        if (window.AdminModal) {
            window.AdminModal.open({
                title: "Desativar paciente",
                description: `Deseja realmente desativar ${nome}?`,
                content: "O paciente deixará de aparecer como ativo no sistema.",
                icon: "bi-exclamation-triangle",
                confirmText: "Desativar",
                cancelText: "Cancelar",
                onConfirm: confirmar
            });
        } else if (window.confirm(`Deseja desativar ${nome}?`)) {
            await confirmar();
        }
    }

    function exportarCSV() {
        const cabecalho = [
            "Nome",
            "CPF",
            "Telefone",
            "Data de cadastro",
            "Situação"
        ];

        const linhas = pacientesFiltrados.map(paciente => [
            paciente.nome_completo || "",
            paciente.cpf || "",
            paciente.telefone || "",
            formatarData(paciente.criado_em),
            paciente.ativo === false ? "Inativo" : "Ativo"
        ]);

        const conteudo = "\uFEFF" + [cabecalho, ...linhas]
            .map(linha => linha.map(valor =>
                `"${String(valor).replace(/"/g, '""')}"`
            ).join(";"))
            .join("\n");

        const arquivo = new Blob(
            [conteudo],
            { type: "text/csv;charset=utf-8;" }
        );

        const url = URL.createObjectURL(arquivo);
        const link = document.createElement("a");

        link.href = url;
        link.download = "pacientes-clinica-sorriso-perfeito.csv";
        link.click();

        URL.revokeObjectURL(url);
    }

    elementos.pesquisa.addEventListener("input", aplicarFiltros);
    elementos.situacao.addEventListener("change", aplicarFiltros);

    elementos.limpar.addEventListener("click", () => {
        elementos.pesquisa.value = "";
        elementos.situacao.value = "";
        aplicarFiltros();
    });

    elementos.exportar.addEventListener("click", exportarCSV);

    elementos.tabela.addEventListener("click", evento => {
        const botao = evento.target.closest("[data-delete-id]");

        if (!botao || !podeGerenciar) return;

        excluirPaciente(
            botao.dataset.deleteId,
            botao.dataset.deleteName
        );
    });

    await carregarPacientes();
});
