# Arquitetura do assistente farmacêutico

A primeira entrega cobre abertura e retomada do atendimento, dados mínimos, checklist e transcrição da prescrição em TB ativa e ILTB (US-002, US-005, US-003 e US-012). O navegador acessa o React e a API pela mesma origem. O Nginx encaminha `/api/` ao FastAPI, e este persiste o atendimento no PostgreSQL. O ator e a unidade ainda são identificadores fixos de demonstração. [Compose local](../compose.yaml) · [Proxy](../frontend/nginx.conf) · [Escopo e pendências](../README.md#entrega-e-limites)

## Caminho de uma gravação

1. O [cliente React](../frontend/src/types.ts) envia o comando. O [adaptador FastAPI](../backend/api.py) valida o formato estrutural e delega à fachada [Atendimento](../backend/application.py). O ponto de composição é `lifespan`, que injeta `PostgresRepository` e `CachedRoteiroCatalog(PostgresRoteiroCatalog)` em `Atendimento`. Os modelos de entrada e saída alimentam o contrato em `/api/openapi.json`.
2. Em [Atendimento.update](../backend/application.py), o caso de uso entrega à porta `Repository.change` uma função que carrega a versão do roteiro pela porta `RoteiroCatalog`, instancia o motor via `build_strategy` ([strategy.py](../backend/strategy.py)) e normaliza os dados no [domínio](../backend/domain.py). A estratégia valida a máquina de estados (`StepState`) e as opções do roteiro. Em um PATCH que inclui `etapa`, os demais campos enviados devem pertencer à etapa de origem.
3. O [adaptador PostgreSQL](../backend/repository.py) usa o esquema declarativo SQLAlchemy Core ([schema.py](../backend/schema.py)), bloqueia a linha do atendimento antes de aplicar a alteração e grava os dados e o evento na mesma transação. O detalhe devolvido ao cliente recompõe a revisão via árvore `Composite` ([rules.py](../backend/rules.py)), as limitações, as opções e as ações permitidas. Use o [DER](der-atendimento.md) para identificar os dados persistidos.

## Onde alterar e como verificar

| Tarefa | Caminho da mudança e critério de conclusão |
| --- | --- |
| Alterar opções de transcrição de TB/ILTB | Publique uma nova versão em `roteiro_versao` (com suas linhas em `roteiro_etapa`), mantendo `tb-v1` imutável para atendimentos anteriores; atualize também a fixture `default_tb_v1_spec` em [strategy.py](../backend/strategy.py) apenas se o cenário padrão de testes mudar. Confira `GET /api/roteiro?doenca=tb` e garanta que combinações incompatíveis sejam rejeitadas preservando o texto livre aceito pela API. |
| Acrescentar campo à prescrição | Para um campo registrado, acompanhe o modelo Pydantic, a normalização e os valores iniciais, a mesclagem no caso de uso, o [esquema SQLAlchemy Core](../backend/schema.py), a gravação **e a releitura** pelo repositório, o tipo TypeScript e o controle na [interface](../frontend/src/main.tsx). Atualize o [DER](der-atendimento.md) e crie uma [migração Alembic](../backend/migrations/versions/) compatível com registros anteriores. Verifique o valor depois de salvar, alterar outro campo e retomar. Para uma pendência calculada a partir de dados existentes, adicione uma folha `RegraClinica` em [rules.py](../backend/rules.py) e teste sua remoção após corrigir o dado de origem. |
| Introduzir outra doença | Cadastre a doença em `doenca` e publique sua versão em `roteiro_versao` + `roteiro_etapa` com `motor="declarativo-v1"` (coleta, opções, checklist e revisão documental sem novo código de motor) ou registre uma nova estratégia em `ENGINES` de [strategy.py](../backend/strategy.py) quando houver regras clínicas determinísticas próprias em [rules.py](../backend/rules.py). A API já aceita `doenca` em `GET /api/roteiro?doenca=...` e `POST /api/atendimentos` (default `"tb"`). Verifique abertura e retomada pelo novo roteiro e por um atendimento `tb-v1` já salvo. [ADR 0001](adr/0001-arquitetura-hexagonal.md) · [ADR 0004](adr/0004-roteiros-versionados-e-monolito-modular.md) |
| Alterar uma avaliação assistencial | Identifique a HU, seus critérios e os dados necessários nos [requisitos](../Requisitos_Chatbot_Tuberculose_v0.2_revisado.md). Registre a edição, o trecho e o estado de aprovação da [fonte técnica](../Documentos_Tecnicos/Tuberculose/) aplicável. Opções de transcrição vêm do feedback de interface. Uma regra decisória exige conteúdo aprovado e exemplos para entradas avaliáveis e dados ausentes. |
| Desenvolver consulta documental | O RAG é um serviço previsto para US-044 a US-046. A migração de pgvector prepara o banco. O Compose atual executa a aplicação assistencial sem agente ou endpoint de consulta. Para implementar esse serviço, siga o [ADR do RAG](adr/0002-servico-rag.md), que define os gatilhos autorizados, o escopo versionado da busca e a resposta diante de evidência insuficiente. |

## Atualização parcial e reenvio

O PATCH combina os campos recebidos de `documentos` e `prescricao` com o estado salvo. Quando `prescricao.medicamentos` é enviada, ela contém a lista completa na ordem desejada. Enviar apenas um item para editar uma lista maior substituiria os demais. A revisão é derivada a cada leitura.

Se uma resposta se perder, o cliente reutiliza a mesma `Idempotency-Key` enquanto método, caminho e corpo da gravação pendente forem os mesmos. No POST, a chave permite reencontrar o atendimento criado. No PATCH, o repositório reconhece a chave já registrada para aquele atendimento e devolve o estado atual sem reaplicar a alteração. Uma edição diferente recebe uma nova chave.

Confira os dois lados da operação: o [teste do cliente](../frontend/src/types.test.ts) exercita a reutilização da chave, e a [integração PostgreSQL](../backend/check_postgres.py) repete POST e PATCH, confere o registro e a contagem de eventos e verifica atualizações concorrentes em campos distintos. Execute essa integração na stack descartável indicada no [procedimento de CI](ci.md).

## Decisões e referências

- [Arquitetura hexagonal e padrões de projeto](fundamentacao-arquitetura-hexagonal.md)
- [Roteiros versionados no PostgreSQL e monólito modular hexagonal](adr/0004-roteiros-versionados-e-monolito-modular.md)
- [Monorepo e ambiente local originalmente proposto](adr/0003-monorepo-e-ambiente-local.md)
- [Glossário do domínio](../CONTEXT.md) e [ordem das entregas](planejamento/cronograma-semanal.md)
