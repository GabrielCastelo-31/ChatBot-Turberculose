---
title: "ADR-0001: Isolar o atendimento dos adaptadores web e de IA com Arquitetura Hexagonal"
status: "Accepted"
date: "2026-11-26"
authors: "Gabriel Castelo"
tags: ["architecture", "hexagonal", "ports-and-adapters", "fastapi", "react"]
supersedes: ""
superseded_by: ""
---

# ADR-0001: Isolar o atendimento dos adaptadores web e de IA com Arquitetura Hexagonal

## Status

**Accepted** *(seção de roteiros refinada pelo [ADR-0004](0004-roteiros-versionados-e-monolito-modular.md))*

## Contexto

O protótipo inicial concentrava validação de entradas, revisão derivada, armazenamento em memória e transporte HTTP em um único arquivo (`server.py`). Embora útil para demonstrações rápidas, esse acoplamento impede exercitar regras clínicas sem subir servidor HTTP, banco de dados ou provedores externos de IA.

O sistema atende farmacêuticos conduzindo atendimentos reais de TB ativa e ILTB — com expansão prevista para outras doenças e consulta documental assistida por RAG (US-044 a US-046, US-050 a US-053). A interface React precisa refletir o fluxo validado no protótipo de referência do Figma Make (confirmado em 25/11/2026 com as correções de `.feedbacks/`), enquanto o núcleo assistencial exige reprodutibilidade, auditabilidade (US-048), recalcular regras após correções (US-004) e restringir chamadas ao RAG apenas às etapas autorizadas pelo roteiro.

## Decisão

Adotar a **Arquitetura Hexagonal (Ports and Adapters)** com backend em **FastAPI** (Python) e frontend em **React** (TypeScript):

1. **Isolamento do núcleo:** regras de domínio (`backend/domain.py`, `backend/rules.py`), casos de uso (`backend/application.py`) e execução de roteiros (`backend/strategy.py`) dependem exclusivamente de **portas** (`Protocol`), permitindo testes unitários determinísticos sem servidor HTTP, navegador, PostgreSQL ou LLM.
2. **Controle de navegação no backend:** o backend determina e valida as transições de etapa e devolve à interface React a etapa atual, os campos editáveis, as opções válidas e as ações permitidas.
3. **Autorização de consulta documental:** o backend verifica a etapa do roteiro antes de acionar o serviço de RAG (autorizado durante a revisão da prescrição e durante a revisão de achados/condutas).
4. **Governança do acervo técnico:** o administrador do sistema realiza o ingresso de documentos técnicos no acervo por tela administrativa; o responsável clínico revisa e publica manualmente cada versão (uma pessoa pode acumular ambos os perfis). A versão publicada vale imediatamente para novos atendimentos, enquanto atendimentos já abertos conservam a versão vinculada na abertura.
5. **Evolução dos roteiros:** na primeira entrega, os roteiros foram definidos em código Python sob responsabilidade da equipe técnica; a evolução para definições versionadas no PostgreSQL combinadas com regras determinísticas em Python está formalizada no [ADR-0004](0004-roteiros-versionados-e-monolito-modular.md).

## Consequências

### Positivas

- **POS-001**: Regras clínicas, transições de roteiro e recálculo de pendências (US-004) são testados em milissegundos em memória (`MemoryRepository` e `MemoryRoteiroCatalog`), alcançando >99% de cobertura de ramos sem infraestrutura externa.
- **POS-002**: Trocas ou evoluções de adaptadores (PostgreSQL, contrato HTTP, provedor de RAG/LLM) ficam isoladas fora do núcleo de domínio.
- **POS-003**: A autorização de etapas antes de acionar o RAG é garantida deterministicamente pelo backend, impedindo chamadas indevidas de IA fora dos pontos clínicos aprovados.
- **POS-004**: O frontend React permanece fino na regra de negócio, consumindo etapas, campos, opções e ações válidas diretamente do backend.

### Negativas

- **NEG-001**: Introduz custo de manutenção de portas (`Protocol`), DTOs e testes de integração separados para os adaptadores (`backend/check_postgres.py`).
- **NEG-002**: Exige disciplina contínua da equipe para evitar vazamento de objetos de framework (FastAPI, SQLAlchemy `Session`, SDK de LLM) para dentro do domínio.
- **NEG-003**: A separação entre estado salvo e revisão derivada exige que o frontend e a API mantenham sincronização clara de campos editáveis por etapa.

## Alternativas Consideradas

### Monólito acoplado em arquivo/camada única (manter `server.py`)

- **ALT-001**: **Description**: Continuar evoluindo validação, persistência, regras clínicas e endpoints HTTP diretamente nos handlers web em um módulo único.
- **ALT-002**: **Rejection Reason**: Impossibilita testar regras clínicas e guardrails do RAG sem infraestrutura completa, eleva o risco de regressões ao adicionar novas doenças e acopla o domínio ao ciclo de vida HTTP.

### Regras clínicas e máquina de estados no frontend React

- **ALT-003**: **Description**: Executar validação de etapas, regras de transcrição e cálculos clínicos no navegador, usando o backend apenas como CRUD de persistência.
- **ALT-004**: **Rejection Reason**: Compromete a auditabilidade e a integridade clínica (qualquer cliente ou versão antiga de bundle poderia persistir transições inválidas) e inviabiliza o controle centralizado de autorização de chamadas ao RAG.

### Fluxo assistencial governado diretamente por agente LLM

- **ALT-005**: **Description**: Delegar a condução das perguntas, validações e transições de etapa a um agente conversacional baseado em LLM.
- **ALT-006**: **Rejection Reason**: Introduz comportamento não determinístico inaceitável para uso assistencial com pacientes reais, viola os requisitos de rastreabilidade (US-045, US-048) e aumenta latência e custo operacional.

## Notas de Implementação

- **IMP-001**: O ponto de composição fica no `lifespan` de [backend/api.py](../../backend/api.py), injetando os adaptadores concretos (`PostgresRepository`, `CachedRoteiroCatalog(PostgresRoteiroCatalog)`) na fachada `Atendimento`.
- **IMP-002**: A interface React segue o protótipo do Figma Make validado em 25/11/2026; mudanças de opções de transcrição e pendências são refletidas via `GET /api/roteiro` e `Detail`.
- **IMP-003**: A política clínica para alterar TB ativa ↔ ILTB após existir prescrição transcrita permanece bloqueada na estratégia até definição formal com farmacêuticos (US-004).
- **IMP-004**: Critério de sucesso — toda nova regra clínica deve ser coberta por testes unitários sem banco/HTTP (cobertura de ramos >= 85% conforme `pyproject.toml`) e toda mudança em persistência/API deve passar pela integração descartável (`compose.ci.yaml`).

## Referências

- **REF-001**: [ADR-0002 — Serviço de consulta documental separado](0002-servico-rag.md)
- **REF-002**: [ADR-0004 — Roteiros versionados no PostgreSQL e monólito modular hexagonal](0004-roteiros-versionados-e-monolito-modular.md)
- **REF-003**: [Fundamentação da arquitetura hexagonal](../fundamentacao-arquitetura-hexagonal.md)
- **REF-004**: [Guia de arquitetura por tarefa](../arquitetura.md)
- **REF-005**: [Protótipo de referência no Figma Make](https://www.figma.com/make/EDgt4Pb9u8RpffC5TfbDk8/Assistente-TB-e-ILTB-%C2%B7-Atendimento-farmac%C3%AAutico)
- **REF-006**: Alistair Cockburn, *Hexagonal Architecture* (2005) e Alistair Cockburn & Juan Manuel Garrido de Paz, *Hexagonal Architecture Explained* (2024).
