"""Ponto de entrada FastAPI: composição hexagonal (lifespan), middlewares, handlers e routers."""
import os
from contextlib import asynccontextmanager
from urllib.parse import urlsplit
from authx.exceptions import AuthXException, CSRFError
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, select
from .adapters.auth.authx import (
    AuthXTokenProvider,
    jwt_secret_from_env,
    privacy_policy_from_env,
)
from .adapters.auth.password import Argon2PasswordHasher
from .adapters.catalog.cmed_postgres import PostgresCmedCatalog
from .adapters.persistence.access_repository import PostgresAccessRepository
from .adapters.persistence.atendimento_repository import PostgresRoteiroCatalog
from .application.access import AccessService
from .application.atendimento import CachedRoteiroCatalog
from .domain.access import AccessError
from .domain.atendimento import ConflictError, InputError
from .routers import admin, atendimentos, auth, catalogo


@asynccontextmanager
async def lifespan(app: FastAPI):
    public_origin = os.getenv("TB_PUBLIC_ORIGIN")
    if public_origin is not None:
        origin = urlsplit(public_origin)
        if not origin.hostname or public_origin != f"https://{origin.hostname}":
            raise ValueError("TB_PUBLIC_ORIGIN deve ser uma origem HTTPS canônica, sem caminho nem porta.")
    app.state.public_origin = public_origin
    engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True, hide_parameters=True)
    local_http = os.getenv("TB_HTTP_LOCAL") == "1"
    app.state.azure_https_proxy = os.getenv("TB_AZURE_HTTPS_PROXY") == "1"
    tokens = AuthXTokenProvider(secret=jwt_secret_from_env(), local_http=local_http)
    app.state.engine = engine
    app.state.catalog = CachedRoteiroCatalog(PostgresRoteiroCatalog(engine))
    app.state.tokens = tokens
    app.state.access = AccessService(
        PostgresAccessRepository(engine),
        privacy_policy_from_env(),
        hasher=Argon2PasswordHasher(),
        tokens=tokens,
    )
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

app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(catalogo.router)
app.include_router(atendimentos.router)


@app.middleware("http")
async def local_request(request: Request, call_next):
    response = None
    if request.method in ("POST", "PATCH", "PUT", "DELETE"):
        fetch_site = (request.headers.get("sec-fetch-site") or "").strip().lower()
        origin = request.headers.get("origin")
        expected_origin = request.app.state.public_origin or f"{request.url.scheme}://{request.headers.get('host')}"
        if fetch_site == "cross-site" or (origin and origin != expected_origin):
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
async def invalid_request(request: Request, exc: RequestValidationError):
    return JSONResponse({"erro": "Campos inválidos. Confira os dados informados."}, 400)


@app.exception_handler(InputError)
async def invalid(request: Request, exc: InputError):
    return JSONResponse({"erro": str(exc)}, 400)


@app.exception_handler(AccessError)
async def access_error(request: Request, exc: AccessError):
    return JSONResponse({"erro": str(exc)}, exc.status)


@app.exception_handler(AuthXException)
async def authx_error(request: Request, exc: AuthXException):
    if isinstance(exc, CSRFError):
        return JSONResponse({"erro": "Token CSRF ausente ou inválido."}, 403)
    return JSONResponse({"erro": "Sessão expirada ou revogada. Entre novamente."}, 401)


@app.exception_handler(ConflictError)
async def conflict(request: Request, exc: ConflictError):
    return JSONResponse({"erro": str(exc)}, 409)


@app.exception_handler(KeyError)
async def missing(request: Request, exc: KeyError):
    return JSONResponse({"erro": "Atendimento não encontrado."}, 404)


@app.get("/health")
def health(request: Request):
    with request.app.state.engine.connect() as conn:
        conn.execute(select(1))
    return {"ok": True}
