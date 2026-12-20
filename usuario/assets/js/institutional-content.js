/* ============================================
   CLÍNICA SORRISO PERFEITO
   INSTITUTIONAL-CONTENT.JS
   Conteúdos institucionais publicados.
============================================ */

(() => {
    "use strict";

    const API_BASE_URL = ["5500", "5501", "5502"].includes(
        window.location.port
    )
        ? `${window.location.protocol}//${window.location.hostname}:8000/api`
        : "/api";

    const ENDPOINT = `${API_BASE_URL}/site-institucional/publico/conteudos/`;

    let conteudos = [];
    let carregamentoIniciado = false;

    function textoValido(valor) {
        return typeof valor === "string" && valor.trim().length > 0;
    }

    function normalizarLista(payload) {
        if (Array.isArray(payload)) return payload;

        if (payload && Array.isArray(payload.results)) {
            return payload.results;
        }

        return [];
    }

    function obterConteudo(tipo, chave) {
        return conteudos.find((item) => {
            return item.tipo === tipo && item.chave === chave;
        }) || null;
    }

    function obterConteudosPorTipo(tipo) {
        return conteudos.filter((item) => item.tipo === tipo);
    }


    const parametrosPreview = new URLSearchParams(window.location.search);
    const modoPreview = parametrosPreview.get("preview") === "1";
    const tokenPreview = parametrosPreview.get("token");

    const origemAdmin = ["5500", "5501", "5502"].includes(
        window.location.port
    )
        ? `${window.location.protocol}//${window.location.hostname}:5502`
        : window.location.origin;

    function criarApiInstitucional(disponivel, erro) {
        return Object.freeze({
            disponivel,
            erro,
            listar: () => [...conteudos],
            obter: obterConteudo,
            porTipo: obterConteudosPorTipo,
            imagem: obterImagem
        });
    }

    function renderizarConteudosInstitucionais(api) {
        renderizarHome(api);
        renderizarEquipeHome(api);
        renderizarDepoimentosHome(api);
        renderizarSobre(api);
        renderizarContato(api);
        renderizarFaq(api);
        renderizarEquipe(api);
        renderizarTratamentos(api);
        renderizarDepoimentos(api);
        renderizarCabecalho(api);
        renderizarRodape(api);
    }

    function receberDadosPreview(evento) {
        if (
            !modoPreview ||
            !tokenPreview ||
            evento.origin !== origemAdmin ||
            evento.source !== window.opener ||
            evento.data?.type !== "clinica:preview:data" ||
            evento.data?.token !== tokenPreview
        ) {
            return;
        }

        const payload = evento.data.payload;

        if (
            !payload ||
            payload.preview !== true ||
            typeof payload.tipo !== "string" ||
            typeof payload.chave !== "string" ||
            !payload.dados ||
            typeof payload.dados !== "object" ||
            Array.isArray(payload.dados) ||
            !Array.isArray(payload.imagens)
        ) {
            console.error("[Prévia institucional] Dados recebidos inválidos.");
            return;
        }

        const registroPreview = {
            ...payload,
            titulo: typeof payload.dados.titulo === "string"
                ? payload.dados.titulo
                : ""
        };

        const indiceExistente = conteudos.findIndex(item =>
            item.tipo === payload.tipo &&
            item.chave === payload.chave
        );

        if (indiceExistente >= 0) {
            conteudos = conteudos.map((item, indice) =>
                indice === indiceExistente ? registroPreview : item
            );
        } else {
            conteudos = [...conteudos, registroPreview];
        }

        const apiPreview = criarApiInstitucional(true, null);

        window.clinicaInstitutionalContent = apiPreview;
        renderizarConteudosInstitucionais(apiPreview);

        document.dispatchEvent(
            new CustomEvent("institutionalContentLoaded", {
                detail: apiPreview
            })
        );

        document.title = `Prévia — ${document.title}`;
        console.info(
            "[Prévia institucional] Rascunho carregado sem publicação."
        );
    }

    window.addEventListener("message", receberDadosPreview);

    function obterImagem(registro, campo, posicao = 0) {
        if (!registro || !Array.isArray(registro.imagens)) {
            return null;
        }

        const imagem = registro.imagens.find((item) => {
            return item.campo === campo &&
                Number(item.posicao) === Number(posicao);
        });

        if (!imagem || typeof imagem.url !== "string") {
            return null;
        }

        try {
            const baseApi = new URL(API_BASE_URL, window.location.origin);
            const url = new URL(imagem.url, baseApi);
            const prefixoPermitido =
                `${baseApi.pathname.replace(/\/+$/, "")}/site-institucional/`;

            if (
                url.origin !== baseApi.origin ||
                !["http:", "https:"].includes(url.protocol) ||
                !url.pathname.startsWith(prefixoPermitido)
            ) {
                return null;
            }

            return url.href;
        } catch (_) {
            return null;
        }
    }

    function atualizarTexto(elemento, valor) {
        if (elemento && textoValido(valor)) {
            elemento.textContent = valor.trim();
        }
    }

    function atualizarHero(registro) {
        const home = registro?.dados;

        if (!home || typeof home !== "object" || Array.isArray(home)) {
            return;
        }

        const hero = home.hero;

        if (!hero || typeof hero !== "object" || Array.isArray(hero)) {
            return;
        }

        const subtitulo = document.querySelector(
            ".hero-content .hero-subtitle"
        );

        atualizarTexto(subtitulo, hero.subtitulo);

        const titulo = document.querySelector(".hero-content h1");

        if (titulo) {
            const destaqueExistente = titulo.querySelector("span");
            const destaque = destaqueExistente || document.createElement("span");

            if (textoValido(hero.destaque)) {
                destaque.textContent = hero.destaque.trim();
            }

            if (textoValido(hero.titulo)) {
                const texto = document.createTextNode(
                    `${hero.titulo.trim()} `
                );

                titulo.replaceChildren(texto, destaque);
            } else if (!destaqueExistente && textoValido(hero.destaque)) {
                titulo.appendChild(destaque);
            }
        }

        const descricao = document.querySelector(
            ".hero-content > p"
        );

        atualizarTexto(descricao, hero.descricao);

        const imagem = document.querySelector(
            ".hero-image-wrapper > img"
        );

        const urlImagem = obterImagem(registro, "hero");

        if (imagem && urlImagem) {
            imagem.src = urlImagem;

            if (textoValido(hero.imagem_alt)) {
                imagem.alt = hero.imagem_alt.trim();
            }
        }
    }

    function atualizarEstatisticas(home) {
        if (!Array.isArray(home.estatisticas)) return;

        const elementos = document.querySelectorAll(
            ".hero-info > div"
        );

        home.estatisticas.forEach((item, indice) => {
            if (!item || typeof item !== "object") return;

            const elemento = elementos[indice];
            if (!elemento) return;

            atualizarTexto(
                elemento.querySelector("strong"),
                item.valor
            );

            atualizarTexto(
                elemento.querySelector("span"),
                item.rotulo
            );
        });
    }

    function atualizarTratamentos(registro) {
        const home = registro?.dados;

        if (!home || typeof home !== "object" || Array.isArray(home)) {
            return;
        }

        if (!Array.isArray(home.tratamentos_destaque)) return;

        const tratamentos = home.tratamentos_destaque.filter((item) => {
            return item && typeof item === "object" && !Array.isArray(item);
        });

        if (!tratamentos.length) return;

        const grade = document.querySelector(
            ".tratamentos .row.g-4"
        );

        if (!grade) return;

        const colunasOriginais = Array.from(grade.children);
        const modelo = colunasOriginais[0];

        if (!modelo) return;

        const novasColunas = tratamentos.map((item, indice) => {
            const base = colunasOriginais[indice] || modelo;
            const coluna = base.cloneNode(true);

            const titulo = coluna.querySelector(
                ".tratamento-content h3"
            );

            const descricao = coluna.querySelector(
                ".tratamento-content p"
            );

            const imagem = coluna.querySelector(
                ".tratamento-image img"
            );

            atualizarTexto(titulo, item.titulo);
            atualizarTexto(descricao, item.descricao);

            if (imagem) {
                const urlImagem = obterImagem(
                    registro,
                    "tratamentos_destaque",
                    indice
                );

                if (urlImagem) {
                    imagem.src = urlImagem;

                    if (textoValido(item.imagem_alt)) {
                        imagem.alt = item.imagem_alt.trim();
                    }
                }
            }

            return coluna;
        });

        grade.replaceChildren(...novasColunas);
    }


    function atualizarTituloComDestaque(elemento, titulo, destaque) {
        if (!elemento) return;

        if (!textoValido(titulo) && !textoValido(destaque)) {
            return;
        }

        const spanExistente = elemento.querySelector("span");
        const span = spanExistente || document.createElement("span");

        if (textoValido(destaque)) {
            span.textContent = destaque.trim();
        }

        if (textoValido(titulo)) {
            elemento.replaceChildren(
                document.createTextNode(`${titulo.trim()} `),
                span
            );
        } else if (!spanExistente && textoValido(destaque)) {
            elemento.appendChild(span);
        }
    }

    function atualizarCardsSobre(
        seletorGrade,
        seletorCard,
        itens
    ) {
        if (!Array.isArray(itens)) return;

        const grade = document.querySelector(seletorGrade);
        if (!grade) return;

        const colunasOriginais = Array.from(grade.children);
        const modelo = colunasOriginais.find((coluna) => {
            return coluna.querySelector(seletorCard);
        });

        if (!modelo) return;

        const itensValidos = itens.filter((item) => {
            return item &&
                typeof item === "object" &&
                !Array.isArray(item);
        });

        if (!itensValidos.length) return;

        const novasColunas = itensValidos.map((item, indice) => {
            const base = colunasOriginais[indice] || modelo;
            const coluna = base.cloneNode(true);
            const card = coluna.querySelector(seletorCard);

            if (!card) return coluna;

            atualizarTexto(
                card.querySelector("h3"),
                item.titulo
            );

            atualizarTexto(
                card.querySelector("p"),
                item.descricao
            );

            return coluna;
        });

        grade.replaceChildren(...novasColunas);

        // Ativa os cards clonados que nao passaram pelo observer inicial.
        novasColunas.forEach((coluna) => {
            coluna.classList.remove("reveal", "reveal-left", "reveal-right", "reveal-zoom");
            coluna.classList.add("active");
        });
    }

    function renderizarSobre(api) {
        const sobre = api.obter("SOBRE", "sobre-clinica");

        if (
            !sobre ||
            !sobre.dados ||
            typeof sobre.dados !== "object" ||
            Array.isArray(sobre.dados)
        ) {
            return;
        }

        const dados = sobre.dados;

        // 1. Banner superior.
        if (dados.banner && typeof dados.banner === "object") {
            const banner = document.querySelector(".page-banner");

            atualizarTituloComDestaque(
                banner?.querySelector("h1"),
                dados.banner.titulo,
                dados.banner.destaque
            );

            atualizarTexto(
                banner?.querySelector("p"),
                dados.banner.descricao
            );
        }

        // 2. Nossa história.
        if (dados.historia && typeof dados.historia === "object") {
            const historia = dados.historia;
            const secao = document.querySelector(".about-history");

            atualizarTexto(
                secao?.querySelector(".section-subtitle"),
                historia.subtitulo
            );

            atualizarTituloComDestaque(
                secao?.querySelector("h2"),
                historia.titulo,
                historia.destaque
            );

            if (Array.isArray(historia.paragrafos)) {
                const paragrafos = secao
                    ? secao.querySelectorAll(".col-lg-6.reveal-right > p")
                    : [];

                historia.paragrafos.forEach((texto, indice) => {
                    atualizarTexto(paragrafos[indice], texto);
                });
            }

            const imagem = secao?.querySelector(
                ".about-image-wrapper img"
            );

            const urlImagem = obterImagem(sobre, "historia");

            if (imagem && urlImagem) {
                imagem.src = urlImagem;

                if (textoValido(historia.imagem_alt)) {
                    imagem.alt = historia.imagem_alt.trim();
                }
            }
        }

        // 3. Missão, visão e valores.
        if (dados.identidade && typeof dados.identidade === "object") {
            const identidade = dados.identidade;
            const secao = document.querySelector(".mission-values");

            atualizarTexto(
                secao?.querySelector(".section-subtitle"),
                identidade.subtitulo
            );

            atualizarTituloComDestaque(
                secao?.querySelector("h2"),
                identidade.titulo,
                identidade.destaque
            );

            atualizarTexto(
                secao?.querySelector(".section-header > p"),
                identidade.descricao
            );

            atualizarCardsSobre(
                ".mission-values .row.g-4.mt-4",
                ".purpose-card",
                identidade.cards
            );
        }

        // 4. Diferenciais.
        if (
            dados.diferenciais &&
            typeof dados.diferenciais === "object"
        ) {
            const diferenciais = dados.diferenciais;
            const secao = document.querySelector(".about-differentials");

            atualizarTexto(
                secao?.querySelector(".section-subtitle"),
                diferenciais.subtitulo
            );

            atualizarTituloComDestaque(
                secao?.querySelector("h2"),
                diferenciais.titulo,
                diferenciais.destaque
            );

            atualizarTexto(
                secao?.querySelector(".section-header > p"),
                diferenciais.descricao
            );

            atualizarCardsSobre(
                ".about-differentials .row.g-4.mt-4",
                ".differential-card",
                diferenciais.cards
            );
        }

        // 5. Chamada para agendamento.
        if (dados.cta && typeof dados.cta === "object") {
            const cta = dados.cta;
            const secao = document.querySelector(".about-cta-content");

            atualizarTexto(
                secao?.querySelector(".section-subtitle"),
                cta.subtitulo
            );

            atualizarTituloComDestaque(
                secao?.querySelector("h2"),
                cta.titulo,
                cta.destaque
            );

            atualizarTexto(
                secao?.querySelector("p"),
                cta.descricao
            );
        }
    }


    function renderizarContato(api) {
        const contato = api.obter("CONTATO", "contato-principal");

        if (
            !contato ||
            !contato.dados ||
            typeof contato.dados !== "object" ||
            Array.isArray(contato.dados)
        ) {
            return;
        }

        const dados = contato.dados;

        // 1. Canais de contato: somente textos, sem alterar links ou ícones.
        if (dados.canais && typeof dados.canais === "object") {
            const canais = dados.canais;
            const secao = document.querySelector(".contact-info-section");

            atualizarTexto(
                secao?.querySelector(".section-label"),
                canais.subtitulo
            );

            atualizarTituloComDestaque(
                secao?.querySelector(".section-heading h2"),
                canais.titulo,
                canais.destaque
            );

            atualizarTexto(
                secao?.querySelector(".section-heading > p"),
                canais.descricao
            );

            if (Array.isArray(canais.cards)) {
                const cards = secao
                    ? secao.querySelectorAll(".contact-info-card")
                    : [];

                canais.cards.forEach((item, indice) => {
                    if (
                        !item ||
                        typeof item !== "object" ||
                        Array.isArray(item)
                    ) return;

                    const card = cards[indice];
                    if (!card) return;

                    atualizarTexto(card.querySelector("h3"), item.titulo);
                    atualizarTexto(card.querySelector("p"), item.descricao);

                    // Atualiza os destinos usando os dados cadastrados no CMS.
                    const link = card.querySelector("a");
                    const valor = typeof item.descricao === "string"
                        ? item.descricao.trim()
                        : "";

                    if (link && valor && indice === 0) {
                        const digitos = valor.replace(/\D/g, "");
                        const telefone = digitos.startsWith("55")
                            ? digitos
                            : `55${digitos}`;

                        if (/^55\d{10,11}$/.test(telefone)) {
                            link.href = `https://wa.me/${telefone}`;
                            link.target = "_blank";
                            link.rel = "noopener noreferrer";
                        }
                    }

                    if (link && valor && indice === 1) {
                        const digitos = valor.replace(/\D/g, "");
                        const telefone = digitos.startsWith("55")
                            ? digitos
                            : `55${digitos}`;

                        if (/^55\d{10,11}$/.test(telefone)) {
                            link.href = `tel:+${telefone}`;
                            atualizarTextoPreservandoIcone(link, valor);
                        }
                    }

                    if (
                        link &&
                        valor &&
                        indice === 2 &&
                        /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(valor)
                    ) {
                        link.href = `mailto:${valor}`;
                    }
                });
            }
        }

        // 2. Horários, endereço e privacidade.
        // Não acessa a coluna nem os elementos do formulário.
        if (dados.atendimento && typeof dados.atendimento === "object") {
            const atendimento = dados.atendimento;
            const secao = document.querySelector(".contact-form-section");
            const detalhes = secao?.querySelectorAll(".contact-detail") || [];

            const horario = detalhes[0];

            atualizarTexto(
                horario?.querySelector("h4"),
                atendimento.titulo_horarios
            );

            if (Array.isArray(atendimento.horarios)) {
                const paragrafos = horario?.querySelectorAll("p") || [];

                atendimento.horarios.forEach((texto, indice) => {
                    atualizarTexto(paragrafos[indice], texto);
                });
            }

            const endereco = detalhes[1];

            atualizarTexto(
                endereco?.querySelector("h4"),
                atendimento.titulo_endereco
            );

            atualizarTexto(
                endereco?.querySelector("p"),
                atendimento.endereco
            );

            atualizarTexto(
                endereco?.querySelector("small"),
                atendimento.endereco_complemento
            );

            const privacidade = detalhes[2];

            atualizarTexto(
                privacidade?.querySelector("h4"),
                atendimento.titulo_privacidade
            );

            atualizarTexto(
                privacidade?.querySelector("p"),
                atendimento.privacidade
            );
        }

        // 3. Localização: textos e título acessível do mapa.
        // O iframe, seu endereço e o link externo permanecem intactos.
        if (dados.localizacao && typeof dados.localizacao === "object") {
            const localizacao = dados.localizacao;
            const secao = document.querySelector(".contact-location-section");

            atualizarTexto(
                secao?.querySelector(".section-label"),
                localizacao.subtitulo
            );

            atualizarTituloComDestaque(
                secao?.querySelector(".section-heading h2"),
                localizacao.titulo,
                localizacao.destaque
            );

            atualizarTexto(
                secao?.querySelector(".section-heading > p"),
                localizacao.descricao
            );

            atualizarTexto(
                secao?.querySelector(".location-description h3"),
                localizacao.nome
            );

            atualizarTexto(
                secao?.querySelector(".location-description p"),
                localizacao.endereco
            );

            atualizarTexto(
                secao?.querySelector(".location-description small"),
                localizacao.complemento
            );

            const mapa = secao?.querySelector(".location-map iframe");
            const linkMapa = secao?.querySelector(
                '.location-description a[href*="google.com/maps"]'
            );

            if (mapa && textoValido(localizacao.mapa_titulo)) {
                mapa.title = localizacao.mapa_titulo.trim();
            }

            // Sincroniza o mapa com o endereço cadastrado no CMS.
            if (textoValido(localizacao.endereco)) {
                const consulta = [
                    localizacao.nome,
                    localizacao.endereco,
                    localizacao.complemento,
                    "Soure, Pará, Brasil"
                ]
                    .filter(textoValido)
                    .map(valor => valor.trim())
                    .join(", ");

                const consultaCodificada = encodeURIComponent(consulta);

                if (mapa) {
                    mapa.src =
                        `https://www.google.com/maps?q=${consultaCodificada}&output=embed`;
                }

                if (linkMapa) {
                    linkMapa.href =
                        `https://www.google.com/maps/search/?api=1&query=${consultaCodificada}`;
                    linkMapa.target = "_blank";
                    linkMapa.rel = "noopener noreferrer";
                }
            }
        }

        // 4. Chamada final: preserva o link e o botão de agendamento.
        if (dados.cta && typeof dados.cta === "object") {
            const cta = dados.cta;
            const secao = document.querySelector(".contact-cta-content");

            atualizarTexto(
                secao?.querySelector(".section-label"),
                cta.subtitulo
            );

            atualizarTexto(
                secao?.querySelector("h2"),
                cta.titulo
            );

            atualizarTexto(
                secao?.querySelector("p"),
                cta.descricao
            );
        }
    }


    function renderizarFaq(api) {
        const faq = api.obter("FAQ", "faq-principal");

        if (
            !faq ||
            !faq.dados ||
            typeof faq.dados !== "object" ||
            Array.isArray(faq.dados)
        ) {
            return;
        }

        const dados = faq.dados;

        // 1. Introdução: preserva a busca e seus identificadores.
        if (dados.introducao && typeof dados.introducao === "object") {
            const introducao = dados.introducao;
            const secao = document.querySelector(".faq-intro");
            const cabecalho = secao?.querySelector(".section-header");

            atualizarTexto(
                cabecalho?.querySelector(".section-subtitle"),
                introducao.subtitulo
            );

            atualizarTituloComDestaque(
                cabecalho?.querySelector("h2"),
                introducao.titulo,
                introducao.destaque
            );

            atualizarTexto(
                cabecalho?.querySelector("p"),
                introducao.descricao
            );

            const busca = secao?.querySelector("#faqSearch");

            if (busca && textoValido(introducao.busca_placeholder)) {
                busca.placeholder = introducao.busca_placeholder.trim();
            }
        }

        // 2. Categorias e perguntas.
        // Atualiza os elementos existentes sem reconstruir accordions,
        // preservar IDs, estados Bootstrap e referências do faq.js.
        if (Array.isArray(dados.categorias)) {
            const categoriasExistentes = document.querySelectorAll(
                ".faq-content .faq-category"
            );

            dados.categorias.forEach((categoria, indiceCategoria) => {
                if (
                    !categoria ||
                    typeof categoria !== "object" ||
                    Array.isArray(categoria)
                ) return;

                const elementoCategoria = categoriasExistentes[indiceCategoria];
                if (!elementoCategoria) return;

                atualizarTexto(
                    elementoCategoria.querySelector(".faq-category-title h2"),
                    categoria.titulo
                );

                if (!Array.isArray(categoria.perguntas)) return;

                const perguntasExistentes = elementoCategoria.querySelectorAll(
                    ".faq-item"
                );

                categoria.perguntas.forEach((item, indicePergunta) => {
                    if (
                        !item ||
                        typeof item !== "object" ||
                        Array.isArray(item)
                    ) return;

                    const elementoPergunta = perguntasExistentes[indicePergunta];
                    if (!elementoPergunta) return;

                    atualizarTexto(
                        elementoPergunta.querySelector(".accordion-button"),
                        item.pergunta
                    );

                    atualizarTexto(
                        elementoPergunta.querySelector(".accordion-body"),
                        item.resposta
                    );
                });
            });
        }

        // 3. Chamada final: preserva os links de contato e agendamento.
        if (dados.cta && typeof dados.cta === "object") {
            const cta = dados.cta;
            const secao = document.querySelector(".faq-contact-card");

            atualizarTexto(
                secao?.querySelector(".section-subtitle"),
                cta.subtitulo
            );

            atualizarTituloComDestaque(
                secao?.querySelector("h2"),
                cta.titulo,
                cta.destaque
            );

            atualizarTexto(
                secao?.querySelector("p"),
                cta.descricao
            );
        }
    }


    function renderizarEquipe(api) {
        const secaoProfissionais = document.querySelector(".team-members");

        // Não exibe cartões ilustrativos sem profissionais publicados.
        if (secaoProfissionais) {
            secaoProfissionais.hidden = true;
        }

        const equipe = api.obter("EQUIPE", "equipe-principal");

        if (
            !equipe ||
            !equipe.dados ||
            typeof equipe.dados !== "object" ||
            Array.isArray(equipe.dados)
        ) {
            return;
        }

        const dados = equipe.dados;

        // 1. Apresentação da equipe.
        if (
            dados.introducao &&
            typeof dados.introducao === "object"
        ) {
            const introducao = dados.introducao;
            const secao = document.querySelector(".team-intro");

            atualizarTexto(
                secao?.querySelector(".section-subtitle"),
                introducao.subtitulo
            );

            atualizarTituloComDestaque(
                secao?.querySelector("h2"),
                introducao.titulo,
                introducao.destaque
            );

            atualizarTexto(
                secao?.querySelector(".section-header > p"),
                introducao.descricao
            );
        }

        // 2. Profissionais.
        // Exibe somente cartões com nome e especialidade cadastrados.
        if (Array.isArray(dados.profissionais)) {
            const cards = document.querySelectorAll(
                ".team-members .team-card"
            );

            cards.forEach((card, indice) => {
                const profissional = dados.profissionais[indice];
                const coluna = card.closest(".col-md-6, .col-lg-4");

                const valido =
                    profissional &&
                    typeof profissional === "object" &&
                    !Array.isArray(profissional);

                const nome = valido && textoValido(profissional.nome)
                    ? profissional.nome.trim()
                    : "";

                const especialidade =
                    valido && textoValido(profissional.especialidade)
                        ? profissional.especialidade.trim()
                        : "";

                const exibir = Boolean(nome && especialidade);

                if (coluna) coluna.hidden = !exibir;
                if (!exibir) return;

                const titulo = card.querySelector("h3");
                const especialidadeElemento =
                    card.querySelector(".team-specialty");
                const descricao = card.querySelector(".team-info > p");
                const registro =
                    card.querySelector(".team-registration");

                if (titulo) titulo.textContent = nome;
                if (especialidadeElemento) {
                    especialidadeElemento.textContent = especialidade;
                }

                if (descricao) {
                    descricao.textContent =
                        textoValido(profissional.descricao)
                            ? profissional.descricao.trim()
                            : "";
                    descricao.hidden = !textoValido(profissional.descricao);
                }

                if (registro) {
                    const temRegistro = textoValido(profissional.registro);
                    registro.hidden = !temRegistro;

                    if (temRegistro) {
                        atualizarTextoPreservandoIcone(
                            registro,
                            profissional.registro
                        );
                    }
                }

                const imagemContainer = card.querySelector(".team-image");
                const imagem = imagemContainer?.querySelector("img");
                const urlImagem = obterImagem(
                    equipe,
                    "profissionais",
                    indice
                );

                if (imagemContainer) {
                    imagemContainer.hidden = !urlImagem;
                }

                if (imagem && urlImagem) {
                    imagem.src = urlImagem;
                    imagem.alt = textoValido(profissional.imagem_alt)
                        ? profissional.imagem_alt.trim()
                        : nome;
                } else if (imagem) {
                    imagem.removeAttribute("src");
                    imagem.alt = "";
                }
            });

            const possuiProfissional = Array.from(cards).some((card) => {
                const coluna = card.closest(".col-md-6, .col-lg-4");
                return coluna && !coluna.hidden;
            });

            if (secaoProfissionais) {
                secaoProfissionais.hidden = !possuiProfissional;
            }
        }

        // 3. Nosso compromisso e benefícios.
        if (
            dados.compromisso &&
            typeof dados.compromisso === "object"
        ) {
            const compromisso = dados.compromisso;
            const secao = document.querySelector(".team-commitment");
            const colunaTexto = secao?.querySelector(
                ".row > .col-lg-6.reveal-left"
            );

            atualizarTexto(
                colunaTexto?.querySelector(".section-subtitle"),
                compromisso.subtitulo
            );

            atualizarTituloComDestaque(
                colunaTexto?.querySelector("h2"),
                compromisso.titulo,
                compromisso.destaque
            );

            if (Array.isArray(compromisso.paragrafos)) {
                const paragrafos = colunaTexto?.querySelectorAll(":scope > p");

                compromisso.paragrafos.forEach((texto, indice) => {
                    atualizarTexto(paragrafos?.[indice], texto);
                });
            }

            if (Array.isArray(compromisso.beneficios)) {
                const beneficios = secao?.querySelectorAll(
                    ".team-benefit-item"
                );

                compromisso.beneficios.forEach((beneficio, indice) => {
                    if (
                        !beneficio ||
                        typeof beneficio !== "object" ||
                        Array.isArray(beneficio)
                    ) return;

                    const elemento = beneficios?.[indice];
                    if (!elemento) return;

                    atualizarTexto(
                        elemento.querySelector("h3"),
                        beneficio.titulo
                    );

                    atualizarTexto(
                        elemento.querySelector("p"),
                        beneficio.descricao
                    );
                });
            }
        }

        // 4. Chamada para agendamento.
        // O link e sua URL permanecem fixos no HTML.
        if (dados.cta && typeof dados.cta === "object") {
            const cta = dados.cta;
            const secao = document.querySelector(
                ".team-cta .about-cta-content"
            );

            atualizarTexto(
                secao?.querySelector(".section-subtitle"),
                cta.subtitulo
            );

            atualizarTituloComDestaque(
                secao?.querySelector("h2"),
                cta.titulo,
                cta.destaque
            );

            atualizarTexto(
                secao?.querySelector("p"),
                cta.descricao
            );
        }
    }


    function renderizarTratamentos(api) {
        const conteudo = api.obter(
            "TRATAMENTO",
            "tratamentos-principais"
        );

        if (
            !conteudo ||
            !conteudo.dados ||
            typeof conteudo.dados !== "object" ||
            Array.isArray(conteudo.dados)
        ) {
            return;
        }

        const dados = conteudo.dados;

        // 1. Introdução.
        if (
            dados.introducao &&
            typeof dados.introducao === "object"
        ) {
            const introducao = dados.introducao;
            const secao = document.querySelector(".treatments-intro");

            atualizarTexto(
                secao?.querySelector(".section-subtitle"),
                introducao.subtitulo
            );

            atualizarTituloComDestaque(
                secao?.querySelector("h2"),
                introducao.titulo,
                introducao.destaque
            );

            atualizarTexto(
                secao?.querySelector(".section-header > p"),
                introducao.descricao
            );
        }

        // 2. Oito especialidades.
        // Não cria, remove ou reordena cards.
        if (Array.isArray(dados.especialidades)) {
            const cards = document.querySelectorAll(
                ".treatments-list .specialty-card"
            );

            dados.especialidades.forEach((especialidade, indice) => {
                if (
                    !especialidade ||
                    typeof especialidade !== "object" ||
                    Array.isArray(especialidade)
                ) return;

                const card = cards[indice];
                if (!card) return;

                atualizarTexto(
                    card.querySelector(".specialty-category"),
                    especialidade.categoria
                );

                atualizarTexto(
                    card.querySelector(".specialty-content > h3"),
                    especialidade.titulo
                );

                atualizarTexto(
                    card.querySelector(".specialty-content > p"),
                    especialidade.descricao
                );

                const textosInfo = card.querySelectorAll(
                    ".specialty-info > p"
                );

                atualizarTexto(
                    textosInfo[0],
                    especialidade.por_que_fazer
                );

                atualizarTexto(
                    textosInfo[1],
                    especialidade.quando_procurar
                );

                // A imagem original permanece quando não há vínculo publicado.
                const imagem = card.querySelector(".specialty-image img");
                const urlImagem = obterImagem(
                    conteudo,
                    "especialidades",
                    indice
                );

                if (imagem && urlImagem) {
                    imagem.src = urlImagem;

                    if (textoValido(especialidade.imagem_alt)) {
                        imagem.alt = especialidade.imagem_alt.trim();
                    } else if (textoValido(especialidade.titulo)) {
                        imagem.alt = especialidade.titulo.trim();
                    }
                }
            });
        }

        // 3. Processo de atendimento.
        if (
            dados.processo &&
            typeof dados.processo === "object"
        ) {
            const processo = dados.processo;
            const secao = document.querySelector(".treatment-process");

            atualizarTexto(
                secao?.querySelector(".section-subtitle"),
                processo.subtitulo
            );

            atualizarTituloComDestaque(
                secao?.querySelector(".section-header h2"),
                processo.titulo,
                processo.destaque
            );

            atualizarTexto(
                secao?.querySelector(".section-header > p"),
                processo.descricao
            );

            if (Array.isArray(processo.etapas)) {
                const cards = secao?.querySelectorAll(".process-card");

                processo.etapas.forEach((etapa, indice) => {
                    if (
                        !etapa ||
                        typeof etapa !== "object" ||
                        Array.isArray(etapa)
                    ) return;

                    const card = cards?.[indice];
                    if (!card) return;

                    atualizarTexto(
                        card.querySelector("h3"),
                        etapa.titulo
                    );

                    atualizarTexto(
                        card.querySelector("p"),
                        etapa.descricao
                    );
                });
            }
        }

        // 4. Benefícios.
        if (
            dados.beneficios &&
            typeof dados.beneficios === "object"
        ) {
            const beneficios = dados.beneficios;
            const secao = document.querySelector(".treatment-benefits");
            const coluna = secao?.querySelector(
                ".row > .col-lg-6.reveal-left"
            );

            atualizarTexto(
                coluna?.querySelector(".section-subtitle"),
                beneficios.subtitulo
            );

            atualizarTituloComDestaque(
                coluna?.querySelector("h2"),
                beneficios.titulo,
                beneficios.destaque
            );

            atualizarTexto(
                coluna?.querySelector(":scope > p"),
                beneficios.descricao
            );

            if (Array.isArray(beneficios.itens)) {
                const itens = coluna?.querySelectorAll(
                    ".treatment-benefits-list > li"
                );

                beneficios.itens.forEach((item, indice) => {
                    const elemento = itens?.[indice];

                    if (!elemento || !textoValido(item)) return;

                    // Preserva o ícone original de cada item.
                    const icone = elemento.querySelector("i");
                    elemento.replaceChildren(
                        ...(icone ? [icone] : []),
                        document.createTextNode(` ${item.trim()}`)
                    );
                });
            }
        }

        // 5. Destaque ao lado da lista de benefícios.
        if (
            dados.destaque &&
            typeof dados.destaque === "object"
        ) {
            const destaque = dados.destaque;
            const elemento = document.querySelector(
                ".treatment-highlight"
            );

            atualizarTexto(
                elemento?.querySelector("h3"),
                destaque.titulo
            );

            atualizarTexto(
                elemento?.querySelector("p"),
                destaque.descricao
            );
        }

        // 6. CTA final.
        // O link e sua URL permanecem fixos no HTML.
        if (dados.cta && typeof dados.cta === "object") {
            const cta = dados.cta;
            const secao = document.querySelector(
                ".about-cta .about-cta-content"
            );

            atualizarTexto(
                secao?.querySelector(".section-subtitle"),
                cta.subtitulo
            );

            atualizarTituloComDestaque(
                secao?.querySelector("h2"),
                cta.titulo,
                cta.destaque
            );

            atualizarTexto(
                secao?.querySelector("p"),
                cta.descricao
            );
        }
    }


    function renderizarDepoimentos(api) {
        // Oculta os exemplos estáticos antes de consultar o CMS.
        // Assim, nenhum relato fictício aparece se não houver conteúdo.
        const gradeInicial = document.querySelector(
            ".testimonials-list .row.g-4"
        );
        const resumoInicial = document.querySelector(
            ".testimonial-summary"
        );
        const avisoInicial = document.querySelector(
            ".testimonials-list .testimonial-disclaimer"
        );

        gradeInicial?.querySelectorAll(
            '[data-institutional-generated="true"]'
        ).forEach((coluna) => coluna.remove());

        gradeInicial?.querySelectorAll(
            ".col-md-6, .col-lg-4"
        ).forEach((coluna) => {
            if (coluna.querySelector(".testimonial-card")) {
                coluna.setAttribute("hidden", "");
            }
        });

        resumoInicial?.setAttribute("hidden", "");

        if (avisoInicial) {
            avisoInicial.textContent =
                "Os depoimentos serão apresentados nesta página somente após cadastro e autorização de publicação pela clínica.";
        }

        const conteudo = api.obter(
            "DEPOIMENTO",
            "depoimentos-principais"
        );

        if (
            !conteudo ||
            !conteudo.dados ||
            typeof conteudo.dados !== "object" ||
            Array.isArray(conteudo.dados)
        ) {
            return;
        }

        const dados = conteudo.dados;

        // 1. Introdução.
        if (
            dados.introducao &&
            typeof dados.introducao === "object"
        ) {
            const introducao = dados.introducao;
            const secao = document.querySelector(".testimonials-intro");

            atualizarTexto(
                secao?.querySelector(".section-subtitle"),
                introducao.subtitulo
            );

            atualizarTituloComDestaque(
                secao?.querySelector("h2"),
                introducao.titulo,
                introducao.destaque
            );

            atualizarTexto(
                secao?.querySelector(".section-header > p"),
                introducao.descricao
            );
        }

        // 2. Depoimentos.
        // Somente relatos explicitamente autorizados são exibidos.
        if (Array.isArray(dados.depoimentos)) {
            const grade = document.querySelector(
                ".testimonials-list .row.g-4"
            );
            const aviso = document.querySelector(
                ".testimonials-list .testimonial-disclaimer"
            );
            const resumo = document.querySelector(
                ".testimonial-summary"
            );

            // Remove clones anteriores, caso o renderizador seja executado novamente.
            grade?.querySelectorAll(
                '[data-institutional-generated="true"]'
            ).forEach((coluna) => coluna.remove());

            const colunasOriginais = grade
                ? Array.from(grade.querySelectorAll(
                    ".col-md-6, .col-lg-4"
                )).filter((coluna) => {
                    return coluna.querySelector(".testimonial-card");
                })
                : [];

            const colunaModelo = colunasOriginais[0] || null;
            const cardModelo = colunaModelo?.querySelector(
                ".testimonial-card"
            );

            const autorizados = dados.depoimentos.filter((item) => {
                if (
                    !item ||
                    typeof item !== "object" ||
                    Array.isArray(item) ||
                    item.autorizado_publicacao !== true
                ) {
                    return false;
                }

                const textoValido =
                    typeof item.texto === "string" &&
                    item.texto.trim().length > 0;

                const identificacaoValida =
                    typeof item.identificacao === "string" &&
                    item.identificacao.trim().length > 0;

                const nota = Number(item.nota);
                const notaValida =
                    Number.isFinite(nota) &&
                    nota >= 1 &&
                    nota <= 5;

                return textoValido &&
                    identificacaoValida &&
                    notaValida;
            });

            // O resumo contém indicadores demonstrativos, portanto
            // permanece oculto mesmo quando existem relatos autorizados.
            resumo?.setAttribute("hidden", "");

            if (aviso) {
                aviso.textContent = autorizados.length > 0
                    ? "Os depoimentos exibidos foram publicados com autorização pela clínica."
                    : "Ainda não há depoimentos autorizados para publicação. Quando houver relatos cadastrados e autorizados, eles serão exibidos aqui.";
            }

            if (autorizados.length > 0 && grade && colunaModelo && cardModelo) {

                const colunas = [...colunasOriginais];

                // Cria cartões adicionais sem limitar a quantidade de relatos.
                while (colunas.length < autorizados.length) {
                    const novaColuna = colunaModelo.cloneNode(true);

                    novaColuna.setAttribute(
                        "data-institutional-generated",
                        "true"
                    );
                    novaColuna.removeAttribute("hidden");

                    // Os novos elementos não passaram pelo observer inicial.
                    novaColuna.classList.remove(
                        "reveal",
                        "reveal-left",
                        "reveal-right",
                        "reveal-zoom"
                    );
                    novaColuna.classList.add("active");

                    grade.appendChild(novaColuna);
                    colunas.push(novaColuna);
                }

                colunas.forEach((coluna, indice) => {
                    const depoimento = autorizados[indice];

                    if (!depoimento) {
                        coluna.setAttribute("hidden", "");
                        return;
                    }

                    coluna.removeAttribute("hidden");

                    const card = coluna.querySelector(
                        ".testimonial-card"
                    );

                    if (!card) return;

                    const texto = card.querySelector(".testimonial-text");
                    const nome = card.querySelector(
                        ".testimonial-author h3"
                    );
                    const identificacaoRotulo = card.querySelector(
                        ".testimonial-author span"
                    );
                    const avatar = card.querySelector(
                        ".testimonial-avatar"
                    );

                    // textContent evita interpretar conteúdo como HTML.
                    if (texto) {
                        texto.textContent =
                            typeof depoimento.texto === "string"
                                ? depoimento.texto.trim()
                                : "";
                    }

                    if (nome) {
                        nome.textContent =
                            typeof depoimento.identificacao === "string"
                                ? depoimento.identificacao.trim()
                                : "";
                    }

                    if (identificacaoRotulo) {
                        identificacaoRotulo.textContent =
                            typeof depoimento.identificacao_rotulo === "string"
                                ? depoimento.identificacao_rotulo.trim()
                                : "";
                    }

                    if (avatar) {
                        const identificacao =
                            typeof depoimento.identificacao === "string"
                                ? depoimento.identificacao.trim()
                                : "";

                        avatar.textContent = identificacao
                            ? identificacao.charAt(0).toLocaleUpperCase("pt-BR")
                            : "";
                    }

                    const nota = Number(depoimento.nota);
                    const estrelas = card.querySelectorAll(
                        ".testimonial-stars i"
                    );
                    const estrelasContainer = card.querySelector(
                        ".testimonial-stars"
                    );

                    const notaValida =
                        Number.isFinite(nota) && nota >= 1 && nota <= 5;

                    estrelas.forEach((estrela, indiceEstrela) => {
                        const preenchida =
                            notaValida && indiceEstrela < Math.round(nota);

                        estrela.classList.toggle(
                            "bi-star-fill",
                            preenchida
                        );
                        estrela.classList.toggle(
                            "bi-star",
                            !preenchida
                        );
                    });

                    estrelasContainer?.setAttribute(
                        "aria-label",
                        notaValida
                            ? `Avaliação autorizada: ${nota} de 5 estrelas`
                            : "Avaliação não informada"
                    );
                });
            }
        }

        // 3. Compromisso com os pacientes.
        if (
            dados.compromisso &&
            typeof dados.compromisso === "object"
        ) {
            const compromisso = dados.compromisso;
            const secao = document.querySelector(
                ".testimonial-commitment"
            );

            const colunaTexto = secao?.querySelector(
                ".row > .col-lg-6.reveal-left"
            );

            atualizarTexto(
                colunaTexto?.querySelector(".section-subtitle"),
                compromisso.subtitulo
            );

            atualizarTituloComDestaque(
                colunaTexto?.querySelector("h2"),
                compromisso.titulo,
                compromisso.destaque
            );

            if (Array.isArray(compromisso.paragrafos)) {
                const paragrafos = colunaTexto?.querySelectorAll(
                    ":scope > p"
                );

                compromisso.paragrafos.forEach((paragrafo, indice) => {
                    atualizarTexto(paragrafos?.[indice], paragrafo);
                });
            }

            const destaque = compromisso.destaque_card;

            if (
                destaque &&
                typeof destaque === "object" &&
                !Array.isArray(destaque)
            ) {
                const card = secao?.querySelector(
                    ".testimonial-commitment-card"
                );

                atualizarTexto(
                    card?.querySelector("h3"),
                    destaque.titulo
                );

                atualizarTexto(
                    card?.querySelector("p"),
                    destaque.descricao
                );
            }
        }

        // 4. CTA final. O link permanece fixo no HTML.
        if (dados.cta && typeof dados.cta === "object") {
            const cta = dados.cta;
            const secao = document.querySelector(
                ".about-cta .about-cta-content"
            );

            atualizarTexto(
                secao?.querySelector(".section-subtitle"),
                cta.subtitulo
            );

            atualizarTituloComDestaque(
                secao?.querySelector("h2"),
                cta.titulo,
                cta.destaque
            );

            atualizarTexto(
                secao?.querySelector("p"),
                cta.descricao
            );
        }

        // O resumo demonstrativo e seu aviso não são convertidos
        // em estatísticas reais por esta integração.
    }


    function atualizarTextoPreservandoIcone(elemento, valor) {
        if (!elemento || !textoValido(valor)) return;

        const icone = elemento.querySelector("i");

        elemento.replaceChildren(
            ...(icone ? [icone] : []),
            document.createTextNode(
                `${icone ? " " : ""}${valor.trim()}`
            )
        );
    }

    function atualizarRedeSocial(container, rede, url) {
        if (!container || !textoValido(url)) return;

        try {
            const endereco = new URL(url.trim());

            if (endereco.protocol !== "https:") return;

            const link = [...container.querySelectorAll("a")].find(
                elemento =>
                    elemento.getAttribute("aria-label")?.toLowerCase() === rede
            );

            if (link) {
                link.href = endereco.href;
                link.target = "_blank";
                link.rel = "noopener noreferrer";
            }
        } catch (_) {
            // Endereço inválido: mantém o link estático original.
        }
    }

    function renderizarCabecalho(api) {
        const registro = api.obter(
            "CABECALHO",
            "cabecalho-principal"
        );

        if (!registro || !registro.dados ||
            typeof registro.dados !== "object") return;

        const dados = registro.dados;

        const marca = dados.marca;
        if (marca && typeof marca === "object") {
            const linhas = document.querySelectorAll(
                "#site-header .logo-text strong"
            );

            atualizarTexto(linhas[0], marca.linha1);
            atualizarTexto(linhas[1], marca.linha2);

            atualizarTexto(
                document.querySelector("#site-header .logo-text small"),
                marca.assinatura
            );
        }

        const barra = dados.barra_superior;
        if (barra && typeof barra === "object") {
            const itens = document.querySelectorAll(
                "#site-header .topbar-info > span"
            );

            atualizarTextoPreservandoIcone(
                itens[0],
                barra.localizacao
            );

            atualizarTextoPreservandoIcone(
                itens[1],
                barra.atendimento
            );
        }

        const redes = dados.redes_sociais;
        if (redes && typeof redes === "object") {
            const social = document.querySelector(
                "#site-header .topbar-social"
            );

            atualizarRedeSocial(social, "instagram", redes.instagram);
            atualizarRedeSocial(social, "facebook", redes.facebook);
        }
    }

    function renderizarRodape(api) {
        const registro = api.obter(
            "RODAPE",
            "rodape-principal"
        );

        if (!registro || !registro.dados ||
            typeof registro.dados !== "object") return;

        const dados = registro.dados;

        const identidade = dados.identidade;
        if (identidade && typeof identidade === "object") {
            atualizarTexto(
                document.querySelector("#site-footer .footer-logo span"),
                identidade.nome
            );

            atualizarTexto(
                document.querySelector("#site-footer .footer-description"),
                identidade.descricao
            );
        }

        const titulos = dados.titulos;
        if (titulos && typeof titulos === "object") {
            const colunas = document.querySelectorAll(
                "#site-footer footer .row > div"
            );

            atualizarTexto(colunas[1]?.querySelector("h3"), titulos.links_rapidos);
            atualizarTexto(colunas[2]?.querySelector("h3"), titulos.tratamentos);
            atualizarTexto(colunas[3]?.querySelector("h3"), titulos.contato);
        }

        const contato = dados.contato;
        if (contato && typeof contato === "object") {
            const itens = document.querySelectorAll(
                "#site-footer .footer-contact > li"
            );

            atualizarTextoPreservandoIcone(
                itens[0],
                contato.localizacao
            );

            atualizarTextoPreservandoIcone(
                itens[1],
                contato.atendimento
            );
        }

        const redes = dados.redes_sociais;
        if (redes && typeof redes === "object") {
            const social = document.querySelector(
                "#site-footer .footer-social"
            );

            atualizarRedeSocial(social, "instagram", redes.instagram);
            atualizarRedeSocial(social, "facebook", redes.facebook);
        }
    }


    function renderizarEquipeHome(api) {
        const secao = document.querySelector("section.equipe");
        if (!secao) return;

        const equipe = api.obter("EQUIPE", "equipe-principal");

        if (
            !equipe ||
            !equipe.dados ||
            typeof equipe.dados !== "object" ||
            Array.isArray(equipe.dados)
        ) {
            secao.hidden = true;
            return;
        }

        const dados = equipe.dados;
        const introducao = dados.introducao;

        if (introducao && typeof introducao === "object") {
            const cabecalho = secao.querySelector(".section-heading");

            atualizarTexto(
                cabecalho?.querySelector(".section-subtitle"),
                introducao.subtitulo
            );

            atualizarTituloComDestaque(
                cabecalho?.querySelector("h2"),
                introducao.titulo,
                introducao.destaque
            );

            atualizarTexto(
                cabecalho?.querySelector("p"),
                introducao.descricao
            );
        }

        const profissionais = Array.isArray(dados.profissionais)
            ? dados.profissionais
            : [];

        const indice = profissionais.findIndex((item) => {
            return (
                item &&
                typeof item === "object" &&
                !Array.isArray(item) &&
                textoValido(item.nome) &&
                textoValido(item.especialidade)
            );
        });

        const coluna = secao.querySelector(
            ".row.justify-content-center > .col-md-6.col-lg-4"
        );

        const card = coluna?.querySelector(".equipe-card");

        if (indice < 0 || !coluna || !card) {
            secao.hidden = true;
            return;
        }

        const profissional = profissionais[indice];

        secao.hidden = false;
        coluna.hidden = false;

        atualizarTexto(
            card.querySelector(".equipe-info > span"),
            profissional.especialidade
        );

        atualizarTexto(
            card.querySelector(".equipe-info > h3"),
            profissional.nome
        );

        const descricao = card.querySelector(".equipe-info > p");
        const temDescricao = textoValido(profissional.descricao);

        if (descricao) {
            descricao.hidden = !temDescricao;

            if (temDescricao) {
                descricao.textContent = profissional.descricao.trim();
            }
        }

        const imagem = card.querySelector("img");
        const urlImagem = obterImagem(equipe, "profissionais", indice);

        if (imagem) {
            if (urlImagem) {
                imagem.src = urlImagem;
                imagem.alt = textoValido(profissional.imagem_alt)
                    ? profissional.imagem_alt.trim()
                    : profissional.nome.trim();
                imagem.hidden = false;
            } else {
                imagem.removeAttribute("src");
                imagem.alt = "";
                imagem.hidden = true;
            }
        }
    }


    function renderizarDepoimentosHome(api) {
        const secao = document.querySelector("section.depoimentos");
        if (!secao) return;

        const conteudo = api.obter(
            "DEPOIMENTO",
            "depoimentos-principais"
        );

        if (
            !conteudo ||
            !conteudo.dados ||
            typeof conteudo.dados !== "object" ||
            Array.isArray(conteudo.dados)
        ) {
            secao.hidden = true;
            return;
        }

        const dados = conteudo.dados;
        const introducao = dados.introducao;

        if (introducao && typeof introducao === "object") {
            const cabecalho = secao.querySelector(".section-heading");

            atualizarTexto(
                cabecalho?.querySelector(".section-subtitle"),
                introducao.subtitulo
            );

            atualizarTituloComDestaque(
                cabecalho?.querySelector("h2"),
                introducao.titulo,
                introducao.destaque
            );

            atualizarTexto(
                cabecalho?.querySelector("p"),
                introducao.descricao
            );
        }

        const autorizados = Array.isArray(dados.depoimentos)
            ? dados.depoimentos.filter((item) => {
                if (
                    !item ||
                    typeof item !== "object" ||
                    Array.isArray(item) ||
                    item.autorizado_publicacao !== true ||
                    !textoValido(item.texto) ||
                    !textoValido(item.identificacao)
                ) {
                    return false;
                }

                const nota = Number(item.nota);

                return Number.isFinite(nota) && nota >= 1 && nota <= 5;
            })
            : [];

        const grade = secao.querySelector(".row.g-4");

        const colunas = grade
            ? Array.from(grade.querySelectorAll(
                ":scope > .col-md-6.col-lg-4"
            ))
            : [];

        if (autorizados.length === 0 || colunas.length === 0) {
            secao.hidden = true;
            return;
        }

        secao.hidden = false;

        colunas.forEach((coluna, indice) => {
            const depoimento = autorizados[indice];

            if (!depoimento) {
                coluna.hidden = true;
                return;
            }

            coluna.hidden = false;

            const card = coluna.querySelector(".depoimento-card");
            if (!card) {
                coluna.hidden = true;
                return;
            }

            atualizarTexto(
                card.querySelector("p"),
                depoimento.texto
            );

            atualizarTexto(
                card.querySelector("strong"),
                depoimento.identificacao
            );

            const identificacao = card.querySelector("small");
            const temIdentificacao = textoValido(
                depoimento.identificacao_rotulo
            );

            if (identificacao) {
                identificacao.hidden = !temIdentificacao;

                if (temIdentificacao) {
                    identificacao.textContent =
                        depoimento.identificacao_rotulo.trim();
                }
            }

            const nota = Number(depoimento.nota);
            const estrelas = card.querySelectorAll(
                ".depoimento-stars i"
            );

            estrelas.forEach((estrela, indiceEstrela) => {
                const preenchida = indiceEstrela < Math.round(nota);

                estrela.classList.toggle(
                    "bi-star-fill",
                    preenchida
                );

                estrela.classList.toggle(
                    "bi-star",
                    !preenchida
                );
            });
        });
    }

    function renderizarHome(api) {
        const home = api.obter("HOME", "home-principal");

        if (!home || !home.dados || typeof home.dados !== "object") {
            return;
        }

        atualizarHero(home);
        atualizarEstatisticas(home.dados);
        atualizarTratamentos(home);
    }


    const parametrosImportacao = new URLSearchParams(window.location.search);
    const modoImportacao = parametrosImportacao.get("import") === "1";
    const tokenImportacao = parametrosImportacao.get("token");
    const tipoImportacao = parametrosImportacao.get("tipo");
    const TIPOS_IMPORTACAO = [
        "HOME", "SOBRE", "TRATAMENTO", "EQUIPE", "FAQ",
        "CONTATO", "DEPOIMENTO", "CABECALHO", "RODAPE"
    ];

    function textoDOM(elemento) {
        return elemento
            ? (elemento.textContent || "").replace(/\s+/g, " ").trim()
            : "";
    }

    function textoSemIcones(elemento) {
        if (!elemento) return "";
        const copia = elemento.cloneNode(true);
        copia.querySelectorAll("i, svg, .bi, [aria-hidden='true']").forEach(el => el.remove());
        return textoDOM(copia);
    }

    function tituloDOM(elemento) {
        if (!elemento) return { titulo: "", destaque: "" };

        const destaque = textoDOM(elemento.querySelector(":scope > span"));
        const titulo = Array.from(elemento.childNodes)
            .filter(no => no.nodeType === Node.TEXT_NODE)
            .map(no => no.textContent)
            .join(" ")
            .replace(/\s+/g, " ")
            .trim();

        return {
            titulo: titulo || (destaque ? "" : textoDOM(elemento)),
            destaque
        };
    }

    function textoSeletor(base, seletor) {
        return textoDOM(base?.querySelector(seletor));
    }

    function tituloSeletor(base, seletor) {
        return tituloDOM(base?.querySelector(seletor));
    }

    function listaParagrafos(elemento, seletor = ":scope > p") {
        return elemento
            ? Array.from(elemento.querySelectorAll(seletor)).map(textoDOM).filter(Boolean)
            : [];
    }

    function cardsDOM(seletor, callback) {
        return Array.from(document.querySelectorAll(seletor))
            .filter(el => !el.hidden)
            .map(callback);
    }

    function socialDOM(seletor, rede) {
        const link = Array.from(document.querySelectorAll(`${seletor} a[href]`))
            .find(el => el.getAttribute("aria-label")?.toLowerCase() === rede);
        try {
            const url = new URL(link?.getAttribute("href") || "");
            return url.protocol === "https:" ? url.href : "";
        } catch {
            return "";
        }
    }

    function preencherAte(lista, quantidade, fabrica) {
        while (lista.length < quantidade) lista.push(fabrica());
        return lista.slice(0, quantidade);
    }

    function extrairConteudoParaImportacao(tipo) {
        const vazio = () => "";
        const secao = seletor => document.querySelector(seletor);
        const titulo = (base, seletor) => tituloSeletor(base, seletor);
        const texto = (base, seletor) => textoSeletor(base, seletor);

        if (tipo === "HOME") {
            const hero = secao(".hero-content");
            const h1 = titulo(hero, "h1");
            const imagem = secao(".hero-image-wrapper > img");

            const estatisticas = Array.from(document.querySelectorAll(".hero-info > div"))
                .slice(0, 2)
                .map(el => ({
                    valor: texto(el, "strong"),
                    rotulo: texto(el, "span")
                }));

            const tratamentos = cardsDOM(".tratamentos .row.g-4 > *", coluna => {
                const card = coluna.querySelector(".tratamento-content");
                const img = coluna.querySelector(".tratamento-image img");
                return {
                    titulo: texto(card, "h3"),
                    descricao: texto(card, "p"),
                    imagem_alt: img?.alt || ""
                };
            }).filter(item => item.titulo || item.descricao);

            return {
                hero: {
                    subtitulo: texto(hero, ".hero-subtitle"),
                    titulo: h1.titulo,
                    destaque: h1.destaque,
                    descricao: texto(hero, ":scope > p"),
                    imagem_alt: imagem?.alt || ""
                },
                estatisticas: preencherAte(estatisticas, 2, () => ({ valor: "", rotulo: "" })),
                tratamentos_destaque: preencherAte(tratamentos, 6, () => ({
                    titulo: "", descricao: "", imagem_alt: ""
                }))
            };
        }

        if (tipo === "SOBRE") {
            const banner = secao(".page-banner");
            const historia = secao(".about-history");
            const historiaColuna = historia?.querySelector(".row > .col-lg-6.reveal-right");
            const identidade = secao(".mission-values");
            const diferenciais = secao(".about-differentials");
            const cta = secao(".about-cta-content");

            const cardsIdentidade = cardsDOM(".mission-values .purpose-card", el => ({
                titulo: texto(el, "h3"), descricao: texto(el, "p")
            }));
            const cardsDiferenciais = cardsDOM(".about-differentials .differential-card", el => ({
                titulo: texto(el, "h3"), descricao: texto(el, "p")
            }));

            const histTitulo = titulo(historia, "h2");
            const identTitulo = titulo(identidade, "h2");
            const difTitulo = titulo(diferenciais, "h2");
            const ctaTitulo = titulo(cta, "h2");

            return {
                banner: {
                    titulo: texto(banner, "h1"),
                    destaque: "",
                    descricao: texto(banner, "p")
                },
                historia: {
                    subtitulo: texto(historia, ".section-subtitle"),
                    titulo: histTitulo.titulo,
                    destaque: histTitulo.destaque,
                    paragrafos: preencherAte(listaParagrafos(historiaColuna), 3, vazio),
                    imagem_alt: secao(".about-image-wrapper img")?.alt || ""
                },
                identidade: {
                    subtitulo: texto(identidade, ".section-subtitle"),
                    titulo: identTitulo.titulo,
                    destaque: identTitulo.destaque,
                    descricao: texto(identidade, ".section-header > p"),
                    cards: preencherAte(cardsIdentidade, 3, () => ({ titulo: "", descricao: "" }))
                },
                diferenciais: {
                    subtitulo: texto(diferenciais, ".section-subtitle"),
                    titulo: difTitulo.titulo,
                    destaque: difTitulo.destaque,
                    descricao: texto(diferenciais, ".section-header > p"),
                    cards: preencherAte(cardsDiferenciais, 3, () => ({ titulo: "", descricao: "" }))
                },
                cta: {
                    subtitulo: texto(cta, ".section-subtitle"),
                    titulo: ctaTitulo.titulo,
                    destaque: ctaTitulo.destaque,
                    descricao: texto(cta, "p")
                }
            };
        }

        if (tipo === "CONTATO") {
            const canais = secao(".contact-info-section");
            const atendimento = secao(".contact-form-section");
            const local = secao(".contact-location-section");
            const cta = secao(".contact-cta-content");
            const canaisTitulo = titulo(canais, ".section-heading h2");
            const localTitulo = titulo(local, ".section-heading h2");

            const cards = cardsDOM(".contact-info-section .contact-info-card", el => ({
                titulo: texto(el, "h3"),
                descricao: texto(el, "p")
            }));

            const detalhes = atendimento
                ? Array.from(atendimento.querySelectorAll(".contact-detail"))
                : [];

            const horarios = detalhes[0]
                ? listaParagrafos(detalhes[0])
                : [];

            const enderecoTitulo = detalhes[1]
                ? texto(detalhes[1], "h4") : "";
            const enderecoParagrafos = detalhes[1]
                ? listaParagrafos(detalhes[1]) : [];
            const privacidade = detalhes[2];

            return {
                canais: {
                    subtitulo: texto(canais, ".section-label"),
                    titulo: canaisTitulo.titulo,
                    destaque: canaisTitulo.destaque,
                    descricao: texto(canais, ".section-heading > p"),
                    cards: preencherAte(cards, 4, () => ({ titulo: "", descricao: "" }))
                },
                atendimento: {
                    titulo_horarios: detalhes[0] ? texto(detalhes[0], "h4") : "",
                    horarios: preencherAte(horarios, 2, vazio),
                    titulo_endereco: enderecoTitulo,
                    endereco: enderecoParagrafos[0] || "",
                    endereco_complemento: enderecoParagrafos[1] || "",
                    titulo_privacidade: texto(privacidade, "h4"),
                    privacidade: texto(privacidade, "p")
                },
                localizacao: {
                    subtitulo: texto(local, ".section-label"),
                    titulo: localTitulo.titulo,
                    destaque: localTitulo.destaque,
                    descricao: texto(local, ".section-heading > p"),
                    nome: texto(local, ".location-description h3"),
                    endereco: texto(local, ".location-description p"),
                    complemento: texto(local, ".location-description small"),
                    mapa_titulo: local?.querySelector("iframe")?.title || ""
                },
                cta: {
                    subtitulo: texto(cta, ".section-label"),
                    titulo: texto(cta, "h2"),
                    descricao: texto(cta, "p")
                }
            };
        }

        if (tipo === "FAQ") {
            const intro = secao(".faq-intro");
            const faq = secao(".faq-content");
            const cta = secao(".faq-contact-card");
            const introTitulo = titulo(intro, "h2");
            const ctaTitulo = titulo(cta, "h2");

            const categorias = faq
                ? Array.from(faq.querySelectorAll(".faq-category")).map(cat => ({
                    titulo: texto(cat, ".faq-category-title h2"),
                    perguntas: Array.from(cat.querySelectorAll(".faq-item")).map(item => ({
                        pergunta: texto(item, ".accordion-button"),
                        resposta: texto(item, ".accordion-body")
                    }))
                }))
                : [];

            const quantidades = [3, 3, 2, 2];
            const categoriasFixas = preencherAte(categorias, 4, () => ({
                titulo: "", perguntas: []
            })).map((cat, i) => ({
                titulo: cat.titulo,
                perguntas: preencherAte(cat.perguntas || [], quantidades[i], () => ({
                    pergunta: "", resposta: ""
                }))
            }));

            return {
                introducao: {
                    subtitulo: texto(intro, ".section-subtitle"),
                    titulo: introTitulo.titulo,
                    destaque: introTitulo.destaque,
                    descricao: texto(intro, ".section-header > p"),
                    busca_placeholder: intro?.querySelector("#faqSearch")?.placeholder || ""
                },
                categorias: categoriasFixas,
                cta: {
                    subtitulo: texto(cta, ".section-subtitle"),
                    titulo: ctaTitulo.titulo,
                    destaque: ctaTitulo.destaque,
                    descricao: texto(cta, "p")
                }
            };
        }

        if (tipo === "EQUIPE") {
            const intro = secao(".team-intro");
            const compromisso = secao(".team-commitment");
            const coluna = compromisso?.querySelector(".row > .col-lg-6.reveal-left");
            const cta = secao(".team-cta .about-cta-content");
            const introTitulo = titulo(intro, "h2");
            const compromissoTitulo = titulo(coluna, "h2");
            const ctaTitulo = titulo(cta, "h2");

            const profissionais = cardsDOM(".team-members .team-card", card => {
                const colunaCard = card.closest(".col-md-6, .col-lg-4");
                if (colunaCard?.hidden) return null;

                const nome = texto(card, "h3");
                const especialidade = texto(card, ".team-specialty");
                if (!nome || !especialidade) return null;

                return {
                    nome,
                    especialidade,
                    descricao: texto(card, ".team-info > p"),
                    registro: textoSemIcones(card.querySelector(".team-registration")),
                    imagem_alt: card.querySelector(".team-image img")?.alt || ""
                };
            }).filter(Boolean);

            const beneficios = cardsDOM(".team-commitment .team-benefit-item", el => ({
                titulo: texto(el, "h3"), descricao: texto(el, "p")
            }));

            return {
                introducao: {
                    subtitulo: texto(intro, ".section-subtitle"),
                    titulo: introTitulo.titulo,
                    destaque: introTitulo.destaque,
                    descricao: texto(intro, ".section-header > p")
                },
                profissionais: preencherAte(profissionais, 6, () => ({
                    especialidade: "", nome: "", descricao: "", registro: "", imagem_alt: ""
                })),
                compromisso: {
                    subtitulo: texto(coluna, ".section-subtitle"),
                    titulo: compromissoTitulo.titulo,
                    destaque: compromissoTitulo.destaque,
                    paragrafos: preencherAte(listaParagrafos(coluna), 2, vazio),
                    beneficios: preencherAte(beneficios, 3, () => ({ titulo: "", descricao: "" }))
                },
                cta: {
                    subtitulo: texto(cta, ".section-subtitle"),
                    titulo: ctaTitulo.titulo,
                    destaque: ctaTitulo.destaque,
                    descricao: texto(cta, "p")
                }
            };
        }

        if (tipo === "TRATAMENTO") {
            const intro = secao(".treatments-intro");
            const processo = secao(".treatment-process");
            const beneficios = secao(".treatment-benefits");
            const colunaBeneficios = beneficios?.querySelector(".row > .col-lg-6.reveal-left");
            const destaque = secao(".treatment-highlight");
            const cta = secao(".about-cta .about-cta-content");
            const introTitulo = titulo(intro, "h2");
            const processoTitulo = titulo(processo, ".section-header h2");
            const beneficiosTitulo = titulo(colunaBeneficios, "h2");
            const ctaTitulo = titulo(cta, "h2");

            const especialidades = cardsDOM(".treatments-list .specialty-card", card => ({
                categoria: texto(card, ".specialty-category"),
                titulo: texto(card, ".specialty-content > h3"),
                descricao: texto(card, ".specialty-content > p"),
                por_que_fazer: texto(card, ".specialty-info > p:nth-of-type(1)"),
                quando_procurar: texto(card, ".specialty-info > p:nth-of-type(2)"),
                imagem_alt: card.querySelector(".specialty-image img")?.alt || ""
            }));

            const etapas = cardsDOM(".treatment-process .process-card", card => ({
                titulo: texto(card, "h3"), descricao: texto(card, "p")
            }));

            const itensBeneficios = colunaBeneficios
                ? Array.from(colunaBeneficios.querySelectorAll(".treatment-benefits-list > li"))
                    .map(textoSemIcones)
                : [];

            return {
                introducao: {
                    subtitulo: texto(intro, ".section-subtitle"),
                    titulo: introTitulo.titulo,
                    destaque: introTitulo.destaque,
                    descricao: texto(intro, ".section-header > p")
                },
                especialidades: preencherAte(especialidades, 8, () => ({
                    categoria: "", titulo: "", descricao: "",
                    por_que_fazer: "", quando_procurar: "", imagem_alt: ""
                })),
                processo: {
                    subtitulo: texto(processo, ".section-subtitle"),
                    titulo: processoTitulo.titulo,
                    destaque: processoTitulo.destaque,
                    descricao: texto(processo, ".section-header > p"),
                    etapas: preencherAte(etapas, 3, () => ({ titulo: "", descricao: "" }))
                },
                beneficios: {
                    subtitulo: texto(colunaBeneficios, ".section-subtitle"),
                    titulo: beneficiosTitulo.titulo,
                    destaque: beneficiosTitulo.destaque,
                    descricao: texto(colunaBeneficios, ":scope > p"),
                    itens: preencherAte(itensBeneficios, 4, vazio)
                },
                destaque: {
                    titulo: texto(destaque, "h3"),
                    descricao: texto(destaque, "p")
                },
                cta: {
                    subtitulo: texto(cta, ".section-subtitle"),
                    titulo: ctaTitulo.titulo,
                    destaque: ctaTitulo.destaque,
                    descricao: texto(cta, "p")
                }
            };
        }

        if (tipo === "DEPOIMENTO") {
            const intro = secao(".testimonials-intro");
            const compromisso = secao(".testimonial-commitment");
            const coluna = compromisso?.querySelector(".row > .col-lg-6.reveal-left");
            const cardCompromisso = secao(".testimonial-commitment-card");
            const cta = secao(".about-cta .about-cta-content");
            const introTitulo = titulo(intro, "h2");
            const compromissoTitulo = titulo(coluna, "h2");
            const ctaTitulo = titulo(cta, "h2");

            const apiPublica = window.clinicaInstitutionalContent;

            // Sem resposta da API, os cartões estáticos são apenas exemplos.
            // Só importamos depoimentos quando a API pública foi carregada.
            const depoimentos = apiPublica?.disponivel
                ? cardsDOM(".testimonials-list .testimonial-card", card => {
                const colunaCard = card.closest(".col-md-6, .col-lg-4");
                if (colunaCard?.hidden) return null;

                const textoRelato = texto(card, ".testimonial-text");
                const identificacao = texto(card, ".testimonial-author h3");
                const rotulo = texto(card, ".testimonial-author span");
                const aria = card.querySelector(".testimonial-stars")?.getAttribute("aria-label") || "";
                const notaMatch = aria.match(/(\d+(?:[.,]\d+)?)\s*de\s*5\s*estrelas/i);
                const nota = notaMatch ? Number(notaMatch[1].replace(",", ".")) : NaN;

                if (!textoRelato || !identificacao || !Number.isFinite(nota) || nota < 1 || nota > 5) {
                    return null;
                }

                return {
                    texto: textoRelato,
                    identificacao,
                    identificacao_rotulo: rotulo,
                    nota,
                    autorizado_publicacao: true
                };
            }).filter(Boolean)
                : [];

            const destaqueCard = {
                titulo: texto(cardCompromisso, "h3"),
                descricao: texto(cardCompromisso, "p")
            };

            return {
                introducao: {
                    subtitulo: texto(intro, ".section-subtitle"),
                    titulo: introTitulo.titulo,
                    destaque: introTitulo.destaque,
                    descricao: texto(intro, ".section-header > p")
                },
                depoimentos,
                compromisso: {
                    subtitulo: texto(coluna, ".section-subtitle"),
                    titulo: compromissoTitulo.titulo,
                    destaque: compromissoTitulo.destaque,
                    paragrafos: preencherAte(listaParagrafos(coluna), 2, vazio),
                    destaque_card: destaqueCard
                },
                cta: {
                    subtitulo: texto(cta, ".section-subtitle"),
                    titulo: ctaTitulo.titulo,
                    destaque: ctaTitulo.destaque,
                    descricao: texto(cta, "p")
                }
            };
        }

        if (tipo === "CABECALHO") {
            const linhas = document.querySelectorAll("#site-header .logo-text strong");
            const topbar = document.querySelectorAll("#site-header .topbar-info > span");

            return {
                marca: {
                    linha1: textoDOM(linhas[0]),
                    linha2: textoDOM(linhas[1]),
                    assinatura: textoDOM(secao("#site-header .logo-text small"))
                },
                barra_superior: {
                    localizacao: textoSemIcones(topbar[0]),
                    atendimento: textoSemIcones(topbar[1])
                },
                redes_sociais: {
                    instagram: socialDOM("#site-header .topbar-social", "instagram"),
                    facebook: socialDOM("#site-header .topbar-social", "facebook")
                }
            };
        }

        if (tipo === "RODAPE") {
            const colunas = document.querySelectorAll("#site-footer footer .row > div");
            const contato = document.querySelectorAll("#site-footer .footer-contact > li");

            return {
                identidade: {
                    nome: textoDOM(secao("#site-footer .footer-logo span")),
                    descricao: textoDOM(secao("#site-footer .footer-description"))
                },
                titulos: {
                    links_rapidos: texto(colunas[1], "h3"),
                    tratamentos: texto(colunas[2], "h3"),
                    contato: texto(colunas[3], "h3")
                },
                contato: {
                    localizacao: textoSemIcones(contato[0]),
                    atendimento: textoSemIcones(contato[1])
                },
                redes_sociais: {
                    instagram: socialDOM("#site-footer .footer-social", "instagram"),
                    facebook: socialDOM("#site-footer .footer-social", "facebook")
                }
            };
        }

        throw new Error("Tipo de conteúdo não reconhecido para importação.");
    }

    function extrairImagensPublicas() {
        const imagens = Array.from(document.querySelectorAll("img"));
        const resultado = [];
        const urlsEncontradas = new Set();

        for (const imagem of imagens) {
            // Não depende de getClientRects(): a medição geométrica
            // pode falhar durante a renderização da aba de importação.
            if (imagem.closest("[hidden], [aria-hidden='true']")) {
                continue;
            }

            let elemento = imagem;
            let oculto = false;

            while (elemento && elemento.nodeType === Node.ELEMENT_NODE) {
                const estilo = window.getComputedStyle(elemento);

                if (
                    estilo.display === "none" ||
                    estilo.visibility === "hidden"
                ) {
                    oculto = true;
                    break;
                }

                elemento = elemento.parentElement;
            }

            if (oculto) continue;

            const origem = imagem.getAttribute("src") || "";
            const urlImagem = imagem.currentSrc || imagem.src;

            if (!urlImagem) continue;

            let url;

            try {
                url = new URL(urlImagem, window.location.href);
            } catch {
                continue;
            }

            if (
                !["http:", "https:"].includes(url.protocol) ||
                url.origin !== window.location.origin ||
                urlsEncontradas.has(url.href)
            ) {
                continue;
            }

            urlsEncontradas.add(url.href);

            const contexto = imagem.closest(
                "article, figure, .card, section, .row > div"
            );

            const tituloContexto = contexto?.querySelector(
                "h1, h2, h3, h4, .card-title"
            );

            resultado.push({
                origem,
                url: url.href,
                alt: imagem.alt || "",
                titulo: textoDOM(tituloContexto) ||
                    imagem.alt ||
                    "Imagem pública"
            });

            if (resultado.length >= 80) break;
        }

        return resultado;
    }

    function enviarSnapshotImportacao() {
        if (!modoImportacao) return;

        if (
            modoPreview ||
            !tokenImportacao ||
            !TIPOS_IMPORTACAO.includes(tipoImportacao) ||
            !window.opener
        ) {
            console.error("[Importação institucional] Solicitação inválida.");
            return;
        }

        try {
            const dados = extrairConteudoParaImportacao(tipoImportacao);

            window.opener.postMessage({
                type: "clinica:import:result",
                token: tokenImportacao,
                tipo: tipoImportacao,
                dados,
                imagensPublicas: extrairImagensPublicas()
            }, origemAdmin);
        } catch (erro) {
            window.opener.postMessage({
                type: "clinica:import:error",
                token: tokenImportacao,
                tipo: tipoImportacao,
                mensagem: erro.message || "Não foi possível extrair o conteúdo."
            }, origemAdmin);
        }
    }

    async function carregarConteudos() {
        if (carregamentoIniciado) return;

        carregamentoIniciado = true;

        let disponivel = false;
        let erro = null;

        try {
            const response = await fetch(ENDPOINT, {
                method: "GET",
                headers: {
                    "Accept": "application/json"
                },
                credentials: "same-origin"
            });

            if (!response.ok) {
                throw new Error(
                    `API institucional respondeu com HTTP ${response.status}.`
                );
            }

            const payload = await response.json();
            conteudos = normalizarLista(payload);
            disponivel = true;

        } catch (error) {
            erro = error;
            conteudos = [];

            console.warn(
                "[Site institucional] Não foi possível carregar os conteúdos publicados. O conteúdo estático será mantido.",
                error
            );
        }

        const apiPublica = criarApiInstitucional(disponivel, erro);

        window.clinicaInstitutionalContent = apiPublica;

        if (disponivel && !modoPreview) {
            renderizarConteudosInstitucionais(apiPublica);
        }

        document.dispatchEvent(
            new CustomEvent("institutionalContentLoaded", {
                detail: apiPublica
            })
        );

        if (modoImportacao) {
            enviarSnapshotImportacao();
        }

        if (modoPreview) {
            if (!tokenPreview || !window.opener) {
                console.error(
                    "[Prévia institucional] Origem da prévia indisponível."
                );
                return;
            }

            window.opener.postMessage({
                type: "clinica:preview:ready",
                token: tokenPreview
            }, origemAdmin);
        }
    }

    document.addEventListener(
        "componentsLoaded",
        carregarConteudos,
        { once: true }
    );
})();
