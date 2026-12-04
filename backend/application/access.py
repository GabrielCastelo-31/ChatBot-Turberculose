"""Casos de uso de acesso profissional isolados de AuthX, Argon2, SQLAlchemy e HTTP."""
from __future__ import annotations
import re
from datetime import UTC, datetime
from typing import Callable
from uuid import UUID, uuid4
from ..domain.access import (
    ADMIN_ROLES,
    CLINICAL_ROLES,
    LOCKOUT_DURATION,
    MAX_LOGIN_FAILURES,
    STATUS_DENIAL_MESSAGES,
    AccessError,
    AccountCredentials,
    PrivacyPolicy,
    Professional,
    SessionTokens,
    decide_account_review,
    login_key,
    validate_new_password,
)
from ..domain.atendimento import InputError, text_value
from .ports import AccessRepository, PasswordHasher, TokenProvider


class AccessService:
    """Casos de uso de identidade profissional, sessões JWT e governança de contas."""

    def __init__(
        self,
        repo: AccessRepository,
        policy: PrivacyPolicy | None,
        *,
        hasher: PasswordHasher,
        tokens: TokenProvider | None = None,
        clock: Callable[[], datetime] | None = None,
    ):
        self.repo = repo
        self.policy = policy
        self.hasher = hasher
        self.tokens = tokens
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
