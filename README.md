🦷 Clínica Sorriso Perfeito
Plataforma web institucional e sistema de gestão odontológica
O Clínica Sorriso Perfeito é um projeto demonstrativo de desenvolvimento web para uma clínica odontológica fictícia. A proposta é oferecer uma área pública para apresentação da clínica e, futuramente, uma área administrativa para apoiar o gerenciamento de pacientes, profissionais, consultas e demais processos.

O projeto está sendo desenvolvido por etapas, começando pela interface institucional com HTML, CSS, JavaScript e Bootstrap 5. A arquitetura foi planejada para separar a experiência dos pacientes da futura área interna de gestão.
Aviso: este projeto é demonstrativo. Não utilize dados reais de pacientes, prontuários ou informações pessoais nesta versão.

🎯 Objetivos
- Criar um site institucional responsivo para apresentar a clínica.
- Facilitar o acesso dos pacientes a informações sobre tratamentos, equipe e contato.
- Disponibilizar uma interface para solicitação de agendamentos.
- Separar a área pública da futura área administrativa.
- Evoluir o projeto para um sistema de gestão odontológica com autenticação, banco de dados e controle de permissões.
🧩 Organização da plataforma
O projeto será dividido em duas áreas principais:
1. Área do usuário
Área pública destinada aos pacientes e visitantes. Reúne a apresentação da clínica, informações sobre os serviços e o formulário de solicitação de agendamento.

Funcionalidades da interface:
- Página inicial institucional.
- Página sobre a clínica.
- Apresentação da equipe.
- Tratamentos e especialidades odontológicas.
- Depoimentos demonstrativos.
- Perguntas frequentes (FAQ).
- Página de contato.
- Solicitação de agendamento.
- Navegação responsiva para computadores, tablets e celulares.
2. Área administrativa
Área interna planejada para usuários autorizados, como administradores, recepcionistas e dentistas.

Módulos previstos:
- Dashboard com indicadores da clínica.
- Cadastro e gerenciamento de pacientes.
- Cadastro e gerenciamento de dentistas e especialidades.
- Agenda e gerenciamento de consultas.
- Prontuários, anamnese, odontograma e evolução clínica.
- Registro manual de pagamentos e despesas.
- Relatórios administrativos e financeiros.
- Cadastro de usuários e controle de permissões.
Status: a área administrativa está planejada. Sua interface e suas funcionalidades serão desenvolvidas em etapas posteriores. A estrutura de pastas não representa, por si só, funcionalidades já implementadas.
🦷 Tratamentos e especialidades
A página inicial apresenta uma seleção de tratamentos odontológicos:
1. Avaliação odontológica.
2. Limpeza dentária.
3. Clareamento dental.
4. Restauração dentária.
5. Tratamento de canal.
6. Extração dentária.
A página de especialidades foi planejada para apresentar:
1. Clínica Geral.
2. Ortodontia.
3. Estética Dental.
4. Endodontia.
5. Odontopediatria.
6. Implantodontia.
7. Periodontia.
8. Higiene e Prevenção.
🛠️ Tecnologias
Tecnologias utilizadas na interface
- HTML5 — estruturação das páginas.
- CSS3 — estilos, identidade visual e responsividade.
- JavaScript — interatividade e funcionalidades no navegador.
- Bootstrap 5 — componentes e recursos responsivos.
- Bootstrap Icons — ícones da interface.
- Git e GitHub — versionamento e hospedagem do código.
Tecnologias consideradas para a evolução
Para transformar a área administrativa em um sistema funcional, está prevista a avaliação e implementação de:
- Python e Django — backend e regras de negócio.
- PostgreSQL — banco de dados.
- Autenticação e controle de permissões — acesso restrito por perfil.
Essas tecnologias fazem parte do planejamento da evolução e não devem ser consideradas implementadas na versão front-end atual.
📁 Estrutura planejada do projeto
A organização proposta separa os arquivos da área pública e da área administrativa:
clinica-sorriso-perfeito/
│
├── index.html                  # Entrada do site / direcionamento para a área pública
├── README.md
├── .gitignore
│
├── usuario/                    # Área pública dos pacientes
│   ├── index.html
│   ├── pages/
│   │   ├── sobre.html
│   │   ├── equipe.html
│   │   ├── tratamentos.html
│   │   ├── depoimentos.html
│   │   ├── faq.html
│   │   ├── contato.html
│   │   └── agendamento.html
│   │
│   ├── components/
│   │   ├── header.html
│   │   └── footer.html
│   │
│   └── assets/
│       ├── css/
│       │   ├── style.css
│       │   ├── responsive.css
│       │   └── animations.css
│       │
│       ├── js/
│       │   ├── components.js
│       │   ├── main.js
│       │   ├── navigation.js
│       │   ├── form.js
│       │   └── faq.js
│       │
│       └── images/
│           ├── tratamentos/
│           └── equipe/
│
└── admin/                      # Área administrativa (planejada)
    ├── login.html
    ├── index.html
    │
    ├── pages/
    │   ├── pacientes/
    │   ├── profissionais/
    │   ├── agenda/
    │   ├── prontuarios/
    │   ├── financeiro/
    │   ├── relatorios/
    │   └── configuracoes/
    │
    ├── components/
    │   ├── sidebar.html
    │   ├── header.html
    │   ├── footer.html
    │   └── modal.html
    │
    └── assets/
        ├── css/
        ├── js/
        └── images/
A estrutura acima representa a organização planejada. Atualize este documento se os nomes ou a disposição dos arquivos forem alterados durante a implementação.

▶️ Como executar a área pública
1. Clone ou baixe o repositório.
2. Abra a pasta do projeto no Visual Studio Code.
3. Instale a extensão Live Server, caso ainda não esteja instalada.
4. Abra o arquivo de entrada index.html ou usuario/index.html, conforme a organização local.
5. Clique com o botão direito e selecione Open with Live Server.
O projeto utiliza fetch() para carregar componentes compartilhados. Por isso, execute as páginas por um servidor local, como o Live Server, em vez de abrir os arquivos diretamente com file://.
🌐 Publicação
O código-fonte é versionado no GitHub. A área pública poderá ser publicada pelo GitHub Pages, desde que a configuração de publicação e os caminhos dos arquivos estejam ajustados à estrutura final do repositório.

O GitHub Pages hospeda arquivos estáticos. Ele não executa Django, não oferece banco de dados e não implementa autenticação ou processamento seguro de formulários. Essas funcionalidades exigirão um backend hospedado em um serviço compatível.
🔐 Segurança e privacidade
- O projeto é fictício e possui finalidade demonstrativa.
- Não inserir dados reais de pacientes nesta versão.
- Prontuários e informações odontológicas são dados pessoais sensíveis e exigem proteção adequada.
- A futura área administrativa deverá implementar autenticação, permissões por perfil, proteção de dados e registros de operações.
- Depoimentos de exemplo devem permanecer identificados como demonstrativos.
- Formulários front-end não enviam e-mails nem armazenam informações de forma persistente sem integração com um serviço ou backend.
- Imagens de terceiros devem ser utilizadas respeitando suas licenças.
🗺️ Etapas de desenvolvimento
- [x] Definição da proposta e da identidade visual.
- [x] Criação da estrutura inicial do site institucional.
- [x] Desenvolvimento das páginas públicas iniciais.
- [x] Versionamento inicial do projeto no GitHub.
- [ ] Reorganização definitiva dos arquivos nas pastas usuario/ e admin/.
- [ ] Revisão dos caminhos de CSS, JavaScript, imagens e componentes após a reorganização.
- [ ] Testes de navegação e responsividade da área pública.
- [ ] Publicação e validação da área pública pelo GitHub Pages.
- [ ] Desenvolvimento da interface administrativa.
- [ ] Implementação do backend e do banco de dados.
- [ ] Implementação de autenticação e permissões.
- [ ] Desenvolvimento e testes dos módulos administrativos.
Marque uma etapa como concluída somente depois de implementá-la e testá-la.

👨‍💻 Desenvolvedor
David Favacho
Bacharel em Sistemas de Informação — Universidade Federal Rural da Amazônia (UFRA).

Projeto desenvolvido como aplicação prática de conhecimentos em desenvolvimento web, organização de aplicações e engenharia de software.