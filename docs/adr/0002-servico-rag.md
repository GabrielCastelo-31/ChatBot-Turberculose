# Serviço de consulta documental separado da API de atendimento

O backend assistencial será modular, em FastAPI, organizado em camadas de domínio, aplicação e adaptadores conforme o ADR 0001, com persistência em PostgreSQL. Para compartilhar a capacidade de consulta documental entre diferentes doenças, o RAG será um serviço separado. A comunicação entre serviços será feita por contrato de API. O serviço de RAG usará PostgreSQL com a extensão pgvector para recuperação e acessará o LLM por API.

O backend assistencial autoriza a etapa e fornece a pergunta, o roteiro, a etapa e a versão do acervo vinculada ao atendimento. Quando a pergunta estiver vinculada a um achado, pode incluir o identificador da regra e sua referência documental. Idade, peso, prescrição e exames ficam fora do contexto automático enviado ao RAG. A resposta é consultiva e deve trazer as fontes e versões utilizadas ou explicitar a insuficiência de evidência.

A separação permite evoluir ingestão e recuperação independentemente dos roteiros. Em contrapartida, a aplicação deverá tratar indisponibilidade do serviço e incompatibilidade de versões do contrato. Uma falha da consulta documental deve ser visível ao farmacêutico e permitir a continuidade do registro assistencial.

## Recuperação com PostgreSQL e pgvector

O serviço de RAG mantém os trechos, seus vetores, as referências documentais e a composição de cada versão publicada do acervo em PostgreSQL. Toda busca restringe os candidatos à doença do roteiro e às edições pertencentes à versão vinculada na abertura do atendimento. A restrição vale também para perguntas reformuladas. Cada trecho recuperado preserva o vínculo com a edição e a localização disponível na fonte.

A equipe considerou Qdrant para operar e dimensionar o índice vetorial separadamente. PostgreSQL com pgvector permite relacionar os trechos às publicações em SQL e manter a ativação de cada versão em uma transação no catálogo do RAG. A escolha reduz a quantidade de tecnologias de armazenamento a operar no protótipo. O serviço assistencial consulta o acervo pela API do RAG.

## Contratos de API e portas para os modelos

O React consome a API assistencial. Esta valida a ação solicitada, resolve o escopo do atendimento e chama o serviço interno de RAG. As duas APIs usam REST com JSON e contratos descritos em OpenAPI.

O RAG define duas portas independentes. Uma produz embeddings para os trechos e as perguntas. A outra gera respostas a partir das evidências recuperadas. Os provedores permanecem em aberto. Cada índice registra o modelo de embeddings utilizado para que a pergunta seja vetorizada de forma compatível. A troca isolada do modelo gerador preserva o índice.

## Limite de recuperação por pergunta

Se a busca inicial trouxer evidência insuficiente, o RAG pode reformular a pergunta uma vez e realizar uma busca adicional. Ambas usam a mesma doença e a mesma versão do acervo vinculada ao atendimento. Com evidência suficiente na primeira busca, o RAG responde com as referências recuperadas. Se a evidência continuar insuficiente após a segunda busca, informa a limitação e encerra a consulta documental.
