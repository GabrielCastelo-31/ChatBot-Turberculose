"""
Rotas de Início e Roteamento de Atendimento Farmacêutico (HU2 / US-002).
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from src.api.deps import get_current_user
from src.domain.attendance import Attendance, CareType, TreatmentPhase, TreatmentStatus, WorkflowStep
from src.domain.user import ProfessionalUser
from src.services.attendance_service import attendance_service

router = APIRouter(prefix="/api/attendances", tags=["Atendimento Clínico e Roteamento"])


class StartAttendanceRequest(BaseModel):
    tipo_cuidado: CareType = Field(..., description="TB_ATIVA ou ILTB")
    status_tratamento: TreatmentStatus = Field(..., description="INICIANDO, EM_CURSO ou CONCLUIDO")
    fase_tratamento: Optional[TreatmentPhase] = Field(None, description="Fase clínica do tratamento")
    observacoes_iniciais: Optional[str] = Field(None, description="Observações iniciais do acolhimento")


class PreviewWorkflowRequest(BaseModel):
    tipo_cuidado: CareType
    status_tratamento: TreatmentStatus
    fase_tratamento: Optional[TreatmentPhase] = None


@router.post("", response_model=Attendance, status_code=status.HTTP_201_CREATED)
def start_attendance(
    payload: StartAttendanceRequest,
    user: ProfessionalUser = Depends(get_current_user),
):
    """
    Inicia um novo atendimento clínico (HU2 / US-002).
    Abre o fluxo correspondente com etapas e regras compatíveis com a situação informada.
    """
    try:
        attendance = attendance_service.start_attendance(
            farmaceutico=user,
            tipo_cuidado=payload.tipo_cuidado,
            status_tratamento=payload.status_tratamento,
            fase_tratamento=payload.fase_tratamento,
            observacoes_iniciais=payload.observacoes_iniciais,
        )
        return attendance
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Erro ao iniciar atendimento: {str(e)}")


@router.post("/preview-workflow", response_model=list[WorkflowStep])
def preview_workflow(
    payload: PreviewWorkflowRequest,
    user: ProfessionalUser = Depends(get_current_user),
):
    """
    Simula e visualiza o roteiro dinâmico de etapas e perguntas antes da criação formal.
    """
    return attendance_service.build_tailored_workflow(
        tipo_cuidado=payload.tipo_cuidado,
        status_tratamento=payload.status_tratamento,
        fase_tratamento=payload.fase_tratamento,
    )


@router.get("", response_model=list[Attendance])
def list_attendances(user: ProfessionalUser = Depends(get_current_user)):
    """Lista todos os atendimentos da unidade de saúde vinculada ao usuário."""
    return attendance_service.list_attendances(user)


@router.get("/{attendance_id}", response_model=Attendance)
def get_attendance(
    attendance_id: str,
    user: ProfessionalUser = Depends(get_current_user),
):
    """Recupera detalhes de um atendimento garantindo isolamento por unidade de saúde."""
    try:
        attendance = attendance_service.get_attendance(attendance_id, user)
        if not attendance:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Atendimento não encontrado.")
        return attendance
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
