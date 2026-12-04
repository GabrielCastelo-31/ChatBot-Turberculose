# Integração contínua

O workflow [CI](../.github/workflows/ci.yml) executa em pull requests, pushes na `main` e acionamento manual no GitHub Actions. Não publica imagens nem executa deploy. Não exige credenciais de hospedagem ou acesso ao banco da aplicação.

| Check | Critério de aprovação |
| --- | --- |
| Backend | Ruff, Pytest com cobertura mínima de 85% e compatibilidade de dependências com `pip check`. |
| Frontend | ESLint, TypeScript, Vitest com os limites de cobertura atuais e `npm audit` sem vulnerabilidades altas/críticas. |
| Build and integration | Build das duas imagens, inicialização saudável, migrações Alembic, teste real API/PostgreSQL e requisições ao frontend e proxy. |

Backend e Frontend começam em paralelo e não dependem um do outro. Cada job instala suas dependências uma única vez e executa passos identificados como Lint, Tests e Quality. Uma falha interrompe os passos posteriores daquele componente, mas não cancela o outro job. Build and integration depende da aprovação de ambos. Relatórios ficam nos artefatos `test-reports-backend` e `test-reports-frontend` por sete dias, inclusive após falhas nos testes que produzam relatórios.

Backend e Frontend executam diretamente em runners `ubuntu-24.04`. `actions/setup-python` seleciona Python 3.14 e `actions/setup-node` seleciona Node 22. O job Frontend usa `defaults.run.working-directory: frontend`: todos os passos `run` desse job começam na pasta frontend. Essa configuração não altera os caminhos de `with` das actions, que continuam relativos ao workspace. As imagens da aplicação continuam sendo construídas pelos Dockerfiles no job Build and integration.

## Caches e build

As actions `setup-python` e `setup-node` gerenciam os caches de downloads pip e npm por meio de `cache: pip` e `cache: npm`. Os arquivos de invalidação são definidos explicitamente em `cache-dependency-path`: `backend/requirements*.txt` e `frontend/package-lock.json`. Isso mantém o cache associado aos manifests corretos do monorepo. As instalações executam mesmo com cache disponível; ambientes virtuais e `node_modules` não são armazenados por essas configurações. Os passos de cache manual, as variáveis de caminho e a preparação de diretórios foram removidos.

O frontend instala com `npm ci --prefer-offline --no-audit`; a auditoria é um passo explícito executado uma vez. O Dockerfile também desativa a auditoria automática durante o empacotamento.

Buildx/Bake usa `source: .` para ler o checkout local e `compose.ci.yaml`, constrói os dois targets e carrega as imagens no daemon do mesmo runner. O cache de camadas usa `type=gha`, `mode=max` e scopes separados `tb-ci-backend` e `tb-ci-frontend`. Erros ao exportar o cache não invalidam um build bem-sucedido. As tags locais explícitas `tb-ci-backend:local` e `tb-ci-frontend:local` são usadas pelo Compose com `--no-build`, sem publicar imagens ou transferi-las entre jobs. O banco permanece exclusivo do projeto Compose de cada execução.

## Reutilização e localização dos testes

Os testes unitários Python ficam em `backend/tests/`, descobertos pelo pytest a partir de `pyproject.toml`. Os testes de frontend ficam junto do código em `frontend/src/**/*.test.ts`, descobertos pelo Vitest. Execute ambos a partir da raiz com os comandos abaixo.

O workflow define o passo de checkout com `&checkout` e o reutiliza com `*checkout` nos demais jobs. A referência da action de upload também usa anchor/alias, mantendo seu SHA em um único ponto. As actions de setup gerenciam o cache de cada runtime; cada job conserva seus próprios nomes e caminhos de relatórios. Anchors reutilizam conteúdo dentro do mesmo YAML; para compartilhar jobs entre arquivos, o GitHub oferece reusable workflows com `workflow_call`. [Documentação oficial](https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations).

## Escopo da cobertura

A cobertura Python inclui linhas e ramos de `backend/domain.py`, `backend/application.py`, `backend/strategy.py`, `backend/rules.py`, `backend/diseases/tb.py`, `backend/access.py`, `backend/authx_adapter.py`, `backend/concomitants.py`, `backend/medicine_names.py`, `backend/cmed_curated.py` e `backend/cmed_parser.py` (mínimo de 85% em `pyproject.toml`). Os adaptadores PostgreSQL (`backend/repository.py`, `backend/access_repository.py`, `backend/cmed.py`, `backend/schema.py`) e a API (`backend/api.py`, `backend/access_api.py`) têm verificação de integração real em `backend/check_postgres.py`. O frontend exige 90% em linhas, ramos, funções e instruções de `src/types.ts` (cliente HTTP com CSRF e refresh transparente) e `src/navigation.ts` (navegação entre etapas e formatação legível de diffs/turnos). Esse limite é aplicado pelo Vitest no passo de testes do job Frontend.

Os testes verificam validação de entradas, transições e saltos do menu lateral, atualização parcial e trilha `antes → depois` em `PATCH` e correções confirmadas (US-004), bloqueio de troca de percurso após transcrição, diagnóstico e compatibilidade de esquema em TB/ILTB (US-006), parser CMED e normalização de radicais DCB/concomitantes (US-008), e ciclo de vida completo de contas profissionais, hash Argon2id, tokens JWT/CSRF AuthX, rotação de refresh com detecção de reuso, lockout, hierarquia de papéis, autoproteção e revogação (US-001/US-051). No frontend, verificam leituras, envio de `X-CSRF-TOKEN`, deduplicação de refresh em 401, erros, preservação e limpeza da chave de idempotência no logout, plano de navegação do menu lateral fixo e formatação legível de diffs. O teste PostgreSQL verifica migrações reversíveis, persistência, concorrência, idempotência, segurança HTTP/CSRF (403 sem `X-CSRF-TOKEN`, rotação e replay em `/api/auth/refresh`), busca CMED agrupada por produto e rollback de alterações inválidas.

## Executar localmente

Use Python 3.14 e Node 22 atualizado (mínimo 22.13 para as ferramentas de lint). Na raiz:

```sh
python3.14 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements-dev.txt
npm ci --prefix frontend --prefer-offline --no-audit

.venv/bin/python -m pytest --cov --cov-report=term-missing --cov-report=xml
.venv/bin/python -m ruff check backend
npm --prefix frontend run test:coverage
npm --prefix frontend run lint
npm --prefix frontend run typecheck
.venv/bin/python -m pip check
npm audit --prefix frontend --audit-level=high
npm --prefix frontend run build
```

Para build e integração, com Docker Compose instalado:

```sh
docker buildx bake -f compose.ci.yaml --load backend frontend
docker compose --env-file /dev/null -p tb-ci-local -f compose.ci.yaml up -d --no-build --wait --wait-timeout 120
docker compose --env-file /dev/null -p tb-ci-local -f compose.ci.yaml exec -T backend python -m backend.check_postgres
docker compose --env-file /dev/null -p tb-ci-local -f compose.ci.yaml down --volumes --remove-orphans
```

Execute o último comando mesmo se o teste falhar. Esse arquivo Compose é independente do ambiente de desenvolvimento: banco em memória temporária, credenciais exclusivas de teste, porta HTTP dinâmica e nenhum volume persistente compartilhado. O banco é apagado ao remover o contêiner. O workflow também verifica o frontend e o endpoint `/api/roteiro` pela porta dinâmica para testar o encaminhamento do Nginx.

## Procedimento de pré-commit

1. Inspecione `git status --short`, `git diff` e `git diff --cached`. Identifique os componentes afetados e mantenha alterações de outras tarefas fora do commit.
2. Confira `python3.14 --version`, `.venv/bin/python --version` e `node --version`. Um `.venv` já existente mantém a versão com que foi criado; o comando de criação não garante a migração de um ambiente antigo. Se houver divergência, prepare outro ambiente Python 3.14 e use seu interpretador nos comandos. Registre quando uma validação local usar runtime diferente do CI.
3. Instale as dependências pelos comandos acima. `make install` usa apenas os requisitos de execução Python e `npm install`: ele não prepara sozinho o conjunto de ferramentas de CI. `make setup` e os scripts `tests/browser.cjs`/`server.py` citados nas seções históricas do README não são o procedimento atual.
4. Execute os checks da tabela abaixo. Um comando com saída diferente de zero é falha; corrija a causa ou relate o impedimento. Preserve os limites de cobertura e as regras configuradas ao corrigir o código.
5. Revise o diff final, execute `git diff --check` e confira o index antes de criar o commit. Inclua apenas arquivos da tarefa, sem `.env`, caches, relatórios gerados ou dados de atendimento. Informe quais checks passaram e quais ficaram pendentes.

| Mudança | Verificação antes do commit |
| --- | --- |
| Código ou testes Python | Ruff, pytest com cobertura e `pip check`, usando os comandos da seção anterior. |
| Código ou testes frontend | ESLint, TypeScript, Vitest com cobertura e build do frontend. |
| Dependências Python | Instalação em ambiente Python 3.14 limpo, checks de backend e build/integração quando afetar a aplicação empacotada. |
| Dependências Node | Instalação com `npm ci`, checks de frontend, `npm audit --audit-level=high` e build. Inclua o lockfile atualizado quando o manifesto mudar. |
| API, repositório PostgreSQL ou migrações | Checks de backend e integração descartável; alterações de contrato também exigem os checks do frontend consumidor. |
| Dockerfiles, Nginx ou Compose de CI | Build com Bake e integração com `--no-build`, incluindo verificações HTTP e limpeza. |
| Workflow | Actionlint, revisão de `needs`, anchors, cache, diretórios e artefatos; execute os comandos ou builds cujo comportamento foi alterado. |
| Somente documentação | Links, consistência com as configurações e `git diff --check`. |

Para validar o YAML, use `actionlint .github/workflows/ci.yml` com actionlint instalado. Ele valida a sintaxe do workflow, mas não executa as actions nem comprova o funcionamento dos serviços de cache. Backend e Frontend devem permanecer independentes; Build and integration deve depender de ambos.

Para reproduzir a verificação HTTP depois de iniciar a stack, execute na raiz com Bash:

```sh
set -euo pipefail
address=$(docker compose --env-file /dev/null -p tb-ci-local -f compose.ci.yaml port frontend 8080)
curl --fail --silent --show-error "http://${address}/" > /dev/null
curl --fail --silent --show-error "http://${address}/api/roteiro" | python3.14 -c 'import json,sys; assert set(json.load(sys.stdin)["esquemas"]) == {"tb", "iltb"}'
```

Ao terminar, execute o comando `down` da seção anterior mesmo se a integração falhar. Use um nome de projeto Compose exclusivo se outra pessoa ou agente estiver validando em paralelo. Evite builds simultâneos que sobrescrevam as mesmas tags locais `tb-ci-backend:local` e `tb-ci-frontend:local`; essas tags são compartilhadas pelo daemon, independentemente do nome do projeto Compose.

## Fontes de configuração e armadilhas

| Fonte versionada | Como usar |
| --- | --- |
| `pyproject.toml` | Fonte das regras Ruff, ordenação de imports, descoberta pytest e cobertura Python. A ordenação isort está configurada sem linhas vazias entre grupos de imports; siga o resultado de `ruff check backend`. |
| `backend/requirements-dev.txt` | Inclui os requisitos da aplicação e as ferramentas de teste/lint. Use para reproduzir os checks Python. |
| `frontend/package.json` e `frontend/package-lock.json` | Scripts e dependências Node; `npm ci` exige concordância entre ambos. |
| `frontend/eslint.config.mjs` | ESLint e regras de hooks; o script trata avisos como falha. |
| `frontend/tsconfig.json` | TypeScript em modo estrito; `typecheck` verifica tipos sem emitir arquivos. |
| `frontend/vitest.config.ts` | Descoberta de testes e limites de cobertura do cliente HTTP. |
| `.github/workflows/ci.yml` | Runtimes, jobs, passos, permissões, caches e publicação dos relatórios. Nomes de passos não implementam regras: os comandos e as configurações das ferramentas fazem isso. |
| `compose.ci.yaml` | Stack isolada com dados de teste; independente do Compose da aplicação e do `.env` local. |

Uma suíte vazia, um build isolado ou cobertura de um subconjunto não comprovam toda a aplicação. Confira os arquivos medidos na seção **Escopo da cobertura**. `pip check` verifica compatibilidade, não vulnerabilidades. A auditoria npm consulta um serviço externo; registre indisponibilidade de rede como impedimento, sem anunciar aprovação.

As validações registradas abaixo são históricas. Mudanças posteriores no worktree, nos manifests ou nas configurações exigem os checks correspondentes; os números anteriores não comprovam o estado atual. Para afirmar CI remoto aprovado, confira a execução do GitHub no commit/ref relevante, incluindo os três jobs e os artefatos. Este documento não comprova que checks obrigatórios foram ativados nem que o cache remoto foi medido.

## Ativar os checks obrigatórios

Depois de enviar os arquivos ao GitHub e obter a primeira execução aprovada, configure a proteção/ruleset da `main` para exigir `Backend`, `Frontend` e `Build and integration`. Isso depende de permissões administrativas e dos recursos disponíveis no plano/visibilidade do repositório. A configuração local não ativa essa proteção automaticamente.

As actions estão fixadas por SHA verificado e usam runtime Node 24, com `contents: read`, timeout por job e cancelamento de execuções antigas da mesma referência. Esse runtime requer runner 2.327.1 ou posterior, atendido pelos runners GitHub-hosted `ubuntu-24.04` usados aqui. Dependências do frontend usam lockfile e as ferramentas Python de desenvolvimento têm versões fixadas; as dependências transitivas Python ainda não têm lockfile. A auditoria de vulnerabilidades desta primeira versão cobre o ecossistema npm; `pip check` verifica compatibilidade de dependências Python, não vulnerabilidades. A auditoria npm consulta avisos externos e pode passar a falhar com novos avisos ou indisponibilidade do serviço.

Referências oficiais: [setup-python](https://github.com/actions/setup-python), [setup-node](https://github.com/actions/setup-node), [diretório padrão dos comandos](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#defaultsrunworking-directory), [GitHub Actions para Python](https://docs.github.com/en/actions/tutorials/build-and-test-code/python), [Ruff](https://docs.astral.sh/ruff/configuration/), [ESLint](https://eslint.org/docs/latest/use/configure/configuration-files), [Vitest e cobertura](https://vitest.dev/guide/coverage.html), [Docker Compose up](https://docs.docker.com/reference/cli/docker/compose/up/).

## Medir a melhoria no GitHub

Após publicar a revisão, executar o workflow duas vezes na mesma referência, sem alterar os manifests. Registrar duração total, duração dos jobs, passos de instalação, acertos/restaurações dos caches e reutilização de camadas do Bake. A primeira execução só representa cache frio se a chave ainda não existir; a segunda permite avaliar o reaproveitamento. Os logs locais não substituem essa medição, e nenhum ganho percentual é presumido.

Referências de eficiência: [cache do GitHub](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching), [cache pip](https://pip.pypa.io/en/stable/topics/caching/), [configuração npm](https://docs.npmjs.com/cli/v11/using-npm/config/), [Bake com Compose](https://docs.docker.com/build/bake/compose-file/), [cache Docker no GitHub Actions](https://docs.docker.com/build/cache/backends/gha/).

## Validação local da revisão

Na revisão anterior de 03/12/2026, executada em imagens Python slim e Node slim: 47 testes Python e seis testes do cliente HTTP passaram; Ruff, ESLint, TypeScript, `pip check` e auditoria npm passaram. A cobertura medida permaneceu em 98,86% nos módulos Python selecionados e 100% no cliente HTTP.

Uma instalação Python em ambiente novo reutilizou os downloads do cache depois da instalação fria; o npm conseguiu reinstalar usando `--offline`. Bake reutilizou as camadas em um segundo build. A integração API/PostgreSQL e as verificações HTTP passaram com `--no-build`; as referências das imagens carregadas foram conferidas nos contêineres. A limpeza da stack temporária também foi verificada após uma falha simulada. Actionlint e a inspeção do grafo confirmaram os três jobs e suas dependências.

O serviço remoto de cache do GitHub e a comparação de duas execuções remotas ainda precisam ser validados após publicar esta revisão. Os testes locais demonstram o reaproveitamento dos downloads e das camadas, não a restauração/exportação pelos serviços do GitHub.

## Relação com o futuro CD

O build de imagens pode ser executado no CI ou na etapa de entrega; não é um requisito de sintaxe do GitHub nem precisa ser duplicado nas duas etapas. Neste projeto, o job final é mantido porque verifica empacotamento, migrações e integração com PostgreSQL, além dos testes unitários. No futuro CD, a proposta é publicar as imagens aprovadas em um registry e implantar pelos mesmos digests, evitando reconstruí-las depois da validação. Atualmente as imagens só são carregadas no Docker temporário do runner e não ficam disponíveis para outro job ou workflow depois que ele termina. [Testar antes de publicar](https://docs.docker.com/build/ci/github-actions/test-before-push/).

Na troca para as actions de setup, actionlint e a inspeção de diretórios/caches passaram. Os 47 testes Python foram repetidos fora de contêiner, em ambiente temporário Python 3.14; Ruff e `pip check` passaram. No frontend, ESLint, TypeScript e os seis testes passaram a partir da própria pasta frontend (Node 26 local; o CI continua configurado para Node 22). A execução remota das actions de setup e seus caches permanece pendente após publicação.
