"""
Testes de Integração End-to-End da API FastAPI.
Valida o fluxo completo de HU1 e HU2 via chamadas HTTP.
"""

import pytest
from fastapi.testclient import TestClient
from src.main import app


@pytest.fixture
def client():
    return TestClient(app)


def test_api_health_check(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_api_html_index(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "Assistente de Cuidado Farmacêutico" in res.text


def test_fluxo_completo_hu1_e_hu2_via_api(client):
    """
    Testa o ciclo de ponta a ponta:
    1. Login do farmacêutico
    2. Consulta do perfil /me
    3. Aceite do termo de privacidade LGPD
    4. Pré-visualização do roteiro de TB ativa
    5. Abertura do atendimento com roteamento dinâmico
    6. Consulta do atendimento aberto por ID
    7. Listagem dos atendimentos da unidade
    8. Verificação do log de auditoria
    """
    # 1. Login com conta de teste
    res_login = client.post(
        "/api/auth/login",
        json={"login": "mariana.farm", "password": "senha123"},
    )
    assert res_login.status_code == 200
    data_login = res_login.json()
    assert data_login["sucesso"] is True
    token = data_login["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Consulta /me
    res_me = client.get("/api/auth/me", headers=headers)
    assert res_me.status_code == 200
    assert res_me.json()["nome"] == "Dra. Mariana Souza (Fictícia)"
    assert res_me.json()["pode_atender"] is True

    # 3. Consulta e Aceite do Termo de Privacidade
    res_notice = client.get("/api/auth/privacy-notice")
    assert res_notice.status_code == 200
    versao = res_notice.json()["versao"]

    res_accept = client.post(
        "/api/auth/privacy-notice/accept",
        json={"versao": versao},
        headers=headers,
    )
    assert res_accept.status_code == 200

    # 4. Preview de Roteiro
    res_preview = client.post(
        "/api/attendances/preview-workflow",
        json={
            "tipo_cuidado": "TB_ATIVA",
            "status_tratamento": "INICIANDO",
            "fase_tratamento": "INTENSIVA",
        },
        headers=headers,
    )
    assert res_preview.status_code == 200
    steps = res_preview.json()
    assert len(steps) >= 5

    # 5. Início de Atendimento (HU2 / US-002)
    res_start = client.post(
        "/api/attendances",
        json={
            "tipo_cuidado": "TB_ATIVA",
            "status_tratamento": "INICIANDO",
            "fase_tratamento": "INTENSIVA",
            "observacoes_iniciais": "Teste via API FastAPI",
        },
        headers=headers,
    )
    assert res_start.status_code == 201
    atd = res_start.json()
    atd_id = atd["id"]
    assert atd_id.startswith("ATD-")
    assert atd["tipo_cuidado"] == "TB_ATIVA"
    assert len(atd["roteiro"]) >= 5

    # 6. Consulta do Atendimento por ID
    res_get = client.get(f"/api/attendances/{atd_id}", headers=headers)
    assert res_get.status_code == 200
    assert res_get.json()["id"] == atd_id

    # 7. Listagem de Atendimentos
    res_list = client.get("/api/attendances", headers=headers)
    assert res_list.status_code == 200
    assert any(item["id"] == atd_id for item in res_list.json())

    # 8. Verificação de Auditoria
    res_audit = client.get(f"/api/audit/logs?recurso_id={atd_id}", headers=headers)
    assert res_audit.status_code == 200
    logs = res_audit.json()
    assert len(logs) >= 1
    assert logs[0]["acao"] == "ATENDIMENTO_INICIADO"


def test_api_bloqueio_conta_inativa(client):
    """Verifica retorno 403 Forbidden para tentativa de login com conta revogada."""
    res = client.post(
        "/api/auth/login",
        json={"login": "roberto.revogado", "password": "senha123"},
    )
    assert res.status_code == 403
    assert "inativa ou revogada" in res.json()["detail"].lower()


def test_api_bloqueio_sem_token(client):
    """Verifica retorno 401 Unauthorized para endpoints protegidos sem cabeçalho."""
    res = client.get("/api/auth/me")
    assert res.status_code == 401
