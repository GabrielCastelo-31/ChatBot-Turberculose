"""Portas de saída (Driven Ports) da arquitetura hexagonal como interfaces ABC explícitas."""
from __future__ import annotations
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from typing import Callable
from uuid import UUID
from ..domain.access import AccountCredentials, Professional, SessionTokens, TokenClaims
from ..domain.strategy import RoteiroSpec


class Repository(ABC):
    """Porta de persistência de atendimentos, prescrições, concomitantes e auditoria."""

    @abstractmethod
    def create(self, record: dict, request_id=None) -> dict: ...

    @abstractmethod
    def get(self, key: str) -> dict: ...

    @abstractmethod
    def list(self) -> list[dict]: ...

    @abstractmethod
    def change(
        self,
        key: str,
        apply: Callable[[dict], dict],
        request_id=None,
        *,
        correction=None,
    ) -> dict: ...

    @abstractmethod
    def corrections(self, key: str) -> list[dict]: ...


class RoteiroCatalog(ABC):
    """Porta de leitura de especificações versionadas de roteiros clínicos."""

    @abstractmethod
    def get(self, roteiro_id: str) -> RoteiroSpec: ...

    @abstractmethod
    def get_vigente(self, doenca_codigo: str | None = None) -> RoteiroSpec: ...


class CmedCatalog(ABC):
    """Porta de consulta e resolução do catálogo de medicamentos (SADF + CMED)."""

    @abstractmethod
    def search(self, phrase: str) -> dict: ...

    @abstractmethod
    def resolve_term(self, phrase: str) -> dict | None: ...


class PasswordHasher(ABC):
    """Porta de derivação e verificação segura de senhas."""

    @abstractmethod
    def hash(self, password: str) -> str: ...

    @abstractmethod
    def verify(self, password: str, stored: str) -> bool: ...

    @abstractmethod
    def dummy_verify(self, password: str) -> None: ...


class TokenProvider(ABC):
    """Porta de emissão e validação de tokens de sessão e CSRF."""

    @abstractmethod
    def issue_tokens(self, account_id: UUID, session_id: UUID) -> SessionTokens: ...

    @abstractmethod
    def verify_access_token(
        self,
        token: str | None,
        *,
        csrf_token: str | None = None,
        verify_csrf: bool = False,
    ) -> TokenClaims: ...

    @abstractmethod
    def verify_refresh_token(
        self,
        token: str | None,
        *,
        csrf_token: str | None = None,
        verify_csrf: bool = True,
    ) -> TokenClaims: ...

    @abstractmethod
    def extract_session_id(
        self,
        access_token: str | None,
        refresh_token: str | None,
        *,
        csrf_token: str | None = None,
        verify_csrf: bool = True,
    ) -> UUID | None: ...


class AccessRepository(ABC):
    """Porta de persistência de unidades, contas profissionais, sessões e eventos administrativos."""

    @abstractmethod
    def list_units(self) -> list[dict]: ...

    @abstractmethod
    def add_unit(self, code: str, name: str) -> None: ...

    @abstractmethod
    def create_account(
        self,
        profile: Professional,
        senha_hash: str,
        *,
        privacy_version: str,
    ) -> bool: ...

    @abstractmethod
    def bootstrap_master(self, profile: Professional, senha_hash: str) -> None: ...

    @abstractmethod
    def get_credentials(self, login: str) -> AccountCredentials | None: ...

    @abstractmethod
    def record_failed_login(
        self,
        account_id: UUID,
        now: datetime,
        lock_duration: timedelta,
        max_failures: int,
    ) -> None: ...

    @abstractmethod
    def complete_login(
        self,
        account_id: UUID,
        session_id: UUID,
        refresh_jti: str,
        now: datetime,
        expires_at: datetime,
    ) -> tuple[Professional, bool]: ...

    @abstractmethod
    def get_session_account(self, session_id: UUID, account_id: UUID, now: datetime) -> Professional | None: ...

    @abstractmethod
    def rotate_session(
        self,
        session_id: UUID,
        account_id: UUID,
        expected_refresh_jti: str,
        new_refresh_jti: str,
        now: datetime,
    ) -> Professional | None: ...

    @abstractmethod
    def delete_session(self, session_id: UUID) -> None: ...

    @abstractmethod
    def acknowledge_privacy(self, actor: Professional, version: str) -> None: ...

    @abstractmethod
    def list_accounts(self, actor: Professional) -> list[dict]: ...

    @abstractmethod
    def apply_account_review(
        self,
        actor: Professional,
        target_id: UUID,
        decide: Callable[[Professional, Professional | None], tuple[str, str, str] | None],
    ) -> None: ...

    @abstractmethod
    def assign_legacy_visit(self, actor: Professional, public_id: UUID, unit: str) -> None: ...
