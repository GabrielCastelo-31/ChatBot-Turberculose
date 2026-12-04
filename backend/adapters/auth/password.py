"""Adaptador Argon2id da porta PasswordHasher (pwdlib[argon2])."""
from __future__ import annotations
from threading import BoundedSemaphore
from typing import Callable
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher
from ...application.ports import PasswordHasher
from ...domain.access import AccessError
from ...domain.atendimento import InputError

PASSWORD_SLOTS = BoundedSemaphore(4)


class Argon2PasswordHasher(PasswordHasher):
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
        return str(self._run_guarded(lambda: self._engine.hash(password)))

    def verify(self, password: str, stored: str) -> bool:
        self._validate_raw(password)
        return bool(self._run_guarded(lambda: self._engine.verify(password, stored)))

    def dummy_verify(self, password: str) -> None:
        self._validate_raw(password)
        if self._dummy_hash is None:
            self._dummy_hash = self._engine.hash("dummy-timing-shield-2026")
        self._run_guarded(lambda: self._engine.verify(password, self._dummy_hash))
