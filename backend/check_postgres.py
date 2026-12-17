"""Integração HTTP e PostgreSQL para a stack descartável de compose.ci.yaml."""
import argparse
import json
import math
import os
from concurrent.futures import ThreadPoolExecutor
from http.cookiejar import CookieJar
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener
from uuid import UUID, uuid4
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from .adapters.auth.authx import privacy_policy_from_env
from .adapters.auth.password import Argon2PasswordHasher
from .adapters.catalog.cmed_postgres import import_catalog
from .adapters.persistence.access_repository import PostgresAccessRepository
from .application.access import AccessService


class Client:
    def __init__(self):
        self.cookies = CookieJar()
        self.http = build_opener(HTTPCookieProcessor(self.cookies))

    def cookie(self, name):
        for item in self.cookies:
            if item.name == name:
                return item.value
        return None

    def request(self, path, method="GET", body=None, status=200, token=None, extra_headers=None, send_csrf=True):
        headers = {"Content-Type": "application/json"}
        if send_csrf and method in ("POST", "PATCH", "PUT", "DELETE"):
            csrf = (
                self.cookie("tb_csrf_refresh") or self.cookie("tb_csrf_access")
                if path in ("auth/refresh", "auth/sair")
                else self.cookie("tb_csrf_access")
            )
            if csrf:
                headers["X-CSRF-TOKEN"] = csrf
        if extra_headers:
            headers.update(extra_headers)
        if token:
            headers["Idempotency-Key"] = token
        req = Request(
            "http://localhost:8000/api/" + path,
            method=method,
            headers=headers,
            data=None if body is None else json.dumps(body).encode(),
        )
        try:
            response = self.http.open(req, timeout=15)
        except HTTPError as error:
            response = error
        with response:
            if response.code < 500:
                assert response.headers.get("Cache-Control") == "no-store"
                assert response.headers.get("X-Content-Type-Options") == "nosniff"
                assert response.headers.get("X-Frame-Options") == "DENY"
            result = json.load(response)
            assert response.code == status, (method, path, response.code, result)
            return result

    def login(self, login, password, status=200):
        return self.request("auth/sessao", "POST", {"login": login, "senha": password}, status=status)


def verify_migrations(engine):
    config = Config(str(Path(__file__).with_name("alembic.ini")))
    legacy = uuid4()
    command.downgrade(config, "base")
    command.upgrade(config, "0001")
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO atendimento (codigo_publico, roteiro_versao_id, tipo, situacao, esquema, etapa, idade)
            SELECT :id, id, 'tb', 'curso', '', 'dados', 41 FROM roteiro_versao WHERE codigo = 'tb-v1'
        """), {"id": legacy})
        conn.execute(text("""
            INSERT INTO checklist (atendimento_id, tipo, estado)
            SELECT id, 'foto', 'presente' FROM atendimento WHERE codigo_publico = :id
        """), {"id": legacy})
    with engine.connect() as conn:
        original = conn.execute(text("""
            SELECT definicao, fonte_referencia FROM roteiro_versao WHERE codigo = 'tb-v1'
        """)).one()
        original_etapas = [
            dict(row)
            for row in conn.execute(text("""
                SELECT re.codigo, re.campos
                FROM roteiro_etapa re
                JOIN roteiro_versao rv ON rv.id = re.roteiro_versao_id
                WHERE rv.codigo = 'tb-v1'
                ORDER BY re.ordem
            """)).mappings()
        ]
    command.upgrade(config, "head")
    command.downgrade(config, "0001")
    command.upgrade(config, "head")
    with engine.connect() as conn:
        assert conn.execute(text("""
            SELECT definicao, fonte_referencia FROM roteiro_versao WHERE codigo = 'tb-v1' AND status = 'arquivado'
        """)).one() == original
        etapas_v1 = [
            dict(row)
            for row in conn.execute(text("""
                SELECT re.codigo, re.campos
                FROM roteiro_etapa re
                JOIN roteiro_versao rv ON rv.id = re.roteiro_versao_id
                WHERE rv.codigo = 'tb-v1'
                ORDER BY re.ordem
            """)).mappings()
        ]
        assert etapas_v1 == original_etapas
        assert conn.execute(
            text("SELECT idade, unidade_id FROM atendimento WHERE codigo_publico = :id"),
            {"id": legacy},
        ).one() == (41, None)
        v2_def = conn.scalar(text("SELECT definicao FROM roteiro_versao WHERE codigo = 'tb-v2'"))
        assert "etapas" not in v2_def
        assert "diagnostico" in v2_def and "concomitantes" in v2_def
        assert "1X_DIA" in v2_def["concomitantes"]["frequencias"]
        for version in ("tb-v1", "tb-v2"):
            for stmt in (
                "UPDATE roteiro_versao SET definicao = '{}'::jsonb WHERE codigo = :version",
                "DELETE FROM roteiro_versao WHERE codigo = :version",
                "UPDATE roteiro_etapa SET rotulo = 'Alterado' WHERE roteiro_versao_id = (SELECT id FROM roteiro_versao WHERE codigo = :version)",
                "DELETE FROM roteiro_etapa WHERE roteiro_versao_id = (SELECT id FROM roteiro_versao WHERE codigo = :version)",
            ):
                try:
                    with conn.begin_nested():
                        conn.execute(text(stmt), {"version": version})
                except ProgrammingError as exc:
                    assert "imutável" in str(exc) or "imutáveis" in str(exc) or "removido" in str(exc)
                else:
                    raise AssertionError("Versão publicada ou arquivada alterada.")
    return legacy


def verify_accounts(engine, legacy, password):
    access = AccessService(
        PostgresAccessRepository(engine),
        privacy_policy_from_env(),
        hasher=Argon2PasswordHasher(),
    )
    access.add_unit("norte", "Unidade Norte")
    access.add_unit("sul", "Unidade Sul")
    master_profile = access.bootstrap("integracao.mestre", password, "norte")
    guest, master, worker, south, local_admin = (Client() for _ in range(5))

    # CSRF cross-site bloqueado
    guest.request("auth/sessao", "POST", {"login": "x", "senha": password}, status=403,
                  extra_headers={"Sec-Fetch-Site": "cross-site"})
    guest.request("auth/sessao", "POST", {"login": "x", "senha": password}, status=403,
                  extra_headers={"Origin": "https://evil.example"})
    public_origin = os.getenv("TB_PUBLIC_ORIGIN", "http://localhost:8000")
    guest.request("auth/refresh", "POST", {}, status=401, extra_headers={"Origin": public_origin})
    guest.request("auth/refresh", "POST", {}, status=403,
                  extra_headers={"Origin": "https://evil.example", "X-Forwarded-Host": "evil.example"})

    guest.request("atendimentos", status=401)
    assert guest.request("auth/privacidade")["politica"]["versao"] == "ci"
    for login, unit in (
        ("profissional.norte", "norte"),
        ("profissional.sul", "sul"),
        ("administrador.norte", "norte"),
        ("profissional.rejeitado", "norte"),
    ):
        guest.request(
            "auth/solicitacoes",
            "POST",
            {"login": login, "senha": password, "unidade": unit, "politica": "ci"},
            status=202,
        )

    # Ciência de privacidade registrada no evento da conta desde o cadastro
    with engine.connect() as conn:
        assert conn.scalar(text(
            "SELECT count(*) FROM evento_conta WHERE acao = 'ciencia_privacidade' AND alteracao->>'versao' = 'ci'"
        )) == 4

    # Conta pendente não recebe sessão
    worker.login("profissional.norte", password, status=403)
    worker.request("atendimentos", status=401)
    worker.request("admin/contas", status=401)

    master.login("integracao.mestre", password)
    assert master.cookie("tb_access") and master.cookie("tb_refresh")
    assert master.cookie("tb_csrf_access") and master.cookie("tb_csrf_refresh")
    master.request("atendimentos", status=403)
    master.request("auth/ciencia", "POST", {"versao": "ci"}, status=403)
    # Sem X-CSRF-TOKEN, AuthX bloqueia mutação autenticada com 403
    master.request("admin/contas/" + str(master_profile.id), "POST", {"acao": "revogar"}, status=403, send_csrf=False)
    accounts = {item["login"]: item for item in master.request("admin/contas")}
    master.request("admin/contas/" + str(master_profile.id), "POST", {"acao": "revogar"}, status=403)
    for login, account in accounts.items():
        if login != "integracao.mestre":
            master.request(
                "admin/contas/" + account["id"],
                "POST",
                {"acao": "rejeitar" if login == "profissional.rejeitado" else "aprovar"},
            )
    master.request(
        "admin/contas/" + accounts["administrador.norte"]["id"],
        "POST",
        {"acao": "papel", "papel": "admin"},
    )
    local_admin.login("administrador.norte", password)
    worker.login("profissional.norte", password)
    south.login("profissional.sul", password)
    assert not worker.request("atendimentos")
    worker.request("atendimentos/" + legacy.hex, status=404)
    local_admin.request("admin/contas/" + accounts["profissional.sul"]["id"], "POST", {"acao": "revogar"}, status=403)
    visible = {item["login"] for item in local_admin.request("admin/contas")}
    assert visible == {"profissional.norte", "profissional.rejeitado"}
    assert not local_admin.request("atendimentos")
    access.assign_legacy(master_profile, legacy, "norte")
    access.assign_legacy(master_profile, legacy, "norte")
    south.request("atendimentos/" + legacy.hex, status=404)
    historical = worker.request("atendimentos/" + legacy.hex)
    assert historical["roteiro"] == "tb-v1" and historical["idade"] == 41
    assert historical["documentos"]["foto"] == "presente"
    assert "etapas" not in historical and "rotulos" not in historical and "checklist" not in historical
    v1_meta = worker.request("roteiro/tb-v1")
    assert [step["codigo"] for step in v1_meta["etapas"]] == ["dados", "documentos", "prescricao", "revisao"]
    return worker, south, master, accounts


def verify_cmed(engine, source, worker):
    def search(phrase):
        return worker.request("catalogo/cmed?" + urlencode({"q": phrase}))

    # Base curada SADF já disponível no PostgreSQL antes mesmo da carga CMED
    dtg = search("DTG")
    assert any(s["termo"] == "DTG" and s["tipo_termo"] == "sigla" and s["origem"] == "curado" for s in dtg["sugestoes"])
    assert dtg["resolvido"]["principio_ativo"] == "dolutegravir"
    glifage = search("Glifage")
    assert glifage["resolvido"]["principio_ativo"] == "metformina"
    assert glifage["resolvido"]["origem"] == "curado"

    # Carga CMED idempotente preservando origem='curado'
    first = import_catalog(engine, source)
    with engine.connect() as conn:
        count, last = conn.execute(text("SELECT count(*), max(id) FROM catalogo_apresentacao WHERE ativa")).one()
    assert first == import_catalog(engine, source)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*), max(id) FROM catalogo_apresentacao WHERE ativa")).one() == (count, last)

    baycuten = search("baycuten")
    assert any(
        s["termo"] == "BAYCUTEN N" and s["principio_ativo"] == "dexametasona + clotrimazol"
        for s in baycuten["sugestoes"]
    )
    assert any(s["principio_ativo"] == "losartana" for s in search("lozartana")["sugestoes"])
    losartana = search("losartana")
    assert losartana["apresentacoes"] and losartana["apresentacoes"]["nivel"] == "generico"
    assert losartana["apresentacoes"]["concentracoes"]
    return losartana["apresentacoes"]


def verify_care(worker, south, presentation, password):
    catalog = worker.request("roteiro")
    assert catalog["codigo"] == "tb-v2"
    assert set(catalog["esquemas"]) == {"tb", "iltb"}
    assert [e["codigo"] for e in catalog["etapas"]] == [
        "dados", "diagnostico", "documentos", "prescricao", "concomitantes", "revisao",
    ]
    assert catalog["rotulos"]["1X_DIA"] == "1x/dia (24/24h)"
    assert worker.request("roteiro?doenca=tb") == catalog
    worker.request("roteiro?doenca=desconhecida", status=400)
    worker.request("atendimentos/id-invalido", status=404)
    opening = {"tipo": "tb", "situacao": "inicio"}
    token = str(uuid4())
    visit = worker.request("atendimentos", "POST", opening, 201, token)
    assert visit["roteiro"] == "tb-v2" and UUID(visit["id"]) != UUID(token)
    assert worker.request("atendimentos", "POST", opening, 201, token) == visit
    worker.request("atendimentos", "POST", {**opening, "tipo": "iltb"}, 409, token)
    other = south.request("atendimentos", "POST", opening, 201, token)
    assert other["id"] != visit["id"]
    path = "atendimentos/" + visit["id"]
    south.request(path, status=404)
    south.request(path, "PATCH", {"idade": 30}, 404)
    south.request(path + "/correcoes", status=404)
    worker.request(path, "PATCH", {"documentos": {"foto": "ausente"}}, 400)
    worker.request(path, "PATCH", {"idade": 41, "peso": -1}, 400)
    assert worker.request(path) == visit
    worker.request(path, "PATCH", {"idade": 35, "peso": 72.5, "etapa": "diagnostico"})
    at_diag = worker.request(path)
    assert at_diag["peso"] == 72.5
    assert set(at_diag["opcoes"]) == {"diagnostico", "diagnostico_meta", "perfil_revisao"}
    dados_ctx = worker.request(path + "/etapas/dados")
    assert dados_ctx["etapa"] == "dados" and "tipos" in dados_ctx["opcoes"]
    worker.request(
        path,
        "PATCH",
        {
            "diagnostico": {
                "forma": "mista",
                "gravidade": "grave",
                "sensibilidade": "aguardando",
                "fase": "intensiva",
                "localizacoes": ["pleural", "outra"],
                "outra_localizacao": "Abdominal",
            },
            "etapa": "documentos",
        },
    )
    parallel = Client()
    parallel.cookies = worker.cookies
    parallel.http = worker.http
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(worker.request, path, "PATCH", {"documentos": {"foto": "ausente"}})
        second = pool.submit(parallel.request, path, "PATCH", {"documentos": {"sus": "presente"}})
        first.result()
        second.result()
    saved = worker.request(path, "PATCH", {"etapa": "prescricao"})
    assert saved["documentos"] == {"foto": "ausente", "sus": "presente", "prescricao": "nao_informado"}
    worker.request(
        path,
        "PATCH",
        {
            "etapa": "concomitantes",
            "prescricao": {
                "emissao": "01/11/2026",
                "medicamentos": [{"nome": "Rifampicina", "concentracao": "300 mg", "horario_prescrito": "08:00"}],
            },
        },
    )
    raw = "  Glifage XR  "
    items = [
        {
            "categoria": "medicamento",
            "entrada_original": raw,
            "concentracao": "500 MG",
            "quantidade_por_tomada": "1",
            "unidade_tomada": "comprimido",
            "horarios": ["08:00"],
            "frequencia": "CUSTOM_TEXT",
            "texto_frequencia": "08:00 e 20:00",
        }
    ]
    items.append({**items[0], "entrada_original": "Metformina", "frequencia": "1X_DIA", "texto_frequencia": ""})
    reviewed = worker.request(
        path,
        "PATCH",
        {"concomitantes": {"estado": "em_uso", "itens": items}, "etapa": "revisao"},
    )
    assert any("possível repetição de metformina" in p for p in reviewed["revisao"]["pendencias"])
    assert reviewed["concomitantes"]["itens"][0]["entrada_original"] == raw
    assert reviewed["concomitantes"]["itens"][0]["catalogo"]["principio_ativo"] == "metformina"
    assert reviewed["concomitantes"]["itens"][0]["catalogo"]["origem"] == "curado"
    assert math.isclose(reviewed["concomitantes"]["itens"][0]["tomadas_por_dia"], 2.0)
    assert reviewed["concomitantes"]["itens"][0]["horarios_sugeridos"] == ["08:00", "20:00"]

    correction = {
        "etapa": "diagnostico",
        "revisao_registro": reviewed["revisao_registro"],
        "respostas": {"diagnostico": {"gravidade": "nao_grave", "sensibilidade": "sensivel"}},
    }
    token = str(uuid4())
    corrected = worker.request(path + "/correcoes", "POST", correction, token=token)
    assert corrected["etapa"] == "revisao" and not any(
        "revisão específica" in p for p in corrected["revisao"]["pendencias"]
    )
    assert worker.request(path + "/correcoes", "POST", correction, token=token) == corrected
    worker.request(path + "/correcoes", "POST", correction, 409)
    items.pop()
    final = worker.request(
        path + "/correcoes",
        "POST",
        {
            "etapa": "concomitantes",
            "revisao_registro": corrected["revisao_registro"],
            "respostas": {"concomitantes": {"estado": "em_uso", "itens": items}},
        },
    )
    assert not any("possível repetição" in p for p in final["revisao"]["pendencias"])
    assert worker.request(path) == final
    history = worker.request(path + "/correcoes")
    assert len(history) == 2
    severity = history[1]["alteracao"]["campos"]["diagnostico"]["gravidade"]
    assert severity == {"antes": "grave", "depois": "nao_grave"}
    assert history[1]["unidade"] == "norte" and UUID(history[1]["ator"])
    listed = worker.request("atendimentos")
    assert any(item["id"] == visit["id"] and item["rotulo_etapa"] == "Revisão" for item in listed)

    # Refresh token rotaciona sessão; reuso do refresh anterior revoga imediatamente a conta
    old_refresh = worker.cookie("tb_refresh")
    old_refresh_csrf = worker.cookie("tb_csrf_refresh")
    worker.request("auth/refresh", "POST", {}, status=403, send_csrf=False)
    refreshed = worker.request("auth/refresh", "POST", {})
    assert refreshed["login"] == "profissional.norte"
    assert worker.cookie("tb_refresh") != old_refresh
    worker.request("atendimentos")
    replay = Client()
    replay.request(
        "auth/refresh",
        "POST",
        {},
        status=401,
        send_csrf=False,
        extra_headers={
            "Cookie": f"tb_refresh={old_refresh}; tb_csrf_refresh={old_refresh_csrf}",
            "X-CSRF-TOKEN": old_refresh_csrf,
        },
    )
    worker.request(path, status=401)
    worker.login("profissional.norte", password)
    worker.request("auth/sair", "POST", {})
    worker.request(path, status=401)
    worker.login("profissional.norte", password)
    return UUID(visit["id"])


def verify_constraints(engine, public_id):
    with engine.connect() as conn:
        visit_id = conn.scalar(text("SELECT id FROM atendimento WHERE codigo_publico = :id"), {"id": public_id})
        assert isinstance(visit_id, int)
        assert conn.scalar(text("""
            SELECT count(*) FROM evento WHERE atendimento_id = :id AND evento = 'atendimento_corrigido'
            AND conta_id IS NOT NULL AND unidade_id = 'norte'
        """), {"id": visit_id}) == 2
        # PATCH com mudança de campos também preserva alteracao para auditoria (US-004 / US-048)
        assert conn.scalar(text("""
            SELECT count(*) FROM evento WHERE atendimento_id = :id AND evento = 'atendimento_atualizado'
            AND alteracao IS NOT NULL
        """), {"id": visit_id}) >= 4
        with conn.begin_nested():
            conn.execute(
                text("UPDATE medicamento SET nome = '  Rifampicina  ' WHERE atendimento_id = :id"),
                {"id": visit_id},
            )
            assert conn.scalar(
                text("SELECT nome FROM medicamento WHERE atendimento_id = :id"),
                {"id": visit_id},
            ) == "Rifampicina"
        for stmt in (
            "UPDATE medicamento SET horario_prescrito = '25:99' WHERE atendimento_id = :id",
            "UPDATE atendimento SET roteiro_versao_id = 999999 WHERE id = :id",
            "UPDATE atendimento SET etapa = 'etapa_inexistente' WHERE id = :id",
        ):
            try:
                with conn.begin_nested():
                    conn.execute(text(stmt), {"id": visit_id})
            except IntegrityError:
                pass
            else:
                raise AssertionError("Restrição PostgreSQL não aplicada.")
        conn.rollback()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cmed", type=Path)
    args = parser.parse_args()
    url = os.environ["DATABASE_URL"]
    policy = privacy_policy_from_env()
    if make_url(url).database != "atendimento_ci" or not policy or policy.versao != "ci":
        raise SystemExit("Execute apenas no banco descartável de compose.ci.yaml.")
    engine = create_engine(url, hide_parameters=True)
    password = os.getenv("TB_SENHA_TESTE") or ("Teste-" + uuid4().hex)
    try:
        legacy = verify_migrations(engine)
        worker, south, master, accounts = verify_accounts(engine, legacy, password)
        with TemporaryDirectory() as folder:
            sample = Path(folder) / "cmed.csv"
            sample.write_text(
                "SUBSTÂNCIA;PRODUTO;APRESENTAÇÃO;TIPO DE PRODUTO (STATUS DO PRODUTO);"
                "RESTRIÇÃO HOSPITALAR;REGISTRO;EAN 1;CÓDIGO GGREM;CLASSE TERAPÊUTICA;COMERCIALIZAÇÃO 2025\n"
                '"21-ACETATO DE DEXAMETASONA;CLOTRIMAZOL";BAYCUTEN N;'
                "10 MG/G + 0,443 MG/G CREM DERM CT BG X 40 G;Novo;Não;1;2;3;CORTICOIDE;Sim\n"
                "LOSARTANA POTÁSSICA;LOSARTANA;50 MG COM REV CT BL X 30;Genérico;Não;4;5;6;ANTI-HIPERTENSIVO;Sim\n",
                encoding="utf-8-sig",
            )
            presentation = verify_cmed(engine, args.cmed or sample, worker)
        public_id = verify_care(worker, south, presentation, password)
        verify_constraints(engine, public_id)
        master.request("admin/contas/" + accounts["profissional.norte"]["id"], "POST", {"acao": "revogar"})
        worker.request("atendimentos", status=401)
        # Conta revogada não recebe nova sessão
        worker.login("profissional.norte", password, status=403)
        worker.request("atendimentos", status=401)
        print("API/PostgreSQL: migrações, legado, contas, escopo, CMED agrupado, diagnóstico, correção e segurança verificados.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
