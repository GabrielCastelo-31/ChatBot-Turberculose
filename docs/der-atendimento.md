# DER lógico da primeira entrega

Consulta no MER do autor corresponde a Atendimento na API. Paciente, farmacêutico e perfil permanecem conceituais nesta fatia. O contexto profissional ainda usa identificadores fixos e não está vinculado à autenticação individual.

```mermaid
erDiagram
    ROTEIRO ||--o{ ATENDIMENTO : orienta
    ATENDIMENTO ||--|{ CHECKLIST : possui
    ATENDIMENTO ||--o| PRESCRICAO : registra
    PRESCRICAO ||--o{ MEDICAMENTO : contem
    ATENDIMENTO ||--|{ EVENTO : gera
    ATENDIMENTO {
        string id PK
        string roteiro
        string tipo
        string situacao
        string esquema
        string etapa
        int idade
        float peso
        timestamp criado_em
    }
    CHECKLIST {
        string atendimento_id PK,FK
        string tipo PK
        string estado
    }
    PRESCRICAO {
        string atendimento_id PK,FK
        string prescritor
        date emissao
        int vias
        string validade_profissional
    }
    MEDICAMENTO {
        string atendimento_id PK,FK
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
        string atendimento_id FK
        string evento
        uuid requisicao
        timestamp em
        string ator
        string unidade
    }
```

| Entidade | Conteúdo e restrições |
| --- | --- |
| Roteiro | Estratégia em Python identificada por `tb-v1`. Cada atendimento referencia uma única versão. |
| Atendimento | ID técnico de 32 dígitos hexadecimais. Percurso tb/iltb, situação inicio/curso/concluido e etapa de retomada obrigatórios. Esquema opcional filtrado por percurso. Idade inteira (0–120) e peso em kg (0,5–500) admitem NULL. Criação com fuso horário. |
| Checklist | Exatamente três linhas na abertura (foto, sus, prescricao). A chave composta impede repetição. O estado inicial nao_informado pode mudar para presente, ausente ou incompleto. |
| Prescrição | A chave compartilhada limita a uma por atendimento. Prescritor opcional, emissão e vias (0–3) anuláveis, validade pendente/regular/irregular. Uma linha representa a transcrição mesmo se o documento estiver ausente. |
| Medicamento | Até 20 posições ordenadas a partir de 1. Campos textuais opcionais de até 120 caracteres. Horários vazios ou HH:MM, independentes. Texto vazio representa dado textual ainda não preenchido. |
| Evento | Uma linha na criação e a cada PATCH aceito. ID sequencial, instante com fuso, tipo de evento e contexto profissional com identificadores fixos, ainda sem vínculo autenticado. Transação compartilhada com a mudança. A chave opcional de requisição é única por atendimento e identifica reenvios após falha de comunicação. |

## Percurso de verificação anterior à migração

Ao abrir TB ativa, o peso desconhecido fica NULL e os três itens começam não informados. Marcar foto ausente altera somente aquela linha. Transcrever dois itens cria uma prescrição e as posições 1 e 2. Um item com 08:00/09:00 e outro com 12:00/12:00 produz uma divergência. Ao retomar, o ID técnico localiza a etapa, os três documentos e a prescrição. A leitura ordena os itens por posição e recalcula a revisão. Corrigir 09:00 para 08:00 remove a divergência na próxima leitura.
