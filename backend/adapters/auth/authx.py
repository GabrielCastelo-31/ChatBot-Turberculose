"""Adaptador AuthX da porta TokenProvider (JWT em cookies HttpOnly + CSRF double-submit)."""
from __future__ import annotations
import json
import os
from dataclasses import asdict
from datetime import UTC, timedelta
from typing import Literal
from uuid import UUID
from authx import AuthX, AuthXConfig, RequestToken
from authx.exceptions import AuthXException, CSRFError
from ...application.ports import TokenProvider
from ...domain.access import (
    ACCESS_TOKEN_AGE,
    REFRESH_TOKEN_AGE,
    AccessError,
    PrivacyPolicy,
    SessionTokens,
    TokenClaims,
)

ACCESS_COOKIE_NAME = "tb_access"
REFRESH_COOKIE_NAME = "tb_refresh"
ACCESS_CSRF_COOKIE_NAME = "tb_csrf_access"
REFRESH_CSRF_COOKIE_NAME = "tb_csrf_refresh"
CSRF_HEADER_NAME = "X-CSRF-TOKEN"
MIN_JWT_SECRET_BYTES = 32


def jwt_secret_from_env() -> str:
    secret = os.getenv("TB_JWT_SECRET", "")
    if len(secret.encode("utf-8")) < MIN_JWT_SECRET_BYTES:
        raise ValueError("TB_JWT_SECRET deve ser definida com pelo menos 32 bytes.")
    return secret


def privacy_policy_from_env() -> PrivacyPolicy | None:
    raw = os.getenv("TB_POLITICA_PRIVACIDADE")
    if not raw:
        return None
    values = json.loads(raw)
    policy = PrivacyPolicy(**values)
    if not all(isinstance(value, str) and value.strip() for value in asdict(policy).values()):
        raise ValueError("Política de privacidade incompleta")
    return policy


class AuthXTokenProvider(TokenProvider):
    """Implementa TokenProvider encapsulando AuthX fora do domínio puro (ADR-0001)."""

    def __init__(
        self,
        *,
        secret: str,
        local_http: bool = False,
        access_expires: timedelta = ACCESS_TOKEN_AGE,
        refresh_expires: timedelta = REFRESH_TOKEN_AGE,
    ):
        if len(secret.encode("utf-8")) < MIN_JWT_SECRET_BYTES:
            raise ValueError("TB_JWT_SECRET deve ter pelo menos 32 bytes.")
        self.access_expires = access_expires
        self.refresh_expires = refresh_expires
        self.config = AuthXConfig(
            JWT_ALGORITHM="HS256",
            JWT_SECRET_KEY=secret,
            JWT_TOKEN_LOCATION=["cookies"],
            JWT_ACCESS_COOKIE_NAME=ACCESS_COOKIE_NAME,
            JWT_REFRESH_COOKIE_NAME=REFRESH_COOKIE_NAME,
            JWT_ACCESS_CSRF_COOKIE_NAME=ACCESS_CSRF_COOKIE_NAME,
            JWT_REFRESH_CSRF_COOKIE_NAME=REFRESH_CSRF_COOKIE_NAME,
            JWT_ACCESS_CSRF_HEADER_NAME=CSRF_HEADER_NAME,
            JWT_REFRESH_CSRF_HEADER_NAME=CSRF_HEADER_NAME,
            JWT_ACCESS_COOKIE_PATH="/api",
            JWT_REFRESH_COOKIE_PATH="/api/auth",
            JWT_ACCESS_CSRF_COOKIE_PATH="/",
            JWT_REFRESH_CSRF_COOKIE_PATH="/",
            JWT_COOKIE_CSRF_PROTECT=True,
            JWT_COOKIE_HTTP_ONLY=True,
            JWT_COOKIE_SAMESITE="strict",
            JWT_COOKIE_SECURE=not local_http,
            JWT_ACCESS_TOKEN_EXPIRES=access_expires,
            JWT_REFRESH_TOKEN_EXPIRES=refresh_expires,
        )
        self.auth = AuthX(config=self.config)

    def issue_tokens(self, account_id: UUID, session_id: UUID) -> SessionTokens:
        uid = str(account_id)
        extra = {"sid": str(session_id)}
        access_token = self.auth.create_access_token(uid=uid, data=extra, expiry=self.access_expires)
        refresh_token = self.auth.create_refresh_token(uid=uid, data=extra, expiry=self.refresh_expires)
        refresh_payload = self.auth._decode_token(refresh_token)
        expires_at = refresh_payload.exp
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        return SessionTokens(
            access_token=access_token,
            refresh_token=refresh_token,
            refresh_jti=str(refresh_payload.jti),
            expires_at=expires_at,
        )

    def _verify(
        self,
        token: str | None,
        *,
        expected_type: Literal["access", "refresh"],
        csrf_token: str | None = None,
        verify_csrf: bool = False,
    ) -> TokenClaims:
        if not token:
            raise AccessError(401, "Entre com sua conta profissional.")
        request_token = RequestToken(
            token=token,
            type=expected_type,
            location="cookies",
            csrf=csrf_token,
        )
        try:
            payload = self.auth.verify_token(request_token, verify_type=True, verify_csrf=verify_csrf)
        except CSRFError:
            raise AccessError(403, "Token CSRF ausente ou inválido.") from None
        except AuthXException:
            raise AccessError(401, "Sessão expirada ou revogada. Entre novamente.") from None
        try:
            account_id = UUID(str(payload.sub))
            session_id = UUID(str(getattr(payload, "sid", "")))
            jti = str(payload.jti or "")
        except ValueError:
            raise AccessError(401, "Sessão expirada ou revogada. Entre novamente.") from None
        if not jti:
            raise AccessError(401, "Sessão expirada ou revogada. Entre novamente.")
        return TokenClaims(account_id=account_id, session_id=session_id, jti=jti)

    def verify_access_token(
        self,
        token: str | None,
        *,
        csrf_token: str | None = None,
        verify_csrf: bool = False,
    ) -> TokenClaims:
        return self._verify(token, expected_type="access", csrf_token=csrf_token, verify_csrf=verify_csrf)

    def verify_refresh_token(
        self,
        token: str | None,
        *,
        csrf_token: str | None = None,
        verify_csrf: bool = True,
    ) -> TokenClaims:
        return self._verify(token, expected_type="refresh", csrf_token=csrf_token, verify_csrf=verify_csrf)

    def extract_session_id(
        self,
        access_token: str | None,
        refresh_token: str | None,
        *,
        csrf_token: str | None = None,
        verify_csrf: bool = True,
    ) -> UUID | None:
        if refresh_token:
            return self.verify_refresh_token(refresh_token, csrf_token=csrf_token, verify_csrf=verify_csrf).session_id
        if access_token:
            return self.verify_access_token(access_token, csrf_token=csrf_token, verify_csrf=verify_csrf).session_id
        return None

    def set_cookies(self, response, tokens: SessionTokens) -> None:
        self.auth.set_access_cookies(tokens.access_token, response, max_age=int(self.access_expires.total_seconds()))
        self.auth.set_refresh_cookies(
            tokens.refresh_token, response, max_age=int(self.refresh_expires.total_seconds()),
        )

    def unset_cookies(self, response) -> None:
        self.auth.unset_cookies(response)
