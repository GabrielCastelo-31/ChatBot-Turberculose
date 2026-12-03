"""Verificação da API em execução com registros de teste, inclusive rollback, concorrência e integridade."""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import UUID, uuid4
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, ProgrammingError


def request(path="", method="GET", body=None, token=None, base="http://localhost:8000/api/atendimentos"):
    req = Request(base + path, method=method,
                  data=None if body is None else json.dumps(body).encode(),
                  headers={"Content-Type": "application/json", **({"Idempotency-Key": token} if token else {})})
    with urlopen(req, timeout=10) as response:
        return json.load(response)


def main():
    catalog = request(base="http://localhost:8000/api/roteiro")
    assert set(catalog["esquemas"]) == {"tb", "iltb"}
    assert request("?doenca=tb", base="http://localhost:8000/api/roteiro") == catalog
    try:
        request("?doenca=desconhecida", base="http://localhost:8000/api/roteiro")
    except HTTPError as error:
        assert error.code == 400 and set(json.load(error)) == {"erro"}
    else:
        raise AssertionError("Doença inexistente foi aceita em /api/roteiro")

    # ID não-UUID deve responder 404 sem expor erro interno
    try:
        request("/id-invalido")
    except HTTPError as error:
        assert error.code == 404
    else:
        raise AssertionError("ID não-UUID não retornou 404")

    opening = {"tipo": "tb", "situacao": "inicio"}
    token = str(uuid4())
    visit = request(method="POST", body=opening, token=token)
    assert visit["roteiro"] == "tb-v1"
    public_uuid = UUID(visit["id"])
    assert request(method="POST", body=opening, token=token) == visit
    key = visit["id"]
    path = "/" + key
    engine = create_engine(os.environ["DATABASE_URL"])
    barrier = Barrier(2)

    def update(fields):
        barrier.wait(timeout=5)
        return request(path, "PATCH", fields)

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(update, [{"documentos": {"foto": "ausente"}}, {"documentos": {"sus": "presente"}}]))
    token = str(uuid4())
    for _ in range(2):
        request(path, "PATCH", {"idade": 35}, token)
    before = request(path)
    assert before["documentos"] == {"foto": "ausente", "sus": "presente", "prescricao": "nao_informado"}
    try:
        request(path, "PATCH", {"idade": 41, "peso": -1})
    except HTTPError as error:
        assert error.code == 400 and set(json.load(error)) == {"erro"}
    else:
        raise AssertionError("PATCH inválido foi aceito")
    assert request(path) == before
    assert {"id": key, "tipo": "tb", "situacao": "inicio"} in request()

    with engine.connect() as conn:
        # Confere PK interna bigint e contagem de eventos vinculada a ela
        visit_db_id = conn.scalar(
            text("select id from atendimento where codigo_publico = :uid"),
            {"uid": public_uuid},
        )
        assert isinstance(visit_db_id, int) and visit_db_id >= 1
        count = conn.scalar(
            text("select count(*) from evento where atendimento_id = :visit_db_id"),
            {"visit_db_id": visit_db_id},
        )
        assert count == 4

        # Confere descricao populada em roteiro_etapa
        descricoes = conn.execute(
            text(
                "select e.codigo, e.descricao from roteiro_etapa e "
                "join roteiro_versao rv on rv.id = e.roteiro_versao_id "
                "where rv.codigo = 'tb-v1' order by e.ordem"
            )
        ).all()
        assert len(descricoes) == 4 and all(desc for _, desc in descricoes)

        # Verifica trigger de imutabilidade de roteiro publicado (UPDATE e DELETE bloqueados)
        try:
            with conn.begin_nested():
                conn.execute(text("update roteiro_versao set definicao='{}'::jsonb where codigo='tb-v1'"))
        except ProgrammingError as exc:
            assert "imutável" in str(exc)
        else:
            raise AssertionError("Trigger de imutabilidade não bloqueou UPDATE em tb-v1")

        try:
            with conn.begin_nested():
                conn.execute(text("delete from roteiro_versao where codigo='tb-v1'"))
        except ProgrammingError as exc:
            assert "removido" in str(exc)
        else:
            raise AssertionError("Trigger de imutabilidade não bloqueou DELETE em tb-v1")

        # Verifica FK única de atendimento -> roteiro_versao(id)
        try:
            with conn.begin_nested():
                conn.execute(
                    text("update atendimento set roteiro_versao_id = 999999 where id = :visit_db_id"),
                    {"visit_db_id": visit_db_id},
                )
        except IntegrityError:
            pass
        else:
            raise AssertionError("FK de roteiro_versao não bloqueou roteiro inexistente")

        # Verifica trigger btrim e CHECK de horário HH:MM em medicamento
        with conn.begin_nested():
            conn.execute(
                text(
                    "insert into prescricao (atendimento_id, prescritor, emissao, vias, validade_profissional) "
                    "values (:visit_db_id, '', null, null, 'pendente')"
                ),
                {"visit_db_id": visit_db_id},
            )
            conn.execute(
                text(
                    "insert into medicamento (atendimento_id, posicao, nome, forma, concentracao, dose, "
                    "frequencia, duracao, horario_prescrito, horario_planejado) "
                    "values (:visit_db_id, 1, '  Rifampicina  ', ' Comprimido ', ' 300 mg ', ' 2 comp ', "
                    "' 1x/dia ', ' 6 meses ', '08:00', '08:00')"
                ),
                {"visit_db_id": visit_db_id},
            )
            trimmed = conn.execute(
                text("select nome, forma, horario_prescrito from medicamento where atendimento_id = :visit_db_id"),
                {"visit_db_id": visit_db_id},
            ).one()
            assert trimmed == ("Rifampicina", "Comprimido", "08:00")

            try:
                with conn.begin_nested():
                    conn.execute(
                        text(
                            "update medicamento set horario_prescrito = '25:99' "
                            "where atendimento_id = :visit_db_id and posicao = 1"
                        ),
                        {"visit_db_id": visit_db_id},
                    )
            except IntegrityError:
                pass
            else:
                raise AssertionError("CHECK de horário não bloqueou '25:99'")
            # Desfaz o insert de teste em prescricao/medicamento
        conn.rollback()

    print(
        "API/PostgreSQL: PKs bigint, UUID público, roteiro_etapa.descricao, triggers (imutabilidade e btrim), "
        "CHECK de horários, concorrência, idempotência e rollback verificados."
    )


if __name__ == "__main__":
    main()
