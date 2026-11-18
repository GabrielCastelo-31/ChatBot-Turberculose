"""
Serviço de Gestão do Atendimento Clínico e Roteamento (HU2 / US-002).

Implementa os critérios BDD de US-002:
1. Inicia um novo atendimento informando se o cuidado é para TB ativa ou ILTB.
2. Informa o status do tratamento: iniciando, em curso ou concluído.
3. Abre o fluxo correspondente com perguntas, etapas e regras compatíveis.
4. Aplica identificador interno pseudonimizado (RT-01) e isolamento por unidade e profissional.
5. Registra evento de auditoria de início do atendimento (US-048).
"""

from datetime import datetime, timezone
from typing import Optional

from src.domain.attendance import (
    Attendance,
    AttendanceStatus,
    CareType,
    ClinicalQuestion,
    StepStatus,
    TreatmentPhase,
    TreatmentStatus,
    WorkflowStep,
)
from src.domain.audit import AuditAction
from src.domain.user import ProfessionalUser, UserRole
from src.services.audit_service import AuditService, audit_service
from src.storage.repository import Repository, repo


class AttendanceService:
    def __init__(self, repository: Repository = repo, auditor: AuditService = audit_service):
        self.repo = repository
        self.auditor = auditor

    def build_tailored_workflow(
        self,
        tipo_cuidado: CareType,
        status_tratamento: TreatmentStatus,
        fase_tratamento: Optional[TreatmentPhase] = None,
    ) -> list[WorkflowStep]:
        """
        Gera dinamicamente o roteiro de etapas e perguntas clínicas compatíveis
        com o tipo de cuidado e o status do tratamento informado (Critério BDD US-002).
        """
        steps: list[WorkflowStep] = []

        if tipo_cuidado == CareType.TB_ATIVA:
            if status_tratamento == TreatmentStatus.INICIANDO:
                steps = self._workflow_tb_iniciando()
            elif status_tratamento == TreatmentStatus.EM_CURSO:
                steps = self._workflow_tb_em_curso(fase_tratamento)
            elif status_tratamento == TreatmentStatus.CONCLUIDO:
                steps = self._workflow_tb_concluido()
        elif tipo_cuidado == CareType.ILTB:
            if status_tratamento == TreatmentStatus.INICIANDO:
                steps = self._workflow_iltb_iniciando(fase_tratamento)
            elif status_tratamento == TreatmentStatus.EM_CURSO:
                steps = self._workflow_iltb_em_curso(fase_tratamento)
            elif status_tratamento == TreatmentStatus.CONCLUIDO:
                steps = self._workflow_iltb_concluido()

        return steps

    def _workflow_tb_iniciando(self) -> list[WorkflowStep]:
        """Roteiro específico para Tuberculose Ativa - Paciente Iniciando Tratamento."""
        return [
            WorkflowStep(
                id_etapa="etapa-doc-01",
                ordem=1,
                titulo="Acolhimento e Checklist Documental",
                descricao="Verificação das condições documentais obrigatórias antes da dispensação inicial.",
                us_relacionada="US-003",
                status=StepStatus.EM_ANDAMENTO,
                obrigatoria=True,
                perguntas=[
                    ClinicalQuestion(
                        id="q-doc-foto",
                        enunciado="O paciente ou responsável apresentou documento de identificação com foto?",
                        campo="doc_com_foto",
                        tipo_resposta="radio",
                        opcoes=["Presente", "Ausente", "Incompleto"],
                        obrigatorio=True,
                        dica="Não é necessário reter ou fotografar o documento (RT-01).",
                    ),
                    ClinicalQuestion(
                        id="q-doc-sus",
                        enunciado="O Cartão Nacional de Saúde (SUS) foi apresentado?",
                        campo="cartao_sus",
                        tipo_resposta="radio",
                        opcoes=["Presente", "Ausente", "Incompleto"],
                        obrigatorio=True,
                    ),
                    ClinicalQuestion(
                        id="q-doc-receita",
                        enunciado="A prescrição médica original está em 2 vias e legível?",
                        campo="prescricao_vias",
                        tipo_resposta="radio",
                        opcoes=["Presente (2 vias)", "Presente (1 via apenas)", "Ausente"],
                        obrigatorio=True,
                    ),
                ],
            ),
            WorkflowStep(
                id_etapa="etapa-dados-02",
                ordem=2,
                titulo="Dados Clínicos Mínimos e Antropométricos",
                descricao="Coleta de idade e peso para definição e cálculo da dose do esquema de fase intensiva.",
                us_relacionada="US-005",
                status=StepStatus.PENDENTE,
                obrigatoria=True,
                perguntas=[
                    ClinicalQuestion(
                        id="q-idade",
                        enunciado="Idade do paciente (em anos completos):",
                        campo="idade_anos",
                        tipo_resposta="number",
                        obrigatorio=True,
                        dica="Fundamental para diferenciar esquema pediátrico e adulto.",
                    ),
                    ClinicalQuestion(
                        id="q-peso",
                        enunciado="Peso atual medido do paciente (em kg):",
                        campo="peso_kg",
                        tipo_resposta="number",
                        obrigatorio=True,
                        dica="Define a faixa de comprimidos de dose fixa combinada (RHZE).",
                    ),
                ],
            ),
            WorkflowStep(
                id_etapa="etapa-diag-03",
                ordem=3,
                titulo="Diagnóstico e Forma Clínica da Tuberculose",
                descricao="Registro da forma clínica e método de confirmação diagnóstica basal.",
                us_relacionada="US-006",
                status=StepStatus.PENDENTE,
                obrigatoria=True,
                perguntas=[
                    ClinicalQuestion(
                        id="q-forma-clinica",
                        enunciado="Qual a forma clínica da TB ativa?",
                        campo="forma_clinica",
                        tipo_resposta="select",
                        opcoes=["Pulmonar", "Extrapulmonar", "Mista (Pulmonar + Extrapulmonar)"],
                        obrigatorio=True,
                    ),
                    ClinicalQuestion(
                        id="q-metodo-confirmacao",
                        enunciado="Qual método diagnóstico inicial foi realizado?",
                        campo="metodo_diagnostico",
                        tipo_resposta="select",
                        opcoes=[
                            "TRM-TB (Teste Rápido Molecular)",
                            "Baciloscopia de escarro (BAAR)",
                            "Cultura para micobactérias",
                            "Diagnóstico clínico-radiológico",
                            "Não disponível / Aguardando laudo",
                        ],
                        obrigatorio=True,
                        dica="Conforme RT-02, exames são opcionais e a indisponibilidade não impede o fluxo.",
                    ),
                    ClinicalQuestion(
                        id="q-resistencia-rif",
                        enunciado="Há detecção de resistência à Rifampicina no TRM-TB ou teste de sensibilidade?",
                        campo="resistencia_rifampicina",
                        tipo_resposta="radio",
                        opcoes=["Não detectada (TB Sensível)", "Detectada (TB-RR/MDR)", "Indeterminado / Não realizado"],
                        obrigatorio=True,
                    ),
                ],
            ),
            WorkflowStep(
                id_etapa="etapa-presc-04",
                ordem=4,
                titulo="Análise Técnica da Prescrição Inicial (RHZE)",
                descricao="Revisão dos itens obrigatórios, aprazamento e cálculo de dose de acordo com o peso.",
                us_relacionada="US-012, US-013, US-014",
                status=StepStatus.PENDENTE,
                obrigatoria=True,
                perguntas=[
                    ClinicalQuestion(
                        id="q-esquema-prescrito",
                        enunciado="Qual esquema de TB ativa está prescrito?",
                        campo="esquema_prescrito",
                        tipo_resposta="select",
                        opcoes=[
                            "RHZE Fase Intensiva (Comprimido 4 em 1 - DFC)",
                            "RHZ Pediátrico dispersível",
                            "Esquema Especial (Individualizado)",
                        ],
                        obrigatorio=True,
                    ),
                    ClinicalQuestion(
                        id="q-posologia-prescrita",
                        enunciado="Quantidade de comprimidos prescrita por tomada diária:",
                        campo="dose_comprimidos_dia",
                        tipo_resposta="number",
                        obrigatorio=True,
                        dica="Referência adulta: 20-35kg: 2 comp; 36-50kg: 3 comp; >50kg: 4 comp.",
                    ),
                ],
            ),
            WorkflowStep(
                id_etapa="etapa-cond-05",
                ordem=5,
                titulo="Condições Especiais e Medicamentos Concomitantes",
                descricao="Identificação de comorbidades (HIV, diabetes, hepatopatias) e possíveis interações.",
                us_relacionada="US-007, US-008",
                status=StepStatus.PENDENTE,
                obrigatoria=True,
                perguntas=[
                    ClinicalQuestion(
                        id="q-comorbidades",
                        enunciado="O paciente possui alguma condição clínica especial?",
                        campo="comorbidades",
                        tipo_resposta="checkbox",
                        opcoes=[
                            "Nenhuma informada",
                            "Infecção pelo HIV",
                            "Diabetes Mellitus",
                            "Hepatopatia crônica",
                            "Doença renal crônica",
                            "Gestante ou lactante",
                            "Uso problemático de álcool",
                        ],
                        obrigatorio=True,
                    ),
                ],
            ),
            WorkflowStep(
                id_etapa="etapa-transm-06",
                ordem=6,
                titulo="Transmissão e Investigação de Contatos",
                descricao="Orientações sobre uso de máscara nos primeiros 15 dias e convocação de contatos.",
                us_relacionada="US-041",
                status=StepStatus.PENDENTE,
                obrigatoria=True,
                perguntas=[
                    ClinicalQuestion(
                        id="q-contatos-domiciliares",
                        enunciado="Foram identificados contatos domiciliares para convocação à UBS?",
                        campo="investigacao_contatos",
                        tipo_resposta="radio",
                        opcoes=["Sim, contatos identificados e orientados", "Não há contatos próximos", "Pendente de investigação"],
                        obrigatorio=True,
                    ),
                ],
            ),
            WorkflowStep(
                id_etapa="etapa-disp-07",
                ordem=7,
                titulo="Primeira Dispensação e Orientações Basais",
                descricao="Registro de entrega dos medicamentos, orientações de tomada em jejum e data do retorno.",
                us_relacionada="US-034, US-035, US-039",
                status=StepStatus.PENDENTE,
                obrigatoria=True,
                perguntas=[
                    ClinicalQuestion(
                        id="q-orientacao-jejum",
                        enunciado="O paciente foi orientado sobre a tomada única matinal em jejum e a urina avermelhada?",
                        campo="orientacoes_fornecidas",
                        tipo_resposta="radio",
                        opcoes=["Sim, orientações confirmadas e compreendidas", "Parcialmente", "Não realizada"],
                        obrigatorio=True,
                    ),
                ],
            ),
        ]

    def _workflow_tb_em_curso(self, fase: Optional[TreatmentPhase]) -> list[WorkflowStep]:
        """Roteiro específico para Tuberculose Ativa - Paciente Já em Tratamento (Acompanhamento)."""
        return [
            WorkflowStep(
                id_etapa="etapa-retorno-01",
                ordem=1,
                titulo="Verificação Documental e Cartão de Tratamento",
                descricao="Checagem do registro de doses tomadas e continuidade da prescrição.",
                us_relacionada="US-003, US-028",
                status=StepStatus.EM_ANDAMENTO,
                obrigatoria=True,
                perguntas=[
                    ClinicalQuestion(
                        id="q-cartao-tdo",
                        enunciado="O cartão de tratamento / registro de TDO foi apresentado?",
                        campo="apresentou_cartao_tdo",
                        tipo_resposta="radio",
                        opcoes=["Sim", "Não", "Em formato digital"],
                        obrigatorio=True,
                    ),
                ],
            ),
            WorkflowStep(
                id_etapa="etapa-peso-fase-02",
                ordem=2,
                titulo="Acompanhamento Ponderal e Transição de Fase",
                descricao="Reavaliação do peso e confirmação da transição para fase de manutenção (RH).",
                us_relacionada="US-005, US-006, US-029",
                status=StepStatus.PENDENTE,
                obrigatoria=True,
                perguntas=[
                    ClinicalQuestion(
                        id="q-fase-atual",
                        enunciado="Em qual fase do tratamento o paciente se encontra neste atendimento?",
                        campo="fase_atual_atendimento",
                        tipo_resposta="select",
                        opcoes=[
                            "Fase Intensiva (1º ou 2º mês)",
                            "Transição para Fase de Manutenção (fim do 2º mês)",
                            "Fase de Manutenção (3º ao 6º mês)",
                        ],
                        obrigatorio=True,
                    ),
                    ClinicalQuestion(
                        id="q-peso-atual",
                        enunciado="Peso atual na consulta de retorno (kg):",
                        campo="peso_retorno_kg",
                        tipo_resposta="number",
                        obrigatorio=True,
                    ),
                ],
            ),
            WorkflowStep(
                id_etapa="etapa-adesao-03",
                ordem=3,
                titulo="Avaliação de Adesão e Interrupções",
                descricao="Rastreio de doses perdidas, motivos de esquecimento e risco de abandono.",
                us_relacionada="US-027",
                status=StepStatus.PENDENTE,
                obrigatoria=True,
                perguntas=[
                    ClinicalQuestion(
                        id="q-doses-perdidas",
                        enunciado="Houve perda ou esquecimento de doses no último mês?",
                        campo="doses_perdidas_mes",
                        tipo_resposta="select",
                        opcoes=[
                            "Nenhuma dose perdida (Adesão integral)",
                            "1 a 3 doses perdidas (Adesão moderada)",
                            "Mais de 3 doses perdidas ou interrupção prolongada",
                        ],
                        obrigatorio=True,
                    ),
                ],
            ),
            WorkflowStep(
                id_etapa="etapa-reacoes-04",
                ordem=4,
                titulo="Rastreamento de Reações Adversas e Toxicidade",
                descricao="Diferenciação entre sintomas menores comuns e sinais de alarme hepatotóxicos.",
                us_relacionada="US-023, US-024",
                status=StepStatus.PENDENTE,
                obrigatoria=True,
                perguntas=[
                    ClinicalQuestion(
                        id="q-sinais-alerta",
                        enunciado="O paciente relata icterícia (olhos amarelos), vômitos intensos, dor abdominal ou febre?",
                        campo="reacoes_maiores_alerta",
                        tipo_resposta="radio",
                        opcoes=["Não apresenta sinais de alarme", "Sim (Possível hepatotoxicidade - Requer avaliação médica urgente)"],
                        obrigatorio=True,
                    ),
                    ClinicalQuestion(
                        id="q-reacoes-menores",
                        enunciado="Presença de reações menores (náuseas leves, queimação, artralgia leve):",
                        campo="reacoes_menores",
                        tipo_resposta="radio",
                        opcoes=["Ausentes", "Presentes (Manejo farmacêutico local orientado)"],
                        obrigatorio=True,
                    ),
                ],
            ),
            WorkflowStep(
                id_etapa="etapa-disp-retorno-05",
                ordem=5,
                titulo="Dispensação de Continuidade e Próximo Retorno",
                descricao="Cálculo de quantidade para 30 dias de cobertura e agendamento da próxima consulta.",
                us_relacionada="US-034, US-035, US-030",
                status=StepStatus.PENDENTE,
                obrigatoria=True,
                perguntas=[
                    ClinicalQuestion(
                        id="q-dispensar-retorno",
                        enunciado="Decisão farmacêutica quanto à dispensação de continuidade:",
                        campo="decisao_dispensacao_retorno",
                        tipo_resposta="select",
                        opcoes=[
                            "Dispensar normalmente (Tratamento seguro e regular)",
                            "Dispensar com encaminhamento à equipe",
                            "Não dispensar (Sinal de toxicidade ou divergência grave identificada)",
                        ],
                        obrigatorio=True,
                    ),
                ],
            ),
        ]

    def _workflow_tb_concluido(self) -> list[WorkflowStep]:
        """Roteiro específico para Tuberculose Ativa - Tratamento Concluído / Encerramento."""
        return [
            WorkflowStep(
                id_etapa="etapa-desfecho-01",
                ordem=1,
                titulo="Avaliação do Desfecho Terapêutico",
                descricao="Registro formal da conclusão e confirmação do desfecho pela equipe assistencial.",
                us_relacionada="US-043",
                status=StepStatus.EM_ANDAMENTO,
                obrigatoria=True,
                perguntas=[
                    ClinicalQuestion(
                        id="q-tipo-desfecho",
                        enunciado="Qual o desfecho do caso registrado pela equipe de saúde?",
                        campo="desfecho_clinico",
                        tipo_resposta="select",
                        opcoes=[
                            "Cura (Clínica e com baciloscopias negativas comprovadas)",
                            "Tratamento Completo (Sem comprovação laboratorial formal mas remissão total dos sintomas)",
                            "Falência de Tratamento",
                            "Abandono do Tratamento",
                            "Transferência de Unidade",
                        ],
                        obrigatorio=True,
                    ),
                ],
            ),
            WorkflowStep(
                id_etapa="etapa-total-doses-02",
                ordem=2,
                titulo="Conferência de Doses Totais Cumpridas",
                descricao="Verificação se o paciente completou as doses previstas (mínimo de 180 doses no esquema padrão).",
                us_relacionada="US-027, US-028",
                status=StepStatus.PENDENTE,
                obrigatoria=True,
                perguntas=[
                    ClinicalQuestion(
                        id="q-doses-totais",
                        enunciado="O número total de tomadas planejadas foi atingido integralmente?",
                        campo="doses_totais_completadas",
                        tipo_resposta="radio",
                        opcoes=["Sim, total de doses concluído", "Não, tratamento interrompido precocemente"],
                        obrigatorio=True,
                    ),
                ],
            ),
            WorkflowStep(
                id_etapa="etapa-alta-03",
                ordem=3,
                titulo="Orientações de Alta e Vigilância Pós-Tratamento",
                descricao="Instrução do paciente sobre sinais de recidiva e fechamento do prontuário.",
                us_relacionada="US-037, US-039",
                status=StepStatus.PENDENTE,
                obrigatoria=True,
                perguntas=[
                    ClinicalQuestion(
                        id="q-alta-orientada",
                        enunciado="O paciente foi orientado sobre quando retornar imediatamente em caso de tosse recorrente?",
                        campo="orientacoes_alta_fornecidas",
                        tipo_resposta="radio",
                        opcoes=["Sim, orientações de alta concluídas", "Não realizada"],
                        obrigatorio=True,
                    ),
                ],
            ),
        ]

    def _workflow_iltb_iniciando(self, fase: Optional[TreatmentPhase]) -> list[WorkflowStep]:
        """Roteiro específico para ILTB (TPT) - Paciente Iniciando Profilaxia."""
        return [
            WorkflowStep(
                id_etapa="etapa-iltb-ind-01",
                ordem=1,
                titulo="Verificação Documental e Indicação do TPT",
                descricao="Confirmação da indicação profilática e documentação da prescrição.",
                us_relacionada="US-003, US-019",
                status=StepStatus.EM_ANDAMENTO,
                obrigatoria=True,
                perguntas=[
                    ClinicalQuestion(
                        id="q-criterio-iltb",
                        enunciado="Qual o critério de indicação para o Tratamento Preventivo da Tuberculose (TPT)?",
                        campo="criterio_indicacao_tpt",
                        tipo_resposta="select",
                        opcoes=[
                            "Contato de pessoa com TB pulmonar ativa",
                            "Pessoa Vivendo com HIV (PVHIV) com indicação clínica",
                            "PPD / IGRA reator em pessoa com comorbidade/imunossupressão",
                            "Candidato a uso de biológicos ou imunossupressores",
                        ],
                        obrigatorio=True,
                    ),
                ],
            ),
            WorkflowStep(
                id_etapa="etapa-iltb-exclusao-02",
                ordem=2,
                titulo="Exclusão Rigorosa de Tuberculose Ativa",
                descricao="Regra de segurança clínica obrigatória: TPT não pode ser iniciado se houver suspeita de doença ativa.",
                us_relacionada="US-006, US-019",
                status=StepStatus.PENDENTE,
                obrigatoria=True,
                perguntas=[
                    ClinicalQuestion(
                        id="q-sintomas-tb-ativa",
                        enunciado="O paciente apresenta tosse há mais de 2 semanas, febre, perda de peso ou sudorese noturna?",
                        campo="sintomas_tb_ativa_presentes",
                        tipo_resposta="radio",
                        opcoes=[
                            "Não (Paciente assintomático respiratório - Seguro iniciar TPT)",
                            "Sim (Atenção: Suspeita de TB ativa! Suspender TPT e encaminhar para investigação)",
                        ],
                        obrigatorio=True,
                        dica="Se houver suspeita de TB ativa, não iniciar monoterapia para evitar indução de resistência.",
                    ),
                ],
            ),
            WorkflowStep(
                id_etapa="etapa-iltb-esquema-03",
                ordem=3,
                titulo="Esquema Profilático Prescrito e Dose",
                descricao="Seleção do regime de TPT (3HP, 1HP, 6H ou 4R) e validação da posologia.",
                us_relacionada="US-013, US-014",
                status=StepStatus.PENDENTE,
                obrigatoria=True,
                perguntas=[
                    ClinicalQuestion(
                        id="q-esquema-tpt",
                        enunciado="Qual o regime de Tratamento Preventivo prescrito?",
                        campo="esquema_tpt_prescrito",
                        tipo_resposta="select",
                        opcoes=[
                            "3HP (Rifapentina + Isoniazida - 12 doses semanais)",
                            "1HP (Rifapentina + Isoniazida - 28 doses diárias)",
                            "6H (Isoniazida monoterapia diária - 180 doses)",
                            "4R (Rifampicina monoterapia diária - 120 doses)",
                        ],
                        obrigatorio=True,
                    ),
                ],
            ),
            WorkflowStep(
                id_etapa="etapa-iltb-orient-04",
                ordem=4,
                titulo="Orientações sobre Não Transmissão e Adesão",
                descricao="Reforço de que ILTB não é transmissível e esclarecimento das diferenças para TB ativa.",
                us_relacionada="US-039, US-041",
                status=StepStatus.PENDENTE,
                obrigatoria=True,
                perguntas=[
                    ClinicalQuestion(
                        id="q-iltb-nao-transmite",
                        enunciado="Foi esclarecido ao paciente que ILTB é uma infecção latente que NÃO transmite e não exige isolamento?",
                        campo="esclarecido_nao_transmissao",
                        tipo_resposta="radio",
                        opcoes=["Sim, paciente esclarecido", "Não realizado"],
                        obrigatorio=True,
                    ),
                ],
            ),
        ]

    def _workflow_iltb_em_curso(self, fase: Optional[TreatmentPhase]) -> list[WorkflowStep]:
        """Roteiro específico para ILTB (TPT) - Acompanhamento em curso."""
        return [
            WorkflowStep(
                id_etapa="etapa-iltb-ret-01",
                ordem=1,
                titulo="Monitoramento de Adesão ao TPT",
                descricao="Contagem de doses tomadas (semanais ou diárias) e verificação de esquecimentos.",
                us_relacionada="US-027",
                status=StepStatus.EM_ANDAMENTO,
                obrigatoria=True,
                perguntas=[
                    ClinicalQuestion(
                        id="q-tpt-doses-tomadas",
                        enunciado="O paciente completou as doses previstas para o período?",
                        campo="tpt_adesao_regular",
                        tipo_resposta="radio",
                        opcoes=["Sim, tomada pontual", "Houve atraso de doses", "Interrupção"],
                        obrigatorio=True,
                    ),
                ],
            ),
            WorkflowStep(
                id_etapa="etapa-iltb-seg-02",
                ordem=2,
                titulo="Avaliação de Tolerabilidade e Toxicidade",
                descricao="Checagem de náuseas, dor epigástrica e sintomas hepáticos.",
                us_relacionada="US-023, US-024",
                status=StepStatus.PENDENTE,
                obrigatoria=True,
                perguntas=[
                    ClinicalQuestion(
                        id="q-tpt-tolerancia",
                        enunciado="Presença de sintomas de intolerância ou reações adversas:",
                        campo="tpt_reacoes_adversas",
                        tipo_resposta="radio",
                        opcoes=["Boa tolerabilidade sem queixas", "Reações leves orientadas", "Sintoma suspeito de hepatite"],
                        obrigatorio=True,
                    ),
                ],
            ),
        ]

    def _workflow_iltb_concluido(self) -> list[WorkflowStep]:
        """Roteiro específico para ILTB (TPT) - Encerramento."""
        return [
            WorkflowStep(
                id_etapa="etapa-iltb-alta-01",
                ordem=1,
                titulo="Conclusão do Tratamento Preventivo",
                descricao="Registro de encerramento do TPT e declaração de proteção terapêutica.",
                us_relacionada="US-043",
                status=StepStatus.EM_ANDAMENTO,
                obrigatoria=True,
                perguntas=[
                    ClinicalQuestion(
                        id="q-tpt-cumprido",
                        enunciado="O paciente completou o número total de doses necessárias para proteção?",
                        campo="tpt_total_doses_completas",
                        tipo_resposta="radio",
                        opcoes=["Sim, TPT concluído com sucesso", "Não, tratamento incompleto"],
                        obrigatorio=True,
                    ),
                ],
            ),
        ]

    def start_attendance(
        self,
        farmaceutico: ProfessionalUser,
        tipo_cuidado: CareType,
        status_tratamento: TreatmentStatus,
        fase_tratamento: Optional[TreatmentPhase] = None,
        observacoes_iniciais: Optional[str] = None,
    ) -> Attendance:
        """
        Inicia um novo atendimento clínico (HU2 / US-002).
        Valida que o usuário possui conta autorizada e ativa (HU1 / US-001).
        """
        pode_acessar, msg = farmaceutico.pode_acessar_atendimentos()
        if not pode_acessar:
            raise PermissionError(f"Não é permitido abrir atendimento: {msg}")

        attendance_id = self.repo.generate_attendance_id()
        roteiro = self.build_tailored_workflow(
            tipo_cuidado=tipo_cuidado,
            status_tratamento=status_tratamento,
            fase_tratamento=fase_tratamento,
        )

        attendance = Attendance(
            id=attendance_id,
            farmaceutico_id=farmaceutico.id,
            farmaceutico_nome=farmaceutico.nome,
            unidade=farmaceutico.unidade,
            tipo_cuidado=tipo_cuidado,
            status_tratamento=status_tratamento,
            fase_tratamento=fase_tratamento,
            observacoes_iniciais=observacoes_iniciais,
            status=AttendanceStatus.EM_ANDAMENTO,
            data_inicio=datetime.now(timezone.utc),
            roteiro=roteiro,
            dados_coletados={},
        )

        salvo = self.repo.save_attendance(attendance)

        # Evento de auditoria exigido por US-048 / RT-03 para o início de atendimento
        self.auditor.log_event(
            acao=AuditAction.ATENDIMENTO_INICIADO,
            ator=farmaceutico,
            recurso_tipo="atendimento",
            recurso_id=attendance.id,
            detalhes={
                "tipo_cuidado": tipo_cuidado.value,
                "status_tratamento": status_tratamento.value,
                "fase_tratamento": fase_tratamento.value if fase_tratamento else None,
                "qtd_etapas_roteiro": len(roteiro),
            },
        )

        return salvo

    def get_attendance(self, attendance_id: str, usuario: ProfessionalUser) -> Optional[Attendance]:
        """Recupera atendimento garantindo isolamento por unidade do usuário."""
        attendance = self.repo.get_attendance(attendance_id)
        if not attendance:
            return None

        # Isolamento por unidade institucional (RT-03 / US-001)
        if attendance.unidade != usuario.unidade and usuario.perfil != UserRole.AUDITOR_GESTOR:
            raise PermissionError("Acesso negado: o atendimento pertence a outra unidade de saúde.")

        return attendance

    def list_attendances(self, usuario: ProfessionalUser) -> list[Attendance]:
        """Lista os atendimentos da unidade do usuário."""
        # Se for auditor, pode listar todos ou filtrar pela unidade dele
        return self.repo.list_attendances(unidade=usuario.unidade if usuario.perfil != UserRole.AUDITOR_GESTOR else None)


attendance_service = AttendanceService()
