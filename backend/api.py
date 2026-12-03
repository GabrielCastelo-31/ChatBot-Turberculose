import os
from contextlib import asynccontextmanager
from typing import Literal
from uuid import UUID
from fastapi import FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import create_engine, select
from .application import Atendimento, CachedRoteiroCatalog
from .domain import InputError
from .repository import PostgresRepository, PostgresRoteiroCatalog


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Opening(Model):
    doenca: str = "tb"
    tipo: str
    situacao: Literal["inicio", "curso", "concluido"]
    esquema: str = ""


class Medication(Model):
    nome: str = ""
    forma: str = ""
    concentracao: str = ""
    dose: str = ""
    frequencia: str = ""
    duracao: str = ""
    horario_prescrito: str = ""
    horario_planejado: str = ""


class Prescription(Model):
    prescritor: str = ""
    emissao: str = ""
    vias: int | str | None = None
    medicamentos: list[Medication] = []
    validade_profissional: Literal["pendente", "regular", "irregular"] = "pendente"


class Patch(Model):
    tipo: str | None = None
    situacao: Literal["inicio", "curso", "concluido"] | None = None
    etapa: str | None = None
    esquema: str | None = None
    idade: int | str | None = None
    peso: float | str | None = None
    documentos: dict[str, Literal["presente", "ausente", "incompleto", "nao_informado"]] | None = None
    prescricao: Prescription | None = None


class Summary(Model):
    id: str
    tipo: str
    situacao: str


class Detail(Summary):
    roteiro: str
    esquema: str
    etapa: str
    idade: int | None
    peso: float | None
    documentos: dict[str, str]
    prescricao: Prescription
    transcrita: bool
    revisao: dict[str, list[str]]
    contexto_demo: dict[str, str]
    campos: list[str]
    acoes: list[str]
    opcoes: dict


@asynccontextmanager
async def lifespan(app):
    engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True, hide_parameters=True)
    app.state.engine = engine
    catalog = CachedRoteiroCatalog(PostgresRoteiroCatalog(engine))
    app.state.service = Atendimento(PostgresRepository(engine), catalog)
    yield
    engine.dispose()


app = FastAPI(title="Atendimento farmacêutico TB/ILTB", lifespan=lifespan, openapi_url="/api/openapi.json",
              docs_url=None, redoc_url=None)


@app.middleware("http")
async def local_request(request, call_next):
    if request.method in ("PATCH", "POST"):
        origin = request.headers.get("origin")
        if origin and origin != f"{request.url.scheme}://{request.headers.get('host')}":
            return JSONResponse({"erro": "Origem não permitida."}, 400)
        if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            return JSONResponse({"erro": "Envie application/json."}, 400)
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    return JSONResponse({"erro": "Campos inválidos. Confira os dados informados."}, 400)


@app.exception_handler(InputError)
async def invalid(request, exc):
    return JSONResponse({"erro": str(exc)}, 400)


@app.exception_handler(KeyError)
async def missing(request, exc):
    return JSONResponse({"erro": "Atendimento não encontrado."}, 404)


@app.get("/health")
def health(request: Request):
    with request.app.state.engine.connect() as conn:
        conn.execute(select(1))
    return {"ok": True}


@app.get("/api/roteiro")
def opening_options(request: Request, doenca: str = "tb"):
    return request.app.state.service.opening_options(doenca)


@app.get("/api/atendimentos", response_model=list[Summary])
def list_records(request: Request):
    return request.app.state.service.list()


@app.post("/api/atendimentos", status_code=201, response_model=Detail)
def create(payload: Opening, request: Request, idempotency_key: UUID | None = Header(None)):
    return request.app.state.service.create(payload.model_dump(), idempotency_key)


@app.get("/api/atendimentos/{key}", response_model=Detail)
def get(key: str, request: Request):
    return request.app.state.service.get(key)


@app.patch("/api/atendimentos/{key}", response_model=Detail)
def patch(key: str, payload: Patch, request: Request, idempotency_key: UUID | None = Header(None)):
    return request.app.state.service.update(key, payload.model_dump(exclude_unset=True), idempotency_key)
