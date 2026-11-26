# Isolar o atendimento dos adaptadores web e de IA

A arquitetura definida para a evolução do protótipo é hexagonal, com FastAPI no backend e React na interface. As regras de atendimento e os roteiros específicos de cada doença devem poder ser exercitados sem iniciar o servidor HTTP, renderizar uma tela ou chamar um modelo de linguagem.

O protótipo inicial concentra validação, revisão derivada, armazenamento em memória e transporte HTTP em `server.py`. Essa organização facilita a demonstração local. Para incluir doenças com roteiros e acervos próprios, a aplicação passará a expor casos de uso que o adaptador FastAPI chama e a definir as portas de que esses casos de uso precisam. A consulta documental (US-044) será acessível somente nos pontos autorizados pelo roteiro. O farmacêutico pode solicitar essa consulta durante a revisão da prescrição e durante a revisão de achados e condutas. O backend verifica a etapa antes de acionar o RAG.

## Referência para a interface React

A referência de implementação é o [protótipo atual no Figma Make](https://www.figma.com/make/EDgt4Pb9u8RpffC5TfbDk8/Assistente-TB-e-ILTB-%C2%B7-Atendimento-farmac%C3%AAutico). Em 25/11/2026, o autor do projeto confirmou que essa versão incorpora as correções registradas em `.feedbacks/`. O feedback documenta a origem das mudanças e pode orientar os testes de regressão da interface.

## Roteiros e administração do acervo

Somente a equipe técnica incorpora doenças e altera os roteiros em código. Cada atendimento segue um único roteiro. A interface assistencial permite ao farmacêutico conduzir a consulta e acessar as fontes nos momentos definidos acima.

Somente o administrador do sistema pode adicionar documentos técnicos ao acervo, por uma tela de administração. Essa permissão abrange o ingresso do documento. A revisão clínica, a publicação e a vigência seguem as responsabilidades previstas em US-045 e US-046. Uma pessoa pode acumular os perfis de administrador e responsável clínico. Após indexação e revisão, o responsável clínico publica manualmente a nova versão do acervo. Ela vale imediatamente para atendimentos iniciados a partir da publicação. Cada atendimento conserva a versão vinculada na abertura, inclusive quando retomado após uma nova publicação.

## Navegação do atendimento

Cada módulo de doença define em Python a máquina de estados do seu roteiro. O backend determina e valida as transições e informa à interface React a etapa atual, os campos, as opções válidas e as ações permitidas. A interface apresenta esses elementos conforme o Figma.

A US-004 exige recalcular as regras dependentes após uma correção confirmada, retirar achados obsoletos e preservar a trilha da alteração. A conduta específica ao corrigir TB ativa para ILTB ou vice-versa depois de registrar a prescrição fica pendente de definição com o farmacêutico, inclusive quanto à continuidade do atendimento e aos campos que exigirão nova confirmação.
