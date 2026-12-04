# DER lógico do atendimento

Consulta no MER do autor corresponde a Atendimento na API. A segunda entrega incorpora contas profissionais, unidades, sessões revogáveis, catálogo CMED compartilhado, diagnóstico estruturado, concomitantes e histórico de correções auditado.

```mermaid
erDiagram
    UNIDADE ||--o{ CONTA_PROFISSIONAL : vincula
    UNIDADE ||--o{ ATENDIMENTO : escopa
    CONTA_PROFISSIONAL ||--o{ SESSAO_PROFISSIONAL : abre
    CONTA_PROFISSIONAL ||--o{ EVENTO_CONTA : audita
    DOENCA ||--|{ ROTEIRO_VERSAO : possui
    ROTEIRO_VERSAO ||--|{ ROTEIRO_ETAPA : define
    ROTEIRO_VERSAO ||--o{ ATENDIMENTO : orienta
    ATENDIMENTO ||--|{ CHECKLIST : possui
    ATENDIMENTO ||--o| PRESCRICAO : registra
    PRESCRICAO ||--o{ MEDICAMENTO : contem
    ATENDIMENTO ||--o{ CONCOMITANTE : usa
    ATENDIMENTO ||--|{ EVENTO : gera
    CMED_PRODUTO ||--|{ CMED_PRODUTO_SUBSTANCIA : contem
    CMED_SUBSTANCIA ||--o{ CMED_PRODUTO_SUBSTANCIA : compoe
    CMED_PRODUTO ||--|{ CMED_APRESENTACAO : agrupa
    CMED_APRESENTACAO ||--o{ CONCOMITANTE : referencia
    UNIDADE {
        string codigo PK
        string nome
    }
    CONTA_PROFISSIONAL {
        uuid id PK
        string login UK
        string unidade_id FK
        string papel
        string estado
        string politica_lida
    }
    SESSAO_PROFISSIONAL {
        uuid id PK
        uuid conta_id FK
        string refresh_jti
        timestamp expira_em
    }
    EVENTO_CONTA {
        bigint id PK
        uuid conta_id FK
        uuid autor_id FK
        string unidade_id FK
        string acao
        jsonb alteracao
        timestamp em
    }
    DOENCA {
        bigint id PK
        string codigo UK
        string nome
        bool ativa
    }
    ROTEIRO_VERSAO {
        bigint id PK
        string codigo UK
        bigint doenca_id FK
        int versao
        string motor
        string status
        timestamp vigente_desde
        string publicado_por
        string fonte_referencia
        jsonb definicao
        timestamp criado_em
    }
    ROTEIRO_ETAPA {
        bigint id PK
        bigint roteiro_versao_id FK
        string codigo
        string rotulo
        string descricao
        int ordem
        bool permite_rag
    }
    ATENDIMENTO {
        bigint id PK
        uuid codigo_publico UK
        bigint roteiro_versao_id FK
        string unidade_id FK
        uuid criado_por FK
        int revisao_registro
        string tipo
        string situacao
        string esquema
        string etapa
        int idade
        float peso
        jsonb diagnostico
        string estado_concomitantes
        timestamp criado_em
    }
    CHECKLIST {
        bigint atendimento_id PK,FK
        string tipo PK
        string estado
    }
    PRESCRICAO {
        bigint atendimento_id PK,FK
        string prescritor
        date emissao
        int vias
        string validade_profissional
    }
    MEDICAMENTO {
        bigint atendimento_id PK,FK
        int posicao PK
        string nome
        string forma
        string concentracao
        string dose
        string frequencia
        string duracao
        string horario_prescrito
        string horario_planejado
    }
    CONCOMITANTE {
        bigint atendimento_id PK,FK
        int posicao PK
        bigint apresentacao_id FK
        jsonb registro
    }
    CMED_SUBSTANCIA {
        string chave PK
        string nome
        string principio
    }
    CMED_PRODUTO {
        bigint id PK
        string chave UK
        string nome
        string tipo
        string texto_busca
    }
    CMED_PRODUTO_SUBSTANCIA {
        bigint produto_id PK,FK
        int ordem PK
        string substancia_chave FK
    }
    CMED_APRESENTACAO {
        bigint id PK
        bigint produto_id FK
        string chave UK
        string concentracao
        string forma
        string via
        bool comercializada
        bool hospitalar
        bool ativa
    }
    EVENTO {
        bigint id PK
        bigint atendimento_id FK
        string evento
        uuid requisicao
        uuid conta_id FK
        string unidade_id FK
        jsonb alteracao
        timestamp em
        string ator
        string unidade
    }
```

| Entidade | Conteúdo e restrições |
| --- | --- |
| Doença | PK numérica `id` (`bigint IDENTITY`). `codigo` único em formato slug (`^[a-z0-9]+(?:-[a-z0-9]+)*$`), gerado automaticamente a partir do `nome` na tela administrativa (US-053) e editável na criação. Seed inicial: `tb` (`Tuberculose e ILTB`). |
| Roteiro (versão) | PK numérica `id` (`bigint IDENTITY`), `codigo` legível único (ex.: `tb-v1`), `doenca_id` FK e `versao` sequencial por doença (`UNIQUE (doenca_id, versao)`). `motor` seleciona a `Strategy` Python (`declarativo-v1` ou `tb`), `status` (`rascunho`/`publicado`/`arquivado`) com índice parcial único garantindo uma única versão `publicado` por doença, e `definicao` (`jsonb`) com o snapshot da versão. Trigger `trg_roteiro_imutavel` impede alterar `codigo`/`doenca_id`/`versao`/`motor`/`definicao` ou remover versões publicadas. |
| Etapa do roteiro | PK numérica `id` (`bigint IDENTITY`), `roteiro_versao_id` FK, `codigo` único por versão, `rotulo` curto, `descricao` orientadora da etapa, `ordem` única por versão e flag `permite_rag`. |
| Atendimento | PK interna numérica `id` (`bigint IDENTITY`) usada em todas as FKs filhas; `codigo_publico` (`uuid` único) exposto como identificador externo na API (evitando enumeração sequencial). FK única para `roteiro_versao(id)` (alinhada ao MER); `etapa`, percurso (`tipo`) e `esquema` são validados pela `Strategy`/`StepState` da versão vinculada. Situação `inicio`/`curso`/`concluido` obrigatória; idade (0–120) e peso em kg (0,5–500) admitem NULL. |
| Checklist | Itens definidos pelo roteiro na abertura (em `tb-v1`: `foto`, `sus`, `prescricao`). A chave composta `(atendimento_id, tipo)` impede repetição. O estado inicial `nao_informado` pode mudar para `presente`, `ausente` ou `incompleto`. |
| Prescrição | A chave compartilhada `atendimento_id` limita a uma por atendimento. Prescritor opcional, emissão e vias (0–3) anuláveis, validade `pendente`/`regular`/`irregular`. Uma linha representa a transcrição mesmo se o documento estiver ausente. |
| Medicamento (itens da prescrição) | Até 20 posições ordenadas (`posicao` 1–20) garantindo a ordem exata da transcrição. Campos textuais de até 120 caracteres higienizados por trigger `BEFORE INSERT OR UPDATE` (`trg_medicamento_btrim`, aplicando `btrim`). Horários vazios ou `HH:MM` validados por `CHECK` no PostgreSQL (`ck_medicamento_horario_prescrito` e `ck_medicamento_horario_planejado`). |
| Evento | Uma linha na criação e a cada PATCH aceito. ID sequencial, instante com fuso, tipo de evento e vínculos com conta e unidade para novas ações, inclusive correções e consultas. Eventos anteriores preservam o contexto legado. Transação compartilhada com a mudança. A chave opcional `requisicao` (`uuid`) é única por atendimento e conta e garante idempotência de reenvios após falha de comunicação. |

## Origem dos medicamentos

1. **Fase de prescrição da doença (US-012):** cada doença possui uma lista curada fixa de medicamentos e concentrações (armazenada em `roteiro_versao.definicao`), usada para sugerir e validar a transcrição na tabela de itens da prescrição (`medicamento`).
2. **Uso contínuo e concomitantes (US-008).** O [CSV CMED/Anvisa](../materiais_extras/TA_PRECO_MEDICAMENTO.csv) alimenta o catálogo compartilhado para autocomplete e identificação por princípio ativo. O vínculo opcional com uma apresentação convive com o texto original, inclusive para itens fora do catálogo. As interações automatizadas dependem da matriz aprovada na US-021.

## Percurso de verificação anterior à migração

Ao abrir TB ativa, o peso desconhecido fica NULL e os três itens começam não informados. Marcar foto ausente altera somente aquela linha. Transcrever dois itens cria uma prescrição e as posições 1 e 2. Um item com 08:00/09:00 e outro com 12:00/12:00 produz uma divergência. Ao retomar, o `codigo_publico` (UUID) localiza a etapa, os três documentos e a prescrição. A leitura ordena os itens por posição e recalcula a revisão. Corrigir 09:00 para 08:00 remove a divergência na próxima leitura.

## Entidades da segunda entrega

- `unidade`, `conta_profissional`, `sessao_profissional` e `evento_conta` registram o vínculo institucional, as credenciais protegidas (`Argon2id`), a sessão revogável (UUID `id` + `refresh_jti` ativo para rotação e detecção de reuso de refresh token) e as decisões administrativas. Atendimentos novos referenciam a unidade e a conta de abertura. A unidade de registros legados começa ausente até a atribuição auditada.
- `atendimento.diagnostico` guarda o diagnóstico informado e `revisao_registro` identifica o estado esperado para corrigir. `evento.alteracao` guarda as diferenças confirmadas. O histórico acompanha o escopo de acesso do atendimento.
- `cmed_substancia`, `cmed_produto`, `cmed_produto_substancia` e `cmed_apresentacao` formam o catálogo compartilhado. Cada `concomitante` pertence a um atendimento e pode referenciar uma apresentação. O registro preserva o texto original e a composição exibida na seleção.
