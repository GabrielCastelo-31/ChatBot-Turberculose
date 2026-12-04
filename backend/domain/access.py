"""Domínio puro de identidade profissional, política de privacidade e governança de acesso."""
from __future__ import annotations
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID
from .atendimento import ConflictError, InputError, text_value

ACCESS_TOKEN_AGE = timedelta(minutes=15)
REFRESH_TOKEN_AGE = timedelta(hours=8)
LOCKOUT_DURATION = timedelta(minutes=15)
MAX_LOGIN_FAILURES = 5
PROFILE_COLUMNS = ("id", "login", "unidade_id", "papel", "estado", "politica_lida")
CLINICAL_ROLES = frozenset({"farmaceutico", "admin"})
ADMIN_ROLES = frozenset({"admin", "admin_mestre"})

STATUS_DENIAL_MESSAGES = {
    "pendente": "Solicitação pendente de aprovação pela unidade.",
    "rejeitada": "Solicitação de conta rejeitada. Procure o administrador da unidade.",
    "revogada": "Conta revogada. Procure o administrador da unidade.",
}


class AccessError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class PrivacyPolicy:
    versao: str
    aviso: str
    canal: str


@dataclass(frozen=True)
class Professional:
    id: UUID
    login: str
    unidade_id: str
    papel: str
    estado: str
    politica_lida: str | None

    @classmethod
    def from_row(cls, row: dict) -> Professional:
        return cls(**{key: row[key] for key in PROFILE_COLUMNS})


@dataclass(frozen=True)
class AccountCredentials:
    profile: Professional
    senha_hash: str
    falhas: int
    bloqueado_ate: datetime | None


@dataclass(frozen=True)
class SessionTokens:
    access_token: str
    refresh_token: str
    refresh_jti: str
    expires_at: datetime


@dataclass(frozen=True)
class TokenClaims:
    account_id: UUID
    session_id: UUID
    jti: str


def login_key(value: str) -> str:
    cleaned = text_value(value, "Identificador profissional", 80).lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9._@+-]{2,79}", cleaned):
        raise InputError("Use um identificador de 3 a 80 caracteres, sem espaços ou acentos.")
    return cleaned


def validate_new_password(password: str, login: str) -> str:
    if not isinstance(password, str) or not 12 <= len(password) <= 128:
        raise InputError("A senha deve ter de 12 a 128 caracteres.")
    if not password.strip():
        raise InputError("A senha não pode conter apenas espaços.")
    if password.strip().lower() == login.lower():
        raise InputError("A senha não pode ser igual ao identificador profissional.")
    try:
        password.encode()
    except UnicodeError:
        raise InputError("Senha inválida.") from None
    return password


def decide_account_review(
    actor: Professional,
    target: Professional | None,
    action: str,
    role: str | None = None,
) -> tuple[str, str, str] | None:
    """Valida escopo administrativo, hierarquia e transição de conta (US-051)."""
    if (
        target is None
        or target.id == actor.id
        or target.papel == "admin_mestre"
        or (
            actor.papel == "admin"
            and (target.unidade_id != actor.unidade_id or target.papel != "farmaceutico")
        )
    ):
        raise AccessError(403, "Conta fora do seu escopo de administração.")

    transitions = {
        "aprovar": ({"pendente", "rejeitada", "revogada"}, "aprovada"),
        "rejeitar": ({"pendente"}, "rejeitada"),
        "revogar": ({"aprovada"}, "revogada"),
    }
    if action == "papel":
        if actor.papel != "admin_mestre" or target.estado != "aprovada" or role not in CLINICAL_ROLES:
            raise AccessError(403, "Alteração de papel indisponível.")
        field, old, new = "papel", target.papel, role
    elif action in transitions:
        allowed, new = transitions[action]
        field, old = "estado", target.estado
        if old != new and old not in allowed:
            raise ConflictError("A conta mudou de situação. Atualize a lista.")
    else:
        raise InputError("Ação administrativa inválida.")
    if old == new:
        return None
    return field, old, new
