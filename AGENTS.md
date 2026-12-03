# Orientações para agentes

Este repositório contém um sistema de apoio ao atendimento de TB/ILTB destinado a farmacêuticos e pacientes reais. Validação de software não equivale a validação clínica ou autorização de uso assistencial.

Para alterar roteiro, contrato REST, persistência ou consulta documental no código atual, siga o [guia de arquitetura por tarefa](docs/arquitetura.md).
Para projetar novas doenças, versionar roteiros no PostgreSQL, compor regras clínicas (`Strategy`, `State`, `Composite`) ou evoluir o adaptador de persistência (Core/ORM, índices, triggers), siga o [ADR 0004](docs/adr/0004-roteiros-versionados-e-monolito-modular.md).

## Antes de editar e de fazer commit

1. Leia [docs/ci.md](docs/ci.md), especialmente **Procedimento de pré-commit**, antes de alterar código, dependências, testes, lint, cobertura ou CI, e antes de preparar um commit. Execute os checks indicados para os componentes afetados.
2. Confira `git status --short` e os diffs do worktree e do index. Preserve alterações de outros trabalhos; selecione explicitamente os arquivos ou hunks da tarefa.
3. Use as configurações versionadas como fonte de verdade: `pyproject.toml` para Python; scripts e configurações em `frontend/` para Node; `.github/workflows/ci.yml` para a execução remota. Consulte novamente esses arquivos quando divergirem da documentação.
4. Antes do commit, registre os comandos executados, resultados e checks não executados com o motivo. Separe evidência local da execução do GitHub e associe resultados ao estado efetivamente testado. Para mudanças apenas documentais, confira links e `git diff --check`; não repita suítes sem necessidade.

## Convenções de execução

- Backend: Python 3.12, dependências de desenvolvimento em `backend/requirements-dev.txt`, testes em `backend/tests/`; execute os comandos Python a partir da raiz para manter imports e descoberta de configurações.
- Frontend: Node 22 atualizado; testes junto do código em `frontend/src/`. No CI, os comandos `run` começam em `frontend/`; os parâmetros de actions continuam relativos ao workspace.
- Para alterações em Docker, migrações, API ou persistência, use a stack descartável de `compose.ci.yaml` e o procedimento de integração de `docs/ci.md`. O módulo `backend.check_postgres` grava registros e deve usar esse banco de testes.
- Mantenha as regras e os limites versionados ao corrigir falhas; alterações intencionais da política de qualidade precisam aparecer no escopo e na descrição da mudança.
