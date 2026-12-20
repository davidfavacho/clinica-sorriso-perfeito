document.addEventListener("DOMContentLoaded", async () => {
    const elements = {
        date: document.getElementById("dashboardDate"),
        patients: document.getElementById("totalPatients"),
        appointments: document.getElementById("totalAppointments"),
        professionals: document.getElementById("totalProfessionals"),
        revenue: document.getElementById("totalRevenue"),
        appointmentTable: document.getElementById("todayAppointments"),
        completedCount: document.getElementById("completedCount"),
        pendingCount: document.getElementById("pendingCount"),
        cancelledCount: document.getElementById("cancelledCount"),
        absenceCount: document.getElementById("absenceCount"),
        completedProgress: document.getElementById("completedProgress"),
        pendingProgress: document.getElementById("pendingProgress"),
        cancelledProgress: document.getElementById("cancelledProgress"),
        absenceProgress: document.getElementById("absenceProgress"),
        summaryTotal: document.getElementById("appointmentsSummaryTotal"),
        activityPatients: document.getElementById("activityPatients"),
        activityAppointments: document.getElementById("activityAppointments"),
        activityProfessionals: document.getElementById("activityProfessionals"),
        activityFinance: document.getElementById("activityFinance")
    };

    function formatCurrency(value) {
        return Number(value || 0).toLocaleString("pt-BR", {
            style: "currency",
            currency: "BRL"
        });
    }

    function escapeHTML(value) {
        return String(value ?? "").replace(/[&<>"']/g, character => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#039;"
        })[character]);
    }

    function atualizarData(dataReferencia) {
        let data;

        if (dataReferencia) {
            const [ano, mes, dia] = dataReferencia.split("-").map(Number);
            data = new Date(ano, mes - 1, dia);
        } else {
            data = new Date();
        }

        elements.date.textContent = data.toLocaleDateString("pt-BR", {
            day: "2-digit",
            month: "long",
            year: "numeric"
        });
    }

    function mostrarSemAcesso(elemento) {
        if (elemento) elemento.textContent = "Sem acesso";
    }

    function atualizarIndicadores(dados) {
        const pacientes = dados.pacientes;
        const profissionais = dados.profissionais;
        const agenda = dados.agenda;
        const financeiro = dados.financeiro;

        elements.patients.textContent = pacientes.acesso
            ? pacientes.total.toLocaleString("pt-BR")
            : "—";

        elements.appointments.textContent = agenda.acesso
            ? agenda.total_hoje.toLocaleString("pt-BR")
            : "—";

        elements.professionals.textContent = profissionais.acesso
            ? profissionais.ativos.toLocaleString("pt-BR")
            : "—";

        elements.revenue.textContent = financeiro.acesso
            ? formatCurrency(financeiro.pagamentos_liquidos)
            : "Sem acesso";

        atualizarResumo(agenda);
        atualizarAgenda(agenda);
        atualizarVisaoGeral(pacientes, agenda, profissionais, financeiro);
        atualizarData(dados.data_referencia);
    }

    function atualizarResumo(agenda) {
        const elementos = [
            elements.completedCount,
            elements.pendingCount,
            elements.cancelledCount,
            elements.absenceCount,
            elements.summaryTotal
        ];

        if (!agenda.acesso || !agenda.resumo) {
            elementos.forEach(mostrarSemAcesso);

            elements.completedProgress.style.width = "0%";
            elements.pendingProgress.style.width = "0%";
            elements.cancelledProgress.style.width = "0%";
            elements.absenceProgress.style.width = "0%";
            return;
        }

        const resumo = agenda.resumo;
        const total = agenda.total_hoje;

        elements.completedCount.textContent = resumo.realizadas;
        elements.pendingCount.textContent = resumo.pendentes;
        elements.cancelledCount.textContent = resumo.canceladas;
        elements.absenceCount.textContent = resumo.faltas;
        elements.summaryTotal.textContent = total;

        const percentual = valor => total ? (valor / total) * 100 : 0;

        elements.completedProgress.style.width =
            `${percentual(resumo.realizadas)}%`;
        elements.pendingProgress.style.width =
            `${percentual(resumo.pendentes)}%`;
        elements.cancelledProgress.style.width =
            `${percentual(resumo.canceladas)}%`;
        elements.absenceProgress.style.width =
            `${percentual(resumo.faltas)}%`;
    }

    function obterStatus(status) {
        const mapa = {
            CONCLUIDA: { label: "Realizada", classe: "status-success" },
            EM_ANDAMENTO: { label: "Em atendimento", classe: "status-info" },
            CANCELADA: { label: "Cancelada", classe: "status-danger" },
            FALTOU: { label: "Faltou", classe: "status-danger" },
            CONFIRMADA: { label: "Confirmada", classe: "status-info" },
            AGENDADA: { label: "Aguardando", classe: "status-warning" }
        };

        return mapa[status] || {
            label: status || "Não informado",
            classe: "status-warning"
        };
    }

    function atualizarAgenda(agenda) {
        if (!agenda.acesso) {
            elements.appointmentTable.innerHTML = `
                <tr>
                    <td colspan="5" class="dashboard-empty">
                        Sem acesso à agenda.
                    </td>
                </tr>
            `;
            return;
        }

        const consultas = agenda.consultas || [];

        if (!consultas.length) {
            elements.appointmentTable.innerHTML = `
                <tr>
                    <td colspan="5" class="dashboard-empty">
                        <i class="bi bi-calendar2-x"></i>
                        Nenhuma consulta cadastrada para hoje.
                    </td>
                </tr>
            `;
            return;
        }

        elements.appointmentTable.innerHTML = consultas
            .slice(0, 8)
            .map(consulta => {
                const status = obterStatus(consulta.status);

                return `
                    <tr>
                        <td>
                            <strong>${escapeHTML(consulta.horario_inicio || "--:--")}</strong>
                        </td>
                        <td class="patient-name">
                            ${escapeHTML(consulta.paciente)}
                        </td>
                        <td>${escapeHTML(consulta.profissional)}</td>
                        <td>${escapeHTML(consulta.procedimento)}</td>
                        <td>
                            <span class="dashboard-status ${status.classe}">
                                ${escapeHTML(status.label)}
                            </span>
                        </td>
                    </tr>
                `;
            })
            .join("");
    }

    function atualizarVisaoGeral(pacientes, agenda, profissionais, financeiro) {
        elements.activityPatients.textContent = pacientes.acesso
            ? `${pacientes.total} paciente(s) disponível(is) no sistema.`
            : "Sem acesso aos pacientes.";

        elements.activityAppointments.textContent = agenda.acesso
            ? `${agenda.total_hoje} consulta(s) agendada(s) para hoje.`
            : "Sem acesso à agenda.";

        elements.activityProfessionals.textContent = profissionais.acesso
            ? `${profissionais.ativos} profissional(is) ativo(s) no sistema.`
            : "Sem acesso aos profissionais.";

        elements.activityFinance.textContent = financeiro.acesso
            ? `${financeiro.quantidade_registros} registro(s) de pagamento encontrado(s).`
            : "Sem acesso ao financeiro.";
    }

    function mostrarErro(erro) {
        console.error("Erro ao carregar o dashboard:", erro);

        [
            elements.patients,
            elements.appointments,
            elements.professionals,
            elements.revenue
        ].forEach(elemento => {
            elemento.textContent = "Indisponível";
        });

        elements.appointmentTable.innerHTML = `
            <tr>
                <td colspan="5" class="dashboard-empty">
                    Não foi possível carregar os dados da agenda.
                </td>
            </tr>
        `;

        [
            elements.activityPatients,
            elements.activityAppointments,
            elements.activityProfessionals,
            elements.activityFinance
        ].forEach(elemento => {
            elemento.textContent = "Não foi possível carregar os dados.";
        });
    }

    try {
        const usuario = await window.AdminAuth?.verificarSessao();

        if (!usuario) return;

        const dados = await window.AdminAuth.requisicaoAPI("/dashboard/");
        atualizarIndicadores(dados);

    } catch (erro) {
        mostrarErro(erro);
    }
});
