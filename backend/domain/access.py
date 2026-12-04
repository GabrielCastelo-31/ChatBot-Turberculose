"""Domínio puro e casos de uso de identidade profissional, sessões e governança de acesso."""
from __future__ import annotations
import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from threading import BoundedSemaphore
from typing import Callable, Protocol
from uuid import UUID, uuid4
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher
from .atendimento import ConflictError, InputError, text_value

ACCESS_TOKEN_AGE = timedelta(minutes=15)
REFRESH_TOKEN_AGE = timedelta(hours=8)
LOCKOUT_DURATION = timedelta(minutes=15)
MAX_LOGIN_FAILURES = 5
PASSWORD_SLOTS = BoundedSemaphore(4)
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

    @classmethod
    def configured(cls) -> PrivacyPolicy | None:
        raw = os.getenv("TB_POLITICA_PRIVACIDADE")
        if not raw:
            return None
        values = json.loads(raw)
        policy = cls(**values)
        if not all(isinstance(value, str) and value.strip() for value in asdict(policy).values()):
            raise ValueError("Política de privacidade incompleta")
        return policy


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


class PasswordHasher(Protocol):
    def hash(self, password: str) -> str: ...
    def verify(self, password: str, stored: str) -> bool: ...
    def dummy_verify(self, password: str) -> None: ...


class TokenProvider(Protocol):
    def issue_tokens(self, account_id: UUID, session_id: UUID) -> SessionTokens: ...
    def verify_access_token(
        self,
        token: str | None,
        *,
        csrf_token: str | None = None,
        verify_csrf: bool = False,
    ) -> TokenClaims: ...
    def verify_refresh_token(
        self,
        token: str | None,
        *,
        csrf_token: str | None = None,
        verify_csrf: bool = True,
    ) -> TokenClaims: ...
    def extract_session_id(
        self,
        access_token: str | None,
        refresh_token: str | None,
        *,
        csrf_token: str | None = None,
        verify_csrf: bool = True,
    ) -> UUID | None: ...


class AccessRepository(Protocol):
    def list_units(self) -> list[dict]: ...
    def add_unit(self, code: str, name: str) -> None: ...
    def create_account(
        self,
        profile: Professional,
        senha_hash: str,
        *,
        privacy_version: str,
    ) -> bool: ...
    def bootstrap_master(self, profile: Professional, senha_hash: str) -> None: ...
    def get_credentials(self, login: str) -> AccountCredentials | None: ...
    def record_failed_login(
        self,
        account_id: UUID,
        now: datetime,
        lock_duration: timedelta,
        max_failures: int,
    ) -> None: ...
    def complete_login(
        self,
        account_id: UUID,
        session_id: UUID,
        refresh_jti: str,
        now: datetime,
        expires_at: datetime,
    ) -> tuple[Professional, bool]: ...
    def get_session_account(self, session_id: UUID, account_id: UUID, now: datetime) -> Professional | None: ...
    def rotate_session(
        self,
        session_id: UUID,
        account_id: UUID,
        expected_refresh_jti: str,
        new_refresh_jti: str,
        now: datetime,
    ) -> Professional | None: ...
    def delete_session(self, session_id: UUID) -> None: ...
    def acknowledge_privacy(self, actor: Professional, version: str) -> None: ...
    def list_accounts(self, actor: Professional) -> list[dict]: ...
    def apply_account_review(
        self,
        actor: Professional,
        target_id: UUID,
        decide: Callable[[Professional, Professional | None], tuple[str, str, str] | None],
    ) -> None: ...
    def assign_legacy_visit(self, actor: Professional, public_id: UUID, unit: str) -> None: ...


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


class Argon2PasswordHasher:
    """Derivação Argon2id via pwdlib[argon2] com proteção de concorrência e timing shield."""

    def __init__(self):
        self._engine = PasswordHash((Argon2Hasher(),))
        self._dummy_hash: str | None = None

    def _validate_raw(self, password: str) -> None:
        if not isinstance(password, str) or not 12 <= len(password) <= 128:
            raise InputError("A senha deve ter de 12 a 128 caracteres.")
        try:
            password.encode()
        except UnicodeError:
            raise InputError("Senha inválida.") from None

    def _run_guarded(self, fn: Callable[[], object]):
        if not PASSWORD_SLOTS.acquire(blocking=False):
            raise AccessError(429, "Muitas solicitações. Tente novamente em instantes.")
        try:
            return fn()
        finally:
            PASSWORD_SLOTS.release()

    def hash(self, password: str) -> str:
        self._validate_raw(password)
        return self._run_guarded(lambda: self._engine.hash(password))

    def verify(self, password: str, stored: str) -> bool:
        self._validate_raw(password)
        return bool(self._run_guarded(lambda: self._engine.verify(password, stored)))

    def dummy_verify(self, password: str) -> None:
        self._validate_raw(password)
        if self._dummy_hash is None:
            self._dummy_hash = self._engine.hash("dummy-timing-shield-2026")
        self._run_guarded(lambda: self._engine.verify(password, self._dummy_hash))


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


class AccessService:
    """Casos de uso de acesso profissional isolados de AuthX, SQLAlchemy e HTTP (ADR-0001)."""

    def __init__(
        self,
        repo: AccessRepository,
        policy: PrivacyPolicy | None,
        *,
        tokens: TokenProvider | None = None,
        hasher: PasswordHasher | None = None,
        clock: Callable[[], datetime] | None = None,
    ):
        self.repo = repo
        self.policy = policy
        self.tokens = tokens
        self.hasher = hasher or Argon2PasswordHasher()
        self.clock = clock or (lambda: datetime.now(UTC))

    def _require_tokens(self) -> TokenProvider:
        if self.tokens is None:
            raise RuntimeError("TokenProvider não configurado para operações de sessão.")
        return self.tokens

    def require_policy(self) -> PrivacyPolicy:
        if self.policy is None:
            raise AccessError(503, "A instituição ainda não habilitou o acesso assistencial.")
        return self.policy

    def units(self) -> list[dict]:
        return self.repo.list_units()

    def register(self, login: str, password: str, unit: str, policy_version: str) -> None:
        policy = self.require_policy()
        if policy_version != policy.versao:
            raise InputError("Leia a versão atual do aviso de privacidade.")
        normalized_login = login_key(login)
        validate_new_password(password, normalized_login)
        profile = Professional(uuid4(), normalized_login, unit, "farmaceutico", "pendente", policy.versao)
        digest = self.hasher.hash(password)
        self.repo.create_account(profile, digest, privacy_version=policy.versao)

    def _verify_credentials(self, login: str, password: str, now: datetime) -> AccountCredentials:
        if not isinstance(password, str) or not 12 <= len(password) <= 128:
            raise AccessError(401, "Identificador ou senha inválidos.")
        try:
            normalized_login = login_key(login)
        except InputError:
            raise AccessError(401, "Identificador ou senha inválidos.") from None

        creds = self.repo.get_credentials(normalized_login)
        if creds is None:
            self.hasher.dummy_verify(password)
            raise AccessError(401, "Identificador ou senha inválidos.")
        if creds.bloqueado_ate is not None and creds.bloqueado_ate > now:
            self.hasher.dummy_verify(password)
            raise AccessError(401, "Identificador ou senha inválidos.")
        if not self.hasher.verify(password, creds.senha_hash):
            self.repo.record_failed_login(creds.profile.id, now, LOCKOUT_DURATION, MAX_LOGIN_FAILURES)
            raise AccessError(401, "Identificador ou senha inválidos.")
        return creds

    def login(self, login: str, password: str) -> tuple[SessionTokens, Professional]:
        provider = self._require_tokens()
        now = self.clock()
        creds = self._verify_credentials(login, password, now)
        session_id = uuid4()
        session_tokens = provider.issue_tokens(creds.profile.id, session_id)
        profile, issued = self.repo.complete_login(
            creds.profile.id,
            session_id,
            session_tokens.refresh_jti,
            now,
            session_tokens.expires_at,
        )
        if not issued:
            if profile.estado in STATUS_DENIAL_MESSAGES:
                raise AccessError(403, STATUS_DENIAL_MESSAGES[profile.estado])
            raise AccessError(401, "Identificador ou senha inválidos.")
        return session_tokens, profile

    def authenticate_master(self, login: str, password: str) -> Professional:
        """Autentica o administrador mestre para operações CLI sem emitir cookies JWT."""
        now = self.clock()
        creds = self._verify_credentials(login, password, now)
        if creds.profile.estado != "aprovada" or creds.profile.papel != "admin_mestre":
            raise AccessError(403, "Acesso restrito ao administrador mestre aprovado.")
        return creds.profile

    def session(
        self,
        access_token: str | None,
        *,
        csrf_token: str | None = None,
        verify_csrf: bool = False,
    ) -> Professional:
        provider = self._require_tokens()
        claims = provider.verify_access_token(access_token, csrf_token=csrf_token, verify_csrf=verify_csrf)
        profile = self.repo.get_session_account(claims.session_id, claims.account_id, self.clock())
        if profile is None or profile.estado != "aprovada":
            raise AccessError(401, "Sessão expirada ou revogada. Entre novamente.")
        return profile

    def refresh(
        self,
        refresh_token: str | None,
        *,
        csrf_token: str | None = None,
        verify_csrf: bool = True,
    ) -> tuple[SessionTokens, Professional]:
        provider = self._require_tokens()
        claims = provider.verify_refresh_token(refresh_token, csrf_token=csrf_token, verify_csrf=verify_csrf)
        rotated = provider.issue_tokens(claims.account_id, claims.session_id)
        profile = self.repo.rotate_session(
            claims.session_id,
            claims.account_id,
            claims.jti,
            rotated.refresh_jti,
            self.clock(),
        )
        if profile is None or profile.estado != "aprovada":
            raise AccessError(401, "Sessão expirada ou revogada. Entre novamente.")
        return rotated, profile

    def logout(
        self,
        access_token: str | None,
        refresh_token: str | None = None,
        *,
        csrf_token: str | None = None,
        verify_csrf: bool = True,
    ) -> None:
        provider = self._require_tokens()
        session_id = provider.extract_session_id(
            access_token, refresh_token, csrf_token=csrf_token, verify_csrf=verify_csrf,
        )
        if session_id is not None:
            self.repo.delete_session(session_id)

    def acknowledge(self, actor: Professional, version: str) -> None:
        policy = self.require_policy()
        if policy.versao != version:
            raise InputError("Leia a versão atual do aviso de privacidade.")
        if actor.estado != "aprovada" or actor.papel not in CLINICAL_ROLES:
            raise AccessError(403, "A conta não está habilitada para registrar ciência assistencial.")
        if actor.politica_lida == version:
            return
        self.repo.acknowledge_privacy(actor, version)

    def accounts(self, actor: Professional) -> list[dict]:
        if actor.estado != "aprovada" or actor.papel not in ADMIN_ROLES:
            raise AccessError(403, "Acesso profissional indisponível para este perfil.")
        return self.repo.list_accounts(actor)

    def review(self, actor: Professional, target_id: UUID, action: str, role: str | None = None) -> None:
        if actor.estado != "aprovada" or actor.papel not in ADMIN_ROLES:
            raise AccessError(403, "Acesso profissional indisponível para este perfil.")

        def decide(current_actor: Professional, target: Professional | None):
            return decide_account_review(current_actor, target, action, role)

        self.repo.apply_account_review(actor, target_id, decide)

    def add_unit(self, code: str, name: str) -> None:
        code = text_value(code, "Código da unidade", 60)
        name = text_value(name, "Nome da unidade")
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", code) or not name:
            raise InputError("Informe o nome e um código de unidade como farmacia-escola.")
        self.repo.add_unit(code, name)

    def bootstrap(self, login: str, password: str, unit: str) -> Professional:
        normalized_login = login_key(login)
        validate_new_password(password, normalized_login)
        profile = Professional(uuid4(), normalized_login, unit, "admin_mestre", "aprovada", None)
        digest = self.hasher.hash(password)
        self.repo.bootstrap_master(profile, digest)
        return profile

    def assign_legacy(self, actor: Professional, public_id: UUID, unit: str) -> None:
        if actor.estado != "aprovada" or actor.papel != "admin_mestre":
            raise AccessError(403, "Acesso profissional indisponível para este perfil.")
        self.repo.assign_legacy_visit(actor, public_id, unit)
