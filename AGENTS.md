# Orientações para agentes

Sistema de apoio ao atendimento de TB/ILTB para farmacêuticos e pacientes reais. Validação de software nunca substitui validação clínica ou autorização assistencial.

## Ponteiros por tarefa

- **Contexto consolidado, invariantes de arquitetura, CSP e armadilhas conhecidas:** leia [docs/contexto-agentes.md](docs/contexto-agentes.md) ao iniciar uma nova sessão ou refatoração.
- **Roteiro, contrato REST, persistência, UI ou consulta documental:** leia [docs/arquitetura.md](docs/arquitetura.md).
- **Novas doenças, roteiros versionados, regras (`Strategy`, `State`, `Composite`) ou SQLAlchemy Core/triggers:** leia [docs/adr/0004-roteiros-versionados-e-monolito-modular.md](docs/adr/0004-roteiros-versionados-e-monolito-modular.md).
- **Autenticação (`AuthX`, CSRF `X-CSRF-TOKEN`, `Argon2id`, `TB_JWT_SECRET`), contas, CMED ou correções:** leia [docs/segunda-entrega.md](docs/segunda-entrega.md).
- **Qualidade, testes, cobertura, stack descartável `compose.ci.yaml` e pré-commit:** leia [docs/ci.md](docs/ci.md) antes de editar código, dependências, testes ou CI.

## Antes de editar e commitar

1. Inspecione `git status --short` e os diffs do worktree e do index. Preserve alterações de outros trabalhos; selecione explicitamente arquivos ou hunks da tarefa.
2. Consulte as configurações versionadas como fonte única de verdade (`pyproject.toml`, `frontend/package.json`, `frontend/vitest.config.ts`, `frontend/eslint.config.mjs`, `.github/workflows/ci.yml`).
3. Execute os checks de [docs/ci.md](docs/ci.md) para cada componente alterado, mantendo os limites de cobertura e lint versionados (mudanças intencionais de política devem constar no escopo e na descrição).
4. Para alterações em Docker, migrações, API ou persistência, valide na stack descartável de `compose.ci.yaml` com `python -m backend.check_postgres` e remova a stack ao final (`down --volumes --remove-orphans`).
5. Para mudanças exclusivamente documentais, verifique links e `git diff --check`.
6. Conclua apenas após registrar comandos executados, resultados, runtime utilizado e eventuais checks pendentes com motivo, separando evidência local de execução remota no GitHub.

## Convenções do projeto

- **Backend:** execute comandos Python a partir da raiz do repositório; dependências de desenvolvimento estão em `backend/requirements-dev.txt` e testes em `backend/tests/`.
- **Frontend:** arquitetura hexagonal em `frontend/src/` (`domain/`, `adapters/`, `presentation/`), componentes oficiais `shadcn/ui` (`base-nova` / `@base-ui/react` em `frontend/src/components/ui/`) com Tailwind CSS 4 (`frontend/src/style.css`), notificações via `react-toastify` (`frontend/src/adapters/notifications/toast.tsx`, compatível com CSP `default-src 'self'`), datas em `dd/mm/aaaa` e horários em 24h `HH:MM`.
- **Contas de desenvolvimento:** provisione exclusivamente via `.env` + `scripts/seed-dev-accounts.sh` (`make seed-dev`), mantendo credenciais fora do código Python e React.
