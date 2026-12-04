"""Rotas HTTP de autenticação, cadastro, sessão JWT em cookies (AuthX), refresh e ciência."""
from dataclasses import asdict
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from ..adapters.auth.authx import (
    ACCESS_COOKIE_NAME,
    CSRF_HEADER_NAME,
    REFRESH_COOKIE_NAME,
)
from ..dependencies import SignedInDep, local_transport

router = APIRouter(prefix="/api/auth", tags=["auth"])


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


@router.get("/privacidade")
def privacy(request: Request):
    policy = request.app.state.access.policy
    return {"politica": asdict(policy) if policy else None}


@router.get("/unidades")
def units(request: Request):
    request.app.state.access.require_policy()
    return request.app.state.access.units()


@router.post("/solicitacoes", status_code=202)
def registration(form: Registration, request: Request):
    local_transport(request)
    request.app.state.access.register(form.login, form.senha, form.unidade, form.politica)
    return {"ok": True}


@router.post("/sessao")
def login(form: Credentials, request: Request, response: Response):
    local_transport(request)
    tokens, actor = request.app.state.access.login(form.login, form.senha)
    request.app.state.tokens.set_cookies(response, tokens)
    return asdict(actor)


@router.post("/refresh")
def refresh_session(request: Request, response: Response):
    local_transport(request)
    tokens, actor = request.app.state.access.refresh(
        request.cookies.get(REFRESH_COOKIE_NAME),
        csrf_token=request.headers.get(CSRF_HEADER_NAME),
        verify_csrf=True,
    )
    request.app.state.tokens.set_cookies(response, tokens)
    return asdict(actor)


@router.get("/sessao")
def session(actor: SignedInDep):
    return asdict(actor)


@router.post("/sair")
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


@router.post("/ciencia")
def acknowledgment(form: Acknowledgment, request: Request, actor: SignedInDep):
    request.app.state.access.acknowledge(actor, form.versao)
    return {"ok": True}
