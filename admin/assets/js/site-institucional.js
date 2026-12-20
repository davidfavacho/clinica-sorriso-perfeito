(() => {
    "use strict";

    const API = "site-institucional/";
    const TIPOS = {
        HOME: "Página inicial",
        SOBRE: "Sobre",
        CONTATO: "Contato",
        FAQ: "Perguntas frequentes",
        DEPOIMENTO: "Depoimento",
        TRATAMENTO: "Tratamento",
        EQUIPE: "Equipe",
        CABECALHO: "Cabeçalho",
        RODAPE: "Rodapé"
    };

    const STATUS = {
        RASCUNHO: "Rascunho",
        PUBLICADO: "Publicado",
        DESPUBLICADO: "Despublicado",
        ARQUIVADO: "Arquivado"
    };

    const PERMISSOES = {
        visualizar: "site_institucional.view_conteudoinstitucional",
        criar: "site_institucional.add_conteudoinstitucional",
        editar: "site_institucional.change_conteudoinstitucional",
        publicar: "site_institucional.publicar_conteudo",
        arquivar: "site_institucional.arquivar_conteudo",
        historico: "site_institucional.view_historicoconteudoinstitucional"
    };

    let conteudos = [];
    let selecionado = null;
    let versaoBaseImagensEditor = null;
    let carregamentoImagensEditorId = 0;
    let imagensPublicasEditor = [];
    let filtroTipo = "";
    let filtroStatus = "";

    let bibliotecaImagensEditor = [];
    let imagensSelecionadasEditor = [];
    let imagensEditorCarregadas = false;
    let erroCarregamentoImagensEditor = null;

    const app = document.getElementById("institutionalContentApp");

    function permitido(chave) {
        return Boolean(
            window.AdminAuth?.possuiPermissao(PERMISSOES[chave])
        );
    }

    function escapar(valor) {
        return String(valor ?? "").replace(/[&<>"']/g, caractere => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        })[caractere]);
    }

    function dataFormatada(valor) {
        if (!valor) return "—";
        const data = new Date(valor);
        return Number.isNaN(data.getTime())
            ? "—"
            : data.toLocaleString("pt-BR");
    }

    function mensagem(texto, erro = false) {
        const area = document.getElementById("siteMensagem");
        if (!area) return;

        area.textContent = texto;
        area.className = erro
            ? "site-message site-message-error"
            : "site-message site-message-success";
    }

    async function requisitar(endpoint, opcoes = {}) {
        return window.AdminAuth.requisicaoAPI(
            API + endpoint,
            opcoes
        );
    }

    function botoesAcao(item) {
        const botoes = [];

        if (item.status !== "ARQUIVADO" && permitido("editar")) {
            botoes.push(`
                <button class="site-btn site-btn-secondary"
                    data-action="editar" data-id="${item.id}">
                    Editar
                </button>
            `);
        }

        if (item.status !== "ARQUIVADO" && permitido("editar")) {
            botoes.push(`
                <button class="site-btn site-btn-secondary"
                    data-action="preview" data-id="${item.id}">
                    Prévia
                </button>
            `);
        }

        const rascunhos = (item.versoes || [])
            .filter(v => v.status === "RASCUNHO")
            .sort((a, b) => b.numero - a.numero);

        if (rascunhos.length && permitido("publicar")) {
            botoes.push(`
                <button class="site-btn site-btn-primary"
                    data-action="publicar"
                    data-id="${item.id}"
                    data-version="${rascunhos[0].id}">
                    Publicar v${rascunhos[0].numero}
                </button>
            `);
        }

        if (item.status === "PUBLICADO" && permitido("publicar")) {
            botoes.push(`
                <button class="site-btn site-btn-warning"
                    data-action="despublicar" data-id="${item.id}">
                    Despublicar
                </button>
            `);
        }

        if (item.status !== "ARQUIVADO" && permitido("arquivar")) {
            botoes.push(`
                <button class="site-btn site-btn-danger"
                    data-action="arquivar" data-id="${item.id}">
                    Arquivar
                </button>
            `);
        }

        if (item.status === "ARQUIVADO" && permitido("arquivar")) {
            botoes.push(`
                <button class="site-btn site-btn-secondary"
                    data-action="restaurar" data-id="${item.id}">
                    Restaurar
                </button>
            `);
        }

        if (permitido("historico")) {
            botoes.push(`
                <button class="site-btn site-btn-secondary"
                    data-action="historico" data-id="${item.id}">
                    Histórico
                </button>
            `);
        }

        return botoes.join("");
    }

    function renderizar() {
        const lista = conteudos.filter(item =>
            (!filtroTipo || item.tipo === filtroTipo) &&
            (!filtroStatus || item.status === filtroStatus)
        );

        app.innerHTML = `
            <div class="site-message" id="siteMensagem"
                role="status" aria-live="polite"></div>

            <div class="site-toolbar">
                <div>
                    <h2>Conteúdos cadastrados</h2>
                    <p>Gerencie os conteúdos e suas versões.</p>
                </div>

                ${permitido("criar") ? `
                    <button class="site-btn site-btn-primary"
                        data-action="novo">
                        + Novo conteúdo
                    </button>
                ` : ""}
            </div>

            <div class="site-filters">
                <label>
                    Tipo
                    <select id="filtroTipo">
                        <option value="">Todos os tipos</option>
                        ${Object.entries(TIPOS).map(([valor, nome]) => `
                            <option value="${valor}"
                                ${filtroTipo === valor ? "selected" : ""}>
                                ${nome}
                            </option>
                        `).join("")}
                    </select>
                </label>

                <label>
                    Situação
                    <select id="filtroStatus">
                        <option value="">Todas as situações</option>
                        ${Object.entries(STATUS).map(([valor, nome]) => `
                            <option value="${valor}"
                                ${filtroStatus === valor ? "selected" : ""}>
                                ${nome}
                            </option>
                        `).join("")}
                    </select>
                </label>

                <button class="site-btn site-btn-secondary"
                    data-action="atualizar">
                    Atualizar
                </button>
            </div>

            <div class="site-table-wrapper">
                <table class="site-table">
                    <thead>
                        <tr>
                            <th>Conteúdo</th>
                            <th>Tipo</th>
                            <th>Situação</th>
                            <th>Versão publicada</th>
                            <th>Atualizado em</th>
                            <th>Ações</th>
                        </tr>
                    </thead>
                    <tbody>
                        ${lista.length ? lista.map(item => `
                            <tr>
                                <td>
                                    <strong>${escapar(item.titulo)}</strong>
                                    <small>${escapar(item.chave)}</small>
                                </td>
                                <td>${escapar(TIPOS[item.tipo] || item.tipo)}</td>
                                <td>
                                    <span class="site-status site-status-${String(item.status).toLowerCase()}">
                                        ${escapar(STATUS[item.status] || item.status)}
                                    </span>
                                </td>
                                <td>
                                    ${item.versao_publicada
                                        ? "v" + item.versao_publicada.numero
                                        : "—"}
                                </td>
                                <td>${dataFormatada(item.atualizado_em)}</td>
                                <td>
                                    <div class="site-actions">
                                        ${botoesAcao(item)}
                                    </div>
                                </td>
                            </tr>
                        `).join("") : `
                            <tr>
                                <td colspan="6" class="site-empty">
                                    Nenhum conteúdo encontrado.
                                </td>
                            </tr>
                        `}
                    </tbody>
                </table>
            </div>

            <div id="siteEditor"></div>
        `;

        document.getElementById("filtroTipo").addEventListener(
            "change", evento => {
                filtroTipo = evento.target.value;
                renderizar();
            }
        );

        document.getElementById("filtroStatus").addEventListener(
            "change", evento => {
                filtroStatus = evento.target.value;
                renderizar();
            }
        );
    }


    // Chaves institucionais fixas: o administrador escolhe o tipo,
    // mas não precisa conhecer nem digitar a chave técnica.
    const CHAVES_INSTITUCIONAIS = {
        HOME: "home-principal",
        SOBRE: "sobre-clinica",
        CONTATO: "contato-principal",
        FAQ: "faq-principal",
        DEPOIMENTO: "depoimentos-principais",
        TRATAMENTO: "tratamentos-principais",
        EQUIPE: "equipe-principal",
        CABECALHO: "cabecalho-principal",
        RODAPE: "rodape-principal"
    };

    const campoInstitucional = (caminho, rotulo, tipo = "text") => ({
        caminho, rotulo, tipo
    });

    const grupoInstitucional = (titulo, campos) => ({
        titulo, campos
    });

    const repetirCamposInstitucionais = (prefixo, quantidade, campos) => {
        const resultado = [];

        for (let indice = 0; indice < quantidade; indice += 1) {
            for (const item of campos) {
                resultado.push(campoInstitucional(
                    item[0] ? `${prefixo}.${indice}.${item[0]}` : `${prefixo}.${indice}`,
                    `${indice + 1}. ${item[1]}`,
                    item[2] || "text"
                ));
            }
        }

        return resultado;
    };

    const ESQUEMAS_INSTITUCIONAIS = {
        HOME: [
            grupoInstitucional("Apresentação principal", [
                campoInstitucional("hero.subtitulo", "Subtítulo"),
                campoInstitucional("hero.titulo", "Título"),
                campoInstitucional("hero.destaque", "Texto em destaque"),
                campoInstitucional("hero.descricao", "Descrição", "textarea"),
                campoInstitucional("hero.imagem_alt", "Descrição acessível da imagem")
            ]),
            grupoInstitucional("Estatísticas", repetirCamposInstitucionais(
                "estatisticas", 2, [
                    ["valor", "Valor"],
                    ["rotulo", "Rótulo"]
                ]
            )),
            grupoInstitucional("Tratamentos em destaque", repetirCamposInstitucionais(
                "tratamentos_destaque", 6, [
                    ["titulo", "Título"],
                    ["descricao", "Descrição", "textarea"],
                    ["imagem_alt", "Descrição acessível da imagem"]
                ]
            ))
        ],

        SOBRE: [
            grupoInstitucional("Banner", [
                campoInstitucional("banner.titulo", "Título"),
                campoInstitucional("banner.destaque", "Destaque"),
                campoInstitucional("banner.descricao", "Descrição", "textarea")
            ]),
            grupoInstitucional("História da clínica", [
                campoInstitucional("historia.subtitulo", "Subtítulo"),
                campoInstitucional("historia.titulo", "Título"),
                campoInstitucional("historia.destaque", "Destaque"),
                ...repetirCamposInstitucionais("historia.paragrafos", 3, [
                    ["", "Parágrafo", "textarea"]
                ]),
                campoInstitucional("historia.imagem_alt", "Descrição acessível da imagem")
            ]),
            grupoInstitucional("Missão, visão e valores", [
                campoInstitucional("identidade.subtitulo", "Subtítulo"),
                campoInstitucional("identidade.titulo", "Título"),
                campoInstitucional("identidade.destaque", "Destaque"),
                campoInstitucional("identidade.descricao", "Descrição", "textarea"),
                ...repetirCamposInstitucionais("identidade.cards", 3, [
                    ["titulo", "Título"],
                    ["descricao", "Descrição", "textarea"]
                ])
            ]),
            grupoInstitucional("Diferenciais", [
                campoInstitucional("diferenciais.subtitulo", "Subtítulo"),
                campoInstitucional("diferenciais.titulo", "Título"),
                campoInstitucional("diferenciais.destaque", "Destaque"),
                campoInstitucional("diferenciais.descricao", "Descrição", "textarea"),
                ...repetirCamposInstitucionais("diferenciais.cards", 3, [
                    ["titulo", "Título"],
                    ["descricao", "Descrição", "textarea"]
                ])
            ]),
            grupoInstitucional("Chamada final", [
                campoInstitucional("cta.subtitulo", "Subtítulo"),
                campoInstitucional("cta.titulo", "Título"),
                campoInstitucional("cta.destaque", "Destaque"),
                campoInstitucional("cta.descricao", "Descrição", "textarea")
            ])
        ],

        CONTATO: [
            grupoInstitucional("Canais de atendimento", [
                campoInstitucional("canais.subtitulo", "Subtítulo"),
                campoInstitucional("canais.titulo", "Título"),
                campoInstitucional("canais.destaque", "Destaque"),
                campoInstitucional("canais.descricao", "Descrição", "textarea"),
                ...repetirCamposInstitucionais("canais.cards", 4, [
                    ["titulo", "Título"],
                    ["descricao", "Descrição", "textarea"]
                ])
            ]),
            grupoInstitucional("Horários, endereço e privacidade", [
                campoInstitucional("atendimento.titulo_horarios", "Título dos horários"),
                ...repetirCamposInstitucionais("atendimento.horarios", 2, [
                    ["", "Horário"]
                ]),
                campoInstitucional("atendimento.titulo_endereco", "Título do endereço"),
                campoInstitucional("atendimento.endereco", "Endereço"),
                campoInstitucional("atendimento.endereco_complemento", "Complemento"),
                campoInstitucional("atendimento.titulo_privacidade", "Título de privacidade"),
                campoInstitucional("atendimento.privacidade", "Texto de privacidade", "textarea")
            ]),
            grupoInstitucional("Localização", [
                campoInstitucional("localizacao.subtitulo", "Subtítulo"),
                campoInstitucional("localizacao.titulo", "Título"),
                campoInstitucional("localizacao.destaque", "Destaque"),
                campoInstitucional("localizacao.descricao", "Descrição", "textarea"),
                campoInstitucional("localizacao.nome", "Nome do local"),
                campoInstitucional("localizacao.endereco", "Endereço"),
                campoInstitucional("localizacao.complemento", "Complemento"),
                campoInstitucional("localizacao.mapa_titulo", "Título do mapa")
            ]),
            grupoInstitucional("Chamada final", [
                campoInstitucional("cta.subtitulo", "Subtítulo"),
                campoInstitucional("cta.titulo", "Título"),
                campoInstitucional("cta.descricao", "Descrição", "textarea")
            ])
        ],

        FAQ: [
            grupoInstitucional("Introdução e busca", [
                campoInstitucional("introducao.subtitulo", "Subtítulo"),
                campoInstitucional("introducao.titulo", "Título"),
                campoInstitucional("introducao.destaque", "Destaque"),
                campoInstitucional("introducao.descricao", "Descrição", "textarea"),
                campoInstitucional("introducao.busca_placeholder", "Texto do campo de busca")
            ]),
            grupoInstitucional("Categorias e perguntas", [
                ...repetirCamposInstitucionais("categorias", 4, [
                    ["titulo", "Nome da categoria"]
                ]),
                ...[3, 3, 2, 2].flatMap((quantidade, categoria) =>
                    repetirCamposInstitucionais(
                        `categorias.${categoria}.perguntas`,
                        quantidade,
                        [
                            ["pergunta", "Pergunta"],
                            ["resposta", "Resposta", "textarea"]
                        ]
                    )
                )
            ]),
            grupoInstitucional("Chamada final", [
                campoInstitucional("cta.subtitulo", "Subtítulo"),
                campoInstitucional("cta.titulo", "Título"),
                campoInstitucional("cta.destaque", "Destaque"),
                campoInstitucional("cta.descricao", "Descrição", "textarea")
            ])
        ],

        EQUIPE: [
            grupoInstitucional("Apresentação da equipe", [
                campoInstitucional("introducao.subtitulo", "Subtítulo"),
                campoInstitucional("introducao.titulo", "Título"),
                campoInstitucional("introducao.destaque", "Destaque"),
                campoInstitucional("introducao.descricao", "Descrição", "textarea")
            ]),
            grupoInstitucional("Profissionais", repetirCamposInstitucionais(
                "profissionais", 6, [
                    ["especialidade", "Especialidade"],
                    ["nome", "Nome"],
                    ["descricao", "Descrição", "textarea"],
                    ["registro", "Registro profissional"],
                    ["imagem_alt", "Descrição acessível da imagem"]
                ]
            )),
            grupoInstitucional("Nosso compromisso", [
                campoInstitucional("compromisso.subtitulo", "Subtítulo"),
                campoInstitucional("compromisso.titulo", "Título"),
                campoInstitucional("compromisso.destaque", "Destaque"),
                ...repetirCamposInstitucionais("compromisso.paragrafos", 2, [
                    ["", "Parágrafo", "textarea"]
                ]),
                ...repetirCamposInstitucionais("compromisso.beneficios", 3, [
                    ["titulo", "Título"],
                    ["descricao", "Descrição", "textarea"]
                ])
            ]),
            grupoInstitucional("Chamada final", [
                campoInstitucional("cta.subtitulo", "Subtítulo"),
                campoInstitucional("cta.titulo", "Título"),
                campoInstitucional("cta.destaque", "Destaque"),
                campoInstitucional("cta.descricao", "Descrição", "textarea")
            ])
        ],

        TRATAMENTO: [
            grupoInstitucional("Apresentação", [
                campoInstitucional("introducao.subtitulo", "Subtítulo"),
                campoInstitucional("introducao.titulo", "Título"),
                campoInstitucional("introducao.destaque", "Destaque"),
                campoInstitucional("introducao.descricao", "Descrição", "textarea")
            ]),
            grupoInstitucional("Especialidades", repetirCamposInstitucionais(
                "especialidades", 8, [
                    ["categoria", "Categoria"],
                    ["titulo", "Título"],
                    ["descricao", "Descrição", "textarea"],
                    ["por_que_fazer", "Por que fazer", "textarea"],
                    ["quando_procurar", "Quando procurar", "textarea"],
                    ["imagem_alt", "Descrição acessível da imagem"]
                ]
            )),
            grupoInstitucional("Etapas do atendimento", [
                campoInstitucional("processo.subtitulo", "Subtítulo"),
                campoInstitucional("processo.titulo", "Título"),
                campoInstitucional("processo.destaque", "Destaque"),
                campoInstitucional("processo.descricao", "Descrição", "textarea"),
                ...repetirCamposInstitucionais("processo.etapas", 3, [
                    ["titulo", "Título"],
                    ["descricao", "Descrição", "textarea"]
                ])
            ]),
            grupoInstitucional("Benefícios", [
                campoInstitucional("beneficios.subtitulo", "Subtítulo"),
                campoInstitucional("beneficios.titulo", "Título"),
                campoInstitucional("beneficios.destaque", "Destaque"),
                campoInstitucional("beneficios.descricao", "Descrição", "textarea"),
                ...repetirCamposInstitucionais("beneficios.itens", 4, [
                    ["", "Benefício"]
                ])
            ]),
            grupoInstitucional("Destaque e chamada final", [
                campoInstitucional("destaque.titulo", "Título do destaque"),
                campoInstitucional("destaque.descricao", "Descrição do destaque", "textarea"),
                campoInstitucional("cta.subtitulo", "Subtítulo"),
                campoInstitucional("cta.titulo", "Título"),
                campoInstitucional("cta.destaque", "Destaque"),
                campoInstitucional("cta.descricao", "Descrição", "textarea")
            ])
        ],

        DEPOIMENTO: [
            grupoInstitucional("Apresentação", [
                campoInstitucional("introducao.subtitulo", "Subtítulo"),
                campoInstitucional("introducao.titulo", "Título"),
                campoInstitucional("introducao.destaque", "Destaque"),
                campoInstitucional("introducao.descricao", "Descrição", "textarea")
            ]),
            grupoInstitucional("Depoimentos", [
                campoInstitucional("depoimentos", "Lista de depoimentos", "json")
            ]),
            grupoInstitucional("Nosso compromisso", [
                campoInstitucional("compromisso.subtitulo", "Subtítulo"),
                campoInstitucional("compromisso.titulo", "Título"),
                campoInstitucional("compromisso.destaque", "Destaque"),
                ...repetirCamposInstitucionais("compromisso.paragrafos", 2, [
                    ["", "Parágrafo", "textarea"]
                ]),
                campoInstitucional("compromisso.destaque_card.titulo", "Título do card"),
                campoInstitucional("compromisso.destaque_card.descricao", "Descrição do card", "textarea")
            ]),
            grupoInstitucional("Chamada final", [
                campoInstitucional("cta.subtitulo", "Subtítulo"),
                campoInstitucional("cta.titulo", "Título"),
                campoInstitucional("cta.destaque", "Destaque"),
                campoInstitucional("cta.descricao", "Descrição", "textarea")
            ])
        ],

        CABECALHO: [
            grupoInstitucional("Identidade visual textual", [
                campoInstitucional("marca.linha1", "Primeira linha da marca"),
                campoInstitucional("marca.linha2", "Segunda linha da marca"),
                campoInstitucional("marca.assinatura", "Assinatura")
            ]),
            grupoInstitucional("Barra superior", [
                campoInstitucional("barra_superior.localizacao", "Localização"),
                campoInstitucional("barra_superior.atendimento", "Atendimento")
            ]),
            grupoInstitucional("Redes sociais", [
                campoInstitucional("redes_sociais.instagram", "Instagram", "url"),
                campoInstitucional("redes_sociais.facebook", "Facebook", "url")
            ])
        ],

        RODAPE: [
            grupoInstitucional("Identidade", [
                campoInstitucional("identidade.nome", "Nome"),
                campoInstitucional("identidade.descricao", "Descrição", "textarea")
            ]),
            grupoInstitucional("Títulos das colunas", [
                campoInstitucional("titulos.links_rapidos", "Links rápidos"),
                campoInstitucional("titulos.tratamentos", "Tratamentos"),
                campoInstitucional("titulos.contato", "Contato")
            ]),
            grupoInstitucional("Contato", [
                campoInstitucional("contato.localizacao", "Localização"),
                campoInstitucional("contato.atendimento", "Atendimento")
            ]),
            grupoInstitucional("Redes sociais", [
                campoInstitucional("redes_sociais.instagram", "Instagram", "url"),
                campoInstitucional("redes_sociais.facebook", "Facebook", "url")
            ])
        ]
    };

    function obterValorInstitucional(objeto, caminho) {
        return caminho.split(".").reduce((atual, parte) => {
            if (atual === null || atual === undefined) return undefined;

            if (Array.isArray(atual) && /^\d+$/.test(parte)) {
                return atual[Number(parte)];
            }

            return atual[parte];
        }, objeto);
    }

    function renderizarCampoInstitucional(item, dados) {
        const valor = obterValorInstitucional(dados, item.caminho);
        const identificador = escapar(item.caminho);
        const rotulo = escapar(item.rotulo);

        if (item.tipo === "json") {
            return `
                <label class="site-field site-field-wide">
                    <span>${rotulo}</span>
                    <textarea rows="10" data-campo="${identificador}"
                        data-tipo-campo="json"
                        spellcheck="false">${escapar(
                            JSON.stringify(valor ?? [], null, 2)
                        )}</textarea>
                    <small>Informe uma lista JSON. Cada depoimento deve conter texto,
                    identificação, identificação do rótulo, nota e autorização de publicação.</small>
                </label>
            `;
        }

        if (item.tipo === "textarea") {
            return `
                <label class="site-field site-field-wide">
                    <span>${rotulo}</span>
                    <textarea rows="3" data-campo="${identificador}"
                        data-tipo-campo="texto">${escapar(valor ?? "")}</textarea>
                </label>
            `;
        }

        return `
            <label class="site-field">
                <span>${rotulo}</span>
                <input type="${item.tipo === "url" ? "url" : "text"}"
                    data-campo="${identificador}"
                    data-tipo-campo="${item.tipo}"
                    value="${escapar(valor ?? "")}">
            </label>
        `;
    }

    function renderizarFormularioInstitucional(tipo, dados) {
        const grupos = ESQUEMAS_INSTITUCIONAIS[tipo];

        if (!grupos) {
            throw new Error("Não existe formulário definido para este tipo de conteúdo.");
        }

        return grupos.map(grupo => `
            <section class="site-form-section">
                <h3>${escapar(grupo.titulo)}</h3>
                <div class="site-form-grid">
                    ${grupo.campos.map(item =>
                        renderizarCampoInstitucional(item, dados)
                    ).join("")}
                </div>
            </section>
        `).join("");
    }

    function renderizarAreaImagens(tipo, dados = {}) {
        const ehHome = tipo === "HOME";

        const campos = ehHome
            ? [
                { campo: "hero", posicao: 0, titulo: "Imagem principal do banner" },
                ...Array.from({ length: 6 }, (_, posicao) => ({
                    campo: "tratamentos_destaque",
                    posicao,
                    titulo: `Imagem do tratamento ${posicao + 1}`
                }))
            ]
            : Array.from({ length: 8 }, (_, posicao) => ({
                campo: "especialidades",
                posicao,
                titulo: `Imagem — ${dados.especialidades?.[posicao]?.titulo || `Especialidade ${posicao + 1}`}`
            }));

        const destinos = campos.map(item => `
            <option value="${item.campo}:${item.posicao}">
                ${item.titulo}
            </option>
        `).join("");

        return `
            <section class="site-image-library" id="editorImagensHome">
                <div class="site-image-library-heading">
                    <h3>${ehHome ? "Imagens da página inicial" : "Imagens da página de tratamentos"}</h3>
                    <p>${ehHome
                        ? "Escolha imagens da biblioteca para o banner e os seis tratamentos em destaque."
                        : "Escolha uma imagem da biblioteca para cada uma das oito especialidades."}
                    </p>
                </div>

                <div class="site-image-library-grid">
                    ${campos.map(item => `
                        <article class="site-image-slot"
                            data-image-slot
                            data-campo="${item.campo}"
                            data-posicao="${item.posicao}">
                            <div class="site-image-slot-preview">
                                <img data-image-preview alt="" hidden>
                                <span data-image-empty>Imagem não selecionada</span>
                            </div>
                            <div class="site-image-slot-info">
                                <strong>${escapar(item.titulo)}</strong>
                                <select data-image-select
                                    aria-label="${escapar(item.titulo)}">
                                    <option value="">Carregando biblioteca...</option>
                                </select>
                                <button type="button"
                                    class="site-btn site-btn-secondary"
                                    data-action="remover-imagem"
                                    data-campo="${item.campo}"
                                    data-posicao="${item.posicao}">
                                    Remover seleção
                                </button>
                            </div>
                        </article>
                    `).join("")}
                </div>

                <div class="site-image-upload">
                    <h4>Adicionar imagem à biblioteca</h4>
                    <p>O arquivo será enviado à biblioteca. A associação ao conteúdo ocorrerá ao salvar o rascunho.</p>
                    <label>
                        <span>Associar imagem a</span>
                        <select id="editorImagemDestino">
                            ${destinos}
                        </select>
                    </label>
                    <label>
                        <span>Título da imagem</span>
                        <input type="text" id="editorImagemTitulo"
                            maxlength="180" placeholder="Ex.: Fachada da clínica">
                    </label>
                    <label>
                        <span>Arquivo</span>
                        <input type="file" id="editorImagemArquivo"
                            accept="image/jpeg,image/png,image/webp,image/tiff">
                    </label>
                    <button type="button"
                        class="site-btn site-btn-secondary"
                        data-action="enviar-imagem">
                        Enviar para a biblioteca
                    </button>
                    <span id="editorImagemMensagem" aria-live="polite"></span>
                </div>
            </section>
        `;
    }

    async function carregarImagensEditor(item, versaoBase) {
        const area = document.getElementById("editorImagensHome");
        if (!area) return;

        const requisicaoId = ++carregamentoImagensEditorId;
        versaoBaseImagensEditor = versaoBase || null;

        const botaoSalvar = document.querySelector(
            '#siteEditor [data-action="salvar"]'
        );
        const mensagemImagens = document.getElementById(
            "editorImagemMensagem"
        );

        imagensEditorCarregadas = false;
        erroCarregamentoImagensEditor = null;
        imagensSelecionadasEditor = [];
        bibliotecaImagensEditor = [];

        if (botaoSalvar) botaoSalvar.disabled = true;
        if (mensagemImagens) {
            mensagemImagens.textContent = "Carregando biblioteca e imagens vinculadas...";
        }

        try {
            const tarefas = [requisitar("imagens/")];

            if (item && versaoBase?.id) {
                tarefas.push(
                    requisitar(
                        `conteudos/${item.id}/versoes/${versaoBase.id}/imagens/`
                    )
                );
            }

            const resultados = await Promise.all(tarefas);
            if (requisicaoId !== carregamentoImagensEditorId) return;

            const biblioteca = resultados[0];
            const vinculos = resultados[1] || [];

            if (!Array.isArray(biblioteca) || !Array.isArray(vinculos)) {
                throw new Error("A API retornou uma estrutura inválida para as imagens.");
            }

            bibliotecaImagensEditor = biblioteca.filter(imagem =>
                imagem &&
                typeof imagem.id === "string" &&
                imagem.versao_atual &&
                Number.isInteger(Number(imagem.versao_atual.id))
            );

            imagensSelecionadasEditor = vinculos.map(vinculo => {
                const versaoImagemId = Number(vinculo.versao_imagem?.id);

                if (
                    !Number.isInteger(versaoImagemId) ||
                    versaoImagemId < 1 ||
                    !vinculo.campo ||
                    !Number.isInteger(Number(vinculo.posicao))
                ) {
                    throw new Error("Um vínculo de imagem possui dados inválidos.");
                }

                return {
                    versao_imagem_id: versaoImagemId,
                    campo: vinculo.campo,
                    posicao: Number(vinculo.posicao),
                    imagem_id: vinculo.imagem_id,
                    vinculo_id: vinculo.id,
                    titulo: vinculo.imagem_titulo || "Imagem vinculada"
                };
            });

            imagensEditorCarregadas = true;
            renderizarSelecoesImagensEditor();

            if (mensagemImagens) {
                mensagemImagens.textContent =
                    `${bibliotecaImagensEditor.length} imagem(ns) disponível(is) na biblioteca.`;
            }
        } catch (erro) {
            if (requisicaoId !== carregamentoImagensEditorId) return;
            erroCarregamentoImagensEditor = erro;
            imagensEditorCarregadas = false;

            if (mensagemImagens) {
                mensagemImagens.textContent =
                    `Não foi possível carregar as imagens: ${erro.message}`;
            }

            const validacao = document.getElementById("editorValidacao");
            if (validacao) {
                validacao.textContent =
                    "Salvamento bloqueado: não foi possível confirmar os vínculos de imagens.";
            }
        } finally {
            if (requisicaoId !== carregamentoImagensEditorId) return;
            if (botaoSalvar) {
                botaoSalvar.disabled = !imagensEditorCarregadas;
            }
        }
    }

    function renderizarSelecoesImagensEditor() {
        const area = document.getElementById("editorImagensHome");
        if (!area) return;

        area.querySelectorAll("[data-image-slot]").forEach(slot => {
            const campo = slot.dataset.campo;
            const posicao = Number(slot.dataset.posicao);
            const select = slot.querySelector("[data-image-select]");
            const imagem = imagensSelecionadasEditor.find(item =>
                item.campo === campo && item.posicao === posicao
            );
            const preview = slot.querySelector("[data-image-preview]");
            const vazio = slot.querySelector("[data-image-empty]");

            if (!select) return;

            const opcoes = bibliotecaImagensEditor.map(item => {
                const versaoId = Number(item.versao_atual.id);
                const valor = `${item.id}:${versaoId}`;
                const selecionada = imagem &&
                    imagem.imagem_id === item.id &&
                    imagem.versao_imagem_id === versaoId;

                return `
                    <option value="${escapar(valor)}"
                        ${selecionada ? "selected" : ""}>
                        ${escapar(item.titulo || item.versao_atual.nome_arquivo || "Imagem")}
                    </option>
                `;
            });

            if (imagem && !bibliotecaImagensEditor.some(item =>
                item.id === imagem.imagem_id &&
                Number(item.versao_atual.id) === imagem.versao_imagem_id
            )) {
                opcoes.unshift(`
                    <option value="${escapar(`${imagem.imagem_id}:${imagem.versao_imagem_id}`)}"
                        selected>
                        ${escapar(imagem.titulo)} (versão vinculada)
                    </option>
                `);
            }

            select.innerHTML = `
                <option value="">Nenhuma imagem selecionada</option>
                ${opcoes.join("")}
            `;

            if (imagem && preview) {
                const baseApi = String(window.API_URL).replace(/\/+$/, "");
                const versaoBase = versaoBaseImagensEditor;

                let url = null;

                if (imagem.vinculo_id && selecionado && versaoBase?.id) {
                    url = `${baseApi}/${API}conteudos/${selecionado.id}/versoes/${versaoBase.id}/imagens/vinculos/${imagem.vinculo_id}/arquivo/`;
                } else if (imagem.imagem_id) {
                    url = `${baseApi}/${API}imagens/${imagem.imagem_id}/arquivo/`;
                }

                if (url) {
                    preview.src = url;
                    preview.hidden = false;
                    if (vazio) vazio.hidden = true;
                } else {
                    preview.removeAttribute("src");
                    preview.hidden = true;
                    if (vazio) vazio.hidden = false;
                }
            } else {
                if (preview) {
                    preview.removeAttribute("src");
                    preview.hidden = true;
                }
                if (vazio) vazio.hidden = false;
            }
        });
    }

    function obterVersaoBaseEditor() {
        if (!selecionado) return null;

        return [...(selecionado.versoes || [])]
            .filter(versao => versao.status === "RASCUNHO")
            .sort((a, b) => b.numero - a.numero)[0] ||
            selecionado.versao_publicada ||
            null;
    }

    function removerImagemSelecionada(campo, posicao) {
        imagensSelecionadasEditor = imagensSelecionadasEditor.filter(item =>
            !(item.campo === campo && item.posicao === posicao)
        );

        renderizarSelecoesImagensEditor();

        const mensagemImagens = document.getElementById("editorImagemMensagem");
        if (mensagemImagens) {
            mensagemImagens.textContent =
                "Seleção removida. A imagem continua na biblioteca.";
        }
    }

    async function enviarImagemEditor(botao) {
        if (!imagensEditorCarregadas) {
            throw new Error("A biblioteca ainda não foi carregada.");
        }

        const tituloInput = document.getElementById("editorImagemTitulo");
        const arquivoInput = document.getElementById("editorImagemArquivo");
        const destinoInput = document.getElementById("editorImagemDestino");
        const mensagemImagens = document.getElementById("editorImagemMensagem");

        const titulo = tituloInput?.value.trim();
        const arquivo = arquivoInput?.files?.[0];
        const destino = destinoInput?.value || "";
        const separador = destino.lastIndexOf(":");
        const campo = separador >= 0 ? destino.slice(0, separador) : "";
        const posicao = separador >= 0
            ? Number(destino.slice(separador + 1))
            : NaN;

        if (!titulo) {
            throw new Error("Informe o título da imagem.");
        }

        if (!arquivo) {
            throw new Error("Selecione um arquivo de imagem.");
        }

        const tipoEditor = document.getElementById("editorTipo")?.value;

        const destinoValido = tipoEditor === "HOME"
            ? (
                (campo === "hero" && posicao === 0) ||
                (campo === "tratamentos_destaque" &&
                    Number.isInteger(posicao) && posicao >= 0 && posicao <= 5)
            )
            : tipoEditor === "TRATAMENTO"
                ? campo === "especialidades" &&
                    Number.isInteger(posicao) && posicao >= 0 && posicao <= 7
                : false;

        if (!destinoValido) {
            throw new Error("Selecione um destino válido para a imagem.");
        }

        const formData = new FormData();
        formData.append("titulo", titulo);
        formData.append("arquivo", arquivo);

        if (botao) botao.disabled = true;
        if (mensagemImagens) mensagemImagens.textContent = "Enviando imagem...";

        try {
            const imagem = await requisitar("imagens/upload/", {
                method: "POST",
                body: formData
            });

            const versaoImagemId = Number(imagem?.versao_atual?.id);

            if (
                !imagem ||
                typeof imagem.id !== "string" ||
                !Number.isInteger(versaoImagemId) ||
                versaoImagemId < 1
            ) {
                throw new Error("A API retornou dados incompletos da imagem enviada.");
            }

            bibliotecaImagensEditor = [
                ...bibliotecaImagensEditor.filter(item => item.id !== imagem.id),
                imagem
            ];

            imagensSelecionadasEditor = imagensSelecionadasEditor.filter(item =>
                !(item.campo === campo && item.posicao === posicao)
            );

            imagensSelecionadasEditor.push({
                versao_imagem_id: versaoImagemId,
                campo,
                posicao,
                imagem_id: imagem.id,
                vinculo_id: null,
                titulo: imagem.titulo || titulo
            });

            renderizarSelecoesImagensEditor();

            if (arquivoInput) arquivoInput.value = "";

            if (mensagemImagens) {
                mensagemImagens.textContent =
                    "Imagem enviada e selecionada. Salve o rascunho para registrar o vínculo.";
            }
        } finally {
            if (botao?.isConnected) botao.disabled = false;
        }
    }

    function atualizarAvisoConteudoExistente(tipo) {
        const aviso = document.getElementById("editorConteudoExistente");
        if (!aviso) return;

        const chave = CHAVES_INSTITUCIONAIS[tipo];
        const existente = conteudos.find(item =>
            item.tipo === tipo && item.chave === chave
        );

        if (!existente) {
            aviso.className = "site-message site-message-success";
            aviso.innerHTML = `
                Ainda não existe conteúdo cadastrado para este tipo.
                ${permitido("criar")
                    ? "Você pode preencher os campos e criar um novo rascunho."
                    : "Você não possui permissão para criar este conteúdo."}
            `;
            return;
        }

        const status = STATUS[existente.status] || existente.status;

        if (existente.status === "ARQUIVADO") {
            aviso.className = "site-message site-message-error";
            aviso.textContent =
                `Este conteúdo já existe, mas está arquivado. Restaure-o pela listagem antes de editar.`;
            return;
        }

        aviso.className = "site-message site-message-success";
        aviso.innerHTML = `
            <strong>Este conteúdo já está cadastrado.</strong>
            <p>Status atual: ${escapar(status)}.</p>
            ${permitido("editar")
                ? `<button class="site-btn site-btn-secondary"
                    data-action="abrir-existente"
                    data-id="${escapar(existente.id)}">
                    Abrir conteúdo existente
                </button>`
                : "Você não possui permissão para editar este conteúdo."}
        `;
    }

    function abrirEditor(item = null) {
        selecionado = item;
        imagensPublicasEditor = [];

        const editor = document.getElementById("siteEditor");
        const versoesOrdenadas = item
            ? [...(item.versoes || [])]
                .sort((a, b) => b.numero - a.numero)
            : [];

        const rascunho = versoesOrdenadas
            .filter(v => v.status === "RASCUNHO")[0] || null;

        const temDadosEditaveis = (dados) => {
            if (!dados || typeof dados !== "object" || Array.isArray(dados)) {
                return false;
            }

            const contemValor = (valor) => {
                if (typeof valor === "string") {
                    return valor.trim().length > 0;
                }

                if (typeof valor === "number") {
                    return Number.isFinite(valor);
                }

                if (Array.isArray(valor)) {
                    return valor.some(contemValor);
                }

                if (valor && typeof valor === "object") {
                    return Object.values(valor).some(contemValor);
                }

                return false;
            };

            return Object.entries(dados).some(([chave, valor]) =>
                chave !== "titulo" && contemValor(valor)
            );
        };

        const rascunhoComDados = versoesOrdenadas.find(v =>
            v.status === "RASCUNHO" && temDadosEditaveis(v.dados)
        );

        const dadosPublicados = item?.versao_publicada?.dados;

        const versaoHistoricaComDados = versoesOrdenadas.find(v =>
            temDadosEditaveis(v.dados)
        );

        const dados = rascunhoComDados?.dados ||
            (temDadosEditaveis(dadosPublicados) ? dadosPublicados : null) ||
            versaoHistoricaComDados?.dados ||
            rascunho?.dados ||
            dadosPublicados ||
            {};
        const tipoInicial = item?.tipo || "HOME";
        const chave = item?.chave ||
            CHAVES_INSTITUCIONAIS[tipoInicial];

        editor.innerHTML = `
            <section class="site-editor">
                <div class="site-toolbar">
                    <div>
                        <h2>${item ? "Editar conteúdo" : "Novo conteúdo"}</h2>
                        <p>Preencha os campos organizados por seção.
                        As alterações serão salvas como rascunho.</p>
                    </div>
                    ${((item && permitido("editar")) || (!item && permitido("criar")))
                        ? `<button type="button" class="site-btn site-btn-secondary"
                            data-action="importar-publico">
                            Carregar conteúdo atual do site público
                        </button>`
                        : ""}
                    <button class="site-btn site-btn-secondary"
                        data-action="fechar-editor">
                        Fechar
                    </button>
                </div>

                <div class="site-form-identification">
                    <label>
                        <span>Tipo de conteúdo</span>
                        <select id="editorTipo" ${item ? "disabled" : ""}>
                            ${Object.entries(TIPOS).map(([valor, nome]) => `
                                <option value="${valor}"
                                    ${valor === tipoInicial ? "selected" : ""}>
                                    ${escapar(nome)}
                                </option>
                            `).join("")}
                        </select>
                    </label>

                    <div>
                        <span>Chave institucional</span>
                        <strong id="editorChave">${escapar(chave)}</strong>
                    </div>
                </div>

                <div id="editorConteudoExistente"
                    class="site-message" aria-live="polite"></div>

                <label class="site-field site-field-wide">
                    <span>Título administrativo</span>
                    <input id="editorTitulo" maxlength="180"
                        value="${escapar(rascunho?.dados?.titulo ?? item?.versao_publicada?.dados?.titulo ?? item?.titulo ?? TIPOS[tipoInicial])}">
                </label>

                <div id="editorCampos">
                    ${renderizarFormularioInstitucional(tipoInicial, dados)}
                </div>

                <div id="editorAreaImagens">
                    ${["HOME", "TRATAMENTO"].includes(tipoInicial)
                        ? renderizarAreaImagens(tipoInicial, dados)
                        : ""}
                </div>

                <textarea id="editorDados" hidden>${escapar(
                    JSON.stringify(dados, null, 2)
                )}</textarea>

                <div class="site-editor-footer">
                    <span id="editorValidacao">
                        As alterações serão salvas como rascunho.
                    </span>
                    <button class="site-btn site-btn-primary"
                        data-action="salvar">
                        Salvar rascunho
                    </button>
                </div>
            </section>
        `;

        if (!item) {
            atualizarAvisoConteudoExistente(tipoInicial);
        }

        editor.scrollIntoView({ behavior: "smooth", block: "start" });

        if (["HOME", "TRATAMENTO"].includes(tipoInicial)) {
            carregarImagensEditor(item, rascunho || item?.versao_publicada || null);
        }
    }


    function renderizarPainelImagensPublicas(imagens) {
        const lista = Array.isArray(imagens) ? imagens : [];

        return `
            <section class="site-message" aria-label="Imagens encontradas no site público">
                <h3>Imagens encontradas no site público</h3>
                <p>
                    Referências temporárias para consulta.
                    Estas imagens não pertencem à biblioteca do CMS e
                    não serão salvas nem associadas automaticamente.
                </p>
                ${lista.length
                    ? `<div class="site-public-image-list">
                        ${lista.map((imagem, indice) => `
                            <article class="site-public-image-item"
                                style="display:flex;gap:14px;align-items:center;padding:12px 0;border-top:1px solid var(--border-color, #ddd);">
                                <img
                                    src="${escapar(imagem.url)}"
                                    alt="${escapar(imagem.alt)}"
                                    loading="lazy"
                                    style="width:104px;height:78px;object-fit:cover;border-radius:6px;flex:0 0 104px;"
                                >
                                <div style="min-width:0;">
                                    <strong>${escapar(imagem.titulo || `Imagem ${indice + 1}`)}</strong>
                                    <p>${escapar(imagem.alt || "Sem texto alternativo")}</p>
                                    <small style="overflow-wrap:anywhere;">
                                        ${escapar(imagem.origem || imagem.url)}
                                    </small>
                                </div>
                            </article>
                        `).join("")}
                    </div>`
                    : `<p>Nenhuma imagem visível encontrada nesta página.</p>`
                }
            </section>
        `;
    }

    async function importarConteudoPublico(tipo) {
        const paginas = {
            HOME: "/index.html",
            SOBRE: "/pages/sobre.html",
            CONTATO: "/pages/contato.html",
            FAQ: "/pages/faq.html",
            DEPOIMENTO: "/pages/depoimentos.html",
            TRATAMENTO: "/pages/tratamentos.html",
            EQUIPE: "/pages/equipe.html",
            CABECALHO: "/index.html",
            RODAPE: "/index.html"
        };

        if (!Object.hasOwn(paginas, tipo)) {
            throw new Error("Tipo de conteúdo inválido para importação.");
        }

        const desenvolvimento = ["5500", "5501", "5502"].includes(
            window.location.port
        );

        const origemPublica = desenvolvimento
            ? `${window.location.protocol}//${window.location.hostname}:5501`
            : window.location.origin;

        const destino = new URL(paginas[tipo], origemPublica);
        const token = window.crypto.randomUUID();

        destino.searchParams.set("import", "1");
        destino.searchParams.set("token", token);
        destino.searchParams.set("tipo", tipo);

        // A nova aba é aberta antes de qualquer operação assíncrona.
        const janela = window.open(destino.href, "_blank");

        if (!janela) {
            throw new Error(
                "O navegador bloqueou a nova aba. Permita pop-ups para importar o conteúdo."
            );
        }

        return new Promise((resolve, reject) => {
            let concluido = false;

            const limpar = () => {
                window.removeEventListener("message", receberResultado);
                window.clearTimeout(limite);
            };

            const finalizar = (erro, dados) => {
                if (concluido) return;
                concluido = true;
                limpar();

                if (!janela.closed) {
                    janela.close();
                }

                if (erro) reject(erro);
                else resolve(dados);
            };

            const receberResultado = evento => {
                if (
                    evento.origin !== origemPublica ||
                    evento.source !== janela ||
                    evento.data?.token !== token ||
                    evento.data?.tipo !== tipo
                ) {
                    return;
                }

                if (evento.data.type === "clinica:import:error") {
                    finalizar(new Error(
                        evento.data.mensagem ||
                        "O site público não conseguiu extrair o conteúdo."
                    ));
                    return;
                }

                if (
                    evento.data.type !== "clinica:import:result" ||
                    !evento.data.dados ||
                    typeof evento.data.dados !== "object" ||
                    Array.isArray(evento.data.dados)
                ) {
                    return;
                }

                const imagensPublicas = Array.isArray(evento.data.imagensPublicas)
                    ? evento.data.imagensPublicas.slice(0, 80).flatMap(imagem => {
                        if (!imagem || typeof imagem !== "object") return [];

                        try {
                            const url = new URL(String(imagem.url || ""), origemPublica);

                            if (
                                !["http:", "https:"].includes(url.protocol) ||
                                url.origin !== origemPublica
                            ) {
                                return [];
                            }

                            return [{
                                url: url.href,
                                origem: String(imagem.origem || "").slice(0, 500),
                                alt: String(imagem.alt || "").slice(0, 300),
                                titulo: String(imagem.titulo || "").slice(0, 300)
                            }];
                        } catch {
                            return [];
                        }
                    })
                    : [];

                finalizar(null, {
                    dados: evento.data.dados,
                    imagensPublicas
                });
            };

            window.addEventListener("message", receberResultado);

            const limite = window.setTimeout(() => {
                finalizar(new Error(
                    "A importação demorou demais. Verifique se a página pública terminou de carregar e tente novamente."
                ));
            }, 30000);
        });
    }

    async function aplicarImportacaoPublica() {
        const tipo = selecionado
            ? selecionado.tipo
            : document.getElementById("editorTipo")?.value;

        if (selecionado) {
            if (!permitido("editar")) {
                throw new Error("Você não possui permissão para editar este conteúdo.");
            }
        } else if (!permitido("criar")) {
            throw new Error("Você não possui permissão para criar conteúdos.");
        }

        const resultado = await importarConteudoPublico(tipo);
        const dados = resultado.dados;
        imagensPublicasEditor = resultado.imagensPublicas;

        const campoDados = document.getElementById("editorDados");
        const campos = document.getElementById("editorCampos");
        const validacao = document.getElementById("editorValidacao");

        if (!campoDados || !campos) {
            throw new Error("O formulário não está mais disponível.");
        }

        // Atualiza os dados-base e os campos visíveis.
        // Não altera imagensSelecionadasEditor nem envia requisições.
        campoDados.value = JSON.stringify(dados, null, 2);
        campos.innerHTML = renderizarFormularioInstitucional(tipo, dados);
        campos.insertAdjacentHTML(
            "beforeend",
            renderizarPainelImagensPublicas(imagensPublicasEditor)
        );

        if (validacao) {
            validacao.textContent =
                "Conteúdo público carregado. Revise os campos e salve como rascunho quando desejar.";
        }

        // A importação pública deve usar os vínculos da publicação,
        // nunca os vínculos de um rascunho ainda não publicado.
        if (["HOME", "TRATAMENTO"].includes(tipo)) {
            // A importação pública não deve herdar vínculos de versões
            // anteriores. Carrega somente a biblioteca, sem associações.
            await carregarImagensEditor(null, null);
        }

        mensagem(
            "Conteúdo atual do site público carregado no formulário. Nenhuma alteração foi salva."
        );
    }

    async function carregar() {
        app.innerHTML = `
            <p class="site-loading">Carregando conteúdos institucionais...</p>
        `;

        try {
            conteudos = await requisitar("conteudos/");

            if (!Array.isArray(conteudos)) {
                throw new Error("Formato inesperado na resposta da API.");
            }

            renderizar();
        } catch (erro) {
            app.innerHTML = `
                <div class="site-message site-message-error">
                    Não foi possível carregar os conteúdos.
                    <p>${escapar(erro.message)}</p>
                    <button class="site-btn site-btn-secondary"
                        data-action="atualizar">
                        Tentar novamente
                    </button>
                </div>
            `;
        }
    }

    app.addEventListener("click", async evento => {
        const botao = evento.target.closest("[data-action]");
        if (!botao || botao.disabled) return;

        try {
            botao.disabled = true;
            const acao = botao.dataset.action;

            if (acao === "novo") {
                abrirEditor();
            } else if (acao === "editar" || acao === "abrir-existente") {
                if (!permitido("editar")) {
                    throw new Error("Você não possui permissão para editar conteúdos.");
                }

                const item = await requisitar(
                    `conteudos/${botao.dataset.id}/`
                );
                abrirEditor(item);
            } else if (acao === "fechar-editor") {
                document.getElementById("siteEditor").innerHTML = "";
                selecionado = null;
                imagensPublicasEditor = [];
            } else if (acao === "importar-publico") {
                await aplicarImportacaoPublica();
            } else if (acao === "atualizar") {
                await carregar();
            } else if (acao === "remover-imagem") {
                removerImagemSelecionada(
                    botao.dataset.campo,
                    Number(botao.dataset.posicao)
                );
            } else if (acao === "enviar-imagem") {
                await enviarImagemEditor(botao);
            } else {
                await executarAcao(botao);
            }
        } catch (erro) {
            mensagem(erro.message || "Não foi possível concluir a ação.", true);
        } finally {
            if (botao.isConnected) botao.disabled = false;
        }
    });

    app.addEventListener("change", evento => {
        const selectImagem = evento.target.closest("[data-image-select]");

        if (selectImagem) {
            if (!imagensEditorCarregadas) return;

            const slot = selectImagem.closest("[data-image-slot]");
            if (!slot) return;

            const campo = slot.dataset.campo;
            const posicao = Number(slot.dataset.posicao);
            const valor = selectImagem.value;

            const selecaoAnterior = imagensSelecionadasEditor.find(item =>
                item.campo === campo && item.posicao === posicao
            );

            imagensSelecionadasEditor = imagensSelecionadasEditor.filter(item =>
                !(item.campo === campo && item.posicao === posicao)
            );

            if (valor) {
                const separador = valor.lastIndexOf(":");
                const imagemId = separador >= 0
                    ? valor.slice(0, separador)
                    : "";
                const versaoId = separador >= 0
                    ? Number(valor.slice(separador + 1))
                    : NaN;

                const imagemBiblioteca = bibliotecaImagensEditor.find(item =>
                    item.id === imagemId &&
                    Number(item.versao_atual?.id) === versaoId
                );

                const vinculoAnterior = selecaoAnterior &&
                    selecaoAnterior.imagem_id === imagemId &&
                    selecaoAnterior.versao_imagem_id === versaoId
                    ? selecaoAnterior
                    : null;

                if (imagemBiblioteca) {
                    imagensSelecionadasEditor.push({
                        versao_imagem_id: versaoId,
                        campo,
                        posicao,
                        imagem_id: imagemBiblioteca.id,
                        vinculo_id: null,
                        titulo: imagemBiblioteca.titulo || "Imagem"
                    });
                } else if (vinculoAnterior) {
                    imagensSelecionadasEditor.push(vinculoAnterior);
                } else {
                    throw new Error("A imagem selecionada não está disponível na biblioteca.");
                }
            }

            renderizarSelecoesImagensEditor();

            const mensagemImagens = document.getElementById("editorImagemMensagem");
            if (mensagemImagens) {
                mensagemImagens.textContent =
                    "Seleção atualizada. Salve o rascunho para registrar a alteração.";
            }
            return;
        }

        if (evento.target.id !== "editorTipo" || selecionado) return;

        const tipo = evento.target.value;
        const chave = CHAVES_INSTITUCIONAIS[tipo];

        document.getElementById("editorChave").textContent = chave;
        document.getElementById("editorTitulo").value = TIPOS[tipo];
        document.getElementById("editorDados").value = "{}";
        document.getElementById("editorCampos").innerHTML =
            renderizarFormularioInstitucional(tipo, {});

        const areaImagens = document.getElementById("editorAreaImagens");
        if (areaImagens) {
            areaImagens.innerHTML = ["HOME", "TRATAMENTO"].includes(tipo)
                ? renderizarAreaImagens(tipo, {})
                : "";
        }

        imagensSelecionadasEditor = [];
        renderizarSelecoesImagensEditor();
        atualizarAvisoConteudoExistente(tipo);
    });

    document.addEventListener("DOMContentLoaded", async () => {
        try {
            const usuario = await window.AdminAuthReady;

            if (!usuario || !permitido("visualizar")) {
                app.textContent =
                    "Você não possui permissão para visualizar os conteúdos.";
                return;
            }

            await carregar();
        } catch (erro) {
            console.error("[Site institucional]", erro);
            app.textContent =
                "Não foi possível inicializar o gerenciamento institucional.";
        }
    });

    function mostrarResultado(titulo, dados) {
        const eventos = Array.isArray(dados) ? dados : [];

        function decodificarTexto(valor) {
            return String(valor ?? "").replace(
                /&#(?:x([0-9a-f]{1,6})|(\d{1,7}));?/gi,
                (entidade, hexadecimal, decimal) => {
                    const codigo = hexadecimal
                        ? parseInt(hexadecimal, 16)
                        : Number(decimal);

                    if (
                        !Number.isInteger(codigo) ||
                        codigo <= 0 ||
                        codigo > 0x10FFFF ||
                        (codigo >= 0xD800 && codigo <= 0xDFFF)
                    ) {
                        return entidade;
                    }

                    return String.fromCodePoint(codigo);
                }
            );
        }

        if (!window.AdminModal || typeof window.AdminModal.open !== "function") {
            window.alert("O modal do painel não está disponível para exibir o histórico.");
            return;
        }

        const rotulos = {
            CRIACAO: "Criação",
            RASCUNHO: "Criação de rascunho",
            EDICAO: "Edição",
            PUBLICACAO: "Publicação",
            DESPUBLICACAO: "Despublicação",
            ARQUIVAMENTO: "Arquivamento",
            RESTAURACAO: "Restauração",
            RESTAURACAO_VERSAO: "Restauração de versão anterior"
        };

        window.AdminModal.open({
            title: titulo || "Histórico do conteúdo",
            description: "Registro de alterações e ações realizadas neste conteúdo.",
            content: '<div id="historicoConteudo"></div>',
            icon: "bi-clock-history",
            showCancel: false,
            showConfirm: false
        });

        const container = document.getElementById("historicoConteudo");
        const modal = document.getElementById("adminModal");
        const overlay = document.getElementById("adminModalOverlay");
        const botaoFechar = document.getElementById("modalClose");

        if (modal && overlay) {
            const larguraAnterior = modal.style.maxWidth;
            modal.style.maxWidth = "760px";

            const restaurarLargura = () => {
                modal.style.maxWidth = larguraAnterior;
                botaoFechar?.removeEventListener("click", restaurarLargura);
                overlay.removeEventListener("click", fecharPeloFundo);
                document.removeEventListener("keydown", fecharPeloEscape);
            };

            const fecharPeloFundo = (evento) => {
                if (evento.target === overlay) {
                    restaurarLargura();
                }
            };

            const fecharPeloEscape = (evento) => {
                if (evento.key === "Escape") {
                    restaurarLargura();
                }
            };

            botaoFechar?.addEventListener("click", restaurarLargura);
            overlay.addEventListener("click", fecharPeloFundo);
            document.addEventListener("keydown", fecharPeloEscape);
        }

        if (!container) {
            return;
        }

        if (!eventos.length) {
            const vazio = document.createElement("p");
            vazio.textContent = "Nenhum evento registrado para este conteúdo.";
            vazio.style.padding = "18px 4px";
            vazio.style.textAlign = "center";
            vazio.style.color = "#64748b";
            container.appendChild(vazio);
            return;
        }

        const eventosOrdenados = eventos.slice().sort((a, b) => {
            const dataA = new Date(a.criado_em || 0).getTime();
            const dataB = new Date(b.criado_em || 0).getTime();

            return (Number.isFinite(dataB) ? dataB : 0)
                - (Number.isFinite(dataA) ? dataA : 0);
        });

        eventosOrdenados.forEach((evento) => {
            const cartao = document.createElement("article");
            cartao.style.border = "1px solid #e2e8f0";
            cartao.style.borderRadius = "10px";
            cartao.style.padding = "14px";
            cartao.style.marginBottom = "12px";
            cartao.style.background = "#ffffff";

            const cabecalho = document.createElement("div");
            cabecalho.style.display = "flex";
            cabecalho.style.justifyContent = "space-between";
            cabecalho.style.alignItems = "center";
            cabecalho.style.flexWrap = "wrap";
            cabecalho.style.gap = "8px";
            cabecalho.style.marginBottom = "10px";

            const nomeEvento = document.createElement("strong");
            nomeEvento.textContent = decodificarTexto(
                rotulos[evento.tipo_evento] ||
                evento.tipo_evento ||
                "Evento"
            );

            const data = evento.criado_em
                ? new Date(evento.criado_em)
                : null;

            const dataFormatada = data && !Number.isNaN(data.getTime())
                ? data.toLocaleString("pt-BR")
                : "Data não informada";

            const dataElemento = document.createElement("span");
            dataElemento.textContent = dataFormatada;
            dataElemento.style.fontSize = "12px";
            dataElemento.style.color = "#64748b";

            cabecalho.append(nomeEvento, dataElemento);
            cartao.appendChild(cabecalho);

            function adicionarCampo(rotulo, valor) {
                const linha = document.createElement("p");
                linha.style.margin = "6px 0";
                linha.style.fontSize = "13px";
                linha.style.lineHeight = "1.5";

                const nome = document.createElement("strong");
                nome.textContent = `${rotulo}: `;

                const conteudo = document.createElement("span");
                conteudo.textContent =
                    valor === null || valor === undefined || valor === ""
                        ? "Não informado"
                        : decodificarTexto(valor);

                linha.append(nome, conteudo);
                cartao.appendChild(linha);
            }

            adicionarCampo("Versão", evento.versao_numero);
            adicionarCampo("Responsável", evento.usuario_email || "Não identificado");
            adicionarCampo("Descrição", evento.descricao || "Sem descrição.");

            const campos = Array.isArray(evento.campos_alterados)
                ? evento.campos_alterados.map((campo) => {
                    if (typeof campo === "string") {
                        return decodificarTexto(campo);
                    }

                    try {
                        return JSON.stringify(campo);
                    } catch {
                        return String(campo);
                    }
                }).filter(Boolean).join(", ")
                : "";

            adicionarCampo("Campos alterados", campos || "Nenhum informado");

            container.appendChild(cartao);
        });
    }


    function definirValorInstitucional(objeto, caminho, valor) {
        const partes = caminho.split(".");
        let atual = objeto;

        partes.forEach((parte, indice) => {
            const ultima = indice === partes.length - 1;
            const chave = /^\d+$/.test(parte) ? Number(parte) : parte;

            if (ultima) {
                atual[chave] = valor;
                return;
            }

            const proxima = partes[indice + 1];
            const deveSerArray = /^\d+$/.test(proxima);

            if (
                atual[chave] === null ||
                typeof atual[chave] !== "object"
            ) {
                atual[chave] = deveSerArray ? [] : {};
            }

            atual = atual[chave];
        });
    }

    function coletarDadosInstitucionais() {
        const campoDados = document.getElementById("editorDados");
        const validacao = document.getElementById("editorValidacao");
        let dados;

        try {
            dados = JSON.parse(campoDados.value || "{}");
        } catch {
            throw new Error("Não foi possível recuperar os dados originais.");
        }

        if (!dados || typeof dados !== "object" || Array.isArray(dados)) {
            throw new Error("A estrutura inicial dos dados é inválida.");
        }

        // Preserva propriedades que não possuem campo editável nesta tela.
        dados = JSON.parse(JSON.stringify(dados));

        document.querySelectorAll("#editorCampos [data-campo]").forEach(campo => {
            // Alguns campos representam diretamente itens de listas de texto.
            const caminho = campo.dataset.campo.replace(/\.$/, "");
            const tipo = campo.dataset.tipoCampo;
            let valor = campo.value;

            if (tipo === "json") {
                try {
                    valor = JSON.parse(valor);
                } catch {
                    campo.focus();
                    throw new Error(
                        `O campo "${caminho}" precisa conter JSON válido.`
                    );
                }

                if (!Array.isArray(valor)) {
                    campo.focus();
                    throw new Error(
                        `O campo "${caminho}" precisa conter uma lista.`
                    );
                }
            } else {
                valor = valor.trim();
            }

            if (tipo === "url" && valor) {
                let endereco;

                try {
                    endereco = new URL(valor);
                } catch {
                    campo.focus();
                    throw new Error(`Informe uma URL válida em "${caminho}".`);
                }

                if (endereco.protocol !== "https:") {
                    campo.focus();
                    throw new Error(
                        `A URL de "${caminho}" precisa utilizar HTTPS.`
                    );
                }
            }

            definirValorInstitucional(dados, caminho, valor);
        });

        validacao.textContent = "Campos validados. Enviando rascunho...";
        return dados;
    }

    async function salvar() {
        const titulo = document.getElementById("editorTitulo")?.value.trim();

        if (!titulo) {
            throw new Error("Informe o título administrativo.");
        }

        const dados = coletarDadosInstitucionais();

        let endpoint;
        let payload;

        if (selecionado) {
            if (!permitido("editar")) {
                throw new Error("Você não possui permissão para editar conteúdos.");
            }

            endpoint = `conteudos/${selecionado.id}/rascunhos/`;
            payload = { titulo, dados };
        } else {
            if (!permitido("criar")) {
                throw new Error("Você não possui permissão para criar conteúdos.");
            }

            const tipo = document.getElementById("editorTipo")?.value;
            const chave = CHAVES_INSTITUCIONAIS[tipo];

            if (!tipo || !Object.hasOwn(TIPOS, tipo) || !chave) {
                throw new Error("Selecione um tipo de conteúdo válido.");
            }

            const duplicado = conteudos.some(item =>
                item.tipo === tipo && item.chave === chave
            );

            if (duplicado) {
                throw new Error(
                    "Já existe um conteúdo cadastrado para este tipo institucional."
                );
            }

            endpoint = "conteudos/";
            payload = { tipo, chave, titulo, dados };
        }

        const tipoConteudo = selecionado
            ? selecionado.tipo
            : document.getElementById("editorTipo")?.value;

        if (["HOME", "TRATAMENTO"].includes(tipoConteudo)) {
            if (!imagensEditorCarregadas) {
                throw new Error(
                    "Salvamento bloqueado: aguarde o carregamento da biblioteca de imagens."
                );
            }

            payload.imagens = imagensSelecionadasEditor.map(imagem => ({
                versao_imagem_id: imagem.versao_imagem_id,
                campo: imagem.campo,
                posicao: imagem.posicao
            }));
        }

        await requisitar(endpoint, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });

        selecionado = null;
        await carregar();
        mensagem("Rascunho salvo com sucesso.");
    }

    async function abrirPreviaVisual(id) {
        const item = conteudos.find(
            registro => Number(registro.id) === Number(id)
        );

        if (!item || !Object.hasOwn(TIPOS, item.tipo)) {
            throw new Error("Não foi possível identificar o tipo do conteúdo.");
        }

        const paginas = {
            HOME: "/index.html",
            SOBRE: "/pages/sobre.html",
            CONTATO: "/pages/contato.html",
            FAQ: "/pages/faq.html",
            DEPOIMENTO: "/pages/depoimentos.html",
            TRATAMENTO: "/pages/tratamentos.html",
            EQUIPE: "/pages/equipe.html",
            CABECALHO: "/index.html",
            RODAPE: "/index.html"
        };

        const desenvolvimento = ["5500", "5501", "5502"].includes(
            window.location.port
        );

        const origemPublica = desenvolvimento
            ? `${window.location.protocol}//${window.location.hostname}:5501`
            : window.location.origin;

        const destino = new URL(paginas[item.tipo], origemPublica);
        const token = window.crypto.randomUUID();

        destino.searchParams.set("preview", "1");
        destino.searchParams.set("token", token);

        // A abertura ocorre antes da requisição assíncrona para evitar
        // bloqueio do navegador a novas abas.
        const janela = window.open(destino.href, "_blank");

        if (!janela) {
            throw new Error(
                "O navegador bloqueou a nova aba. Permita pop-ups para abrir a prévia."
            );
        }

        let pronto = false;
        let resultado = null;
        let enviado = false;

        const limpar = () => {
            window.removeEventListener("message", receberPronto);
            window.clearTimeout(limite);
        };

        const enviar = () => {
            if (!pronto || !resultado || enviado) return;

            if (janela.closed) {
                limpar();
                return;
            }

            janela.postMessage({
                type: "clinica:preview:data",
                token,
                payload: resultado
            }, origemPublica);

            enviado = true;
            limpar();
        };

        const receberPronto = evento => {
            if (
                evento.origin !== origemPublica ||
                evento.source !== janela ||
                evento.data?.type !== "clinica:preview:ready" ||
                evento.data?.token !== token
            ) {
                return;
            }

            pronto = true;
            enviar();
        };

        window.addEventListener("message", receberPronto);

        const limite = window.setTimeout(() => {
            limpar();

            if (!enviado && !janela.closed) {
                janela.close();
            }
        }, 30000);

        try {
            resultado = await requisitar(`conteudos/${id}/preview/`);

            if (
                !resultado ||
                resultado.preview !== true ||
                resultado.tipo !== item.tipo ||
                !resultado.dados ||
                typeof resultado.dados !== "object"
            ) {
                throw new Error("A API retornou dados inválidos para a prévia.");
            }

            enviar();
        } catch (erro) {
            limpar();

            if (!janela.closed) {
                janela.close();
            }

            throw erro;
        }
    }

    async function executarAcao(botao) {
        const acao = botao.dataset.action;
        const id = botao.dataset.id;

        if (acao === "salvar") {
            await salvar();
            return;
        }

        if (!id) {
            throw new Error("Identificador do conteúdo não informado.");
        }

        const endpoint = `conteudos/${id}/`;

        if (acao === "preview") {
            if (!permitido("editar")) {
                throw new Error("Você não possui permissão para consultar a prévia.");
            }

            await abrirPreviaVisual(id);
            return;
        }

        if (acao === "historico") {
            if (!permitido("historico")) {
                throw new Error("Você não possui permissão para consultar o histórico.");
            }

            const resultado = await requisitar(`${endpoint}historico/`);
            mostrarResultado("Histórico do conteúdo", resultado);
            return;
        }

        if (acao === "publicar") {
            if (!permitido("publicar")) {
                throw new Error("Você não possui permissão para publicar.");
            }

            const versaoId = Number(botao.dataset.version);

            if (!Number.isInteger(versaoId) || versaoId <= 0) {
                throw new Error("Versão de publicação inválida.");
            }

            if (!window.confirm("Confirma a publicação desta versão?")) return;

            await requisitar(`${endpoint}publicar/`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ versao_id: versaoId })
            });

            await carregar();
            mensagem("Conteúdo publicado com sucesso.");
            return;
        }

        const operacoes = {
            despublicar: {
                permissao: "publicar",
                rota: "despublicar/",
                confirmacao: "Confirma a despublicação deste conteúdo?",
                sucesso: "Conteúdo despublicado com sucesso."
            },
            arquivar: {
                permissao: "arquivar",
                rota: "arquivar/",
                confirmacao: "Confirma o arquivamento deste conteúdo?",
                sucesso: "Conteúdo arquivado com sucesso."
            },
            restaurar: {
                permissao: "arquivar",
                rota: "restaurar/",
                confirmacao: "Confirma a restauração deste conteúdo?",
                sucesso: "Conteúdo restaurado com sucesso."
            }
        };

        const operacao = operacoes[acao];

        if (!operacao) {
            throw new Error("Ação não reconhecida.");
        }

        if (!permitido(operacao.permissao)) {
            throw new Error("Você não possui permissão para esta operação.");
        }

        if (!window.confirm(operacao.confirmacao)) return;

        await requisitar(`${endpoint}${operacao.rota}`, {
            method: "POST"
        });

        await carregar();
        mensagem(operacao.sucesso);
    }
})();
