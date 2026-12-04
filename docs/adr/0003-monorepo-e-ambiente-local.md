---
title: "ADR-0003: Monorepo e ambiente local orquestrado com Docker Compose"
status: "Accepted"
date: "2026-11-26"
authors: "Equipe Técnica (PET-Saúde)"
tags: ["architecture", "monorepo", "docker-compose", "devex", "ci"]
supersedes: ""
superseded_by: ""
---

# ADR-0003: Monorepo e ambiente local orquestrado com Docker Compose

## Status

**Accepted**

## Contexto

O sistema é composto por múltiplos componentes com runtimes distintos: interface web em React/TypeScript (`frontend/`), API assistencial em FastAPI/Python (`backend/`), banco relacional/vetorial em PostgreSQL com `pgvector` e o futuro serviço de consulta documental (`rag/`).

Alterações nos contratos REST/OpenAPI, no esquema do banco e nos controles de interface precisam evoluir de forma coordenada por uma equipe enxuta, com setup local reproduzível que preserve dados de desenvolvimento e integração automatizada em ambiente descartável no CI.

## Decisão

Manter todos os componentes no **mesmo repositório (monorepo)**, separados por diretórios de topo (`frontend/`, `backend/` e, quando implementado, `rag/`), cada qual com seus próprios manifests de dependências, configurações de lint/testes e `Dockerfile`.

Orquestrar o ambiente local com **Docker Compose** (`compose.yaml` com volume nomeado persistente para desenvolvimento e `compose.ci.yaml` descartável com `tmpfs` para integração e CI), expondo alvos padronizados no `Makefile` na raiz (`make dev`, `make build`, `make install`) para preparar e subir os serviços preservando dados locais.

## Consequências

### Positivas

- **POS-001**: Mudanças acopladas entre contrato REST (`backend/api.py`), migrações Alembic e consumidor React (`frontend/src/types.ts`) são revisadas e testadas atomicamente no mesmo pull request.
- **POS-002**: O ambiente local espelha a topologia de proxy mesma-origem (Nginx encaminhando `/api/` ao FastAPI) com PostgreSQL + `pgvector` em um único comando (`make dev`).
- **POS-003**: A separação entre `compose.yaml` (desenvolvimento com dados locais persistentes) e `compose.ci.yaml` (stack descartável em memória com porta dinâmica) impede que testes de integração destruam dados locais ou dependam de `.env`.
- **POS-004**: O workflow de CI consegue rodar jobs de `Backend` e `Frontend` em paralelo com caches independentes por manifest (`backend/requirements*.txt` e `frontend/package-lock.json`).

### Negativas

- **NEG-001**: Exige disciplina nas regras de build e CI (`working-directory`, `cache-dependency-path`, `paths-ignore`) para não misturar ferramentas Python e Node nem disparar builds desnecessários.
- **NEG-002**: O uso de Docker como pré-requisito para a stack integrada adiciona consumo local de CPU/RAM e exige atenção à compatibilidade de versões locais de Python (3.14) e Node (22) quando testes são rodados fora de contêiner.
- **NEG-003**: Conforme novos componentes entrarem (`rag/`), o tempo de build integrado aumentará se o cache de camadas (`docker buildx bake`) não for mantido por target.

## Alternativas Consideradas

### Repositórios separados por componente (polyrepo)

- **ALT-001**: **Description**: Criar repositórios Git independentes para `frontend`, `backend`, `rag` e infraestrutura/Compose.
- **ALT-002**: **Rejection Reason**: Aumenta a fricção para sincronizar alterações de contrato OpenAPI, exige versionamento entre repositórios desde a primeira entrega e dificulta reproduzir a stack completa localmente para revisão e testes E2E.

### Execução local sem contêineres (serviços instalados diretamente no sistema operacional)

- **ALT-003**: **Description**: Exigir instalação nativa de PostgreSQL 16 + extensão `pgvector`, Nginx, Python 3.14 e Node 22 diretamente na máquina de cada desenvolvedor.
- **ALT-004**: **Rejection Reason**: Gera divergências de versão de banco/extensão entre máquinas Linux, macOS e Windows e dificulta garantir a paridade com a stack de integração executada no GitHub Actions.

## Notas de Implementação

- **IMP-001**: O desenvolvimento local utiliza [compose.yaml](../../compose.yaml) e os alvos [Makefile](../../Makefile) (`make dev` / `make build`); o antigo alvo `make setup` citado em registros históricos foi substituído por esse fluxo.
- **IMP-002**: Validações de migrações, API e persistência devem usar exclusivamente a stack isolada de [compose.ci.yaml](../../compose.ci.yaml) com `--env-file /dev/null`, encerrando sempre com `down --volumes --remove-orphans` (ver [docs/ci.md](../ci.md)).
- **IMP-003**: Ao adicionar `rag/`, criar seu próprio `Dockerfile`, manifests de dependência, suíte de testes e target correspondente no Bake/Compose mantendo os jobs do CI desacoplados.
- **IMP-004**: Critério de sucesso — `docker buildx bake -f compose.ci.yaml --load backend frontend` + `compose.ci.yaml up --wait` sobem todos os serviços saudáveis com migrações aplicadas e passam em `backend.check_postgres` e na checagem HTTP do proxy Nginx.

## Referências

- **REF-001**: [ADR-0001 — Arquitetura Hexagonal](0001-arquitetura-hexagonal.md)
- **REF-002**: [ADR-0002 — Serviço de consulta documental (RAG)](0002-servico-rag.md)
- **REF-003**: [Procedimento de CI e stack descartável](../ci.md)
- **REF-004**: [Makefile](../../Makefile), [compose.yaml](../../compose.yaml) e [compose.ci.yaml](../../compose.ci.yaml)
