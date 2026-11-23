
# 🦷 Clínica Sorriso Perfeito

### Sistema Web de Apresentação e Gestão Odontológica

O **Clínica Sorriso Perfeito** é um projeto de desenvolvimento web voltado para uma clínica odontológica fictícia, com o objetivo de oferecer uma experiência digital moderna, intuitiva e responsiva aos pacientes.

A plataforma foi planejada para apresentar a clínica, divulgar tratamentos odontológicos, disponibilizar informações sobre a equipe profissional e permitir solicitações de agendamento de consultas.

O projeto está sendo desenvolvido em etapas, começando pela interface Front-end e evoluindo posteriormente para um sistema completo com gerenciamento de pacientes, profissionais e agendamentos.

---

## 📌 Sobre o Projeto

O sistema busca modernizar o atendimento odontológico por meio de uma plataforma digital que facilite o acesso às informações da clínica e organize os processos de atendimento.

A proposta contempla:

- Apresentação institucional da clínica.
- Divulgação dos tratamentos odontológicos.
- Apresentação da equipe profissional.
- Informações de contato e localização.
- Solicitação de agendamentos.
- Futuro gerenciamento administrativo da clínica.

**Localização de referência:** Soure – Pará, Brasil.

---

## 🎯 Objetivos

- Desenvolver uma plataforma web moderna e responsiva.
- Proporcionar uma navegação simples e intuitiva.
- Facilitar o contato entre pacientes e clínica.
- Disponibilizar informações sobre tratamentos e profissionais.
- Implementar futuramente um sistema de gerenciamento odontológico.
- Aplicar boas práticas de desenvolvimento, organização e acessibilidade.

---

## 🚀 Funcionalidades

### Front-end

| Funcionalidade | Descrição |
|---|---|
| Página inicial | Apresentação da clínica e destaques |
| Sobre nós | História, missão, visão e valores |
| Nossa equipe | Apresentação dos profissionais |
| Tratamentos | Informações sobre serviços odontológicos |
| Depoimentos | Exibição de avaliações demonstrativas |
| FAQ | Perguntas e respostas frequentes |
| Contato | Informações e formulário de contato |
| Agendamento | Formulário para solicitação de consultas |
| Layout responsivo | Adaptação para computadores, tablets e celulares |
| Navegação dinâmica | Carregamento compartilhado de cabeçalho e rodapé |
| Animações | Efeitos visuais e transições de interface |

### Funcionalidades futuras

- Cadastro e gerenciamento de pacientes.
- Autenticação e controle de acesso.
- Cadastro de profissionais.
- Gerenciamento de tratamentos.
- Controle de horários e disponibilidade.
- Gerenciamento de consultas.
- Histórico de atendimentos.
- Registro manual de pagamentos.
- Painel administrativo.
- Banco de dados integrado.

---

## 🛠️ Tecnologias Utilizadas

### Front-end

- **HTML5:** estruturação das páginas.
- **CSS3:** estilização e identidade visual.
- **JavaScript:** interatividade e funcionalidades.
- **Bootstrap 5:** componentes e responsividade.
- **Bootstrap Icons:** ícones da interface.

### Back-end (planejado)

- **Python:** linguagem de programação.
- **Django:** framework para desenvolvimento do sistema.
- **PostgreSQL:** gerenciamento do banco de dados.

---

## 🎨 Identidade Visual

O projeto utiliza uma identidade visual que transmite confiança, profissionalismo, tranquilidade e cuidado com a saúde bucal.

| Elemento | Cor |
|---|---|
| Azul escuro | `#123B50` |
| Azul claro | `#269CCB` |
| Branco | `#FFFFFF` |
| Fundo claro | `#F2F8FA` |
| Cinza | `#687985` |

---

## 📂 Estrutura do Projeto

```text
clinica-sorriso-perfeito/
│
├── index.html
│
├── components/
│   ├── header.html
│   └── footer.html
│
├── pages/
│   ├── sobre.html
│   ├── equipe.html
│   ├── tratamentos.html
│   ├── depoimentos.html
│   ├── faq.html
│   ├── contato.html
│   └── agendamento.html
│
├── assets/
│   ├── css/
│   │   ├── style.css
│   │   ├── responsive.css
│   │   └── animations.css
│   │
│   ├── js/
│   │   ├── components.js
│   │   ├── main.js
│   │   ├── navigation.js
│   │   ├── form.js
│   │   ├── faq.js
│   │   └── appointment.js
│   │
│   └── images/
│       ├── favicon.png
│       ├── hero-clinica.jpg
│       ├── clinica-interior.jpg
│       ├── dentista.jpg
│       └── equipe/
│
└── README.md
```

---

## 💻 Como Executar o Projeto

### 1. Clonar o repositório

```bash
git clone URL_DO_REPOSITORIO
```

### 2. Acessar a pasta

```bash
cd clinica-sorriso-perfeito
```

### 3. Abrir no Visual Studio Code

```bash
code .
```

### 4. Executar o projeto

Como o projeto utiliza JavaScript para carregar componentes HTML externos, recomenda-se utilizar a extensão **Live Server** do Visual Studio Code.

1. Abra o projeto no VS Code.
2. Instale a extensão Live Server, caso ainda não tenha.
3. Clique com o botão direito em `index.html`.
4. Selecione **Open with Live Server**.

O navegador abrirá o projeto em um endereço local, geralmente:

```text
http://127.0.0.1:5500/
```

---

## 📱 Responsividade

A interface foi planejada para funcionar em diferentes dispositivos:

- Computadores e notebooks.
- Tablets.
- Smartphones.

O objetivo é garantir uma experiência de navegação consistente, independentemente do tamanho da tela.

---

## 🔒 Observações

Este projeto está em desenvolvimento e possui caráter demonstrativo.

- Os profissionais e registros apresentados são ilustrativos.
- Os depoimentos são demonstrativos.
- Os formulários ainda dependem de integração com o back-end para processar e armazenar informações.
- Os pedidos de agendamento não representam consultas confirmadas.
- A integração com Django e PostgreSQL será implementada em uma etapa posterior.

---

## 🗺️ Etapas de Desenvolvimento

- [x] Planejamento da estrutura do projeto.
- [x] Definição da identidade visual.
- [x] Desenvolvimento da página inicial.
- [x] Desenvolvimento das páginas institucionais.
- [x] Desenvolvimento da página da equipe.
- [x] Desenvolvimento da página de tratamentos.
- [x] Desenvolvimento da página de depoimentos.
- [x] Desenvolvimento da página de perguntas frequentes.
- [x] Desenvolvimento da página de contato.
- [x] Desenvolvimento da página de agendamento.
- [ ] Revisão geral do Front-end.
- [ ] Testes de responsividade e acessibilidade.
- [ ] Integração com Python e Django.
- [ ] Configuração do PostgreSQL.
- [ ] Desenvolvimento do sistema de autenticação.
- [ ] Desenvolvimento do painel administrativo.
- [ ] Implementação do gerenciamento de pacientes.
- [ ] Implementação do gerenciamento de consultas.
- [ ] Testes e implantação do sistema.

---

## 👨‍💻 Desenvolvedor

**David Favacho**

Bacharel em Sistemas de Informação pela Universidade Federal Rural da Amazônia (UFRA).

Profissional de tecnologia com atuação em desenvolvimento de software, infraestrutura de TI e educação tecnológica.

**Áreas de interesse:**
- Desenvolvimento Web.
- Engenharia de Software.
- Banco de Dados.
- Inteligência Artificial.
- Robótica e Inovação Tecnológica.

---

## 📄 Licença

Este projeto foi desenvolvido para fins educacionais, demonstrativos e de portfólio profissional.

---

<p align="center">
  Desenvolvido com dedicação por <strong>David Favacho</strong> ❤️
  <br>
  Clínica Sorriso Perfeito © 2026
</p>
