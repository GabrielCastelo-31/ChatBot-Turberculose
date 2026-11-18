"""
Serviço de Auditoria (US-048 / RT-03).
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from src.domain.audit import AuditAction, AuditLog
from src.domain.user import ProfessionalUser
from src.storage.repository import Repository, repo


class AuditService:
    def __init__(self, repository: Repository = repo):
        self.repo = repository

    def log_event(
        self,
        acao: AuditAction,
        ator: ProfessionalUser,
        recurso_tipo: str,
        recurso_id: str,
        detalhes: Optional[dict[str, Any]] = None,
    ) -> AuditLog:
        """
        Registra evento de auditoria protegido sem dados sensíveis (RT-01/RT-03/US-048).
        """
        log = AuditLog(
            id=f"aud-{uuid.uuid4().hex[:12]}",
            timestamp=datetime.now(timezone.utc),
            acao=acao,
            ator_id=ator.id,
            ator_nome=ator.nome,
            ator_perfil=ator.perfil.value,
            unidade=ator.unidade,
            recurso_tipo=recurso_tipo,
            recurso_id=recurso_id,
            detalhes=detalhes or {},
        )
        return self.repo.add_audit_log(log)

    def list_logs(
        self,
        recurso_id: Optional[str] = None,
        acao: Optional[AuditAction] = None,
    ) -> list[AuditLog]:
        return self.repo.list_audit_logs(recurso_id=recurso_id, acao=acao)


audit_service = AuditService()
