"""
Domínio de Auditoria do Atendimento e Acesso (US-048 / RT-03).

Critérios:
- Rastreamento de acessos, habilitações, revogações e inícios de atendimento.
- Separação entre logs de auditoria clínica/governança e logs técnicos.
- Minimização de dados: nunca registrar senhas, nomes ou dados pessoais sensíveis nos logs de auditoria.
"""

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from pydantic import BaseModel, Field


class AuditAction(str, Enum):
    LOGIN_SUCESSO = "LOGIN_SUCESSO"
    LOGIN_FALHA = "LOGIN_FALHA"
    ACESSO_NEGADO = "ACESSO_NEGADO"
    AVISO_PRIVACIDADE_ACEITO = "AVISO_PRIVACIDADE_ACEITO"
    CONTA_CRIADA = "CONTA_CRIADA"
    CONTA_HABILITADA = "CONTA_HABILITADA"
    CONTA_REVOGADA = "CONTA_REVOGADA"
    ATENDIMENTO_INICIADO = "ATENDIMENTO_INICIADO"
    ATENDIMENTO_VISUALIZADO = "ATENDIMENTO_VISUALIZADO"
    ATENDIMENTO_ATUALIZADO = "ATENDIMENTO_ATUALIZADO"


class AuditLog(BaseModel):
    """Registro de evento de auditoria protegido."""
    id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    acao: AuditAction
    ator_id: str
    ator_nome: str
    ator_perfil: str
    unidade: str
    recurso_tipo: str
    recurso_id: str
    detalhes: dict[str, Any] = Field(default_factory=dict)
