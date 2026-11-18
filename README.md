# ChatBot - Assistente de Cuidado Farmacêutico em Tuberculose

Sistema de apoio à decisão clínica e ao cuidado farmacêutico em **Tuberculose Ativa** e **Infecção Latente por Tuberculose (ILTB / TPT)**, em conformidade com o Manual de Engenharia de Requisitos (v0.2 revisado), as diretrizes da LGPD, as normas da ANPD e os manuais técnicos do Ministério da Saúde.

---

## 📌 Histórias de Usuário Implementadas

### 🔹 HU1 / US-001: Acesso Profissional Autorizado e Governança de Contas (Must)
- **Objetivo**: Permitir que o farmacêutico acesse o assistente com conta individual e perfil aprovado para conduzir atendimentos com acesso protegido.
- **Critérios de Aceite Atendidos**:
  1. Coleta minimizada de dados de identificação profissional (Nome, Registro/CRF, E-mail/Login, Perfil e Unidade de Saúde - RT-01).
  2. Apresentação compulsória e registro de aceite do Aviso de Privacidade Institucional (LGPD / RT-01 / RT-03).
  3. Bloqueio automático de acesso a atendimentos para contas com status *Pendente de Aprovação* ou *Inativa / Revogada*.
  4. Validação estrita de sessões ativas com expiração e bloqueio de sessões inválidas.
  5. Habilitação e revogação de acessos auditáveis com registro de motivo, ator responsável e timestamp (US-048).

### 🔹 HU2 / US-002: Início do Atendimento e Roteamento Clínico Dinâmico (Must)
- **Objetivo**: Iniciar o atendimento informando se o cuidado é para TB ativa ou ILTB e o status do tratamento (Iniciando, Em curso ou Concluído), aplicando roteiro estruturado com perguntas e regras pertinentes à situação informada.
- **Critérios de Aceite Atendidos**:
  1. Seleção de Tipo de Cuidado: `TB_ATIVA` vs `ILTB` (Tratamento Preventivo da Tuberculose).
  2. Seleção de Status do Tratamento: `INICIANDO` (1º atendimento), `EM_CURSO` (acompanhamento/retorno) e `CONCLUIDO` (avaliação de desfecho/alta).
  3. Geração de Identificador Interno único pseudonimizado (ex: `ATD-2026-00001` - RT-01), sem expor nem exigir CPF, RG ou nome completo do paciente na abertura.
  4. Roteamento dinâmico do fluxo clínico:
     - **TB Ativa Iniciando**: Acolhimento, checklist documental (US-003), dados antropométricos basais (US-005), diagnóstico e sensibilidade (US-006), análise técnica da prescrição (RHZE) (US-012/013/014), condições especiais (US-007), investigação de contatos intradomiciliares (US-041) e primeira dispensação (US-034/035).
     - **TB Ativa Em Curso**: Cartão de tratamento/TDO (US-028), monitoramento de adesão e doses perdidas (US-027), rastreamento de toxicidade hepática/sinais de alarme (US-023/024) e transição de fase (intensiva para manutenção).
     - **TB Ativa Concluído**: Avaliação de desfecho clínico/bacteriológico (US-043), cumprimento do total de doses e orientações de alta.
     - **ILTB (TPT)**: Exclusão rigorosa de TB ativa prévia, escolha do esquema preventivo (3HP, 1HP, 6H, 4R) e orientações sobre a não transmissibilidade da infecção latente.
  5. Isolamento por Unidade de Saúde (RT-03): profissionais só acessam atendimentos da sua unidade (exceto auditores).
  6. Registro de Auditoria compulsório para o início de atendimento (US-048).

---

## 🏗️ Arquitetura do Software

A solução foi desenvolvida em **Python 3.12** com **FastAPI** e arquitetura modular orientada a domínio (Clean / Domain-Driven Architecture):

```
ChatBot-Turberculose/
├── src/
│   ├── domain/               # Entidades de Domínio puras (User, Attendance, Audit)
│   ├── services/             # Regras de negócio (AuthService, AttendanceService, AuditService)
│   ├── storage/              # Repositório thread-safe e persistência protegida
│   ├── api/                  # Endpoints REST (FastAPI) com injeção de dependências
│   ├── web/                  # Interface Web Acessível (HTML5 semântico, CSS acessível, JS)
│   └── main.py               # Ponto de entrada da aplicação
├── tests/
│   ├── test_hu1_acesso_profissional.py   # Testes BDD de HU1 / US-001
│   ├── test_hu2_inicio_atendimento.py   # Testes BDD de HU2 / US-002
│   └── test_api_integration.py          # Testes de integração End-to-End da API
├── requirements.txt
└── README.md
```

---

## 🚀 Como Executar

### 1. Criar e Ativar Ambiente Virtual
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Rodar a Aplicação Web
```bash
uvicorn src.main:app --host 127.0.0.1 --port 8000 --reload
```
Acesse no navegador: **http://127.0.0.1:8000**

### 3. Rodar a Suíte de Testes Automatizados (Pytest)
```bash
pytest -v
```

---

## 👥 Contas Fictícias de Demonstração (RT-01 / Cronograma)

| Perfil | Login | Senha | Cenário de Teste |
|---|---|---|---|
| Farmacêutica Ativa | `mariana.farm` | `senha123` | Conta aprovada, termo aceito, apta a conduzir atendimentos |
| Farmacêutico Novo | `lucas.novo` | `senha123` | Conta aprovada, exige apresentação e aceite do Aviso LGPD |
| Farmacêutica Pendente | `beatriz.pendente` | `senha123` | Aguardando homologação institucional (bloqueia login) |
| Farmacêutico Revogado | `roberto.revogado` | `senha123` | Conta inativada/revogada (bloqueia login e revoga sessões) |
| Auditora / Gestora | `ana.auditoria` | `senha123` | Visualização de logs de auditoria e habilitação/revogação de contas |
