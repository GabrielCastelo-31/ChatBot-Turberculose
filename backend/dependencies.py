"""Dependências compartilhadas do FastAPI (autenticação, autorização e composição de serviços)."""
from __future__ import annotations
from typing import Annotated
from fastapi import Depends, Request
from .adapters.auth.authx import ACCESS_COOKIE_NAME, CSRF_HEADER_NAME
from .adapters.persistence.atendimento_repository import PostgresRepository
from .application.atendimento import Atendimento
from .domain.access import CLINICAL_ROLES, AccessError, Professional

MUTATING_METHODS = frozenset({"POST", "PATCH", "PUT", "DELETE"})


def local_transport(request: Request) -> bool:
    local_http = request.app.state.local_http and request.url.hostname in {"localhost", "127.0.0.1", "::1"}
    proxy_https = (
        request.app.state.azure_https_proxy and request.headers.getlist("x-forwarded-proto") == ["https"]
    )
    if request.url.scheme != "https" and not local_http and not proxy_https:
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


SignedInDep = Annotated[Professional, Depends(signed_in)]


def clinical_user(request: Request, actor: SignedInDep) -> Professional:
    policy = request.app.state.access.require_policy()
    if actor.estado != "aprovada" or actor.papel not in CLINICAL_ROLES:
        raise AccessError(403, "A conta não está habilitada para conduzir atendimentos.")
    if actor.politica_lida != policy.versao:
        raise AccessError(403, "Leia o aviso de privacidade vigente antes de acessar os atendimentos.")
    return actor


ClinicalUserDep = Annotated[Professional, Depends(clinical_user)]


def care_service(request: Request, actor: ClinicalUserDep) -> Atendimento:
    return Atendimento(
        PostgresRepository(request.app.state.engine, actor),
        request.app.state.catalog,
        request.app.state.cmed,
    )


CareServiceDep = Annotated[Atendimento, Depends(care_service)]
