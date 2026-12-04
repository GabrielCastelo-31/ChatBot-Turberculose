"""Rotas HTTP de catálogo de roteiros e busca de medicamentos no PostgreSQL."""
from typing import Annotated
from fastapi import APIRouter, Query, Request
from ..application.atendimento import opening_options as resolve_opening_options
from ..dependencies import ClinicalUserDep

router = APIRouter(prefix="/api", tags=["catalogo"])


@router.get("/roteiro")
def opening_options(request: Request, doenca: str | None = None):
    return resolve_opening_options(request.app.state.catalog, doenca)


@router.get("/catalogo/cmed")
def cmed_search(
    request: Request,
    q: Annotated[str, Query(min_length=2, max_length=120)],
    actor: ClinicalUserDep,
):
    del actor
    return request.app.state.cmed.search(q)
