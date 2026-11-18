"""
Domínio do Atendimento Farmacêutico e Roteamento Clínico (HU2 / US-002).

Conforme US-002, RT-01, RT-02 e Materiais Técnicos de Dispensação:
- Seleção de Cuidado: TB ativa vs ILTB (Tratamento Preventivo da Tuberculose).
- Status do Tratamento: Iniciando, Em curso (Já em tratamento), Concluído.
- Identificador Interno do Atendimento (pseudonimização, sem exigir CPF/nome completo na abertura).
- Determinação do Roteiro Dinâmico de Etapas e Perguntas Clínicas compatíveis com a situação informada.
"""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field


class CareType(str, Enum):
    TB_ATIVA = "TB_ATIVA"
    ILTB = "ILTB"  # Infecção Latente por Tuberculose (TPT)


class TreatmentStatus(str, Enum):
    INICIANDO = "INICIANDO"
    EM_CURSO = "EM_CURSO"
    CONCLUIDO = "CONCLUIDO"


class TreatmentPhase(str, Enum):
    # Para TB Ativa
    INTENSIVA = "INTENSIVA"        # 2 meses (ex: RHZE)
    MANUTENCAO = "MANUTENCAO"      # 4 meses (ex: RH)
    ENCERRAMENTO = "ENCERRAMENTO"  # Conclusão do tratamento
    
    # Para ILTB / TPT
    ILTB_3HP = "ILTB_3HP"          # Rifapentina + Isoniazida semanal (12 doses)
    ILTB_1HP = "ILTB_1HP"          # Rifapentina + Isoniazida diário (28 doses)
    ILTB_6H = "ILTB_6H"            # Isoniazida monoterapia (180 doses)
    ILTB_9H = "ILTB_9H"            # Isoniazida monoterapia (270 doses)
    ILTB_4R = "ILTB_4R"            # Rifampicina monoterapia (120 doses)
    OUTRO_ESPECIAL = "OUTRO_ESPECIAL"


class AttendanceStatus(str, Enum):
    EM_ANDAMENTO = "EM_ANDAMENTO"
    CONCLUIDO = "CONCLUIDO"
    CANCELADO = "CANCELADO"


class StepStatus(str, Enum):
    PENDENTE = "pendente"
    EM_ANDAMENTO = "em_andamento"
    CONCLUIDO = "concluido"
    NAO_APLICAVEL = "nao_aplicavel"


class ClinicalQuestion(BaseModel):
    """Pergunta clínica estruturada adaptada ao tipo de cuidado e status."""
    id: str
    enunciado: str
    campo: str
    tipo_resposta: str  # "select", "radio", "text", "number", "checkbox"
    opcoes: list[str] = Field(default_factory=list)
    obrigatorio: bool = True
    dica: Optional[str] = None
    fonte_referencia: Optional[str] = None


class WorkflowStep(BaseModel):
    """Etapa do roteiro clínico."""
    id_etapa: str
    ordem: int
    titulo: str
    descricao: str
    us_relacionada: str  # Ex: US-003, US-005, US-012, etc.
    status: StepStatus = StepStatus.PENDENTE
    obrigatoria: bool = True
    perguntas: list[ClinicalQuestion] = Field(default_factory=list)


class Attendance(BaseModel):
    """Entidade central do Atendimento Clínico Farmacêutico."""
    id: str  # Ex: "ATD-2026-0001"
    farmaceutico_id: str
    farmaceutico_nome: str
    unidade: str
    tipo_cuidado: CareType
    status_tratamento: TreatmentStatus
    fase_tratamento: Optional[TreatmentPhase] = None
    observacoes_iniciais: Optional[str] = None
    status: AttendanceStatus = AttendanceStatus.EM_ANDAMENTO
    data_inicio: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    data_fim: Optional[datetime] = None
    roteiro: list[WorkflowStep] = Field(default_factory=list)
    dados_coletados: dict[str, Any] = Field(default_factory=dict)
