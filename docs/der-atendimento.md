# DER lógico da primeira entrega

Consulta no MER do autor corresponde a Atendimento na API. Paciente, farmacêutico e perfil permanecem conceituais nesta fatia. O contexto profissional ainda usa identificadores fixos e não está vinculado à autenticação individual.

```mermaid
erDiagram
    DOENCA ||--|{ ROTEIRO_VERSAO : possui
    ROTEIRO_VERSAO ||--|{ ROTEIRO_ETAPA : define
    ROTEIRO_VERSAO ||--o{ ATENDIMENTO : orienta
    ATENDIMENTO ||--|{ CHECKLIST : possui
    ATENDIMENTO ||--o| PRESCRICAO : registra
    PRESCRICAO ||--o{ MEDICAMENTO : contem
    ATENDIMENTO ||--|{ EVENTO : gera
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
        string tipo
        string situacao
        string esquema
        string etapa
        int idade
        float peso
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
    EVENTO {
        bigint id PK
        bigint atendimento_id FK
        string evento
        uuid requisicao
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
| Evento | Uma linha na criação e a cada PATCH aceito. ID sequencial, instante com fuso, tipo de evento e contexto profissional com identificadores fixos, ainda sem vínculo autenticado. Transação compartilhada com a mudança. A chave opcional `requisicao` (`uuid`) é única por atendimento e garante idempotência de reenvios após falha de comunicação. |

## Origem dos medicamentos: prescrição da doença vs. uso contínuo

1. **Fase de prescrição da doença (US-012):** cada doença possui uma lista curada fixa de medicamentos e concentrações (armazenada em `roteiro_versao.definicao`), usada para sugerir e validar a transcrição na tabela de itens da prescrição (`medicamento`).
2. **Fase de medicamentos de uso contínuo / concomitantes (US-008):** os medicamentos de uso regular do paciente serão cadastrados no PostgreSQL a partir da base CMED/Anvisa ([TA_PRECO_MEDICAMENTO.csv](../materiais_extras/TA_PRECO_MEDICAMENTO.csv)), compondo a tabela/catálogo de medicamentos do banco (conforme [Orientações para Script Autocomplete Medicamentos-Completo.md](../materiais_extras/Orientações%20para%20Script%20Autocomplete%20Medicamentos-Completo.md)) para autocomplete, normalização por princípio ativo (DCB) e verificação de interações medicamentosas (US-020). Ao implementar a US-008, a tabela de catálogo CMED coexistirá separadamente dos itens transcritos da prescrição.

## Percurso de verificação anterior à migração

Ao abrir TB ativa, o peso desconhecido fica NULL e os três itens começam não informados. Marcar foto ausente altera somente aquela linha. Transcrever dois itens cria uma prescrição e as posições 1 e 2. Um item com 08:00/09:00 e outro com 12:00/12:00 produz uma divergência. Ao retomar, o `codigo_publico` (UUID) localiza a etapa, os três documentos e a prescrição. A leitura ordena os itens por posição e recalcula a revisão. Corrigir 09:00 para 08:00 remove a divergência na próxima leitura.
