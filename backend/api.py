import os
from contextlib import asynccontextmanager
from typing import Literal
from uuid import UUID
from authx.exceptions import AuthXException, CSRFError
from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import create_engine, select
from .access import AccessError, AccessService, PrivacyPolicy, Professional
from .access_api import clinical_user
from .access_api import router as access_router
from .access_repository import PostgresAccessRepository
from .application import (
    Atendimento,
    CachedRoteiroCatalog,
    WriteRequest,
)
from .application import (
    opening_options as resolve_opening_options,
)
from .authx_adapter import AuthXTokenProvider, jwt_secret_from_env
from .cmed import PostgresCmedCatalog
from .domain import ConflictError, InputError
from .repository import PostgresRepository, PostgresRoteiroCatalog


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Opening(Model):
    doenca: str | None = None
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


class Diagnosis(Model):
    forma: str = ""
    gravidade: str = ""
    sensibilidade: str = ""
    fase: str = ""
    localizacoes: list[str] = Field(default_factory=list, max_length=7)
    outra_localizacao: str = ""


class Concomitant(Model):
    categoria: Literal["medicamento", "alimento", "produto_saude"]
    entrada_original: str = Field(max_length=200)
    apresentacao_id: int | None = Field(default=None, gt=0, lt=2**63)
    concentracao: str = ""
    quantidade_por_tomada: str = Field(default="", max_length=40)
    unidade_tomada: str = Field(default="", max_length=40)
    horarios: list[str] = Field(default_factory=list, max_length=24)
    frequencia: str = "NAO_INFORMADA"
    texto_frequencia: str = ""
    confirmada: bool = False


class Concomitants(Model):
    estado: Literal["nao_informado", "nao_usa", "em_uso"]
    itens: list[Concomitant] = Field(default_factory=list, max_length=40)


class Answers(Model):
    tipo: str | None = None
    situacao: Literal["inicio", "curso", "concluido"] | None = None
    esquema: str | None = None
    idade: int | str | None = None
    peso: float | str | None = None
    documentos: dict[str, Literal["presente", "ausente", "incompleto", "nao_informado"]] | None = None
    prescricao: Prescription | None = None
    diagnostico: Diagnosis | None = None
    concomitantes: Concomitants | None = None


class Patch(Answers):
    etapa: str | None = None
    revisao_registro: int | None = Field(default=None, ge=0)


class Correction(Model):
    etapa: str = Field(min_length=1, max_length=64)
    revisao_registro: int = Field(ge=0)
    respostas: Answers


class Summary(Model):
    id: str
    tipo: str
    situacao: str


class ListItem(Summary):
    etapa: str
    rotulo_percurso: str
    rotulo_etapa: str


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
    revisao_registro: int
    diagnostico: dict
    concomitantes: dict
    campos: list[str]
    acoes: list[str]
    opcoes: dict
    etapas: list[dict]
    checklist: list[dict]
    rotulos: dict[str, str]


@asynccontextmanager
async def lifespan(app):
    engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True, hide_parameters=True)
    local_http = os.getenv("TB_HTTP_LOCAL") == "1"
    tokens = AuthXTokenProvider(secret=jwt_secret_from_env(), local_http=local_http)
    app.state.engine = engine
    app.state.catalog = CachedRoteiroCatalog(PostgresRoteiroCatalog(engine))
    app.state.tokens = tokens
    app.state.access = AccessService(PostgresAccessRepository(engine), PrivacyPolicy.configured(), tokens=tokens)
    app.state.cmed = PostgresCmedCatalog(engine)
    app.state.local_http = local_http
    try:
        yield
    finally:
        engine.dispose()


app = FastAPI(
    title="Assistente de atendimento farmacêutico",
    lifespan=lifespan,
    openapi_url="/api/openapi.json",
    docs_url=None,
    redoc_url=None,
)
app.include_router(access_router)


def care(request: Request, actor: Professional = Depends(clinical_user)):
    return Atendimento(PostgresRepository(request.app.state.engine, actor), request.app.state.catalog)


@app.middleware("http")
async def local_request(request, call_next):
    response = None
    if request.method in ("POST", "PATCH", "PUT", "DELETE"):
        fetch_site = (request.headers.get("sec-fetch-site") or "").strip().lower()
        origin = request.headers.get("origin")
        if fetch_site == "cross-site" or (origin and origin != f"{request.url.scheme}://{request.headers.get('host')}"):
            response = JSONResponse({"erro": "Origem não permitida."}, 403)
        elif request.method in ("POST", "PATCH", "PUT"):
            if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
                response = JSONResponse({"erro": "Envie application/json."}, 400)
    if response is None:
        response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
    return response


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    return JSONResponse({"erro": "Campos inválidos. Confira os dados informados."}, 400)


@app.exception_handler(InputError)
async def invalid(request, exc):
    return JSONResponse({"erro": str(exc)}, 400)


@app.exception_handler(AccessError)
async def access_error(request, exc):
    return JSONResponse({"erro": str(exc)}, exc.status)


@app.exception_handler(AuthXException)
async def authx_error(request, exc):
    if isinstance(exc, CSRFError):
        return JSONResponse({"erro": "Token CSRF ausente ou inválido."}, 403)
    return JSONResponse({"erro": "Sessão expirada ou revogada. Entre novamente."}, 401)


@app.exception_handler(ConflictError)
async def conflict(request, exc):
    return JSONResponse({"erro": str(exc)}, 409)


@app.exception_handler(KeyError)
async def missing(request, exc):
    return JSONResponse({"erro": "Atendimento não encontrado."}, 404)


@app.get("/health")
def health(request: Request):
    with request.app.state.engine.connect() as conn:
        conn.execute(select(1))
    return {"ok": True}


@app.get("/api/roteiro")
def opening_options(request: Request, doenca: str | None = None):
    return resolve_opening_options(request.app.state.catalog, doenca)


@app.get("/api/catalogo/cmed")
def cmed_search(
    request: Request,
    q: str = Query(min_length=3, max_length=120),
    actor: Professional = Depends(clinical_user),
):
    return request.app.state.cmed.search(q)


@app.get("/api/atendimentos", response_model=list[ListItem])
def list_records(service: Atendimento = Depends(care)):
    return service.list()


@app.post("/api/atendimentos", status_code=201, response_model=Detail)
def create(payload: Opening, idempotency_key: UUID | None = Header(None), service: Atendimento = Depends(care)):
    data = payload.model_dump()
    return service.create(data, WriteRequest.from_payload(idempotency_key, data))


@app.get("/api/atendimentos/{key}", response_model=Detail)
def get(key: str, service: Atendimento = Depends(care)):
    return service.get(key)


@app.patch("/api/atendimentos/{key}", response_model=Detail)
def patch(
    key: str,
    payload: Patch,
    idempotency_key: UUID | None = Header(None),
    service: Atendimento = Depends(care),
):
    data = payload.model_dump(exclude_unset=True, exclude={"revisao_registro"})
    stamp = WriteRequest.from_payload(idempotency_key, payload.model_dump(exclude_unset=True))
    return service.update(key, data, stamp, expected=payload.revisao_registro)


@app.post("/api/atendimentos/{key}/correcoes", response_model=Detail)
def correct(
    key: str,
    payload: Correction,
    idempotency_key: UUID | None = Header(None),
    service: Atendimento = Depends(care),
):
    stamp = WriteRequest.from_payload(idempotency_key, payload.model_dump(exclude_unset=True))
    return service.correct(
        key,
        payload.etapa,
        payload.respostas.model_dump(exclude_unset=True),
        payload.revisao_registro,
        stamp,
    )


@app.get("/api/atendimentos/{key}/correcoes")
def corrections(key: str, service: Atendimento = Depends(care)):
    return service.corrections(key)
