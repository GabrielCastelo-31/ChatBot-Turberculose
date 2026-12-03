# Assistente TB e ILTB — primeira entrega

Sistema de apoio ao atendimento farmacêutico de TB e ILTB, destinado ao uso por **farmacêuticos com pacientes reais**. A implementação atual ainda tem pendências de contas individuais, autorização por perfil, armazenamento institucional e homologação clínica. A revisão clínica e a decisão de dispensação cabem ao farmacêutico.

## Integração contínua

O [workflow CI](.github/workflows/ci.yml) valida pull requests e a `main` com os jobs **Backend e Frontend em paralelo**, seguidos por **Build and integration**. Tests, Lint e Quality aparecem como passos de cada componente; caches de dependências e de camadas Docker reaproveitam downloads e etapas do build. Inclui Pytest, Vitest, Ruff, ESLint, cobertura, TypeScript, auditoria npm e build das duas imagens com integração em PostgreSQL descartável. Consulte [os comandos locais, limites da cobertura e configuração dos checks obrigatórios](docs/ci.md). Os comandos de testes e `make setup` nas seções históricas abaixo descrevem a entrega anterior; a configuração atual de CI está em `docs/ci.md`.

## Executar a aplicação local

Com Docker Compose e Make instalados, execute na raiz:

```sh
make setup
```

Abra [a aplicação local](http://127.0.0.1:8765). O setup constrói a interface React e a API FastAPI, aguarda o PostgreSQL, aplica as migrações Alembic e verifica a saúde dos serviços. Para escolher outra porta, execute `FRONTEND_PORT=8876 make setup`. O volume nomeado `atendimentos` preserva os registros ao repetir o setup ou parar os contêineres com `docker compose stop`. A interface ainda usa identificadores fixos de ator e unidade, sem autenticação individual, e dispensa credenciais de IA.

Para demonstrar a entrega, abra um atendimento de TB ativa ou ILTB, deixe o peso em branco, marque um documento ausente e transcreva dois medicamentos com horários distintos. Na revisão, confira a pendência documental e a comparação de horários. Anote o ID exibido, execute `docker compose restart` seguido de `make setup` e use **Retomar** para reabrir o mesmo registro.

O [DER editável e o dicionário de dados](docs/der-atendimento.md) descrevem a correspondência Consulta/Atendimento. O domínio, a estratégia de roteiro, os casos de uso e o adaptador PostgreSQL estão em `backend/`. O [contrato OpenAPI da instância local](http://127.0.0.1:8765/api/openapi.json) descreve a API. O PATCH aceita alterações parciais. Em comandos de navegação, a estratégia valida a etapa de origem, os campos alterados e a etapa de destino. Os itens de uma prescrição são enviados como lista ordenada.

### Referência de regressão

Execute `python3 server.py --port 8766` para abrir o protótipo anterior em paralelo. As interfaces [por etapas](http://127.0.0.1:8766/) e [em conversa](http://127.0.0.1:8766/chat.html) usam a memória desse processo. O comando `python3 -m unittest discover -s tests -v` exercita esse protótipo e o domínio da nova entrega.

## Entrega e limites

| História | Fatia demonstrada | Pendente para aceite integral |
| --- | --- | --- |
| US-002 | Seleção de TB ativa/ILTB e situação do tratamento; criação e retomada na etapa salva, inclusive após reinício | Autenticação e identificação profissional reais (US-001); auditoria completa (US-048); roteiro clínico condicionado às fases futuras |
| US-005 | Idade em anos e peso em kg opcionais, com validação de limites plausíveis; ID técnico gerado automaticamente para retomar o atendimento | Vínculo por identificador interno adiado por solicitação do usuário; regras de dose aprovadas (US-014) e política institucional de identificação |
| US-003 | Presente, ausente, incompleto ou não informado para três documentos, com pendências sem bloquear a revisão | Confirmação do fluxo com farmacêuticos e integração com decisão de dispensação (US-034) |
| US-012 | Transcrição estruturada, campos faltantes, comparação de horários e registro manual da validade | Regra institucional de validade aprovada; comparação clínica de esquema/dose/interações (US-013, US-014, US-020, US-045/046) |

O estado `concluido` indica a **situação informada do tratamento** (US-002); não encerra o atendimento nem comprova cura. O sistema não calcula dose, não aprova prescrição e não autoriza dispensação. Campos faltantes produzem pendências ou limitações; não produzem conclusão de segurança. O intervalo de idade 0–120 anos e o de peso 0,5–500 kg são limites operacionais provisórios para rejeitar erros de digitação, não regras clínicas de dose. Pendências são derivadas novamente a cada leitura, de modo que uma correção não preserve alerta obsoleto. O registro mínimo de auditoria contém ID do atendimento, evento, horário, identificadores fixos de ator/unidade (ainda sem autenticação individual) e chave técnica de reenvio quando disponível; não é a trilha completa da US-048.

## Fontes consultadas

- `Requisitos_Chatbot_Tuberculose_v0.2_revisado.md`, versão 0.2 de 09/11/2026: RT-01 a RT-03 e US-002, US-003, US-005, US-012.
- `planejamento/cronograma-semanal.md`, semana 1, prazo 20/11/2026.
- `Materiais_Tecnicos_tuberculose/Etapas para o Assistente de Dispensação- atualizando.docx`, trecho de boas-vindas, documentação e análise técnica da prescrição; documento em atualização.
- `Materiais_Tecnicos_tuberculose/PROTOCOLO_CUIDADO_FARMACEUTICO_TB_ILTB_REVISADO.pdf`, seção 8.4.2, arquivo local com metadados de 23/09/2026. A seção remete os prazos de prescrição dos programas TB/ILTB às diretrizes específicas; por isso o protótipo pede a revisão profissional da validade e não infere um prazo único.

As opções de transcrição de esquema, nome, forma e concentração seguem o feedback de 23/11/2026 em `.feedbacks/Testes 01 - 23_11_2026.pdf`. O JavaScript do site publicado no Figma ainda apresentava uma lista de fases diferente. Nesta fatia prevalece a correção solicitada pelo farmacêutico. Após haver transcrição, a mudança entre TB ativa e ILTB fica bloqueada até a definição da política clínica. A interface ainda utiliza os mesmos identificadores fixos de ator e unidade para todas as alterações; o vínculo com a identidade profissional autenticada permanece pendente.

## Verificação da primeira entrega em 26/11/2026

| Comando ou cenário executado | Resultado observado |
| --- | --- |
| `make setup` | Três serviços saudáveis. Migrações aplicadas, volume persistente e extensão vector 0.8.7 disponível no PostgreSQL. |
| `python3 -m unittest discover -s tests -v` | 19 testes passaram, incluindo os nove cenários do protótipo, os mesmos nove na nova aplicação e um cenário de transições e prescrição com dois itens. |
| `npm --prefix frontend run build` | Verificação de tipos e compilação de produção concluídas. |
| `docker compose exec -T backend python -m backend.check_postgres` | Criação, lista mínima, atualização concorrente de dois campos do checklist e leitura pela API. Reenvios de criação e de alteração preservaram o registro e a contagem de eventos. Um PATCH com peso inválido preservou dados e auditoria. |
| `node tests/browser.cjs` com Chromium e Playwright | TB ativa e ILTB em 1280 e 390 px. Verificados abertura pelo teclado, foco a cada etapa, rótulos, opções por percurso, dois medicamentos, documento ausente, retomada e largura da página. Após descartar uma resposta de gravação, a interface preservou a idade digitada e permitiu repetir a operação. |
| `docker compose restart`, repetição de `make setup` e **Retomar** no navegador | Um registro de TB ativa voltou na revisão, com os dois medicamentos na mesma ordem. A comparação de todo o detalhe JSON antes e depois do reinício foi idêntica. |

O teste de navegador cria quatro atendimentos de teste e salva capturas em `output/playwright/primeira-entrega/`. Para reproduzir em uma máquina com Node.js e sem Playwright instalado, use um diretório temporário para as ferramentas:

```sh
TB_BROWSER_TOOLS=$(mktemp -d)
npm install --prefix "$TB_BROWSER_TOOLS" playwright
"$TB_BROWSER_TOOLS/node_modules/.bin/playwright" install chromium
NODE_PATH="$TB_BROWSER_TOOLS/node_modules" node tests/browser.cjs
```

## Verificação da versão anterior

Em 16/11/2026, os testes `unittest` cobriram criação, dados ausentes, documentos incompletos, divergência de horário, correção de pendência, validade manual, entradas inválidas e separação entre situação do tratamento e decisão de dispensação. O fluxo foi percorrido em navegador real com registros de teste: criar, salvar, revisar e retomar; erro de API; navegação básica por teclado; e tela de 390 px sem rolagem horizontal. O cenário sem documentos, idade, peso ou medicamento prosseguiu e exibiu as limitações uma única vez. Capturas em `output/playwright/desktop.png` e `output/playwright/mobile.png` foram inspecionadas. Isso comprova o comportamento demonstrado, não validação clínica ou segurança para produção.

A revisão posterior de requisitos, WCAG 2.0, segurança/LGPD e heurísticas de Nielsen está em [`docs/revisao-acessibilidade-seguranca-ux.md`](docs/revisao-acessibilidade-seguranca-ux.md). Ela registra as correções aplicadas, capturas do fluxo e as pendências que bloqueiam qualquer uso com dados reais.

## Referências da interface em conversa

- [GOV.UK — Question pages](https://design-system.service.gov.uk/patterns/question-pages/): perguntas focadas, indicação de campos opcionais e possibilidade de voltar.
- [Microsoft — Bot user experience](https://learn.microsoft.com/en-us/azure/bot-service/bot-service-design-user-experience?view=azure-bot-service-4.0): controles guiados quando são mais claros que entrada livre.
- [W3C — Exemplo de `role="log"` em chat](https://www.w3.org/WAI/WCAG22/working-examples/aria-role-log/chatlog.html) e [WCAG 2.0](https://www.w3.org/TR/WCAG20/): mensagens anunciáveis, rótulos, teclado, foco e erros em texto.
- [NHS — Check answers](https://service-manual.nhs.uk/design-system/patterns/check-answers/): revisão dos dados e edição antes de finalizar.
