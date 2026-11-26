# Fundamentação da arquitetura hexagonal

## O que o padrão resolve

Alistair Cockburn descreveu em 2005 um problema que se aplica ao assistente farmacêutico: quando regras de negócio se misturam ao código da tela ou ao acesso a dados, exercitar uma regra passa a exigir toda a infraestrutura. A arquitetura hexagonal delimita a aplicação por **portas**. Cada porta representa uma interação com propósito definido, como recuperar um atendimento salvo. Um **adaptador** traduz essa interação para uma tecnologia específica. O mesmo caso de uso pode ser chamado pela API em produção e diretamente por um teste. [Cockburn, *Hexagonal Architecture* (2005)](https://alistair.cockburn.us/hexagonal-architecture)

No material de *Hexagonal Architecture Explained*, Cockburn e Juan Manuel Garrido de Paz ilustram portas nomeadas por sua finalidade. Para este projeto, isso orienta a escolha de contratos que descrevem o que o núcleo oferece ou precisa. Por exemplo, o domínio conhece a operação de salvar um atendimento, enquanto a implementação PostgreSQL conhece a representação em tabelas. A divisão da aplicação em serviços assistencial e RAG é uma decisão própria do projeto. [Cockburn e Garrido de Paz, figuras da edição prévia (2024)](https://alistaircockburn.com/figs%20hexarch%20book.pdf) · [ADR do RAG](adr/0002-servico-rag.md)

## Aplicação ao atendimento

| Pergunta de projeto | Decisão apoiada pela literatura |
| --- | --- |
| Como variar o comportamento entre doenças? | **Strategy** permite selecionar um comportamento por um contrato comum. No assistente, esse contrato descreve o roteiro. Dentro do roteiro escolhido, uma máquina de estados determina as transições permitidas. Os percursos de TB ativa e ILTB podem compartilhar o módulo de tuberculose. [Cockburn, *Component + Strategy*, seções 1 e 5 (2022)](https://alistaircockburn.com/Component%20plus%20strategy.pdf) · [ADR dos roteiros](adr/0001-arquitetura-hexagonal.md) |
| Como salvar e retomar um atendimento? | **Repository** oferece ao caso de uso operações sobre objetos do domínio, com a persistência encapsulada. Um adaptador persiste em PostgreSQL e uma implementação em memória pode sustentar testes do mesmo caso de uso. [Fowler, catálogo *Repository*](https://martinfowler.com/eaaCatalog/repository.html) |
| Quem escolhe os adaptadores concretos? | A **injeção de dependências** separa a configuração dos componentes de seu uso. Na inicialização de cada serviço, a configuração fornece os adaptadores aos casos de uso. Isso permite testar a consulta documental com uma resposta de evidência controlada. [Fowler, *Inversion of Control Containers and the Dependency Injection pattern* (2004)](https://martinfowler.com/articles/injection.html) |

## Consequência prática para a primeira entrega

A prova de isolamento proposta é abrir um atendimento fictício, registrar dados mínimos e obter as próximas ações do roteiro chamando o caso de uso em Python com persistência em memória. Uma segunda verificação deve usar FastAPI e PostgreSQL para confirmar serialização e retomada do registro persistido. Na US-044, a mesma separação permite testar que uma etapa não autorizada resulta em zero chamadas ao RAG. A manutenção de contratos e os testes dos adaptadores são custos concretos dessa decisão. Concentrar as portas nas interações reais com infraestrutura evita multiplicar interfaces para cada função do roteiro. [Arquitetura e escopo da primeira entrega](arquitetura.md)
