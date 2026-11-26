"""Verificação da API em execução com registros fictícios, inclusive rollback e concorrência."""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from sqlalchemy import create_engine, text


def request(path="", method="GET", body=None, token=None):
    req = Request("http://localhost:8000/api/atendimentos" + path, method=method,
                  data=None if body is None else json.dumps(body).encode(),
                  headers={"Content-Type": "application/json", **({"Idempotency-Key": token} if token else {})})
    with urlopen(req, timeout=10) as response:
        return json.load(response)


def main():
    opening = {"tipo": "tb", "situacao": "inicio"}
    token = str(uuid4())
    visit = request(method="POST", body=opening, token=token)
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
        count = conn.scalar(text("select count(*) from evento where atendimento_id=:key"), {"key": key})
        assert count == 4
    print("API/PostgreSQL: criação, listagem, PATCH concorrente, leitura, idempotência e rollback verificados.")


if __name__ == "__main__":
    main()
