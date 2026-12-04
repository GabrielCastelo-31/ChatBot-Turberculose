# Histórias de usuário selecionadas — Requisitos v0.2

Transcrição das histórias e critérios de aceite do documento `Requisitos_Chatbot_Tuberculose_v0.2_revisado.md`.

## US-006 — Diagnóstico e fase

**Prioridade:** Must  
**História:** Como farmacêutico, eu quero registrar diagnóstico, forma clínica, localização, sensibilidade e fase do tratamento para que o assistente diferencie esquemas básicos, especiais e preventivos.

**Critério de aceite (BDD):**

> Dado que o diagnóstico foi informado  
> Quando eu selecionar forma pulmonar ou extrapulmonar, gravidade, sensibilidade e fase  
> Então o sistema deve aplicar apenas as regras compatíveis e sinalizar dados necessários que estejam ausentes.

## US-008 — Medicamentos concomitantes

**Prioridade:** Must  
**História:** Como farmacêutico, eu quero registrar todos os medicamentos, alimentos e produtos de saúde usados pelo paciente, com concentração e horário, para revisar aprazamento e interações.

**Critério de aceite (BDD):**

> Dado que o paciente utiliza tratamentos concomitantes  
> Quando eu adicionar nome, concentração e horário de cada item  
> Então o sistema deve normalizar a busca, manter o texto originalmente informado e usar a lista na verificação de interações e duplicidades.

## US-004 — Correção de respostas

**Prioridade:** Must  
**História:** Como farmacêutico, eu quero corrigir uma resposta anterior para que alertas, pendências, cálculos e documentos reflitam o dado clínico corrigido.

**Critério de aceite (BDD):**

> Dado que uma resposta já foi registrada  
> Quando eu a editar e confirmar a correção  
> Então o sistema deve recalcular todas as regras dependentes, retirar achados que deixaram de se aplicar e preservar a trilha da alteração.

## US-001 — Acesso profissional

**Prioridade:** Must  
**História:** Como farmacêutico autorizado, eu quero acessar o assistente com conta individual e perfil aprovado para conduzir atendimentos com acesso protegido.

**Critérios de aceite (BDD):**

> Dado que a política institucional de cadastro foi aprovada  
> Quando minha conta for habilitada  
> Então o sistema deve coletar apenas os campos aprovados para identificação profissional, vínculo e autenticação, apresentar o aviso de privacidade e limitar o acesso ao meu perfil e unidade.

> Dado que a conta está inativa, não aprovada ou a sessão é inválida  
> Quando eu tentar acessar  
> Então deve impedir o acesso aos atendimentos. A habilitação e a revogação devem ser auditáveis.
