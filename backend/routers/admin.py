"""Rotas HTTP administrativas de contas profissionais e papéis por unidade."""
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict
from ..dependencies import SignedInDep

router = APIRouter(prefix="/api/admin", tags=["admin"])


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    acao: Literal["aprovar", "rejeitar", "revogar", "papel"]
    papel: Literal["farmaceutico", "admin"] | None = None


@router.get("/contas")
def accounts(request: Request, actor: SignedInDep):
    return request.app.state.access.accounts(actor)


@router.post("/contas/{target_id}")
def review(target_id: UUID, form: Review, request: Request, actor: SignedInDep):
    request.app.state.access.review(actor, target_id, form.acao, form.papel)
    return {"ok": True}
