# Assistente TB e ILTB — primeira entrega

Sistema de apoio ao atendimento farmacêutico de TB e ILTB, destinado ao uso por **farmacêuticos com pacientes reais**. A segunda entrega implementa acesso individual por perfil e unidade, diagnóstico, concomitantes e correções auditadas. A liberação depende da configuração institucional de privacidade e armazenamento e da homologação clínica. A revisão clínica e a decisão de dispensação cabem ao farmacêutico.

## Fluxo visual da aplicação

```mermaid
flowchart TB
    subgraph FRONT["Frontend (frontend/)"]
        UI["src/components/ui/ (shadcn base-nova)\nsrc/access.tsx + src/sidebar.tsx + src/main.tsx\nsrc/clinical-fields.tsx + src/fields.tsx + src/toast.tsx"] --> NAV["src/navigation.ts + src/types.ts"] --> NGINX["nginx.conf (/api/)"]
    end

    subgraph HTTP["Entrada HTTP / CLI (backend/)"]
        API["main.py + dependencies.py\nrouters/{auth,admin,atendimentos,catalogo}.py\ncli/{manage_access,import_cmed}.py"]
    end

    subgraph CORE["Núcleo Hexagonal (backend/)"]
        APP["application/atendimento.py\nAtendimento (Facade) + Portas"]
        ACC["domain/access.py\nAccessService (Domínio)"]
        STRAT["domain/strategy.py + domain/diseases/tb.py\nStrategy, State, Factory e Módulo TB"]
        DOM["domain/{atendimento,concomitants,medicine_names}.py"]
        RULES["domain/rules.py\nComposite de regras"]
        APP --> STRAT
        APP --> DOM
        STRAT --> RULES
    end

    subgraph PERSIST["Adaptadores de Saída (backend/adapters/)"]
        AUTHX["auth/authx.py (AuthX JWT/CSRF)"]
        REPO["persistence/{atendimento,access}_repository.py\ncatalog/cmed_{curated,parser,postgres}.py"] --> SCHEMA["persistence/schema.py (SQLAlchemy Core)"]
        MIG["migrations/ (Alembic)"] --> PG[("PostgreSQL + pg_trgm + pgvector")]
        REPO --> PG
    end

    NGINX --> API
    API --> APP
    API --> ACC
    APP -.-> REPO
    ACC -.-> REPO
    ACC -.-> AUTHX
```

Detalhes do fluxo de gravação, do modelo de dados e das decisões arquiteturais estão em [docs/arquitetura.md](docs/arquitetura.md), [docs/der-atendimento.md](docs/der-atendimento.md) e [docs/adr/0004-roteiros-versionados-e-monolito-modular.md](docs/adr/0004-roteiros-versionados-e-monolito-modular.md).

[Configuração e operação da segunda entrega](docs/segunda-entrega.md).

## Integração contínua

O [workflow CI](.github/workflows/ci.yml) valida pull requests e a `main` com os jobs **Backend e Frontend em paralelo**, seguidos por **Build and integration**. Tests, Lint e Quality aparecem como passos de cada componente; caches de dependências e de camadas Docker reaproveitam downloads e etapas do build. Inclui Pytest, Vitest, Ruff, ESLint, cobertura, TypeScript, auditoria npm e build das duas imagens com integração em PostgreSQL descartável. Consulte [os comandos locais, limites da cobertura e configuração dos checks obrigatórios](docs/ci.md).

## Executar a aplicação local

Com Python, Node, npm, Make e Docker Compose disponíveis, execute na raiz:

```sh
make dev
```

O alvo prepara o ambiente local e aguarda a saúde dos serviços. Alterações nos arquivos do frontend são atualizadas automaticamente no navegador; mudanças nas dependências exigem reconstruir a imagem com `make build`. O backend aplica as migrações Alembic ao iniciar. O endereço usa a porta `FRONTEND_PORT` do ambiente local. Com o valor de [.env.example](.env.example), abra [a aplicação](http://127.0.0.1:8765) ou o [contrato OpenAPI](http://127.0.0.1:8765/api/openapi.json). Consulte os [alvos disponíveis](Makefile). Para o fluxo de contas, use uma unidade provisionada e a configuração do [guia da segunda entrega](docs/segunda-entrega.md).

Para verificar a retomada na stack descartável, abra um atendimento de teste, deixe o peso em branco, marque um documento ausente e transcreva dois medicamentos com horários distintos. Confira as pendências, anote o ID e reinicie os serviços do mesmo projeto Compose de teste. Após os serviços voltarem, use **Retomar** e confira a etapa e a ordem dos medicamentos. O ambiente de desenvolvimento local usa um volume persistente. A stack de CI descarta os dados quando removida.

Para desenvolver uma história, consulte o [guia de arquitetura por tarefa](docs/arquitetura.md). Para reproduzir os testes de regressão e integração no banco descartável, siga o [procedimento de CI](docs/ci.md).

## Entrega e limites

| História | Implementação | Pendente para aceite integral |
| --- | --- | --- |
| US-001 e US-051 | Conta individual, sessão revogável, autorização por papel e unidade e histórico administrativo | Política institucional e aceite no ambiente assistencial (RT-01 a RT-03) |
| US-004 | Correção confirmada, proteção contra sobrescrita concorrente, recálculo e histórico com autoria | Auditoria clínica completa (US-048) |
| US-006 | Forma, localização, gravidade, sensibilidade e fase, com revisão condicionada ao registro | Validação da adequação do esquema (US-013) |
| US-008 | Catálogo CMED, texto original, aprazamento informado e sinalização de possível repetição | Matriz de interações aprovada (US-020 e US-021) |
| US-002 | Seleção de TB ativa/ILTB e situação do tratamento; criação e retomada na etapa salva, inclusive após reinício | Auditoria completa (US-048) e integração com as avaliações clínicas subsequentes |
| US-005 | Idade em anos e peso em kg opcionais, com validação de limites plausíveis; ID técnico gerado automaticamente para retomar o atendimento | Vínculo por identificador interno adiado por solicitação do usuário; regras de dose aprovadas (US-014) e política institucional de identificação |
| US-003 | Presente, ausente, incompleto ou não informado para três documentos, com pendências sem bloquear a revisão | Confirmação do fluxo com farmacêuticos e integração com decisão de dispensação (US-034) |
| US-012 | Transcrição estruturada, campos faltantes, comparação de horários e registro manual da validade | Regra institucional de validade aprovada; comparação clínica de esquema/dose/interações (US-013, US-014, US-020, US-045/046) |

O estado `concluido` indica a **situação informada do tratamento** (US-002); não encerra o atendimento nem comprova cura. O sistema não calcula dose, não aprova prescrição e não autoriza dispensação. Campos faltantes produzem pendências ou limitações; não produzem conclusão de segurança. O intervalo de idade 0–120 anos e o de peso 0,5–500 kg são limites operacionais provisórios para rejeitar erros de digitação, não regras clínicas de dose. Pendências são derivadas novamente a cada leitura, de modo que uma correção não preserve alerta obsoleto. As ações novas identificam a conta e a unidade autenticadas. Correções registram os campos alterados. A auditoria clínica completa segue na US-048.

## Fontes consultadas

- `Requisitos_Chatbot_Tuberculose_v0.2_revisado.md`, versão 0.2 de 09/11/2026: RT-01 a RT-03 e US-002, US-003, US-005, US-012.
- [Cronograma](docs/planejamento/cronograma-semanal.md), semana 1, prazo 20/11/2026.
- [Etapas para o Assistente de Dispensação, versão Markdown](<Documentos_Tecnicos/Tuberculose/Etapas para o Assistente de Dispensação- atualizando.md>), trecho de boas-vindas, documentação e análise técnica da prescrição; documento em atualização.
- `Documentos_Tecnicos/Tuberculose/PROTOCOLO_CUIDADO_FARMACEUTICO_TB_ILTB_REVISADO.pdf`, seção 8.4.2, arquivo local com metadados de 23/09/2026. A seção remete os prazos de prescrição dos programas TB/ILTB às diretrizes específicas; por isso o protótipo pede a revisão profissional da validade e não infere um prazo único.

As opções de transcrição de esquema, nome, forma e concentração seguem o feedback de 23/11/2026 em `.feedbacks/Testes 01 - 23_11_2026.pdf`. O JavaScript do site publicado no Figma ainda apresentava uma lista de fases diferente. Nesta fatia prevalece a correção solicitada pelo farmacêutico. Após haver transcrição, a mudança entre TB ativa e ILTB fica bloqueada até a definição da política clínica.

## Verificação da primeira entrega em 26/11/2026

| Comando ou cenário executado | Resultado observado |
| --- | --- |
| `make setup` | Três serviços saudáveis. Migrações aplicadas, volume persistente e extensão vector 0.8.7 disponível no PostgreSQL. |
| `python3 -m unittest discover -s tests -v` | 19 testes passaram, incluindo os nove cenários do protótipo, os mesmos nove na nova aplicação e um cenário de transições e prescrição com dois itens. |
| `npm --prefix frontend run build` | Verificação de tipos e compilação de produção concluídas. |
| `docker compose exec -T backend python -m backend.check_postgres` | Criação, lista mínima, atualização concorrente de dois campos do checklist e leitura pela API. Reenvios de criação e de alteração preservaram o registro e a contagem de eventos. Um PATCH com peso inválido preservou dados e auditoria. |
| `node tests/browser.cjs` com Chromium e Playwright | TB ativa e ILTB em 1280 e 390 px. Verificados abertura pelo teclado, foco a cada etapa, rótulos, opções por percurso, dois medicamentos, documento ausente, retomada e largura da página. Após descartar uma resposta de gravação, a interface preservou a idade digitada e permitiu repetir a operação. |
| `docker compose restart`, repetição de `make setup` e **Retomar** no navegador | Um registro de TB ativa voltou na revisão, com os dois medicamentos na mesma ordem. A comparação de todo o detalhe JSON antes e depois do reinício foi idêntica. |

Os comandos da tabela registram a execução de 26/11/2026. Os procedimentos aplicáveis ao checkout atual estão em [Integração contínua](docs/ci.md).

## Verificação da versão anterior

Em 16/11/2026, os testes `unittest` cobriram criação, dados ausentes, documentos incompletos, divergência de horário, correção de pendência, validade manual, entradas inválidas e separação entre situação do tratamento e decisão de dispensação. O fluxo foi percorrido em navegador real com registros de teste: criar, salvar, revisar e retomar; erro de API; navegação básica por teclado; e tela de 390 px sem rolagem horizontal. O cenário sem documentos, idade, peso ou medicamento prosseguiu e exibiu as limitações uma única vez. Capturas em `output/playwright/desktop.png` e `output/playwright/mobile.png` foram inspecionadas. Isso comprova o comportamento demonstrado, não validação clínica ou segurança para produção.

A revisão posterior de requisitos, WCAG 2.0, segurança/LGPD e heurísticas de Nielsen está em [`docs/revisao-acessibilidade-seguranca-ux.md`](docs/revisao-acessibilidade-seguranca-ux.md). Ela registra as correções aplicadas, capturas do fluxo e as pendências que bloqueiam qualquer uso com dados reais.

## Referências da interface em conversa

- [GOV.UK — Question pages](https://design-system.service.gov.uk/patterns/question-pages/): perguntas focadas, indicação de campos opcionais e possibilidade de voltar.
- [Microsoft — Bot user experience](https://learn.microsoft.com/en-us/azure/bot-service/bot-service-design-user-experience?view=azure-bot-service-4.0): controles guiados quando são mais claros que entrada livre.
- [W3C — Exemplo de `role="log"` em chat](https://www.w3.org/WAI/WCAG22/working-examples/aria-role-log/chatlog.html) e [WCAG 2.0](https://www.w3.org/TR/WCAG20/): mensagens anunciáveis, rótulos, teclado, foco e erros em texto.
- [NHS — Check answers](https://service-manual.nhs.uk/design-system/patterns/check-answers/): revisão dos dados e edição antes de finalizar.
