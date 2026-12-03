# Revisão do protótipo: requisitos, WCAG 2.0, segurança/LGPD e Nielsen

**Data:** 16/11/2026. **Escopo:** fluxo local da semana 1 (`US-002`, `US-005`, `US-003`, `US-012`) e controles iniciais de `US-047`–`US-049`. Testes com registros de teste em navegador Chromium, larguras de 320, 390 e 768 px, teclado e ampliação de texto a 200%. Esta revisão não é homologação clínica, jurídica ou declaração de conformidade WCAG. Após as capturas, o campo de identificador interno digitado foi retirado por solicitação do usuário; as imagens registram o estado anterior desse campo.

## Evidência visual do fluxo antes dos ajustes

1. [Início](../output/auditoria-2026-11-16/01-inicio.png): seleção clara de TB/ILTB e situação; aviso de operação visível na versão revisada.
2. [Erro no início](../output/auditoria-2026-11-16/02-erro-inicio.png): erro textual e foco no primeiro campo; faltava associação programática entre o campo e a mensagem.
3. [Dados mínimos](../output/auditoria-2026-11-16/03-dados.png): idade/peso opcionais e unidades explícitas.
4. [Documentos](../output/auditoria-2026-11-16/04-documentos.png): ausência e incompletude visíveis; o selo `US-003` quebrava em duas linhas.
5. [Prescrição](../output/auditoria-2026-11-16/05-prescricao.png): conteúdo prescrito separado de horário planejado; o botão Remover estreitava campos no celular.
6. [Revisão](../output/auditoria-2026-11-16/06-revisao.png): pendências explícitas; editar uma seção exigia voltar por várias telas.

O teste de ampliação mostrou [rolagem lateral e campos comprimidos antes](../output/auditoria-2026-11-16/07-texto-200-antes.png). A [captura após ajuste](../output/auditoria-2026-11-16/08-texto-200-depois.png) foi inspecionada; as larguras medidas ficaram iguais às dos visores testados. Algumas palavras longas ainda quebram em ponto não ideal a 200% em 320 px, sem corte de conteúdo.

As capturas [erro após ajuste](../output/auditoria-2026-11-16/09-erro-depois.png), [prescrição após ajuste](../output/auditoria-2026-11-16/10-prescricao-depois.png) e [revisão com edição direta](../output/auditoria-2026-11-16/11-revisao-depois.png) foram inspecionadas depois das mudanças. O campo de medicamento mediu 317 px na tela móvel de 390 px.

## Requisitos do projeto

| Requisito | Resultado desta revisão | Limite |
| --- | --- | --- |
| US-002 | Tipo de cuidado e situação registrados; situação `concluido` continua distinta de encerrar atendimento | O roteiro clínico condicionado ainda não existe. Aceite integral depende de US-001/US-048. |
| US-005 | Idade e peso opcionais validados; ausência permite continuar e torna dose não avaliável; ID técnico gerado automaticamente | Vínculo por identificador interno adiado por solicitação do usuário. Não há regra de dose aprovada ou uso com dados reais. |
| US-003 | Quatro estados (`presente`, `ausente`, `incompleto`, `nao_informado`) e pendências sem bloqueio | Não há decisão de dispensação. |
| US-012 | Campos da prescrição, divergência de horários e validade registrada pelo profissional; conteúdo prescrito preservado | Não há regra automática de prazo, adequação de esquema ou dose. |
| RT-01/03, US-047–049 | Aviso de operação, mínimo de campos, servidor local, sem disco/log de conteúdo, interface responsiva e sem dependência de cor para alertas | Contas, permissões, retenção, auditoria completa e homologação institucional continuam ausentes. |

Base: [requisitos v0.2](../Requisitos_Chatbot_Tuberculose_v0.2_revisado.md) e [cronograma vigente](../planejamento/cronograma-semanal.md).

## Correções aplicadas

| Achado e impacto | Mudança | Evidência de verificação |
| --- | --- | --- |
| A listagem retornava idade, peso e prescrição sem necessidade para localizar atendimento (RT-01, minimização) | `GET /api/atendimentos` agora retorna apenas ID técnico, tipo e situação | Teste unitário e resposta observada no navegador |
| Servidor local aceitava cabeçalho `Host` arbitrário, aumentando risco de acesso por outro nome de domínio | Requisições com `Host` diferente de `127.0.0.1:porta` recebem 403; conteúdo estático nega enquadramento em iframe | `curl` com Host inesperado retornou 403; navegador local continuou funcionando |
| Erro de formulário não estava associado ao campo para tecnologia assistiva (WCAG 2.0 3.3.1/4.1.2) | `role=alert`, `aria-live=assertive`, `aria-invalid` e `aria-describedby` ao apontar o campo; ajuda de idade e peso vinculada | DOM e foco conferidos no navegador; erro textual permanece visível |
| Retomar abria sempre a primeira etapa; editar na revisão exigia recuar várias vezes (Nielsen 3, 6 e 7) | Retomada abre a revisão; cada grupo tem botão de edição com nome acessível | Percurso de edição e retomada no navegador |
| “Salvo na API” expunha termo técnico sem benefício (Nielsen 2/1) | Mensagem passou a “Salvo nesta sessão” | Captura e texto no navegador |
| Selo da HU e campos de medicamento quebravam visualmente no celular | Selo sem quebra; botão Remover deixa a largura dos campos livre; layout ajustado para texto a 200% | Campo medido em 317 px na tela de 390 px; sem rolagem lateral em 320/390/768 px a 200% |

## WCAG 2.0 — critérios avaliados

| Critério | Resultado observado | Limite da evidência |
| --- | --- | --- |
| 1.3.1 Informação e relações; 3.3.2 Rótulos ou instruções | Rótulos HTML, `fieldset`/`legend`, unidades e ajuda vinculada aos campos mínimos | Sem leitura por leitor de tela real |
| 1.4.1 Uso de cor | Pendências e erros têm texto; etapa atual tem `aria-current` e rótulo | Verificação restrita às telas do fluxo |
| 1.4.3 Contraste mínimo (AA) | Pares de texto amostrados: principal 12,13:1; secundário em fundo 5,17:1; botão 7,6:1; erro 8,06:1; selo 6,27:1 | Não é medição exaustiva de todos os pixels/estados |
| 1.4.4 Redimensionar texto (AA) | Com raiz em 200%, sem largura excedente em 320/390/768 px; controles permaneceram visíveis | Quebra de palavras longas ainda pode prejudicar a leitura em 320 px |
| 2.1.1 Teclado; 2.4.3 Ordem do foco; 2.4.7 Foco visível (AA) | Fluxo básico operável por teclado; foco movido para título ao trocar de etapa e para campo com erro; contorno de foco visível | Não foi testado com todos os navegadores e tecnologias assistivas |
| 3.3.1 Identificação de erro; 4.1.2 Nome, função e valor | Erro textual, campo inválido associado à mensagem, botões Retomar e Editar com nomes específicos | Erros gerais da API continuam sem associação a um campo específico |

Os critérios são da [WCAG 2.0 do W3C](https://www.w3.org/TR/WCAG20/). Uma alegação de conformidade A/AA exige avaliação de todos os critérios aplicáveis e testes com tecnologias assistivas; **não foi feita**.

## Heurísticas de Nielsen

| Nº | Heurística | Aplicação observada e pendência |
| --- | --- | --- |
| 1 | Visibilidade do estado | Salvar, alterações não salvas e pendências são visíveis; texto de salvamento agora indica a duração da sessão. |
| 2 | Correspondência com o mundo real | Campos usam termos do atendimento; “API” foi retirado da interface. Terminologia clínica ainda precisa de avaliação com farmacêuticos. |
| 3 | Controle e liberdade | Voltar, sair com aviso de alterações e editar por seção estão disponíveis; não há desfazer de alterações salvas. |
| 4 | Consistência e padrões | Ações Salvar/Continuar e estados documentais têm rótulos consistentes; a revisão distingue situação do tratamento de dispensação. |
| 5 | Prevenção de erros | Limites de entrada e `não informado` inicial evitam presunção de presença; validade “regular” sem documento gera pendência. |
| 6 | Reconhecer em vez de recordar | Revisão mostra dados e pendências, com edição direta por grupo. |
| 7 | Flexibilidade e eficiência | Retomar leva à revisão; não há atalhos adicionais, que dependem de teste com profissionais. |
| 8 | Design essencial | Uma etapa por vez reduz carga; aviso longo ocupa muito espaço no celular, mas comunica limite de segurança necessário. |
| 9 | Reconhecer, diagnosticar e recuperar erros | Erro inicial nomeia o que falta e indica o controle; erro de API oferece tentativa posterior. |
| 10 | Ajuda e documentação | Hints locais e README existem; ajuda clínica contextual e política institucional ainda não existem. |

Referência: [10 heurísticas de Nielsen, Nielsen Norman Group](https://www.nngroup.com/articles/ten-usability-heuristics/). Heurísticas são princípios de avaliação, não certificação de usabilidade.

## Segurança e LGPD: pendências para qualquer dado real

**Bloqueio de uso real:** qualquer processo local ainda pode acessar e alterar atendimentos; não há contas individuais, revogação, autorização por perfil/unidade, TLS, persistência protegida, cópias de segurança, retenção/descarte aprovados, responsável real na auditoria ou canal de direitos. O ator `profissional-demo` não comprova autoria. Os avisos exibidos pela interface não substituem controles de acesso ou proteção dos registros de pacientes. Estes itens correspondem a RT-01/03 e US-001/047/048. Não ativar uso real enquanto não forem implementados, testados e aprovados institucionalmente.

O protótipo já minimiza os campos, não grava atendimentos em disco, não envia dados a serviços externos e não registra conteúdo em logs técnicos. O armazenamento em memória se perde ao parar o processo e não oferece disponibilidade nem retenção institucional. Não se presumiu consentimento como base legal. A instituição precisa definir finalidade, necessidade, base legal aplicável, perfis, prazo de retenção, responsáveis e contato do titular antes de uma implantação. A [LGPD, arts. 6º e 46](https://anttlegis.antt.gov.br/action/ActionDatalegis.php?acao=abrirTextoAto&cod_menu=5408&cod_modulo=161&link=S&numeroAto=00013709&orgao=NI&seqAto=000&tipo=LEI&valorAno=2018) e o [guia da ANPD sobre segurança](https://www.gov.br/anpd/pt-br/centrais-de-conteudo/materiais-educativos-e-publicacoes/processo-guia-orientativo-sobre-seguranca-da-informacao-para-agentes-de-tratamento-de-pequeno-porte.pdf) fundamentam esta separação entre demonstração e operação com dados pessoais.

## Verificação executada e lacunas

- `python3 -m unittest discover -s tests -v`: testes de regras de entrada, dados ausentes, atualização, validade manual e listagem mínima.
- `node --check web/app.js`, `python3 -m py_compile server.py`, `git diff --check`.
- Navegador: início, erro, dados mínimos, documentos ausentes/incompletos, prescrição, revisão, edição direta, retomada, responsividade e erro de console. Via HTTP, `Host` incorreto recebeu 403, `Origin` externo recebeu 400, e a página retornou CSP com `frame-ancestors 'none'` e `X-Frame-Options: DENY`.
- Pendente: teste com leitor de tela (NVDA/Orca/VoiceOver), navegação completa por teclado com farmacêuticos, verificação automatizada de todos os critérios WCAG, análise de ameaças e ensaio institucional de permissões, retenção e incidente.
