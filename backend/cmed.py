"""Adaptador PostgreSQL e CLI de importação/busca do catálogo CMED."""
from __future__ import annotations
import argparse
import logging
import os
from collections import defaultdict
from pathlib import Path
from typing import Protocol
from sqlalchemy import case, create_engine, func, select
from sqlalchemy.dialects.postgresql import insert
from .cmed_parser import build_substance_search_terms, read_csv
from .medicine_names import principle_key, search_key
from .schema import (
    cmed_apresentacao,
    cmed_produto,
    cmed_produto_substancia,
    cmed_substancia,
)

LOGGER = logging.getLogger(__name__)


class CmedCatalog(Protocol):
    def search(self, phrase: str) -> list[dict]: ...


def _upsert(conn, table, rows, keys, *, returning=()):
    results = []
    for start in range(0, len(rows), 500):
        block = rows[start:start + 500]
        stmt = insert(table).values(block)
        values = {k: stmt.excluded[k] for k in block[0] if k not in keys}
        stmt = stmt.on_conflict_do_update(index_elements=keys, set_=values)
        if returning:
            results.extend(conn.execute(stmt.returning(*returning)).all())
        else:
            conn.execute(stmt)
    return results


def import_catalog(engine, path: Path) -> dict:
    parsed = read_csv(path)
    products = parsed.products
    substances = {
        k: name for product in products.values() for k, name in product["substancias"]
    }
    with engine.begin() as conn:
        conn.execute(select(func.pg_advisory_xact_lock(90607)))
        _upsert(
            conn,
            cmed_substancia,
            [{"chave": key, "nome": name, "principio": principle_key(name)} for key, name in substances.items()],
            ["chave"],
        )
        rows = []
        for key, p in products.items():
            name_key = search_key(p["nome"])
            aliases = build_substance_search_terms(p["substancias"])
            rows.append(
                dict(
                    chave=key,
                    nome=p["nome"],
                    tipo=p["tipo"],
                    nome_busca=name_key,
                    substancias_busca=aliases,
                    texto_busca=f"{name_key} | {aliases}",
                )
            )
        ids = dict(_upsert(conn, cmed_produto, rows, ["chave"], returning=(cmed_produto.c.chave, cmed_produto.c.id)))
        imported_product_ids = list(ids.values())
        for start in range(0, len(imported_product_ids), 500):
            batch_ids = imported_product_ids[start:start + 500]
            conn.execute(
                cmed_produto_substancia.delete().where(cmed_produto_substancia.c.produto_id.in_(batch_ids))
            )
        links = []
        presentations = []
        for key, p in products.items():
            product_id = ids[key]
            links.extend(
                dict(produto_id=product_id, ordem=i, substancia_chave=s_key)
                for i, (s_key, _) in enumerate(p["substancias"], 1)
            )
            presentations.extend(
                dict(produto_id=product_id, chave=k, **value) for k, value in p["apresentacoes"].items()
            )
        if links:
            for start in range(0, len(links), 500):
                conn.execute(cmed_produto_substancia.insert(), links[start:start + 500])
        conn.execute(cmed_apresentacao.update().where(cmed_apresentacao.c.ativa).values(ativa=False))
        _upsert(conn, cmed_apresentacao, presentations, ["chave"])

    if parsed.unknown_abbreviations:
        sample = ", ".join(f"{abbr} ({count})" for abbr, count in parsed.unknown_abbreviations.most_common(10))
        LOGGER.warning("CMED ETL: abreviações de apresentação não mapeadas: %s", sample)

    return {
        "produtos": len(products),
        "substancias": len(substances),
        "apresentacoes": len(presentations),
        "sem_concentracao_extraida": sum(not p["concentracao"] for p in presentations),
        "sem_via_extraida": sum(not p["via"] for p in presentations),
        "abreviacoes_nao_mapeadas": len(parsed.unknown_abbreviations),
    }


def _select_presentations():
    a, p = cmed_apresentacao.c, cmed_produto.c
    return select(a.id, a.produto_id, p.nome.label("produto"), p.tipo, a.concentracao, a.forma, a.via).join(
        cmed_produto, p.id == a.produto_id,
    )


def _load_substances_by_product(conn, product_ids: set[int]) -> dict[int, list[dict]]:
    substances: dict[int, list[dict]] = defaultdict(list)
    if not product_ids:
        return substances
    s, link = cmed_substancia.c, cmed_produto_substancia.c
    q = (
        select(link.produto_id, s.nome, s.principio)
        .join(cmed_substancia, s.chave == link.substancia_chave)
        .where(link.produto_id.in_(product_ids))
        .order_by(link.produto_id, link.ordem)
    )
    for row in conn.execute(q):
        substances[row.produto_id].append({"nome": row.nome, "principio": row.principio})
    return substances


def find_presentations(conn, ids: set[int]) -> dict[int, dict]:
    if not ids:
        return {}
    rows = [
        dict(row)
        for row in conn.execute(
            _select_presentations().where(cmed_apresentacao.c.id.in_(ids), cmed_apresentacao.c.ativa)
        ).mappings()
    ]
    substances = _load_substances_by_product(conn, {row["produto_id"] for row in rows})
    result = {}
    for row in rows:
        product_id = row.pop("produto_id")
        row["substancias"] = substances[product_id]
        result[row["id"]] = row
    return result


def search_catalog(engine, phrase: str, *, limit: int = 15) -> list[dict]:
    """Busca híbrida agrupada por Produto Comercial com suas apresentações consolidadas (CMED §4 e §5.1)."""
    key = search_key(phrase)
    if len(key) < 3:
        return []
    radical = principle_key(phrase)
    a, p = cmed_apresentacao.c, cmed_produto.c

    prefix = (
        p.nome_busca.startswith(key)
        | p.substancias_busca.startswith(key)
        | p.substancias_busca.like(f"% | {key}%")
    )
    exact = (
        (p.nome_busca == key)
        | (p.substancias_busca == key)
        | p.substancias_busca.startswith(f"{key} | ")
        | p.substancias_busca.endswith(f" | {key}")
        | p.substancias_busca.like(f"% | {key} | %")
    )
    if radical and radical != key and len(radical) >= 3:
        prefix = (
            prefix
            | p.substancias_busca.startswith(radical)
            | p.substancias_busca.like(f"% | {radical}%")
        )
        exact = (
            exact
            | (p.substancias_busca == radical)
            | p.substancias_busca.startswith(f"{radical} | ")
            | p.substancias_busca.endswith(f" | {radical}")
            | p.substancias_busca.like(f"% | {radical} | %")
        )

    with engine.begin() as conn:
        conn.execute(select(func.set_config("pg_trgm.word_similarity_threshold", "0.35", True)))
        any_comercializado = func.bool_or(a.comercializada).label("comercializado")
        all_hospitalar = func.bool_and(a.hospitalar).label("restricao_hospitalar")
        product_query = (
            select(p.id, p.nome, p.tipo, any_comercializado, all_hospitalar)
            .join(cmed_apresentacao, a.produto_id == p.id)
            .where(a.ativa, prefix | p.texto_busca.bool_op("%>")(key))
            .group_by(p.id)
            .order_by(
                case((exact, 0), (prefix, 1), else_=2),
                any_comercializado.desc(),
                all_hospitalar.asc(),
                func.word_similarity(key, p.texto_busca).desc(),
                p.nome,
                p.id,
            )
            .limit(limit)
        )
        product_rows = [dict(row) for row in conn.execute(product_query).mappings()]
        if not product_rows:
            return []

        product_ids = {row["id"] for row in product_rows}
        substances = _load_substances_by_product(conn, product_ids)
        presentations_by_product: dict[int, list[dict]] = defaultdict(list)
        pres_query = (
            select(a.id, a.produto_id, a.concentracao, a.forma, a.via, a.comercializada, a.hospitalar)
            .where(a.produto_id.in_(product_ids), a.ativa)
            .order_by(a.comercializada.desc(), a.hospitalar.asc(), a.concentracao, a.forma, a.via, a.id)
        )
        for row in conn.execute(pres_query).mappings():
            presentations_by_product[row["produto_id"]].append(
                {
                    "id": row["id"],
                    "concentracao": row["concentracao"],
                    "forma": row["forma"],
                    "via": row["via"],
                    "comercializada": row["comercializada"],
                    "hospitalar": row["hospitalar"],
                }
            )
        return [
            {
                "produto_id": row["id"],
                "produto": row["nome"],
                "tipo": row["tipo"],
                "comercializado": bool(row["comercializado"]),
                "restricao_hospitalar": bool(row["restricao_hospitalar"]),
                "substancias": substances[row["id"]],
                "apresentacoes": presentations_by_product[row["id"]],
            }
            for row in product_rows
        ]


class PostgresCmedCatalog:
    def __init__(self, engine):
        self.engine = engine

    def search(self, phrase: str) -> list[dict]:
        return search_catalog(self.engine, phrase)


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arquivo", type=Path)
    args = parser.parse_args()
    engine = create_engine(os.environ["DATABASE_URL"], hide_parameters=True)
    try:
        result = import_catalog(engine, args.arquivo)
        print(", ".join(f"{label}={n}" for label, n in result.items()))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
