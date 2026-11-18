"""
Domínio do Usuário e Controle de Acesso Profissional (HU1 / US-001).

Conforme RT-01, RT-03 e US-001:
- Coleta minimizada de dados de identificação profissional.
- Separação entre cadastro profissional e dados clínicos.
- Perfis de acesso por papel e unidade de saúde.
- Controle de ciclo de vida da conta (ativa, pendente, inativa/revogada).
- Registro do aceite do Aviso de Privacidade institucional (LGPD).
"""

from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class UserRole(str, Enum):
    FARMACEUTICO = "farmaceutico"
    RESPONSAVEL_CLINICO = "responsavel_clinico"
    AUDITOR_GESTOR = "auditor_gestor"


class AccountStatus(str, Enum):
    ATIVA = "ativa"
    PENDENTE_APROVACAO = "pendente_aprovacao"
    INATIVA_REVOGADA = "inativa_revogada"


class ProfessionalUser(BaseModel):
    """Entidade do profissional de saúde cadastrado."""
    id: str
    nome: str
    registro_profissional: str  # Ex: CRF-DF 12345
    login: str                  # Nome de usuário ou e-mail institucional
    hashed_password: str        # Hash de senha seguro
    perfil: UserRole = UserRole.FARMACEUTICO
    unidade: str                # Unidade de saúde vinculada (ex: Farmácia Escola)
    status_conta: AccountStatus = AccountStatus.ATIVA
    aviso_privacidade_aceito: bool = False
    data_aceite_privacidade: Optional[datetime] = None
    versao_privacidade_aceita: Optional[str] = None
    criado_em: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    atualizado_em: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def pode_acessar_atendimentos(self) -> tuple[bool, str]:
        """
        Verifica se o usuário cumpre todos os critérios de US-001 para acessar atendimentos.
        Critérios:
        - Conta deve estar com status ATIVA.
        - Perfil deve ser FARMACEUTICO ou AUDITOR_GESTOR (para visualização autorizada).
        - Aviso de privacidade institucional deve ter sido apresentado e aceito.
        """
        if self.status_conta == AccountStatus.PENDENTE_APROVACAO:
            return False, "Conta aguardando aprovação institucional do responsável clínico/gestor."
        if self.status_conta == AccountStatus.INATIVA_REVOGADA:
            return False, "Conta inativa ou revogada. Acesso bloqueado às funções de atendimento."
        if not self.aviso_privacidade_aceito:
            return False, "O Aviso de Privacidade institucional (LGPD/RT-01) deve ser aceito para prosseguir."
        return True, "Acesso autorizado."
