---
title: "ADR-0004: Roteiros versionados no PostgreSQL, monólito modular hexagonal e SQLAlchemy Core"
status: "Accepted"
date: "2026-12-03"
authors: "Gabriel Castelo"
tags: ["architecture", "modular-monolith", "postgresql", "sqlalchemy-core", "design-patterns", "multi-disease"]
supersedes: ""
superseded_by: ""
---

# ADR-0004: Roteiros versionados no PostgreSQL, monólito modular hexagonal e SQLAlchemy Core

## Status

**Accepted** *(refina a seção Roteiros e administração do acervo do [ADR-0001](0001-arquitetura-hexagonal.md); implementado inicialmente na migração `0004_roteiros_versionados.py` e em `backend/schema.py`, `backend/rules.py`, `backend/strategy.py`, `backend/application.py` e `backend/repository.py`)*

## Contexto

A primeira entrega manteve todos os catálogos de TB/ILTB (`STEPS`, `FIELDS`, `REGIMENS`, `CONCENTRATIONS`, `NAMES`), restrições de banco (`CHECK (roteiro = 'tb-v1')`, `CHECK (tipo IN ('tb','iltb'))`) e a função de revisão (`domain.review`) fixos em código, além de usar `MetaData().reflect()` em runtime no adaptador PostgreSQL.

O produto precisa evoluir para suportar múltiplas doenças (TB/ILTB, Hanseníase, HIV e outras futuras) em um único backend assistencial, permitindo que o responsável clínico cadastre e publique novas versões de roteiros e perguntas dentro da macroestrutura do cuidado farmacêutico (US-045, US-053) sem quebrar atendimentos já abertos, mantendo a separação entre medicamentos da prescrição da doença (lista curada fixa por doença — US-012) e medicamentos de uso contínuo/concomitantes (catálogo CMED/Anvisa a partir de `TA_PRECO_MEDICAMENTO.csv` — US-008).

## Decisão

Estruturar o backend assistencial como um **monólito modular hexagonal** com **definições de roteiro versionadas no PostgreSQL**, **execução de regras clínicas componíveis em Python** e **persistência declarativa em SQLAlchemy Core**:

1. **Macroarquitetura — monólito modular hexagonal:** manter um único serviço/deploy de backend assistencial sobre o mesmo PostgreSQL, dividido verticalmente em núcleo compartilhado (atendimento, prescrição, concomitantes, auditoria, catálogo de roteiros e portas) e módulos/estratégias isolados por doença, mantendo o serviço de RAG separado ([ADR-0002](0002-servico-rag.md)).
2. **Roteiros híbridos (definição versionada no PostgreSQL + motor em Python):**
   - **No PostgreSQL:** tabelas `doenca`, `roteiro_versao` e `roteiro_etapa` com PKs numéricas `bigint GENERATED ALWAYS AS IDENTITY`. `doenca.codigo` usa slug normalizado único (`^[a-z0-9]+(?:-[a-z0-9]+)*$`) gerado automaticamente a partir do nome na tela administrativa (US-053) e editável na criação. `roteiro_etapa` registra `codigo`, `rotulo`, `descricao`, `ordem` e `permite_rag`. `roteiro_versao` guarda `codigo` único (ex.: `tb-v1`), `versao`, `motor`, `status` (`rascunho | publicado | arquivado`), índice parcial único garantindo uma única versão `publicado` por doença e snapshot `definicao` (`jsonb`) com etapas, perguntas/campos e catálogos curados da doença (percursos, esquemas, lista fixa de medicamentos e concentrações, formas e checklist).
   - **Imutabilidade e vinculação:** o trigger PL/pgSQL `trg_roteiro_imutavel` impede alterar conteúdo ou excluir versões publicadas. `atendimento` usa PK interna `bigint` para joins/FKs filhas, expõe apenas `codigo_publico uuid` na API (evitando enumeração sequencial) e referencia apenas `roteiro_versao(id)` via FK única (alinhada ao MER original), preservando a versão original em atendimentos retomados.
   - **Em Python (Design Patterns):** `Strategy` (`DeclarativeStrategy`, `TuberculosisStrategy`) + `State` (`StepState`) executam a máquina de estados e validações a partir de `RoteiroSpec` carregado pela porta `RoteiroCatalog`; `Factory` (`build_strategy`) resolve o `motor` (`declarativo-v1` para doenças novas sem código novo ou motor específico da doença); `Composite` (`GrupoDeRegras` e folhas `RegraClinica` em `backend/rules.py`) organiza a revisão clínica com `Achado(regra_id, tipo, mensagem, fonte)`; `Decorator` (`CachedRoteiroCatalog`) cacheia apenas versões publicadas; `Facade` (`Atendimento`) isola a API dos adaptadores.
   - **Limite explícito contra over-engineering:** a interface administrativa configura coleta, ordem, condicionais simples e catálogos dentro da macroestrutura fixa do cuidado farmacêutico; cálculos clínicos determinísticos (dose por peso/idade, ajuste hepático/renal, critérios de troca de esquema) permanecem em código Python testado e homologado clinicamente. Generalizações multi-doença (`Template Method`, `Abstract Factory`) entram de forma incremental quando a segunda doença real exigir variação concreta.
3. **Persistência em SQLAlchemy Core e Alembic:**
   - O esquema declarativo vive isolado no adaptador em `backend/schema.py` (`MetaData` + `Table`, sem vazar `Session` ou models ORM para o núcleo) e alimenta `target_metadata` no Alembic.
   - **Alembic** é o único dono da evolução do banco (jamais `metadata.create_all()` em produção). Constraints e índices (inclusive parciais, GIN/`pgvector` e `CHECK` de horários `HH:MM` em `medicamento`) podem ser declarados nos metadados; **triggers, funções PL/pgSQL** (como `trg_roteiro_imutavel` e `trg_medicamento_btrim` para `btrim` automático de textos em `medicamento`) **e extensões** permanecem em SQL explícito (`op.execute`) nas migrações, com `upgrade()` e `downgrade()` reversíveis.
4. **Separação da origem de medicamentos:** na fase de prescrição da doença (US-012), os medicamentos e concentrações vêm da lista curada de cada doença no roteiro; na fase de uso contínuo/concomitantes (US-008) e matriz de interações (US-020/US-021), os medicamentos de `materiais_extras/TA_PRECO_MEDICAMENTO.csv` serão ingeridos no PostgreSQL como catálogo compartilhado entre doenças.

## Consequências

### Positivas

- **POS-001**: Novas doenças (ex.: Hanseníase, HIV) podem operar coleta, opções, checklist, revisão documental e RAG imediatamente com `motor="declarativo-v1"` sem exigir novas migrações de schema ou deploys de código.
- **POS-002**: Atendimentos abertos em `tb-v1` permanecem reprodutíveis e íntegros mesmo após a publicação de `tb-v2`, cumprindo US-045 com proteção garantida no banco (`trg_roteiro_imutavel`).
- **POS-003**: A árvore `Composite` de regras clínicas produz `Achado` estruturado com `regra_id` e `fonte`, permitindo reuso entre doenças (pilar documental e interações) e integração direta com o RAG (ADR-0002).
- **POS-004**: SQLAlchemy Core declarativo elimina `reflect()` em runtime, preserva controle transacional explícito (`FOR UPDATE OF atendimento`, `ON CONFLICT DO NOTHING`) e mantém PKs `bigint` eficientes internamente com `codigo_publico uuid` seguro externamente.

### Negativas

- **NEG-001**: A integridade da coluna `atendimento.etapa` em relação a `roteiro_etapa` passa a depender da validação na aplicação (`StepState`), não de uma FK composta no PostgreSQL (escolha deliberada para alinhar `atendimento` ao MER original).
- **NEG-002**: Triggers e funções PL/pgSQL não são rastreados automaticamente por `alembic --autogenerate`, exigindo manutenção manual disciplinada em SQL nas migrações.
- **NEG-003**: O `definicao` (`jsonb`) exige validação estrutural rigorosa na camada de aplicação (`RoteiroSpec.from_record`) ao criar/publicar versões para evitar inconsistências silenciosas em rascunhos.

## Alternativas Consideradas

### Um microsserviço independente por doença

- **ALT-001**: **Description**: Implantar um serviço e banco de dados separados para TB, outro para Hanseníase, outro para HIV e outro para Hepatite C.
- **ALT-002**: **Rejection Reason**: Multiplica o custo operacional (*Microservice Premium*), duplica autenticação/auditoria e fragmenta dados de pacientes com comorbidades (ex.: TB + HIV, US-011) e verificação cruzada de interações medicamentosas.

### Monólito apenas em camadas horizontais (Controllers → Services → Repositories)

- **ALT-003**: **Description**: Organizar o backend exclusivamente por camadas técnicas compartilhadas, diferenciando doenças com ramificações condicionais dentro dos mesmos serviços.
- **ALT-004**: **Rejection Reason**: Mistura regras de doenças distintas nas mesmas classes, aumenta o acoplamento e favorece regressões cruzadas (padrão observado em projetos piloto mono-doença de grande porte).

### Motor visual no-code de regras clínicas armazenado integralmente no banco

- **ALT-005**: **Description**: Permitir que o farmacêutico crie fórmulas de cálculo de dose, árvores de decisão clínica e regras condicionais arbitrárias pela interface administrativa, interpretadas em runtime a partir do PostgreSQL.
- **ALT-006**: **Rejection Reason**: Configura over-engineering (*inner-platform effect*), dificulta testes automatizados exaustivos e eleva o risco clínico em cálculos determinísticos de dose e segurança.

### Adoção de SQLAlchemy ORM (`DeclarativeBase`) acoplado ao domínio

- **ALT-007**: **Description**: Usar entidades ORM diretamente em `domain.py`, `application.py` e `strategy.py` como modelo único da aplicação.
- **ALT-008**: **Rejection Reason**: Acopla o núcleo ao ciclo de vida da `Session` (lazy-loading, identidade de sessão), quebra o isolamento hexagonal com `MemoryRepository` e reduz a previsibilidade do controle de concorrência (`FOR UPDATE` / `ON CONFLICT`). *(Se o ORM for adotado futuramente no adaptador, seus models devem permanecer estritamente isolados com conversão na fronteira do repositório.)*

## Notas de Implementação

- **IMP-001**: Esquema declarativo em [backend/schema.py](../../backend/schema.py), ligado ao Alembic via `target_metadata = metadata` em [backend/migrations/env.py](../../backend/migrations/env.py) e `prepend_sys_path = %(here)s/..` em [backend/alembic.ini](../../backend/alembic.ini).
- **IMP-002**: Migração [0004_roteiros_versionados.py](../../backend/migrations/versions/0004_roteiros_versionados.py) realiza criação das novas tabelas, seed de `tb-v1`, migração preservando registros existentes de `atendimento` e tabelas filhas para `bigint` + `codigo_publico uuid`, criação dos triggers `trg_roteiro_imutavel` e `trg_medicamento_btrim` e `downgrade()` reversível validado.
- **IMP-003**: O módulo [backend/rules.py](../../backend/rules.py) integra `[tool.coverage.run] source` em [pyproject.toml](../../pyproject.toml) sob a mesma política de cobertura de ramos (>= 85%).
- **IMP-004**: Ao implementar US-008, ingerir [TA_PRECO_MEDICAMENTO.csv](../../materiais_extras/TA_PRECO_MEDICAMENTO.csv) seguindo [Orientações para Script Autocomplete Medicamentos-Completo.md](../../materiais_extras/Orientações%20para%20Script%20Autocomplete%20Medicamentos-Completo.md) em tabela/catálogo de medicamentos separado dos itens transcritos da prescrição da doença.

## Referências

- **REF-001**: [ADR-0001 — Arquitetura Hexagonal](0001-arquitetura-hexagonal.md)
- **REF-002**: [ADR-0002 — Serviço de consulta documental (RAG)](0002-servico-rag.md)
- **REF-003**: [DER lógico do atendimento](../der-atendimento.md)
- **REF-004**: [Requisitos — US-008, US-012, US-045 e US-053](../../Requisitos_Chatbot_Tuberculose_v0.2_revisado.md)
- **REF-005**: [Especificação do catálogo CMED/Anvisa](../../materiais_extras/Orientações%20para%20Script%20Autocomplete%20Medicamentos-Completo.md)
- **REF-006**: Refactoring.Guru (*Design Patterns*), Martin Fowler (*Monolith First* / *Microservices*) e Alistair Cockburn (*Component + Strategy*).
