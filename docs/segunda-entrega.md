# Segunda entrega TB/ILTB

A entrega incorpora acesso profissional, diagnóstico e fase, concomitantes e correções confirmadas. O farmacêutico continua responsável pela avaliação do esquema, pelas interações e pela decisão de dispensação. A matriz de interações segue as US-020 e US-021. O atendimento usa um UUID próprio até a definição do vínculo institucional com o paciente na US-005.

## Acesso e provisionamento

O aplicativo exige uma conta aprovada. Contas `pendente`, `rejeitada` ou `revogada` não recebem cookies nem sessão ativa no banco. Farmacêuticos e administradores locais podem acessar registros da própria unidade. O administrador local decide sobre contas de farmacêuticos dessa unidade. O administrador mestre gerencia contas e papéis por unidade, sem acesso assistencial. A autenticação usa `AuthX` com cookies `HttpOnly` e `SameSite=Strict` (`tb_access` de 15 minutos em `Path=/api` e `tb_refresh` de 8 horas em `Path=/api/auth`) e proteção CSRF nativa por double-submit cookie (`tb_csrf_access` e `tb_csrf_refresh` em `Path=/`, enviados no cabeçalho `X-CSRF-TOKEN` em mutações `POST`/`PATCH`/`PUT`/`DELETE`). A renovação ocorre via `POST /api/auth/refresh`, rotacionando o `refresh_jti` na tabela `sessao_profissional`; eventual replay de um refresh token já rotacionado revoga todas as sessões da conta. Toda mudança efetiva de estado ou papel revoga as sessões anteriores e registra autoria, alvo, unidade, momento e diferença. A verificação criptográfica `Argon2id` (`pwdlib[argon2]`) ocorre fora de transações/locks do PostgreSQL.

Execute os comandos a partir da raiz, com `DATABASE_URL` apontando para a instância autorizada da instituição e o Alembic em `head`. Em contêiner, execute-os no serviço backend e disponibilize temporariamente o CSV dentro dele. Cadastre a primeira unidade e a conta mestre antes de abrir solicitações profissionais. O comando de criação solicita uma senha individual no terminal.

```sh
python -m backend.cli.manage_access unidade CODIGO_DA_UNIDADE "Nome institucional da unidade"
python -m backend.cli.manage_access mestre LOGIN_MESTRE CODIGO_DA_UNIDADE
python -m backend.cli.import_cmed materiais_extras/TA_PRECO_MEDICAMENTO.csv
```

O código da unidade usa minúsculas, números e hífens. A conta mestre inicial confere o vínculo profissional conforme a política institucional, aprova as primeiras contas locais e atribui o papel de administrador. O profissional solicita cadastro pela interface e escolhe sua unidade. Aprovação, rejeição e revogação preservam a solicitação e seu histórico. Após aprovação ou alteração de papel, o profissional entra novamente.

Atribua um atendimento anterior a uma unidade apenas após confirmar a titularidade. O comando autentica o mestre, registra a atribuição e recusa transferências de registros já vinculados.

```sh
python -m backend.cli.manage_access vincular UUID_DO_ATENDIMENTO CODIGO_DA_UNIDADE LOGIN_MESTRE
```

Para desenvolvimento local, use `make seed-dev` (que executa [scripts/seed-dev-accounts.sh](../scripts/seed-dev-accounts.sh) lendo as variáveis `DEV_*` e `VITE_DEV_*` do `.env`, baseadas em [.env.example](../.env.example)), mantendo credenciais de teste fora do código Python e React.

## Roteiro, correções e CMED

A migração `0003` publica `tb-v2` (com opções, metadados e rótulos de diagnóstico e concomitantes em `definicao`, e etapas/campos em `roteiro_etapa`) para novas aberturas. A retomada usa a versão vinculada ao atendimento, inclusive em `tb-v1`. Atualizações usuais via `PATCH` são limitadas aos campos da etapa de origem, aceitam avançar para qualquer etapa futura pelo menu lateral fixo e registram o diff em `evento.alteracao` quando campos salvos mudam. Para voltar e corrigir respostas de etapas anteriores, o menu lateral aciona o fluxo confirmado `POST /api/atendimentos/{id}/correcoes` com `etapa`, `revisao_registro` e `respostas`. A revisão é recalculada após a correção e o histórico legível fica acessível de qualquer etapa via `GET /api/atendimentos/{id}/correcoes`. Conflitos de revisão devolvem HTTP `409`. A chave de idempotência está vinculada à conta e ao contexto da gravação e é limpa no logout.

O catálogo de medicamentos opera **100% em PostgreSQL** (zero leitura de CSV em runtime) com duas tabelas (`catalogo_termo` e `catalogo_apresentacao`): a migração `0002` popula automaticamente a base farmacêutica curada do SADF (`origem='curado'`, cobrindo siglas clínicas, nomes genéricos e marcas comerciais) via [adapters/catalog/cmed_curated.py](../backend/adapters/catalog/cmed_curated.py), e o importador ([adapters/catalog/cmed_parser.py](../backend/adapters/catalog/cmed_parser.py) e [adapters/catalog/cmed_postgres.py](../backend/adapters/catalog/cmed_postgres.py)) ingere o CSV da CMED de forma idempotente (`make seed-cmed` / `python -m backend.cli.import_cmed ...`) como fallback (`origem='cmed'`), sem sobrescrever a curadoria, deduplicando apresentações por `(concentracao, unidade posológica)` e logando abreviações não mapeadas. A busca `GET /api/catalogo/cmed?q=...` aceita a partir de 2 caracteres, busca por **sigla, genérico ou comercial** (com `pg_trgm` para tolerância a erros de digitação), prioriza a base curada e devolve concentrações/unidades agregadas por princípio ativo (para genérico/sigla) ou por produto (para marca comercial). O registro do concomitante salva o snapshot resolvido no banco sem FK frágil para a CMED.

O campo de frequência usa a taxonomia CMED (`1X_DIA`, `1X_JEJUM`, `1X_DEITAR`, `12_12H`, `2X_REFEICAO`, `8_8H`, `3X_REFEICAO`, `6_6H`, `SOS`, `CUSTOM_TEXT`), aceitando quantidade/unidade por tomada e interpretando localmente horários explícitos (ex.: `08:00 e 20:00`), intervalos fixos, rotina e ciclos semanais. A interface permite confirmar a redação relatada quando a interpretação é ambígua. As informações originais permanecem no registro. A identificação de possível repetição cruza princípios ativos da prescrição (curados ou em texto livre) e dos concomitantes (CMED ou manuais) preservando a origem original do conflito. Itens em texto livre sem vínculo no catálogo ficam assinalados para conferência.

## Liberação assistencial

A variável obrigatória `TB_JWT_SECRET` define a chave de assinatura HS256 dos tokens JWT (mínimo de 32 bytes; a API recusa iniciar sem um valor válido). Em desenvolvimento local, `.env.example` fornece um segredo exclusivo de dev; em implantação institucional, gere uma chave aleatória dedicada e mantenha-a fora do repositório.

A variável `TB_POLITICA_PRIVACIDADE` recebe JSON com `versao`, `aviso` e `canal`. Use a versão, o texto e o canal aprovados pela instituição. Cada mudança de versão exige nova ciência do profissional. Sem essa configuração, o serviço bloqueia novas solicitações e a abertura dos atendimentos. A ciência do aviso fica registrada no histórico da conta.

O Compose padrão expõe a interface em loopback. Na implantação institucional, forneça uma configuração Nginx própria baseada em [nginx.conf](../frontend/nginx.conf), com o domínio institucional no `server_name` e na checagem de host. Publique a interface e o prefixo `/api/` na mesma origem HTTPS. Preserve o `Host` externo e sobrescreva `X-Forwarded-Proto` no proxy confiável com o protocolo da conexão externa. Desabilite o registro dos corpos e das consultas da API nos proxies de ingresso. Defina `FORWARDED_ALLOW_IPS` no Uvicorn com os endereços dos proxies que podem enviar esse cabeçalho. Restrinja o acesso direto ao Uvicorn e ao PostgreSQL. `TB_HTTP_LOCAL=1` habilita HTTP exclusivamente para execução local em loopback. O serviço institucional deve manter essa opção desabilitada.

Antes da liberação, aplique a política aprovada de armazenamento, retenção e descarte ao atendimento, às correções, aos eventos e às cópias. Confirme criptografia em trânsito e em repouso, proteção de segredos, restauração de uma cópia, canal dos titulares e aceite clínico dos achados exibidos. O escopo de operação e aprovação está em [RT-01 a RT-03](../Requisitos_Chatbot_Tuberculose_v0.2_revisado.md#regras-transversais-da-revis%C3%A3o). Os downgrades das novas migrações recusam descarte de contas, auditoria e registros da segunda entrega. Para reversão após início da operação, use o plano de restauração da instituição.

## Validação em ambiente descartável

Use [o procedimento de CI](ci.md) e um projeto Compose vazio. O teste `backend.check_postgres` percorre downgrade e upgrade com um atendimento legado antes de criar contas e executar a API. Para verificar o CSV completo, copie o arquivo para o contêiner e execute a integração com o argumento `--cmed`.

```sh
docker compose --env-file /dev/null -p tb-ci-local -f compose.ci.yaml cp \
  materiais_extras/TA_PRECO_MEDICAMENTO.csv backend:/tmp/cmed.csv
docker compose --env-file /dev/null -p tb-ci-local -f compose.ci.yaml exec -T \
  backend python -m backend.check_postgres --cmed /tmp/cmed.csv
```
