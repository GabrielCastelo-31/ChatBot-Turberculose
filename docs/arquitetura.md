# Arquitetura do assistente farmacêutico

O sistema terá duas APIs FastAPI no mesmo repositório. O React acessa a API assistencial por REST/JSON. Essa API conduz o atendimento, persiste os registros em PostgreSQL e aciona a API interna do RAG apenas a pedido do farmacêutico, na revisão da prescrição ou na revisão de achados e condutas. Os contratos das duas APIs serão descritos em OpenAPI.

## Padrão arquitetural e direção das dependências

Cada serviço organiza seu núcleo segundo **Ports and Adapters**. Uma porta descreve uma interação em termos da aplicação. Por exemplo, a operação de registrar a prescrição recebe dados da prescrição e devolve o estado da revisão. O adaptador FastAPI traduz a requisição HTTP para essa operação e converte o resultado em resposta. O caso de uso depende de uma porta para salvar o atendimento. O adaptador PostgreSQL implementa essa porta. Assim, durante a execução o caso de uso aciona o banco, mas a dependência de código aponta do adaptador para o contrato definido pela aplicação. [Cockburn, Hexagonal Architecture (2005)](https://alistair.cockburn.us/hexagonal-architecture)

## Padrões de projeto escolhidos

| Decisão | Responsabilidade no assistente | Como verificar na implementação |
| --- | --- | --- |
| **Strategy** para o roteiro por doença | O caso de uso delega ao roteiro selecionado o cálculo das etapas, opções e ações permitidas. O primeiro módulo implementa os percursos TB ativa e ILTB. A equipe técnica registra cada novo módulo no ponto de composição da aplicação. | Usar um roteiro fictício em teste para exercitar o mesmo caso de uso, sem acrescentar condicionais por doença ao controlador HTTP. |
| **Adapter** nas integrações | O adaptador HTTP assistencial recebe ações do React. Um cliente HTTP implementa a porta de consulta documental. Do lado do RAG há adaptadores distintos para recuperação em pgvector, embeddings e geração de respostas. | Na revisão da prescrição, testar a permissão de consultar fontes com um adaptador de RAG controlado. Em uma etapa sem essa ação, verificar que nenhuma chamada ocorre. |
| **Repository** para o atendimento | Os casos de uso carregam e salvam o atendimento por uma interface no vocabulário do domínio. O adaptador PostgreSQL traduz o registro persistido em estado do atendimento. | Exercitar salvar e retomar com um repositório em memória e verificar o mesmo contrato com PostgreSQL em teste de integração. |
| **Injeção de dependências** na inicialização | A inicialização conecta os casos de uso aos adaptadores concretos. As dependências entram explicitamente nos construtores ou funções em Python. | Instanciar o caso de uso de revisão em teste sem iniciar FastAPI, conectar ao banco ou configurar uma chave de IA. |

Para Strategy e Adapter, ver a discussão sobre comportamento intercambiável e tradução de interfaces. Para persistência e composição, ver as descrições de Fowler. [Cockburn, Component + Strategy](https://alistaircockburn.com/Component%20plus%20strategy.pdf) · [Fowler, Repository](https://martinfowler.com/eaaCatalog/repository.html) · [Fowler, Dependency Injection](https://martinfowler.com/articles/injection.html)

### Como representar o estado do roteiro

A máquina de estados resolve um problema distinto de Strategy. A estratégia define **qual roteiro conduz o atendimento**. Dentro desse roteiro, a máquina define **qual ação é permitida agora e qual etapa resulta dela**. Para a primeira fatia, a proposta é representar estados e transições explicitamente em Python, com funções para as condições de avanço. O padrão GoF *State*, com objetos especializados por estado, acrescentaria complexidade sem uma necessidade identificada no fluxo inicial.

### Exemplo de ponta a ponta

Ao salvar uma prescrição, o adaptador FastAPI interpreta o JSON e chama o caso de uso. Este carrega o atendimento pelo repositório, consulta o roteiro, valida a ação, registra a prescrição e persiste o resultado. O React recebe as pendências e as ações disponíveis. Uma pergunta documental explícita inicia outro caso de uso, que verifica a etapa e aciona a porta de RAG com a versão do acervo vinculada ao atendimento. Isso permite revisar a prescrição mesmo com o RAG indisponível.

A separação do RAG em um serviço com API própria é uma decisão do projeto para compartilhar a recuperação entre doenças. A literatura fundamenta o isolamento entre núcleo e tecnologia. [Fundamentação, fontes e implicações para o projeto](fundamentacao-arquitetura-hexagonal.md)

Na migração do protótipo, a função [review](../server.py#L114) é candidata à extração para o núcleo. O armazenamento de [Store](../server.py#L150) e o tratamento HTTP de [Handler](../server.py#L206) dão pontos concretos para separar persistência, coordenação e transporte.

## Primeiro incremento aprovado

Com dados fictícios, a demonstração deve permitir executar `make setup`, abrir um atendimento (US-002), registrar os dados mínimos disponíveis (US-005), conferir a documentação (US-003), revisar a prescrição (US-012) e retomar o registro salvo em PostgreSQL. O React segue o Figma Make e as opções que o backend autoriza para o roteiro. Essa fatia opera sem credenciais de IA.

A verificação deve incluir a retomada após reiniciar os serviços, a continuidade do fluxo com dados opcionais ausentes, pendências documentais visíveis e a revisão profissional da prescrição. Usar os testes do protótipo como referência de comportamento e conferir teclado, celular e erros da API na nova interface. As pendências para aceite integral continuam descritas no [cronograma](../planejamento/cronograma-semanal.md) e no [README do protótipo](../README.md).

A entrega de consulta documental integra US-044 à publicação e à precedência de fontes (US-045/046). Permanecem abertas a escolha dos provedores de embeddings e geração e a conduta clínica após corrigir o tipo de cuidado com prescrição já registrada.

## Decisões relacionadas

- [Limites do domínio e roteiros](adr/0001-arquitetura-hexagonal.md)
- [Serviço de RAG, pgvector e contratos de API](adr/0002-servico-rag.md)
- [Monorepo, Docker Compose e Makefile](adr/0003-monorepo-e-ambiente-local.md)
