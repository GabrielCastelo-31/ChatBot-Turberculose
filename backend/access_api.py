"""Contrato HTTP de cadastro, sessão JWT em cookies (AuthX), refresh e administração."""
from dataclasses import asdict
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from .access import CLINICAL_ROLES, AccessError, Professional
from .authx_adapter import ACCESS_COOKIE_NAME, CSRF_HEADER_NAME, REFRESH_COOKIE_NAME

router = APIRouter(prefix="/api")
MUTATING_METHODS = frozenset({"POST", "PATCH", "PUT", "DELETE"})


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    login: str = Field(max_length=80)
    senha: str = Field(max_length=128)


class Registration(Credentials):
    unidade: str = Field(max_length=60)
    politica: str = Field(max_length=120)


class Acknowledgment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    versao: str = Field(max_length=120)


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    acao: Literal["aprovar", "rejeitar", "revogar", "papel"]
    papel: Literal["farmaceutico", "admin"] | None = None


def local_transport(request: Request) -> bool:
    local_http = request.app.state.local_http and request.url.hostname in {"localhost", "127.0.0.1", "::1"}
    if request.url.scheme != "https" and not local_http:
        raise AccessError(403, "Use a conexão HTTPS institucional.")
    return local_http and request.url.scheme == "http"


def signed_in(request: Request) -> Professional:
    local_transport(request)
    verify_csrf = request.method in MUTATING_METHODS
    return request.app.state.access.session(
        request.cookies.get(ACCESS_COOKIE_NAME),
        csrf_token=request.headers.get(CSRF_HEADER_NAME),
        verify_csrf=verify_csrf,
    )


def clinical_user(request: Request, actor: Professional = Depends(signed_in)) -> Professional:
    policy = request.app.state.access.require_policy()
    if actor.estado != "aprovada" or actor.papel not in CLINICAL_ROLES:
        raise AccessError(403, "A conta não está habilitada para conduzir atendimentos.")
    if actor.politica_lida != policy.versao:
        raise AccessError(403, "Leia o aviso de privacidade vigente antes de acessar os atendimentos.")
    return actor


@router.get("/auth/privacidade")
def privacy(request: Request):
    policy = request.app.state.access.policy
    return {"politica": asdict(policy) if policy else None}


@router.get("/auth/unidades")
def units(request: Request):
    request.app.state.access.require_policy()
    return request.app.state.access.units()


@router.post("/auth/solicitacoes", status_code=202)
def registration(form: Registration, request: Request):
    local_transport(request)
    request.app.state.access.register(form.login, form.senha, form.unidade, form.politica)
    return {"ok": True}


@router.post("/auth/sessao")
def login(form: Credentials, request: Request, response: Response):
    local_transport(request)
    tokens, actor = request.app.state.access.login(form.login, form.senha)
    request.app.state.tokens.set_cookies(response, tokens)
    return asdict(actor)


@router.post("/auth/refresh")
def refresh_session(request: Request, response: Response):
    local_transport(request)
    tokens, actor = request.app.state.access.refresh(
        request.cookies.get(REFRESH_COOKIE_NAME),
        csrf_token=request.headers.get(CSRF_HEADER_NAME),
        verify_csrf=True,
    )
    request.app.state.tokens.set_cookies(response, tokens)
    return asdict(actor)


@router.get("/auth/sessao")
def session(actor: Professional = Depends(signed_in)):
    return asdict(actor)


@router.post("/auth/sair")
def logout(request: Request, response: Response):
    local_transport(request)
    access_cookie = request.cookies.get(ACCESS_COOKIE_NAME)
    refresh_cookie = request.cookies.get(REFRESH_COOKIE_NAME)
    if access_cookie or refresh_cookie:
        request.app.state.access.logout(
            access_cookie,
            refresh_cookie,
            csrf_token=request.headers.get(CSRF_HEADER_NAME),
            verify_csrf=True,
        )
    request.app.state.tokens.unset_cookies(response)
    return {"ok": True}


@router.post("/auth/ciencia")
def acknowledgment(form: Acknowledgment, request: Request, actor: Professional = Depends(signed_in)):
    request.app.state.access.acknowledge(actor, form.versao)
    return {"ok": True}


@router.get("/admin/contas")
def accounts(request: Request, actor: Professional = Depends(signed_in)):
    return request.app.state.access.accounts(actor)


@router.post("/admin/contas/{target_id}")
def review(target_id: UUID, form: Review, request: Request, actor: Professional = Depends(signed_in)):
    request.app.state.access.review(actor, target_id, form.acao, form.papel)
    return {"ok": True}
