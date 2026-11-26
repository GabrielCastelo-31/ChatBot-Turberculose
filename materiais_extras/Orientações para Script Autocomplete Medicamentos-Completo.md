# **Especificação Técnica: Módulo de Identificação, Normalização e Posologia de Medicamentos (Base CMED/Anvisa)**

## **1\. Objetivo e Papel na Arquitetura do Sistema**

Este módulo atua como a camada de entrada estruturada (**Entity Resolution & Normalization**) entre a entrada do usuário/farmacêutico no chatbot e dois componentes centrais do sistema:

> 1. **Banco de Conhecimento Técnico-Científico Curado:** Motor de regras clínicas para avaliação de causalidade de reações adversas a medicamentos (RAM), interações medicamentosas, adequação posológica e necessidades farmacoterapêuticas.  
> 2. **Gerador de Agenda de Medicamentos (Aprazamento):** Motor responsável por organizar os horários de uso diário do paciente conforme sua rotina e restrições farmacocinéticas.

Nenhum medicamento deve ser persistido apenas como texto livre: toda entrada deve ser resolvida para um registro estruturado contendo **DCB (Denominação Comum Brasileira)**, **concentração**, **forma farmacêutica**, **via de administração** e **posologia estruturada**.

## **2\. Anatomia do Arquivo Base (TA\_PRECO\_MEDICAMENTO.csv)**

A tabela CMED anexada possui **26.635 registros** (codificação UTF-8-SIG, delimitador ;) e **74 colunas**. A equipe deve ingerir apenas as colunas clínicas/regulatórias e descartar as colunas tributárias e de preços (PF, PMC, ICMS, etc.):

| Coluna no CSV | Papel no Sistema | Observações Técnicas para o ETL |
| :---- | :---- | :---- |
| **SUBSTÂNCIA** | Princípio(s) ativo(s) (DCB) | **Crítico:** 3.939 registros são associações em dose fixa separadas por ; dentro do campo (ex.: "21-ACETATO DE DEXAMETASONA;CLOTRIMAZOL"). Deve ser explodida em array (list\[str\]). |
| **PRODUTO** | Nome comercial ou genérico | Nos genéricos, repete a substância (ex.: CLOTRIMAZOL \+ ACETATO DE DEXAMETASONA). Nos de referência/similares, traz a marca (ex.: BAYCUTEN N, ORENCIA). |
| **APRESENTAÇÃO** | String semiestruturada com dose, forma farmacêutica, via e embalagem | Contém caracteres \\xa0 (non-breaking space) ao final de algumas strings e abreviações regulatórias da Anvisa (ex.: COM REV, SOL INJ SC, CREM DERM). |
| **TIPO DE PRODUTO (STATUS DO PRODUTO)** | Classificação regulatória | Valores: Genérico (9.825), Similar (8.945), Novo (3.751), Específico (2.091), Biológico (1.605), Fitoterápico (321), etc. Útil para diferenciar marca de genérico na interface. |
| **COMERCIALIZAÇÃO 2025** | Flag de disponibilidade ativa | Contém Sim (12.974) e Não (13.661). **Não descartar os Não** na base de busca (pacientes usam estoques antigos ou receitas desatualizadas), mas usá-la como fator de *ranking* (priorizar Sim). |
| **RESTRIÇÃO HOSPITALAR** | Filtro de contexto | Valores Sim/Não. Útil para reduzir ruído em farmácia comunitária/ambulatorial (rebaixar no ranking, sem excluir totalmente). |
| **CLASSE TERAPÊUTICA** | Código ATC/EphMRA \+ descrição | Ex.: M1C \- AGENTES ANTI-REUMÁTICOS ESPECÍFICOS. Serve como *fallback* de agrupamento terapêutico. |
| **REGISTRO / EAN 1** | Chaves primárias regulatórias | Permitem futura leitura de código de barras (EAN) ou vinculação com bulário eletrônico da Anvisa. |

**Nota sobre Posologia:** A lista CMED não contém informações de posologia usual. A sugestão e captura posológica são viabilizadas pela integração entre a chave extraída da CMED e as regras definidas nas **Seções 5 e 6**.

## **3\. Pipeline de Ingestão e Parsing (ETL)**

Como a tabela CMED concatena **concentração**, **forma farmacêutica**, **via** e **embalagem** na coluna APRESENTAÇÃO, a equipe deve implementar um *parser* determinístico (Regex \+ Dicionário Controlado de Vocabulário Farmacêutico da Anvisa) antes da indexação.

### **Etapa 1: Limpeza e Normalização Textual**

> 1. **Higienização:** Remover BOM (utf-8-sig), espaços duplos e caracteres não imprimíveis (\\xa0).  
> 2. **Chave Fonética/Normalizada (search\_key):** Gerar uma versão em caixa baixa, sem acentos (unidecode) e sem pontuação para indexação (ex.: LOSARTANA POTÁSSICA $\rightarrow$ losartana potassica).  
> 3. **Desmembramento de Associações:** Quebrar SUBSTÂNCIA pelo delimitador ;, gerando a relação medicamento\_substancia (id\_apresentacao, ordem, substancia\_normalizada, substancia\_exibicao).

> 

### **Etapa 2: Extração Estruturada da Coluna APRESENTAÇÃO**

O padrão da Anvisa segue a estrutura: \[CONCENTRAÇÃO\] \+ \[FORMA FARMACÊUTICA / VIA\] \+ \[EMBALAGEM PRIMÁRIA/SECUNDÁRIA\].

> * **Extração de Concentração/Dose:**  
  * Capturar padrões numéricos seguidos de unidade antes da forma farmacêutica:  
    * Simples: 50 MG, 100 MG/ML, 2000 UI, 0,5 MG/ML, 10 MG/G.  
    * Associações com \+: (3 \+ 0,03) MG, 10 MG/G \+ 0,443 MG/G, (400 \+ 4 \+ 4\) MG.  
  * *Regra de exclusão:* Descartar valores numéricos que aparecem após CT (cartucho), CX (caixa), FR (frasco), BG (bisnaga) ou X (quantidade na embalagem, ex.: X 30 \= 30 comprimidos, não 30 mg).


> * **Mapeamento de Forma Farmacêutica e Inferência de Via de Administração:** O *parser* deve traduzir as abreviações da CMED utilizando o Vocabulário Controlado da Anvisa:

> 

| Abreviação na CMED | Forma Farmacêutica Expandida | Via de Administração Inferida |
| :---- | :---- | :---- |
| COM, COM REV, COM MAST, COM ORODISP, COM LIB PROL | Comprimido (simples, revestido, mastigável, orodispersível, liberação prolongada) | **Oral** |
| CAP, CAP DURA, CAP MOLE | Cápsula (dura, mole) | **Oral** |
| XPE, SOL OR, SUS OR, SOL GOT | Xarope, Solução oral, Suspensão oral, Solução em gotas | **Oral** |
| CREM DERM, POM DERM, GEL DERM, SOL TOP | Creme dermatológico, Pomada dermatológica, Gel dermatológico, Solução tópica | **Tópica / Dermatológica** |
| SOL INJ, SUS INJ, PO LIOF SOL INJ | Solução injetável, Suspensão injetável, Pó liofilizado para solução injetável | **Parenteral** (refinar se houver SC, IV, IM na string, ex.: SOL INJ SC/IV) |
| SOL OFT, SUS OFT, COL | Solução oftálmica, Suspensão oftálmica, Colírio | **Oftálmica** |
| SOL NAS, SPR NAS | Solução nasal, Spray nasal | **Nasal** |
| AER OR, PO INAL, SOL INAL | Aerossol oral, Pó para inalação, Solução para inalação | **Inalatória** |
| SUP, CREM VAG, OVL | Supositório / Creme vaginal / Óvulo | **Retal / Vaginal** |

## **4\. Modelagem de Dados Recomendada**

Para que o chatbot faça *autocomplete* instantâneo e evite exibir dezenas de linhas repetidas da mesma dose por variação de tamanho de embalagem (ex.: caixas X 30 e X 60), a base deve ser estruturada em três entidades hierárquicas:

> 1. **Substancia\_Ativa (Nó Clínico Principal):**  
   * id\_substancia (PK), nome\_dcb (ex.: ABEMACICLIBE), nome\_normalizado, id\_conhecimento\_curado (FK para o banco técnico-científico).

   

> 2. **Produto\_Comercial (Nó de Busca/Autocomplete):**  
   * id\_produto (PK), nome\_exibicao (ex.: VERZENIOS ou LOSARTANA POTÁSSICA (Genérico)), tipo\_produto (Novo, Similar, Genérico, etc.), substancias\_ids (lista de FKs para Substancia\_Ativa).

   

> 3. **Apresentacao\_Clinica (Agrupamento de Dose \+ Forma \+ Via):**  
   * Consolida registros da CMED com mesmo (id\_produto, concentracao\_extraida, forma\_farmaceutica, via\_administracao), mantendo tamanhos de caixa apenas como metadados.  
   * *Exemplo prático:* Para VERZENIOS, em vez de 6 linhas da CMED, o usuário visualiza apenas 4 opções limpas: 50 mg, 100 mg, 150 mg e 200 mg — Comprimido revestido (Oral).

   

## **5\. Identificação do Medicamento e Apresentação (Autocomplete)**

### **5.1. Algoritmo de Busca Híbrida**

> * **Gatilho:** Disparar a partir do **3º caractere** digitado, com *debounce* de 250–300 ms.  
> * **Tolerância a Erros (Fuzzy Matching):** Utilizar busca por trigramas (pg\_trgm no PostgreSQL) ou índice invertido com distância de Levenshtein $\leq 2$ combinada com busca por prefixo para tolerar erros ortográficos comuns (ex.: *"lozartana"*, *"omeprasol"*, *"azitromisina"*).  
> * **Critérios de Ordenação (Ranking):**  
  1. Match exato de prefixo em PRODUTO ou SUBSTÂNCIA.  
  2. Produtos com COMERCIALIZAÇÃO 2025 \== 'Sim'.  
  3. Produtos sem restrição hospitalar (RESTRIÇÃO HOSPITALAR \== 'Não').  
  4. **Exibição desambiguada:** Mostrar sempre o **Nome Comercial** acompanhado dos **Princípios Ativos** entre parênteses (ex.: **Dorflex** — *Dipirona Monoidratada \+ Citrato de Orfenadrina \+ Cafeína*).


## **6\. Captura e Sugestão de Posologia (Quantidade, Frequência e Aprazamento)**

### **6.1. Arquitetura Híbrida (Banco Curado \+ Fallback Padrão)**

Como não é possível documentar todas as combinações posológicas no Banco Técnico-Científico Curado desde o início, o sistema deve operar em dois níveis:

> 1. **Nível 1 — Sugestão Curada (quando mapeada):** O Banco Curado mantém uma tabela posologia\_referencia indexada por (id\_substancia, forma\_farmaceutica\_grupo) (ex.: diferenciando *comprimido de liberação imediata* vs. *liberação prolongada*, ou medicamentos semanais como *Metotrexato* e *Alendronato*). Quando o fármaco possui esquema específico mapeado, o chatbot prioriza essas opções nos botões rápidos.

> 

> 2. **Nível 2 — Fallback Padrão Estruturado (para os demais medicamentos):** Quando não há regra específica curada, o script exibe uma grade universal que **separa explicitamente frequência por intervalo fixo (relógio) de frequência vinculada à rotina/refeições** — evitando confundir, por exemplo, 8/8h com 3x/dia (café, almoço e jantar).

> 

### **6.2. Taxonomia de Natureza do Aprazamento**

Toda frequência registrada no sistema deve ser classificada em um dos seguintes tipos para alimentar corretamente o motor clínico e a agenda:

> * **INTERVALO\_FIXO:** Exige equidistância horária rigorosa (ex.: 6/6h, 8/8h, 12/12h, 24/24h).  
> * **ROTINA\_REFEICAO:** Ancorada em eventos do dia a dia do paciente, sem equidistância horária rígida (ex.: 3x/dia — café, almoço e jantar, 1x/dia — em jejum, 1x/dia — ao deitar).  
> * **SOB\_DEMANDA:** Uso apenas se necessário (SOS).  
> * **CUSTOM\_TEXT:** Esquema livre registrado manualmente pelo farmacêutico/usuário.

> 

### **6.3. Grade de Fallback Padrão (Quick Replies)**

Para mitigar o viés de indução (onde o usuário clica na primeira opção sem refletir) e garantir precisão clínica, a captura posológica ocorre em dois cliques:

> 1. **Quantidade por tomada (adaptada à forma farmacêutica extraída da CMED):**  
   * *Comprimido / Cápsula:* \[ 1/2 comp \] \[ 1 comp \] \[ 2 comps \] \[ Outro \]  
   * *Solução Oral / Gotas:* \[ 5 gotas \] \[ 10 gotas \] \[ 20 gotas \] \[ Outro (gotas/mL) \]  
   * *Tópico (Creme / Pomada / Gel):* \[ Fina camada no local \] \[ Outro \]

   

> 2. **Frequência de uso (Grade de Fallback Padrão):**

> 

| Rótulo Exibido no Botão (UX) | Código (freq\_code) | Tipo de Aprazamento | Tomadas/Dia | Âncora Padrão para Agenda |
| :---- | ----- | ----- | ----- | :---- |
| 1x/dia (24/24h) | 1X\_DIA | INTERVALO\_FIXO | 1 | 08:00 (ou turno escolhido) |
| 1x/dia (em jejum) | 1X\_JEJUM | ROTINA\_REFEICAO | 1 | 30 min antes do café |
| 1x/dia (ao deitar) | 1X\_DEITAR | ROTINA\_REFEICAO | 1 | 22:00 (horário de dormir) |
| 2x/dia (12/12h) | 12\_12H | INTERVALO\_FIXO | 2 | 08:00 e 20:00 |
| 2x/dia (café e jantar) | 2X\_REFEICAO | ROTINA\_REFEICAO | 2 | 08:00 e 19:30 |
| 3x/dia (8/8h) | 8\_8H | INTERVALO\_FIXO | 3 | 06:00, 14:00, 22:00 |
| 3x/dia (café, almoço e jantar) | 3X\_REFEICAO | ROTINA\_REFEICAO | 3 | 08:00, 12:30, 19:30 |
| 4x/dia (6/6h) | 6\_6H | INTERVALO\_FIXO | 4 | 06:00, 12:00, 18:00, 00:00 |
| Se necessário (SOS) | SOS | SOB\_DEMANDA | Variável | Sem horário fixo (sob demanda) |
| Outra frequência | CUSTOM\_TEXT | CUSTOM\_TEXT | A extrair | Extraído via parser/LLM |

### **6.4. Tratamento Obrigatório da Opção "Outra frequência"**

A alternativa **Outra frequência** deve estar sempre visível ao final das opções. Ao selecioná-la, abre-se uma caixa de texto livre para o farmacêutico ou paciente descrever o esquema (ex.: *"1x por semana às segundas"*, *"5x/dia a cada 4h acordado"*, *"2 comprimidos no almoço e 1 no jantar"*).  
Para que essa entrada manual seja aproveitada nas análises clínicas e na agenda, o backend deve submetê-la a um **Normalizador Híbrido (Regex \+ LLM com saída JSON Schema)** que extrai:

> * tomadas\_por\_dia (número decimal, ex.: 1x/semana \= 0.14; dias alternados \= 0.5; 5x/dia \= 5\) — viabiliza o cálculo da **dose diária média** para checagem de subdose ou sobredose.  
> * tipo\_aprazamento (INTERVALO\_FIXO, ROTINA\_REFEICAO, CICLICO\_SEMANAL ou SOB\_DEMANDA).  
> * horarios\_sugeridos (lista de horários ou âncoras de rotina para popular a agenda).  
> * requer\_confirmacao: se houver ambiguidade na interpretação do texto livre, o chatbot exibe um card de confirmação rápida antes de salvar (*"Entendi: 5 tomadas/dia nos horários 07:00, 11:00, 15:00, 19:00, 23:00. Confirmar?"*).

> 

## **7\. Integração com o Motor Clínico e o Gerador de Agenda**

### **7.1. Aproveitamento no Motor de Análise e Manejo de Problemas**

Com a distinção entre INTERVALO\_FIXO e ROTINA\_REFEICAO, o Banco Técnico-Científico Curado consegue identificar automaticamente problemas relacionados à farmacoterapia:

> * **Inadequação de Intervalo Farmacocinético:** Se um antimicrobiano (ex.: *Amoxicilina*) exigir INTERVALO\_FIXO de 8/8h, mas o usuário informar 3x/dia (café, almoço e jantar), o sistema sinaliza risco de janela subterapêutica noturna (\~12h sem dose) e sugere o ajuste para 8/8h.  
> * **Inadequação à Alimentação:** Se um fármaco exigir jejum (ex.: *Levotiroxina*, *Omeprazol*) ou administração com alimentos (ex.: *Rivaroxabana 20 mg*, *Metformina*), e o registro colidir com a regra clínica, o sistema gera recomendação de manejo.  
> * **Interações por Quelação/Absorção Simultânea:** Detecta medicamentos coadministrados na mesma âncora/horário (ex.: *Levotiroxina* e *Carbonato de Cálcio* ambos em CAFE\_MANHA / 08:00) e propõe o espaçamento automático na agenda.

> 

### **7.2. Aproveitamento na Elaboração da Agenda de Medicamentos**

> * **Itens ROTINA\_REFEICAO:** São ancorados dinamicamente nos horários habituais das refeições do paciente, agrupando múltiplos medicamentos no mesmo evento para simplificar a adesão.  
> * **Itens INTERVALO\_FIXO:** São distribuídos matematicamente em intervalos exatos de $24/N$ horas, ajustando o início para preservar o período de sono sempre que clinicamente seguro.

> 

## **8\. Contrato de Saída Unificado (Payload JSON)**

Ao concluir o registro de cada medicamento, o módulo envia o seguinte objeto estruturado para o motor clínico e para o módulo de agenda:

JSON  
{  
  "registro\_paciente\_medicamento": {  
    "entrada\_original": "baycuten",  
    "produto\_selecionado": "BAYCUTEN N",  
    "tipo\_produto": "Novo",  
    "substancias\_ativas": \[  
      {  
        "dcb": "21-ACETATO DE DEXAMETASONA",  
        "dcb\_normalizada": "21-acetato de dexametasona",  
        "concentracao": "0,443 MG/G"  
      },  
      {  
        "dcb": "CLOTRIMAZOL",  
        "dcb\_normalizada": "clotrimazol",  
        "concentracao": "10 MG/G"  
      }  
    \],  
    "forma\_farmaceutica": "Creme dermatológico",  
    "via\_administracao": "Tópica / Dermatológica",  
    "posologia": {  
      "origem\_entrada": "fallback\_quick\_reply",  
      "texto\_exibicao": "2x/dia (café e jantar)",  
      "freq\_code": "2X\_REFEICAO",  
      "tipo\_aprazamento": "ROTINA\_REFEICAO",  
      "quantidade\_por\_tomada": 1,  
      "unidade\_tomada": "aplicação (fina camada)",  
      "tomadas\_por\_dia": 2.0,  
      "dose\_diaria\_total": null,  
      "ancoras\_agenda": \["CAFE\_MANHA", "JANTAR"\],  
      "horarios\_calculados\_agenda": \["08:00", "19:30"\],  
      "confianca\_extracao": 1.0  
    }  
  }  
}

## **9\. Pontos de Atenção e Manutenção (Edge Cases)**

> * **Equivalência de Sais/Ésteres na DCB:** Na CMED, um mesmo fármaco aparece sob diferentes sais ou ésteres (ex.: ACETATO DE DEXAMETASONA vs. 21-ACETATO DE DEXAMETASONA, DICLOFENACO SÓDICO vs. DICLOFENACO POTÁSSICO). O dicionário de vínculo entre a CMED e o Banco Curado deve mapear cada sal ao seu radical ativo base (ex.: DEXAMETASONA, DICLOFENACO) para não omitir alertas de interação ou alergia cruzada.  
> * **Fallback para Itens Fora da CMED (Manipulados / Isentos):** Caso o usuário não localize o item após 2 tentativas, disponibilizar a opção *"Não encontrei na lista"* para busca direta por princípio ativo (DCB) ou registro manual sinalizado para validação do farmacêutico.  
> * **Atualização Mensal da Base:** A Anvisa publica atualizações mensais da tabela CMED. O pipeline de ETL deve ser idempotente, agendado mensalmente e equipado com log de *parsing* para alertar a equipe caso surjam novas abreviações na coluna APRESENTAÇÃO.