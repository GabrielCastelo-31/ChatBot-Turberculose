"""
Rotas de Auditoria de Acessos e Operações (US-048 / RT-03).
"""

from typing import Optional
from fastapi import APIRouter, Depends, Query

from src.api.deps import get_current_user
from src.domain.audit import AuditAction, AuditLog
from src.domain.user import ProfessionalUser
from src.services.audit_service import audit_service

router = APIRouter(prefix="/api/audit", tags=["Auditoria e Rastreabilidade"])


@router.get("/logs", response_model=list[AuditLog])
def list_audit_logs(
    recurso_id: Optional[str] = Query(None, description="Filtrar por ID do recurso auditado"),
    acao: Optional[AuditAction] = Query(None, description="Filtrar por tipo de ação"),
    user: ProfessionalUser = Depends(get_current_user),
):
    """
    Consulta trilha de auditoria protegida (US-048).
    Permitido para auditor, gestor ou profissional visualizando histórico de sua atuação.
    """
    return audit_service.list_logs(recurso_id=recurso_id, acao=acao)
