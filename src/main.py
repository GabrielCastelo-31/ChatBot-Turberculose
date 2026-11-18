"""
Ponto de Entrada da Aplicação FastAPI - Assistente de Cuidado Farmacêutico em Tuberculose.
"""

import os
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from src.api.attendance_routes import router as attendance_router
from src.api.audit_routes import router as audit_router
from src.api.auth_routes import router as auth_router

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(BASE_DIR, "web", "templates")
STATIC_DIR = os.path.join(BASE_DIR, "web", "static")

app = FastAPI(
    title="Assistente de Cuidado Farmacêutico em Tuberculose",
    description="Sistema de apoio ao farmacêutico em tuberculose ativa e ILTB (HU1 / US-001 e HU2 / US-002).",
    version="0.2.0",
)

# CORS para desenvolvimento
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Monta arquivos estáticos e templates
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
templates = Jinja2Templates(directory=TEMPLATES_DIR)

# Registra rotas da API
app.include_router(auth_router)
app.include_router(attendance_router)
app.include_router(audit_router)


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    """Página principal da interface web acessível (US-049)."""
    return templates.TemplateResponse(request=request, name="index.html")


@app.get("/health")
def health_check():
    """Endpoint de checagem de integridade do serviço."""
    return {"status": "ok", "app": "chatbot-tuberculose", "versao": "0.2.0"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("src.main:app", host="0.0.0.0", port=8000, reload=True)
