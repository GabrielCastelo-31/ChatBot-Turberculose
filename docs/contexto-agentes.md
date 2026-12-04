# Contexto técnico para agentes (estado após refatoração da 2ª entrega)

Referência consolidada das decisões arquiteturais, invariantes, armadilhas e mapa do código após a série de commits `f7a4664..8b97eb8` na branch `feat/refactor-project`. Consulte as configurações versionadas (`pyproject.toml`, `frontend/package.json`, `frontend/components.json`, `.github/workflows/ci.yml`) para parâmetros exatos de ferramentas; este documento registra o **porquê** das escolhas e os **invariantes** que os arquivos de configuração não explicam sozinhos.

## 1. Arquitetura hexagonal e módulo vertical TB/ILTB

- **Estrutura de pastas hexagonal + FastAPI `APIRouter`:**
  - `backend/main.py` + `backend/dependencies.py` + `backend/routers/{auth,admin,atendimentos,catalogo}.py`: adaptadores de entrada HTTP com `APIRouter` e dependências tipadas `Annotated[..., Depends(...)]`.
  - `backend/cli/{manage_access,import_cmed}.py`: adaptadores de entrada CLI.
  - `backend/domain/` (`atendimento.py`, `strategy.py`, `rules.py`, `concomitants.py`, `medicine_names.py`, `access.py`, `diseases/tb.py`): núcleo puro sem FastAPI, SQLAlchemy, `pwdlib` ou `os.getenv`.
  - `backend/application/` (`ports.py`, `atendimento.py`, `access.py`): portas `ABC` explícitas (`Repository`, `RoteiroCatalog`, `CmedCatalog`, `AccessRepository`, `PasswordHasher`, `TokenProvider`) e casos de uso (`Atendimento`, `AccessService`, `CachedRoteiroCatalog`).
  - `backend/adapters/` (`auth/{authx,password}.py`, `catalog/cmed_{curated,parser,postgres}.py`, `persistence/{schema,atendimento_repository,access_repository}.py`): adaptadores de saída herdando explicitamente suas portas `ABC`.
- **Roteiros versionados no banco (`roteiro_versao` + `roteiro_etapa`):** `roteiro_etapa` é a fonte única de verdade das etapas (incluindo `campos jsonb` desde [0001_esquema_inicial.py](../backend/migrations/versions/0001_esquema_inicial.py)), protegida por `trg_roteiro_etapa_imutavel` em conjunto com `trg_roteiro_imutavel` em `roteiro_versao`, e vinculada por FK composta `fk_atendimento_roteiro_etapa (roteiro_versao_id, etapa)`. `tb-v1` permanece imutável para atendimentos legados e [0003_publica_tb_v2.py](../backend/migrations/versions/0003_publica_tb_v2.py) publica `tb-v2` com diagnóstico e concomitantes.
- **Payload enxuto por etapa:** `GET /api/roteiro` e `GET /api/roteiro/{codigo}` entregam os metadados estáticos do roteiro uma única vez (cacheados no frontend). `POST`/`GET`/`PATCH` em `/api/atendimentos` retornam apenas `etapa_atual`, `proxima_etapa`, `campos`, `acoes` (transições válidas a partir da etapa atual) e `opcoes` estritamente da etapa ativa conforme as respostas anteriores; correções de etapas anteriores consultam `GET /api/atendimentos/{id}/etapas/{etapa}` sob demanda.
- **Módulo vertical de doença ([backend/domain/diseases/tb.py](../backend/domain/diseases/tb.py)):** isola `TuberculosisStrategy`, `RegraDiagnosticoTB`, `normalize_tb_diagnosis` e `tb_diagnosis_review_profile`, registrado em `ENGINES["tb"]` em [backend/domain/strategy.py](../backend/domain/strategy.py). `Answers.diagnostico` no router aceita `dict[str, Any]` e delega validação estrutural à `Strategy`. Novas doenças declarativas usam `motor="declarativo-v1"`; doenças com regras determinísticas próprias ganham módulo em `backend/domain/diseases/<codigo>.py`.
- **Regras clínicas ([backend/domain/rules.py](../backend/domain/rules.py)):** árvore `Composite` recomputada a cada leitura; todos os achados carregam `spec.fonte_referencia` (zero strings hardcoded de requisito ou chaves mágicas no dicionário de estado).
- **Navegação de etapas e auditoria US-004 ([backend/domain/strategy.py](../backend/domain/strategy.py), [backend/domain/atendimento.py](../backend/domain/atendimento.py), [backend/adapters/persistence/atendimento_repository.py](../backend/adapters/persistence/atendimento_repository.py)):**
  - `PATCH /api/atendimentos/{id}` aceita avançar/saltar etapas (sempre restrito aos campos da etapa de origem) e registra diff estruturado (`compute_field_diff`) em `evento.alteracao` quando há mudança.
  - Voltar a etapas anteriores para editar respostas usa o fluxo confirmado `POST /api/atendimentos/{id}/correcoes` com proteção otimista por `revisao_registro` (`409` em conflito).
  - Histórico legível disponível de qualquer etapa em `GET /api/atendimentos/{id}/correcoes`.
- **Compatibilidade HTTP:** o contrato HTTP não mantém campos legados removidos na refatoração; apenas o valor padrão `doenca="tb"` em `GET /api/roteiro` e `POST /api/atendimentos` é mantido.

## 2. Autenticação (`AuthX` + `Argon2id` + CSRF + refresh rotation)

Arquivos: [backend/adapters/auth/authx.py](../backend/adapters/auth/authx.py), [backend/adapters/auth/password.py](../backend/adapters/auth/password.py), [backend/application/access.py](../backend/application/access.py), [backend/application/ports.py](../backend/application/ports.py), [backend/domain/access.py](../backend/domain/access.py), [backend/adapters/persistence/access_repository.py](../backend/adapters/persistence/access_repository.py), [backend/routers/auth.py](../backend/routers/auth.py), [backend/routers/admin.py](../backend/routers/admin.py), [backend/main.py](../backend/main.py), [frontend/src/adapters/http/client.ts](../frontend/src/adapters/http/client.ts).

- **Separação hexagonal:** `AccessService` depende apenas das portas `AccessRepository`, `PasswordHasher` (`Argon2PasswordHasher` via `pwdlib[argon2]`, com `BoundedSemaphore(4)` e `dummy_verify` contra timing attack) e `TokenProvider` (`AuthXTokenProvider`).
- **Hash fora de lock/transação:** `login()` lê a credencial sem lock, verifica `Argon2id` fora de transação PostgreSQL e só abre transação `FOR UPDATE` curta para registrar falha/lockout ou emitir sessão.
- **Zero sessão para contas não aprovadas:** contas `pendente`, `rejeitada` ou `revogada` retornam `403` sem gravar linha em `sessao_profissional` nem emitir cookies.
- **Cookies AuthX e paths intencionais:**
  - `tb_access`: `HttpOnly`, `SameSite=Strict`, `Path=/api`, TTL **15 min**.
  - `tb_refresh`: `HttpOnly`, `SameSite=Strict`, `Path=/api/auth`, TTL **8 h**.
  - `tb_csrf_access` e `tb_csrf_refresh`: **não-`HttpOnly` em `Path=/`** (necessário para o SPA em `/` ler via `document.cookie` e enviar no header `X-CSRF-TOKEN` em `POST`/`PATCH`/`PUT`/`DELETE`).
  - `Secure=not local_http` (`TB_HTTP_LOCAL=1` existe apenas para loopback local).
- **Rotação e detecção de reuso (`sessao_profissional`):** colunas `(id uuid PK, conta_id, refresh_jti, expira_em)`. `POST /api/auth/refresh` valida `tb_refresh` + `X-CSRF-TOKEN` (`tb_csrf_refresh`) e rotaciona `refresh_jti` sob `FOR UPDATE`. Replay de um `refresh_jti` já rotacionado apaga **todas** as sessões da `conta_id` e retorna `401`.
- **Segredo obrigatório:** `TB_JWT_SECRET` (mínimo 32 bytes) é validado no startup em `jwt_secret_from_env()`; a API falha imediatamente se ausente ou curto.
- **Cliente HTTP do frontend ([frontend/src/adapters/http/client.ts](../frontend/src/adapters/http/client.ts)):** envia `X-CSRF-TOKEN` automaticamente em mutações (usando `tb_csrf_refresh` para `auth/refresh` e `tb_csrf_access` nas demais) e faz refresh transparente deduplicado em `401` preservando `Idempotency-Key` e atualizando o header CSRF no retry.
- **Contas de desenvolvimento:** provisionadas exclusivamente fora do código Python/React via `.env` + [scripts/seed-dev-accounts.sh](../scripts/seed-dev-accounts.sh) (`make seed-dev`). No frontend, presets de dev são lidos apenas de `import.meta.env.VITE_DEV_*` quando `import.meta.env.DEV` é verdadeiro.

## 3. Catálogo de medicamentos 100% em PostgreSQL (base curada SADF + CMED)

Arquivos: [backend/adapters/catalog/cmed_curated.py](../backend/adapters/catalog/cmed_curated.py), [backend/adapters/catalog/cmed_parser.py](../backend/adapters/catalog/cmed_parser.py), [backend/adapters/catalog/cmed_postgres.py](../backend/adapters/catalog/cmed_postgres.py), [backend/domain/medicine_names.py](../backend/domain/medicine_names.py), [backend/domain/concomitants.py](../backend/domain/concomitants.py), [0002_catalogo_medicamentos.py](../backend/migrations/versions/0002_catalogo_medicamentos.py).

- **Regra rígida:** nenhum arquivo CSV ou JSON é lido em runtime pela API. Todos os dados vivem exclusivamente no PostgreSQL em **2 tabelas**:
  1. `catalogo_termo`: índice unificado de busca para `sigla`, `generico` e `comercial`, com `principio_ativo` limpo (sem sais/hidratações), `principio_busca` canônico e `origem` (`'curado'` vs `'cmed'`), indexado com `btree (text_pattern_ops)` e `GIN (gin_trgm_ops)`.
  2. `catalogo_apresentacao`: pares `(principio_busca, produto_busca, concentracao, unidade)` já deduplicados (eliminando repetição por tamanho de embalagem `X 14`/`X 30`/`X 60`).
- **Base curada sempre presente:** a migração `0002` já popula `catalogo_termo` com as marcas comerciais, genéricos e 39 siglas clínicas da curadoria farmacêutica do SADF (`origem='curado'`).
- **ETL CMED idempotente (`python -m backend.cli.import_cmed <csv>` / `make seed-cmed`):** importa `materiais_extras/TA_PRECO_MEDICAMENTO.csv` como fallback (`origem='cmed'`) usando `ON CONFLICT ... WHERE catalogo_termo.origem != 'curado'`, garantindo que a CMED **nunca sobrescreve** entradas curadas.
- **Busca e resolução (`GET /api/catalogo/cmed?q=...`, a partir de 2 caracteres):**
  - Prioriza `origem='curado'` → match exato → prefixo → trigram (`pg_trgm`, a partir de 3 caracteres) → `sigla`/`generico`/`comercial` → `comercializado DESC` → `hospitalar ASC`.
  - Retorna `{sugestoes, apresentacoes, resolvido}`: para genérico/sigla agrega concentrações e unidades de todas as marcas (`nivel='generico'`); para comercial filtra por marca (`nivel='comercial'`) com fallback no princípio ativo.
- **Concomitantes sem FK frágil:** `concomitante` não referencia `apresentacao_id`. Ao salvar, `Atendimento._enrich_concomitants` resolve `entrada_original` via porta `CmedCatalog.resolve_term` antes da persistência em `concomitante.registro`; `RegraConcomitantes` cruza prescrição e concomitantes preservando a origem `"prescrição"` nos alertas de duplicidade.

## 4. Interface (`shadcn/ui` `base-nova` + Tailwind CSS 4 + CSP estrita)

Arquivos: [frontend/components.json](../frontend/components.json), [frontend/src/style.css](../frontend/src/style.css), [frontend/src/components/ui/](../frontend/src/components/ui/), [frontend/src/domain/](../frontend/src/domain/), [frontend/src/adapters/](../frontend/src/adapters/), [frontend/src/presentation/](../frontend/src/presentation/), [frontend/nginx.conf](../frontend/nginx.conf).

- **Estrutura hexagonal no React (`frontend/src/`):**
  - `domain/` (`models.ts`, `navigation.ts`): tipos e regras puras sem React ou `fetch`.
  - `adapters/` (`http/client.ts`, `notifications/toast.tsx`): adaptadores de saída (REST/CSRF/refresh e `react-toastify`).
  - `presentation/` (`access/AccessGate.tsx`, `care/{App,StageSidebar,PrescriptionFields,ClinicalFields}.tsx`): adaptadores de entrada React sobre `components/ui/`.
  - `main.tsx`: composition root enxuto.
- **Stack UI:** `shadcn@4.24.0` no preset `base-nova` (**`@base-ui/react`** + `lucide-react` + Tailwind CSS 4.3.5). **0 wrappers em Radix UI** (`radix-ui` desinstalado; histórico por componente em [.migration/project.md](../.migration/project.md)).
- **Ergonomia, login e ícones descritivos:**
  - `Button`, `Input` e `NativeSelect` usam escala ampliada (`default: h-11` / 44px, `lg: h-12` / 48px, `sm: h-9` / 36px, `xs: h-8` / 32px) para alvos de toque confortáveis em balcão e celular.
  - A tela de login ([AccessGate.tsx](../frontend/src/presentation/access/AccessGate.tsx)) é centralizada em viewport completo (`min-h-screen`), coluna única (`440px` no login, `540px` no cadastro), com selo da marca, toggle acessível de senha (`Eye`/`EyeOff`) e botões em largura total.
  - Ícones `lucide-react` descrevem ações em todos os botões, etapas clínicas no menu lateral e cabeçalhos (`stageIconFor` em [StageSidebar.tsx](../frontend/src/presentation/care/StageSidebar.tsx)), campos do login e campos de alta semântica (`Search`, `Calendar`, `Clock`).
- **Restrição CSP `default-src 'self'` ([frontend/nginx.conf](../frontend/nginx.conf)):**
  - Fontes (`@fontsource-variable/geist`) e CSS de notificações (`react-toastify/dist/ReactToastify.css`) são empacotados localmente pelo Vite — evite CDNs externos e bibliotecas que injetem `<style>` ou atributos `style="..."` inline em runtime.
  - Por esse motivo, selects usam `NativeSelect` (HTML `<select>` estilizado com `ChevronDownIcon`) e notificações usam `react-toastify` em [toast.tsx](../frontend/src/adapters/notifications/toast.tsx).
- **Menu lateral fixo e navegação pura:** [StageSidebar.tsx](../frontend/src/presentation/care/StageSidebar.tsx) é sticky no desktop (`lg:`) e retrátil com `Esc` no mobile; toda decisão de navegação, detecção de alterações não salvas e formatação de tabela `Antes → Depois` fica isolada e testada em [navigation.ts](../frontend/src/domain/navigation.ts).
- **Formatos obrigatórios:** datas de emissão em `dd/mm/aaaa` (`maskBrDate` no frontend, `parse_br_date`/`format_br_date` no backend) e horários em 24h `HH:MM` (`maskTime24` no frontend, regex `^([01][0-9]|2[0-3]):[0-5][0-9]$` no backend e constraints `CHECK` no PostgreSQL).

## 5. Armadilhas e regras operacionais para futuros agentes

1. **Migrações Alembic reversíveis:** [backend/check_postgres.py](../backend/check_postgres.py) valida `base → 0001 → head (0003) → 0001 → head (0003)` com um atendimento legado em `tb-v1`. Toda nova migração precisa manter `downgrade()` funcional quando não houver dados novos incompatíveis e recusar perda de dados clínicos reais caso existam.
2. **Ruff isort:** configurado em `pyproject.toml` com **zero linhas vazias** entre grupos de imports. Rode `ruff check backend` sempre.
3. **Runtimes local vs. Docker vs. CI:** `backend/Dockerfile` usa `python:3.14-slim` e `frontend/Dockerfile` usa `node:22-alpine`; `.github/workflows/ci.yml` executa Python 3.14 e Node 22. Sempre registre qual runtime foi usado na validação local.
4. **Stack descartável de CI:** ao alterar Docker, migrações, API ou persistência, rode `docker buildx bake -f compose.ci.yaml --load backend frontend`, suba `compose.ci.yaml` com projeto dedicado, execute `python -m backend.check_postgres` (e `--cmed /tmp/cmed.csv` quando tocar no catálogo) e **sempre** execute `down --volumes --remove-orphans` ao finalizar.
5. **Escopo de cobertura:** `pyproject.toml` cobre 13 módulos Python (≥ 85% ramos, incluindo `application.access`, `application.atendimento`, `adapters.auth.{authx,password}`, `cmed_curated`, `cmed_parser` e `diseases.tb`); `frontend/vitest.config.ts` cobre `src/adapters/http/client.ts` e `src/domain/navigation.ts` (≥ 90% em todas as métricas).
6. **Limites clínicos pendentes (não inventar regras sem fonte aprovada):** validação clínica de esquema/dose (US-013/US-014), matriz de interações medicamentosas/alimentares (US-020/US-021), decisão de dispensação (US-034), consulta documental RAG (US-044–US-046, US-050), auditoria clínica completa (US-048) e painéis administrativos de acervo/roteiros (US-052/US-053).
