---
title: "ADR-0002: Serviço de consulta documental (RAG) separado da API de atendimento"
status: "Accepted"
date: "2026-12-03"
authors: "Gabriel Castelo"
tags: ["architecture", "rag", "pgvector", "llm", "privacy"]
supersedes: ""
superseded_by: ""
---

# ADR-0002: Serviço de consulta documental (RAG) separado da API de atendimento

## Status

**Accepted** *(atualizado em 2026-12-03 para incorporar US-050 — revisão consultiva complementar de PRMs em paralelo e lições operacionais de RAG)*

## Contexto

O sistema precisa oferecer apoio documental baseado exclusivamente em fontes técnicas aprovadas e vigentes (US-044, US-045, US-046, US-050 e US-052), compartilhado entre múltiplas doenças (TB/ILTB, Hanseníase, HIV e outras futuras).

Cargas de trabalho de RAG e LLM possuem características operacionais distintas do backend assistencial determinístico: maior latência (segundos em vez de milissegundos), dependência de provedores externos de embeddings/geração, pipelines periódicos de ingestão/indexação e risco de indisponibilidade externa. Além disso, as regras transversais RT-01 e RT-03 impõem minimização rigorosa de dados pessoais e aprovação institucional antes de qualquer envio de contexto clínico a serviços externos de IA.

## Decisão

Manter o **serviço de RAG como um serviço interno separado** da API assistencial FastAPI, comunicando-se via REST/JSON (OpenAPI) e utilizando **PostgreSQL com a extensão `pgvector`** para armazenar trechos, vetores, metadados de edição e composição versionada do acervo:

1. **Duas entradas consultivas autorizadas pelo backend assistencial:**
   - **Consulta documental sob demanda (US-044):** acionada pelo farmacêutico em etapas autorizadas pelo roteiro (`permite_rag = true`). Recebe pergunta, doença/roteiro, etapa, versão do acervo vinculada na abertura do atendimento e, quando vinculada a um achado, `regra_id` e referência documental. Idade, peso, prescrição e exames ficam fora do contexto automático.
   - **Revisão consultiva complementar de PRMs em paralelo (US-050):** acionada na entrada da revisão da farmacoterapia, condicionada à aprovação institucional de RT-01 e RT-03. Recebe apenas contexto clínico estritamente desidentificado (esquema, fármacos concomitantes e marcadores clínicos mínimos, jamais identificadores pessoais). Os achados retornam com fonte canônica, são exibidos separadamente dos PRMs determinísticos, nunca bloqueiam a dispensação e não podem sobrescrever alterações concorrentes do atendimento.
2. **Escopo versionado e abstenção em código:** toda busca (inclusive eventual reformulação) restringe candidatos à doença do roteiro e às edições da versão do acervo vinculada na abertura do atendimento. Se nenhum trecho atingir o limiar de similaridade configurado, o serviço abstém-se em código sem chamar o LLM.
3. **Limite de recuperação e citações canônicas:** diante de evidência insuficiente na primeira busca, permite no máximo **uma** reformulação da pergunta dentro do mesmo escopo versionado; persistindo a insuficiência, informa a limitação e encerra. Todas as respostas citam fontes canônicas e versões (jamais nomes internos de arquivo `.md`/`.pdf`) e respeitam a precedência clínica definida (US-046).
4. **Portas independentes para modelos:** o serviço define duas portas separadas — uma para **embeddings** (registrando o modelo utilizado em cada índice para vetorização compatível) e outra para **geração de texto** — permitindo trocar o modelo gerador sem reindexar o acervo.

## Consequências

### Positivas

- **POS-001**: Ingestão, vetorização, calibração de limiares e provedores de LLM evoluem e escalam independentemente dos roteiros determinísticos do atendimento.
- **POS-002**: Indisponibilidade ou lentidão do LLM/RAG degrada apenas a camada consultiva sem interromper o atendimento farmacêutico nem corromper o estado transacional salvo.
- **POS-003**: Usar PostgreSQL com `pgvector` reduz a quantidade de bancos operados no ambiente e permite ativar versões publicadas do acervo em transações SQL junto aos seus metadados de governança.
- **POS-004**: O isolamento do contrato de API reforça em fronteira de rede a política de minimização de dados (RT-01/RT-03) e a separação entre evidência consultiva e regra decisória.

### Negativas

- **NEG-001**: Introduz um contrato HTTP adicional entre serviços, exigindo versionamento de API, timeouts, retry/circuit breaker e tratamento explícito de falhas na API assistencial.
- **NEG-002**: Exige controle de concorrência explícito na US-050 para que resultados assíncronos da revisão complementar de PRMs jamais sobrescrevam respostas mais recentes do farmacêutico.
- **NEG-003**: O `pgvector` acopla o dimensionamento de busca vetorial ao PostgreSQL até que o volume de acervos justifique um motor vetorial dedicado.

## Alternativas Consideradas

### Embutir o pipeline de RAG dentro da API assistencial FastAPI

- **ALT-001**: **Description**: Implementar ingestão, embeddings, busca vetorial e chamadas ao LLM diretamente em módulos internos do processo `backend/`.
- **ALT-002**: **Rejection Reason**: Mistura cargas síncronas críticas de atendimento com chamadas lentas e falíveis de LLM/ingestão, dificulta o reuso independente por múltiplas doenças e aumenta o risco de vazamento acidental de dados identificáveis do atendimento para prompts.

### Utilizar Qdrant como banco vetorial dedicado desde o protótipo

- **ALT-003**: **Description**: Operar um cluster Qdrant separado para armazenar e consultar os vetores do acervo técnico, mantendo apenas metadados ou sessões no PostgreSQL.
- **ALT-004**: **Rejection Reason**: Aumenta a complexidade operacional (mais um serviço e sincronização distribuída entre vetores e versões publicadas do acervo) sem ganho proporcional no volume atual; `pgvector` já resolve consulta relacional + vetorial em transação única.

### Permitir que o RAG consulte diretamente o acervo inteiro sem versão fixa por atendimento

- **ALT-005**: **Description**: Buscar sempre na coleção global mais recente de documentos técnicos, filtrando apenas por similaridade semântica.
- **ALT-006**: **Rejection Reason**: Viola US-045 e US-048 (perda de reprodutibilidade quando um atendimento é retomado após nova publicação) e gera contaminação cruzada entre doenças ou entre diretrizes internacionais e o PCDT vigente no SUS (US-046).

## Notas de Implementação

- **IMP-001**: A extensão `vector` já está preparada pela migração [0002_pgvector.py](../../backend/migrations/versions/0002_pgvector.py) e a autorização por etapa está modelada na coluna `roteiro_etapa.permite_rag` ([0004_roteiros_versionados.py](../../backend/migrations/versions/0004_roteiros_versionados.py)).
- **IMP-002**: Aplicar calibração explícita de embeddings (ex.: `taskType` assimétrico entre ingestão e consulta), limiar mínimo de similaridade verificável em código e controle de orçamento de raciocínio/latência no gerador para evitar timeouts.
- **IMP-003**: Na US-050, persistir ou exibir achados consultivos em estrutura separada dos dados do formulário (nunca substituindo o registro inteiro do atendimento), acompanhados de pós-filtros determinísticos quando necessário para impedir contradição com regras já validadas.
- **IMP-004**: Critério de sucesso — testes automatizados comprovam zero chamadas ao RAG em etapas com `permite_rag = false`, abstenção sem evidência acima do limiar, citações canônicas com versão e continuidade integral do atendimento quando o serviço `rag/` estiver fora do ar.

## Referências

- **REF-001**: [ADR-0001 — Arquitetura Hexagonal](0001-arquitetura-hexagonal.md)
- **REF-002**: [ADR-0003 — Monorepo e ambiente local com Docker Compose](0003-monorepo-e-ambiente-local.md)
- **REF-003**: [ADR-0004 — Roteiros versionados no PostgreSQL e monólito modular hexagonal](0004-roteiros-versionados-e-monolito-modular.md)
- **REF-004**: [Requisitos — RT-01, RT-03, US-044 a US-046, US-050 e US-052](../../Requisitos_Chatbot_Tuberculose_v0.2_revisado.md)
- **REF-005**: [Migração pgvector](../../backend/migrations/versions/0002_pgvector.py)
