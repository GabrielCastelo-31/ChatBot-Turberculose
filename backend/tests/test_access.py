"""Testes unitários em memória para AccessService, AuthXTokenProvider e Argon2PasswordHasher."""
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4
import pytest
from fastapi import FastAPI, Request, Response
from backend.adapters.auth.authx import (
    ACCESS_COOKIE_NAME,
    ACCESS_CSRF_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    REFRESH_CSRF_COOKIE_NAME,
    AuthXTokenProvider,
    jwt_secret_from_env,
    privacy_policy_from_env,
)
from backend.adapters.auth.password import Argon2PasswordHasher
from backend.application.access import AccessService
from backend.application.ports import AccessRepository, PasswordHasher
from backend.dependencies import signed_in
from backend.domain.access import (
    ADMIN_ROLES,
    CLINICAL_ROLES,
    AccessError,
    AccountCredentials,
    PrivacyPolicy,
    Professional,
    login_key,
    validate_new_password,
)
from backend.domain.atendimento import ConflictError, InputError

TEST_SECRET = "test-only-jwt-secret-key-with-at-least-32-bytes"


class FastHasher(PasswordHasher):
    def hash(self, password: str) -> str:
        return f"fast:{password}"

    def verify(self, password: str, stored: str) -> bool:
        return stored == f"fast:{password}"

    def dummy_verify(self, password: str) -> None:
        self.dummy_calls = getattr(self, "dummy_calls", 0) + 1


class MemoryAccessRepository(AccessRepository):
    def __init__(self):
        self.units: dict[str, str] = {}
        self.accounts: dict[UUID, dict] = {}
        self.sessions: dict[UUID, dict] = {}
        self.events: list[dict] = []
        self.legacy_visits: dict[UUID, str | None] = {}

    def list_units(self) -> list[dict]:
        return [{"codigo": k, "nome": v} for k, v in sorted(self.units.items(), key=lambda x: x[1])]

    def add_unit(self, code: str, name: str) -> None:
        self.units.setdefault(code, name)

    def create_account(self, profile: Professional, senha_hash: str, *, privacy_version: str) -> bool:
        if profile.unidade_id not in self.units:
            raise InputError("Selecione uma unidade cadastrada.")
        if any(acc["profile"].login == profile.login for acc in self.accounts.values()):
            return False
        self.accounts[profile.id] = {
            "profile": profile,
            "senha_hash": senha_hash,
            "falhas": 0,
            "bloqueado_ate": None,
        }
        self.events.append({"conta_id": profile.id, "acao": "solicitacao", "alteracao": {"politica": privacy_version}})
        self.events.append({"conta_id": profile.id, "acao": "ciencia_privacidade", "alteracao": {"versao": privacy_version}})
        return True

    def bootstrap_master(self, profile: Professional, senha_hash: str) -> None:
        if any(acc["profile"].papel == "admin_mestre" for acc in self.accounts.values()):
            raise ConflictError("Já existe uma conta de administrador mestre.")
        if profile.unidade_id not in self.units:
            raise InputError("Cadastre a unidade antes de inicializar a conta mestre.")
        if any(acc["profile"].login == profile.login for acc in self.accounts.values()):
            raise ConflictError("O identificador já está em uso.")
        self.accounts[profile.id] = {
            "profile": profile,
            "senha_hash": senha_hash,
            "falhas": 0,
            "bloqueado_ate": None,
        }
        self.events.append({"conta_id": profile.id, "acao": "inicializacao_mestre", "alteracao": {}})

    def get_credentials(self, login: str) -> AccountCredentials | None:
        for acc in self.accounts.values():
            if acc["profile"].login == login:
                return AccountCredentials(acc["profile"], acc["senha_hash"], acc["falhas"], acc["bloqueado_ate"])
        return None

    def record_failed_login(self, account_id: UUID, now: datetime, lock_duration: timedelta, max_failures: int) -> None:
        acc = self.accounts[account_id]
        failures = 1 if acc["bloqueado_ate"] else acc["falhas"] + 1
        acc["falhas"] = failures
        acc["bloqueado_ate"] = now + lock_duration if failures >= max_failures else None

    def complete_login(
        self,
        account_id: UUID,
        session_id: UUID,
        refresh_jti: str,
        now: datetime,
        expires_at: datetime,
    ) -> tuple[Professional, bool]:
        acc = self.accounts[account_id]
        profile = acc["profile"]
        if acc["bloqueado_ate"] and acc["bloqueado_ate"] > now:
            return profile, False
        acc["falhas"] = 0
        acc["bloqueado_ate"] = None
        if profile.estado != "aprovada":
            return profile, False
        self.sessions = {
            sid: s for sid, s in self.sessions.items() if s["conta_id"] != account_id and s["expira_em"] > now
        }
        self.sessions[session_id] = {
            "conta_id": account_id,
            "refresh_jti": refresh_jti,
            "expira_em": expires_at,
        }
        return profile, True

    def get_session_account(self, session_id: UUID, account_id: UUID, now: datetime) -> Professional | None:
        item = self.sessions.get(session_id)
        if not item or item["conta_id"] != account_id or item["expira_em"] <= now:
            return None
        return self.accounts[account_id]["profile"]

    def rotate_session(
        self,
        session_id: UUID,
        account_id: UUID,
        expected_refresh_jti: str,
        new_refresh_jti: str,
        now: datetime,
    ) -> Professional | None:
        item = self.sessions.get(session_id)
        if not item or item["conta_id"] != account_id or item["expira_em"] <= now:
            return None
        if item["refresh_jti"] != expected_refresh_jti:
            self.sessions = {sid: s for sid, s in self.sessions.items() if s["conta_id"] != account_id}
            return None
        profile = self.accounts[account_id]["profile"]
        if profile.estado != "aprovada":
            self.sessions = {sid: s for sid, s in self.sessions.items() if s["conta_id"] != account_id}
            return None
        item["refresh_jti"] = new_refresh_jti
        return profile

    def delete_session(self, session_id: UUID) -> None:
        self.sessions.pop(session_id, None)

    def acknowledge_privacy(self, actor: Professional, version: str) -> None:
        acc = self.accounts[actor.id]
        current = acc["profile"]
        if current.estado != "aprovada" or current.papel not in CLINICAL_ROLES:
            raise AccessError(403, "A conta não está habilitada para registrar ciência assistencial.")
        updated = Professional(current.id, current.login, current.unidade_id, current.papel, current.estado, version)
        acc["profile"] = updated
        self.events.append({"conta_id": actor.id, "acao": "ciencia_privacidade", "alteracao": {"versao": version}})

    def list_accounts(self, actor: Professional) -> list[dict]:
        rows = []
        for acc in self.accounts.values():
            p = acc["profile"]
            if actor.papel == "admin" and (p.unidade_id != actor.unidade_id or p.papel != "farmaceutico"):
                continue
            rows.append({
                "id": p.id, "login": p.login, "unidade_id": p.unidade_id, "papel": p.papel,
                "estado": p.estado, "politica_lida": p.politica_lida, "unidade": self.units[p.unidade_id],
            })
        return rows

    def apply_account_review(self, actor: Professional, target_id: UUID, decide) -> None:
        current_actor = self.accounts[actor.id]["profile"]
        if current_actor.estado != "aprovada" or current_actor.papel not in ADMIN_ROLES:
            raise AccessError(403, "Acesso profissional indisponível para este perfil.")
        target = self.accounts.get(target_id, {}).get("profile")
        decision = decide(current_actor, target)
        if decision is None or target is None:
            return
        field, old, new = decision
        updated = Professional(**{**target.__dict__, field: new})
        self.accounts[target.id]["profile"] = updated
        self.sessions = {sid: s for sid, s in self.sessions.items() if s["conta_id"] != target.id}
        self.events.append({
            "conta_id": target.id,
            "autor_id": actor.id,
            "acao": field,
            "alteracao": {field: {"antes": old, "depois": new}},
        })

    def assign_legacy_visit(self, actor: Professional, public_id: UUID, unit: str) -> None:
        if unit not in self.units:
            raise InputError("Unidade inexistente.")
        if public_id not in self.legacy_visits:
            raise KeyError(public_id)
        if self.legacy_visits[public_id] == unit:
            return
        if self.legacy_visits[public_id] is not None:
            raise ConflictError("O atendimento já foi vinculado a uma unidade.")
        self.legacy_visits[public_id] = unit


@pytest.fixture
def env():
    now = [datetime.now(UTC)]
    repo = MemoryAccessRepository()
    hasher = FastHasher()
    tokens = AuthXTokenProvider(secret=TEST_SECRET, local_http=True)
    policy = PrivacyPolicy("v1", "Aviso institucional", "dpo@inst.example")
    service = AccessService(repo, policy, tokens=tokens, hasher=hasher, clock=lambda: now[0])
    service.add_unit("norte", "Unidade Norte")
    service.add_unit("sul", "Unidade Sul")
    master = service.bootstrap("mestre.inst", "SenhaForte#2026", "norte")
    return service, repo, hasher, tokens, master, now


@pytest.mark.parametrize(("azure_proxy", "forwarded_proto", "status"), [
    (True, [b"https"], 401),
    (False, [b"https"], 403),
    (True, [], 403),
    (True, [b"http"], 403),
    (True, [b"https", b"http"], 403),
])
def test_session_transport_behind_azure_app_service(env, azure_proxy, forwarded_proto, status):
    app = FastAPI()
    app.state.local_http = False
    app.state.azure_https_proxy = azure_proxy
    app.state.access = env[0]
    request = Request({
        "type": "http",
        "app": app,
        "method": "GET",
        "scheme": "http",
        "path": "/api/auth/sessao",
        "headers": [(b"host", b"app.azurewebsites.net"), *[
            (b"x-forwarded-proto", value) for value in forwarded_proto
        ]],
    })
    with pytest.raises(AccessError) as error:
        signed_in(request)
    assert error.value.status == status


def test_privacy_policy_and_jwt_secret_configuration(monkeypatch):
    monkeypatch.delenv("TB_POLITICA_PRIVACIDADE", raising=False)
    assert privacy_policy_from_env() is None
    monkeypatch.setenv("TB_POLITICA_PRIVACIDADE", '{"versao":"v1","aviso":"Texto","canal":"dpo@x"}')
    assert privacy_policy_from_env() == PrivacyPolicy("v1", "Texto", "dpo@x")
    monkeypatch.setenv("TB_POLITICA_PRIVACIDADE", '{"versao":" ","aviso":"Texto","canal":"dpo@x"}')
    with pytest.raises(ValueError, match="incompleta"):
        privacy_policy_from_env()

    monkeypatch.delenv("TB_JWT_SECRET", raising=False)
    with pytest.raises(ValueError, match="32 bytes"):
        jwt_secret_from_env()
    monkeypatch.setenv("TB_JWT_SECRET", "curta")
    with pytest.raises(ValueError, match="32 bytes"):
        jwt_secret_from_env()
    monkeypatch.setenv("TB_JWT_SECRET", TEST_SECRET)
    assert jwt_secret_from_env() == TEST_SECRET
    with pytest.raises(ValueError, match="32 bytes"):
        AuthXTokenProvider(secret="curta")


def test_login_and_password_validations():
    assert login_key("  Ana.Silva  ") == "ana.silva"
    with pytest.raises(InputError):
        login_key("a b")
    with pytest.raises(InputError):
        validate_new_password("curta", "ana.silva")
    with pytest.raises(InputError):
        validate_new_password("            ", "ana.silva")
    with pytest.raises(InputError):
        validate_new_password("ana.silva.1234", "ana.silva.1234")


def test_argon2_hasher_verifies_and_handles_invalid():
    hasher = Argon2PasswordHasher()
    digest = hasher.hash("SenhaSegura#2026")
    assert digest.startswith("$argon2id$")
    assert hasher.verify("SenhaSegura#2026", digest) is True
    assert hasher.verify("OutraSenha#2026", digest) is False
    hasher.dummy_verify("SenhaSegura#2026")
    with pytest.raises(InputError):
        hasher.hash("curta")


def test_authx_token_provider_csrf_cookies_and_type_enforcement():
    provider = AuthXTokenProvider(secret=TEST_SECRET, local_http=True)
    account_id, session_id = uuid4(), uuid4()
    tokens = provider.issue_tokens(account_id, session_id)

    access_payload = provider.auth._decode_token(tokens.access_token)
    refresh_payload = provider.auth._decode_token(tokens.refresh_token)

    # Leitura sem CSRF e escrita com CSRF válido passam
    claims = provider.verify_access_token(tokens.access_token, verify_csrf=False)
    assert claims.account_id == account_id and claims.session_id == session_id
    assert provider.verify_access_token(tokens.access_token, csrf_token=access_payload.csrf, verify_csrf=True) == claims

    # Escrita sem CSRF ou com CSRF errado é rejeitada com 403
    with pytest.raises(AccessError) as exc:
        provider.verify_access_token(tokens.access_token, csrf_token="errado", verify_csrf=True)
    assert exc.value.status == 403
    with pytest.raises(AccessError) as exc:
        provider.verify_refresh_token(tokens.refresh_token, csrf_token=None, verify_csrf=True)
    assert exc.value.status == 403

    # Refresh token não é aceito como access token e vice-versa
    with pytest.raises(AccessError) as exc:
        provider.verify_access_token(tokens.refresh_token, verify_csrf=False)
    assert exc.value.status == 401
    with pytest.raises(AccessError) as exc:
        provider.verify_refresh_token(tokens.access_token, csrf_token=access_payload.csrf, verify_csrf=True)
    assert exc.value.status == 401
    with pytest.raises(AccessError) as exc:
        provider.verify_access_token(None)
    assert exc.value.status == 401

    # Extração de session_id para logout
    assert provider.extract_session_id(None, None) is None
    assert (
        provider.extract_session_id(
            None, tokens.refresh_token, csrf_token=refresh_payload.csrf, verify_csrf=True,
        )
        == session_id
    )
    assert (
        provider.extract_session_id(
            tokens.access_token, None, csrf_token=access_payload.csrf, verify_csrf=True,
        )
        == session_id
    )

    # Cookies definidos e removidos corretamente
    resp = Response()
    provider.set_cookies(resp, tokens)
    headers = [v.decode() for k, v in resp.raw_headers if k.lower() == b"set-cookie"]
    joined = "\n".join(headers)
    assert ACCESS_COOKIE_NAME in joined and REFRESH_COOKIE_NAME in joined
    assert ACCESS_CSRF_COOKIE_NAME in joined and REFRESH_CSRF_COOKIE_NAME in joined
    assert "HttpOnly" in joined and "SameSite=strict" in joined

    unset_resp = Response()
    provider.unset_cookies(unset_resp)
    unset_headers = "\n".join(v.decode() for k, v in unset_resp.raw_headers if k.lower() == b"set-cookie")
    assert ACCESS_COOKIE_NAME in unset_headers and REFRESH_COOKIE_NAME in unset_headers


def test_registration_records_privacy_and_blocks_pending_sessions(env):
    service, repo, hasher, _, _, _ = env
    assert [u["codigo"] for u in service.units()] == ["norte", "sul"]

    service.register("farm.norte", "SenhaSegura#2026", "norte", "v1")
    service.register("farm.norte", "SenhaSegura#2026", "norte", "v1")
    actions = [e["acao"] for e in repo.events]
    assert "solicitacao" in actions and "ciencia_privacidade" in actions

    with pytest.raises(AccessError) as exc:
        service.login("farm.norte", "SenhaSegura#2026")
    assert exc.value.status == 403 and "pendente" in str(exc.value)
    assert repo.sessions == {}

    with pytest.raises(AccessError) as exc:
        service.login("inexistente", "SenhaSegura#2026")
    assert exc.value.status == 401
    assert getattr(hasher, "dummy_calls", 0) == 1

    for bad_login, bad_pwd in (("farm.norte", "curta"), ("a b", "SenhaSegura#2026")):
        with pytest.raises(AccessError) as exc:
            service.login(bad_login, bad_pwd)
        assert exc.value.status == 401

    with pytest.raises(InputError, match="aviso"):
        service.register("outro.user", "SenhaSegura#2026", "norte", "v0")
    with pytest.raises(InputError, match="unidade"):
        service.register("outro.user", "SenhaSegura#2026", "inexistente", "v1")


def test_lockout_refresh_rotation_reuse_detection_and_logout(env):
    service, repo, hasher, tokens_provider, master, now = env
    service.register("farm.norte", "SenhaSegura#2026", "norte", "v1")
    target = next(a["id"] for a in service.accounts(master) if a["login"] == "farm.norte")
    service.review(master, target, "aprovar")

    for _ in range(5):
        with pytest.raises(AccessError) as exc:
            service.login("farm.norte", "SenhaErrada#2026")
        assert exc.value.status == 401

    with pytest.raises(AccessError) as exc:
        service.login("farm.norte", "SenhaSegura#2026")
    assert exc.value.status == 401
    assert getattr(hasher, "dummy_calls", 0) == 1

    now[0] += timedelta(minutes=16)
    session_tokens, actor = service.login("farm.norte", "SenhaSegura#2026")
    assert actor.estado == "aprovada"
    assert service.session(session_tokens.access_token) == actor

    # Rotação do refresh token emite novo par válido
    first_refresh_csrf = tokens_provider.auth._decode_token(session_tokens.refresh_token).csrf
    rotated_tokens, refreshed_actor = service.refresh(
        session_tokens.refresh_token, csrf_token=first_refresh_csrf, verify_csrf=True,
    )
    assert refreshed_actor == actor
    assert rotated_tokens.refresh_jti != session_tokens.refresh_jti
    assert service.session(rotated_tokens.access_token) == actor

    # Reuso do refresh token anterior revoga TODAS as sessões da conta imediatamente!
    with pytest.raises(AccessError) as exc:
        service.refresh(session_tokens.refresh_token, csrf_token=first_refresh_csrf, verify_csrf=True)
    assert exc.value.status == 401
    with pytest.raises(AccessError) as exc:
        service.session(rotated_tokens.access_token)
    assert exc.value.status == 401

    # Novo login e logout com CSRF
    fresh_tokens, _ = service.login("farm.norte", "SenhaSegura#2026")
    fresh_refresh_csrf = tokens_provider.auth._decode_token(fresh_tokens.refresh_token).csrf
    service.logout(
        fresh_tokens.access_token, fresh_tokens.refresh_token, csrf_token=fresh_refresh_csrf, verify_csrf=True,
    )
    with pytest.raises(AccessError) as exc:
        service.session(fresh_tokens.access_token)
    assert exc.value.status == 401


def test_role_hierarchy_self_protection_revocation_master_cli_and_privacy_reack(env):
    service, repo, _, tokens_provider, master, _ = env
    assert service.authenticate_master("mestre.inst", "SenhaForte#2026") == master

    service.register("farm.norte", "SenhaSegura#2026", "norte", "v1")
    service.register("farm.sul", "SenhaSegura#2026", "sul", "v1")
    service.register("admin.norte", "SenhaSegura#2026", "norte", "v1")
    service.register("rejeitado", "SenhaSegura#2026", "norte", "v1")
    accounts = {a["login"]: a["id"] for a in service.accounts(master)}

    with pytest.raises(AccessError):
        service.review(master, master.id, "revogar")

    service.review(master, accounts["farm.norte"], "aprovar")
    service.review(master, accounts["farm.norte"], "aprovar")
    service.review(master, accounts["farm.sul"], "aprovar")
    service.review(master, accounts["admin.norte"], "aprovar")
    service.review(master, accounts["admin.norte"], "papel", "admin")
    service.review(master, accounts["rejeitado"], "rejeitar")

    with pytest.raises(AccessError) as exc:
        service.authenticate_master("farm.norte", "SenhaSegura#2026")
    assert exc.value.status == 403

    with pytest.raises(AccessError) as exc:
        service.login("rejeitado", "SenhaSegura#2026")
    assert exc.value.status == 403 and "rejeitada" in str(exc.value)

    with pytest.raises(ConflictError):
        service.review(master, accounts["rejeitado"], "revogar")
    with pytest.raises(InputError):
        service.review(master, accounts["farm.norte"], "desconhecida")

    _, local_admin = service.login("admin.norte", "SenhaSegura#2026")
    visible = {a["login"] for a in service.accounts(local_admin)}
    assert visible == {"farm.norte", "rejeitado"}
    with pytest.raises(AccessError):
        service.review(local_admin, accounts["farm.sul"], "revogar")
    with pytest.raises(AccessError):
        service.review(local_admin, accounts["farm.norte"], "papel", "admin")

    farm_tokens, farm = service.login("farm.norte", "SenhaSegura#2026")
    with pytest.raises(AccessError):
        service.accounts(farm)
    with pytest.raises(AccessError):
        service.review(farm, accounts["farm.sul"], "revogar")

    service.policy = PrivacyPolicy("v2", "Novo aviso", "dpo@inst.example")
    with pytest.raises(AccessError):
        service.acknowledge(master, "v2")
    with pytest.raises(InputError):
        service.acknowledge(farm, "v1")
    service.acknowledge(farm, "v2")
    updated_farm = service.session(farm_tokens.access_token)
    assert updated_farm.politica_lida == "v2"
    service.acknowledge(updated_farm, "v2")

    # Revogação derruba tanto access quanto refresh imediatamente
    farm_refresh_csrf = tokens_provider.auth._decode_token(farm_tokens.refresh_token).csrf
    service.review(local_admin, accounts["farm.norte"], "revogar")
    with pytest.raises(AccessError) as exc:
        service.session(farm_tokens.access_token)
    assert exc.value.status == 401
    with pytest.raises(AccessError) as exc:
        service.refresh(farm_tokens.refresh_token, csrf_token=farm_refresh_csrf, verify_csrf=True)
    assert exc.value.status == 401
    with pytest.raises(AccessError) as exc:
        service.login("farm.norte", "SenhaSegura#2026")
    assert exc.value.status == 403 and "revogada" in str(exc.value)

    visit_id = uuid4()
    repo.legacy_visits[visit_id] = None
    with pytest.raises(AccessError):
        service.assign_legacy(local_admin, visit_id, "norte")
    service.assign_legacy(master, visit_id, "norte")
    service.assign_legacy(master, visit_id, "norte")
    with pytest.raises(ConflictError):
        service.assign_legacy(master, visit_id, "sul")

    with pytest.raises(InputError):
        service.add_unit("Invalido!", "")
    service.policy = None
    with pytest.raises(AccessError) as exc:
        service.require_policy()
    assert exc.value.status == 503
