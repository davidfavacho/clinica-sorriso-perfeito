/* ============================================
   CLÍNICA SORRISO PERFEITO
   APPOINTMENTS.JS - CADASTRO DE CONSULTAS
   Integração com a API Django REST
============================================ */

(() => {
    "use strict";

    document.addEventListener("DOMContentLoaded", async () => {
        if (!(await window.AdminAuth.aguardarAutenticacao())) return;

        const API = window.AdminAuth;
        const usuario = API.obterUsuario();
        const ehDentista = usuario?.tipo === "DENTISTA";

        const form = document.getElementById("appointmentForm");
        const patientSelect = document.getElementById("patient");
        const professionalSelect = document.getElementById("professional");
        const specialtySelect = document.getElementById("specialty");
        const dateInput = document.getElementById("date");
        const timeInput = document.getElementById("time");
        const durationSelect = document.getElementById("duration");
        const statusSelect = document.getElementById("status");
        const availabilityMessage = document.getElementById("availabilityMessage");

        const params = new URLSearchParams(window.location.search);
        const editingId = params.get("id");

        const permissaoNecessaria = editingId
            ? "agenda.change_consulta"
            : "agenda.add_consulta";

        if (ehDentista || !API.possuiPermissao(permissaoNecessaria)) {
            alert("Você não possui permissão para esta operação.");
            window.location.href = "consultas.html";
            return;
        }

        let patients = [];
        let professionals = [];
        let editingAppointment = null;

        const STATUS_LABELS = {
            AGENDADA: "Agendada",
            CONFIRMADA: "Confirmada",
            EM_ANDAMENTO: "Em andamento",
            CONCLUIDA: "Concluída",
            CANCELADA: "Cancelada",
            FALTOU: "Faltou"
        };

        function obterLista(resposta) {
            if (Array.isArray(resposta)) return resposta;
            if (Array.isArray(resposta?.results)) return resposta.results;
            return [];
        }

        function mostrarErro(mensagem) {
            availabilityMessage.className = "availability-message unavailable";
            availabilityMessage.textContent = mensagem;
        }

        function mostrarSucesso(mensagem) {
            availabilityMessage.className = "availability-message available";
            availabilityMessage.textContent = mensagem;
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

        function adicionarOpcao(select, value, label) {
            const option = document.createElement("option");
            option.value = String(value);
            option.textContent = label;
            select.appendChild(option);
        }

        function nomePaciente(paciente) {
            return paciente.nome_completo || `Paciente ${paciente.id}`;
        }

        function nomeProfissional(profissional) {
            return profissional.nome_completo || `Profissional ${profissional.id}`;
        }

        async function carregarPacientes() {
            const resposta = await API.requisicaoAPI("/pacientes/");
            patients = obterLista(resposta).filter(item => item.ativo === true);

            patientSelect.innerHTML = "";
            adicionarOpcao(patientSelect, "", "Selecione um paciente");

            patients.forEach(paciente => {
                adicionarOpcao(
                    patientSelect,
                    paciente.id,
                    nomePaciente(paciente)
                );
            });
        }

        async function carregarProfissionais() {
            const resposta = await API.requisicaoAPI("/consultas/profissionais/");
            professionals = obterLista(resposta).filter(item => item.ativo === true);

            professionalSelect.innerHTML = "";
            adicionarOpcao(
                professionalSelect,
                "",
                "Selecione um profissional"
            );

            professionals.forEach(profissional => {
                adicionarOpcao(
                    professionalSelect,
                    profissional.id,
                    nomeProfissional(profissional)
                );
            });
        }

        function carregarEspecialidade() {
            const profissional = professionals.find(
                item => String(item.id) === professionalSelect.value
            );

            specialtySelect.innerHTML = "";
            adicionarOpcao(
                specialtySelect,
                "",
                "Selecione uma especialidade"
            );

            if (!profissional) return;

            const codigo = profissional.especialidade || "";
            const descricao = profissional.especialidade_display || codigo;

            adicionarOpcao(specialtySelect, codigo, descricao);
            specialtySelect.value = codigo;
        }

        function formatarDataBR(data) {
            if (!data) return "Não definida";

            const [ano, mes, dia] = data.split("-");
            return `${dia}/${mes}/${ano}`;
        }

        function atualizarResumo() {
            document.getElementById("summaryPatient").textContent =
                patientSelect.selectedOptions[0]?.textContent || "Não selecionado";

            document.getElementById("summaryProfessional").textContent =
                professionalSelect.selectedOptions[0]?.textContent || "Não selecionado";

            document.getElementById("summaryDate").textContent =
                formatarDataBR(dateInput.value);

            document.getElementById("summaryTime").textContent =
                timeInput.value || "Não definido";
        }

        function atualizarPreviaPaciente() {
            const selecionado = patientSelect.selectedOptions[0];
            const preview = document.getElementById("patientPreview");

            preview.hidden = !patientSelect.value;

            if (patientSelect.value) {
                document.getElementById("patientPreviewName").textContent =
                    selecionado?.textContent || "Paciente";
            }
        }

        function calcularHorarioFim(horario, duracao) {
            const [horas, minutos] = horario.split(":").map(Number);
            const total = horas * 60 + minutos + Number(duracao);

            if (total >= 24 * 60) {
                throw new Error("O horário final ultrapassa o limite do dia.");
            }

            const horaFinal = String(Math.floor(total / 60)).padStart(2, "0");
            const minutoFinal = String(total % 60).padStart(2, "0");

            return `${horaFinal}:${minutoFinal}:00`;
        }

        function calcularDuracao(inicio, fim) {
            const [hi, mi] = inicio.split(":").map(Number);
            const [hf, mf] = fim.split(":").map(Number);

            return (hf * 60 + mf) - (hi * 60 + mi);
        }

        function configurarStatus(status = "AGENDADA") {
            statusSelect.innerHTML = "";
            adicionarOpcao(
                statusSelect,
                status,
                STATUS_LABELS[status] || status
            );

            statusSelect.value = status;
            statusSelect.disabled = true;
        }

        async function carregarConsultaParaEdicao() {
            if (!editingId) {
                configurarStatus("AGENDADA");
                return;
            }

            editingAppointment = await API.requisicaoAPI(
                `/consultas/${editingId}/`
            );

            // Garante que os registros relacionados apareçam mesmo
            // se não estiverem presentes na lista de registros ativos.
            if (!patients.some(p => String(p.id) === String(editingAppointment.paciente))) {
                adicionarOpcao(
                    patientSelect,
                    editingAppointment.paciente,
                    editingAppointment.paciente_nome || "Paciente da consulta"
                );
            }

            if (!professionals.some(p => String(p.id) === String(editingAppointment.profissional))) {
                adicionarOpcao(
                    professionalSelect,
                    editingAppointment.profissional,
                    editingAppointment.profissional_nome || "Profissional da consulta"
                );
            }

            patientSelect.value = String(editingAppointment.paciente);
            professionalSelect.value = String(editingAppointment.profissional);

            carregarEspecialidade();

            const procedimento = editingAppointment.procedimento || "";
            const reasonSelect = document.getElementById("reason");

            if (
                procedimento &&
                ![...reasonSelect.options].some(option => option.value === procedimento)
            ) {
                adicionarOpcao(reasonSelect, procedimento, procedimento);
            }

            reasonSelect.value = procedimento;

            dateInput.value = editingAppointment.data;
            timeInput.value = editingAppointment.horario_inicio.substring(0, 5);

            const duracao = calcularDuracao(
                editingAppointment.horario_inicio.substring(0, 5),
                editingAppointment.horario_fim.substring(0, 5)
            );

            durationSelect.value = String(duracao);

            if (![...durationSelect.options].some(option => Number(option.value) === duracao)) {
                adicionarOpcao(durationSelect, duracao, `${duracao} minutos`);
                durationSelect.value = String(duracao);
            }

            document.getElementById("observations").value =
                editingAppointment.observacoes || "";

            configurarStatus(editingAppointment.status);

            document.getElementById("pageTitle").textContent =
                "Editar consulta";

            document.querySelector(".page-heading p").textContent =
                "Atualize as informações do agendamento.";

            document.getElementById("saveButton").innerHTML =
                '<i class="bi bi-check-lg me-2"></i> Salvar alterações';

            atualizarPreviaPaciente();
            atualizarResumo();
        }

        patientSelect.addEventListener("change", () => {
            atualizarPreviaPaciente();
            atualizarResumo();
        });

        professionalSelect.addEventListener("change", () => {
            carregarEspecialidade();
            atualizarResumo();
        });

        [dateInput, timeInput, durationSelect].forEach(campo => {
            campo.addEventListener("change", atualizarResumo);
        });

        form.addEventListener("submit", async event => {
            event.preventDefault();

            if (!form.checkValidity()) {
                form.classList.add("was-validated");

                form.querySelector(":invalid")?.focus();
                return;
            }

            const botaoSalvar = document.getElementById("saveButton");
            const textoOriginal = botaoSalvar.innerHTML;

            botaoSalvar.disabled = true;
            botaoSalvar.textContent = "Salvando...";

            try {
                const horarioFim = calcularHorarioFim(
                    timeInput.value,
                    durationSelect.value
                );

                const motivo = document.getElementById("reason").value.trim();

                const dados = {
                    paciente: Number(patientSelect.value),
                    profissional: Number(professionalSelect.value),
                    data: dateInput.value,
                    horario_inicio: `${timeInput.value}:00`,
                    horario_fim: horarioFim,
                    procedimento: motivo || "Consulta odontológica",
                    observacoes: document.getElementById("observations").value.trim()
                };

                if (!editingId) {
                    dados.status = "AGENDADA";

                    await API.requisicaoAPI("/consultas/", {
                        method: "POST",
                        body: dados
                    });
                } else {
                    await API.requisicaoAPI(`/consultas/${editingId}/`, {
                        method: "PATCH",
                        body: dados
                    });
                }

                alert(
                    editingId
                        ? "Consulta atualizada com sucesso!"
                        : "Consulta cadastrada com sucesso!"
                );

                window.location.href = "consultas.html";

            } catch (erro) {
                console.error("Erro ao salvar consulta:", erro);
                mostrarErro(formatarErro(erro));
                botaoSalvar.disabled = false;
                botaoSalvar.innerHTML = textoOriginal;
            }
        });

        document.getElementById("resetButton").addEventListener("click", () => {
            setTimeout(() => {
                form.classList.remove("was-validated");
                document.getElementById("patientPreview").hidden = true;

                availabilityMessage.className = "availability-message";
                availabilityMessage.textContent = "";

                atualizarResumo();
            }, 0);
        });

        try {
            await Promise.all([
                carregarPacientes(),
                carregarProfissionais()
            ]);

            await carregarConsultaParaEdicao();

            if (!editingId) {
                carregarEspecialidade();
                atualizarResumo();
            }

            mostrarSucesso(
                "Os dados são carregados do banco. A disponibilidade será validada ao salvar."
            );

        } catch (erro) {
            console.error("Erro ao carregar formulário:", erro);
            mostrarErro(
                `Não foi possível carregar os dados: ${formatarErro(erro)}`
            );

            form.querySelectorAll("input, select, textarea, button[type='submit']")
                .forEach(elemento => elemento.disabled = true);
        }
    });
})();
