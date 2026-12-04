"""Adaptador PostgreSQL e CLI de importação/busca do catálogo de medicamentos (curadoria SADF + CMED).

Em runtime, a API consulta exclusivamente as tabelas ``catalogo_termo`` e
``catalogo_apresentacao`` no PostgreSQL — nenhum arquivo CSV é lido em runtime.
"""
from __future__ import annotations
import argparse
import logging
import os
from pathlib import Path
from sqlalchemy import case, create_engine, func, select
from sqlalchemy.dialects.postgresql import insert
from ...application.ports import CmedCatalog
from ...domain.medicine_names import search_key
from ..persistence.schema import catalogo_apresentacao, catalogo_termo
from .cmed_curated import canonical_principle_key
from .cmed_parser import read_csv

LOGGER = logging.getLogger(__name__)


def import_catalog(engine, path: Path) -> dict:
    """Importa o CSV da CMED para o PostgreSQL preservando entradas curadas (origem='curado')."""
    parsed = read_csv(path)
    with engine.begin() as conn:
        conn.execute(select(func.pg_advisory_xact_lock(90607)))
        for start in range(0, len(parsed.terms), 500):
            block = parsed.terms[start:start + 500]
            stmt = insert(catalogo_termo).values(block)
            stmt = stmt.on_conflict_do_update(
                index_elements=["termo_busca", "tipo_termo"],
                set_={
                    "termo": stmt.excluded.termo,
                    "principio_ativo": stmt.excluded.principio_ativo,
                    "principio_busca": stmt.excluded.principio_busca,
                    "comercializado": stmt.excluded.comercializado,
                    "hospitalar": stmt.excluded.hospitalar,
                },
                where=(catalogo_termo.c.origem != "curado"),
            )
            conn.execute(stmt)

        conn.execute(catalogo_apresentacao.update().where(catalogo_apresentacao.c.ativa).values(ativa=False))
        for start in range(0, len(parsed.presentations), 500):
            block = parsed.presentations[start:start + 500]
            stmt = insert(catalogo_apresentacao).values(block)
            stmt = stmt.on_conflict_do_update(
                index_elements=["principio_busca", "produto_busca", "concentracao", "unidade"],
                set_={
                    "forma": stmt.excluded.forma,
                    "via": stmt.excluded.via,
                    "ativa": True,
                },
            )
            conn.execute(stmt)

    if parsed.unknown_abbreviations:
        sample = ", ".join(f"{abbr} ({count})" for abbr, count in parsed.unknown_abbreviations.most_common(10))
        LOGGER.warning("CMED ETL: abreviações de apresentação não mapeadas: %s", sample)

    return {
        "termos": len(parsed.terms),
        "apresentacoes": len(parsed.presentations),
        "abreviacoes_nao_mapeadas": len(parsed.unknown_abbreviations),
    }


def _term_priority_order():
    t = catalogo_termo.c
    return (
        case((t.origem == "curado", 0), else_=1),
        case((t.tipo_termo == "sigla", 0), (t.tipo_termo == "generico", 1), else_=2),
        t.comercializado.desc(),
        t.hospitalar.asc(),
        t.termo.asc(),
        t.id.asc(),
    )


def resolve_term(conn, phrase: str) -> dict | None:
    """Resolve um termo exato (sigla, genérico ou comercial) diretamente no PostgreSQL."""
    key = search_key(phrase)
    if not key:
        return None
    canonical = canonical_principle_key(phrase)
    t = catalogo_termo.c
    match_cond = (t.termo_busca == key) | (t.principio_busca == key)
    if canonical and canonical != key:
        match_cond = match_cond | (t.principio_busca == canonical)

    row = conn.execute(
        select(t.termo, t.termo_busca, t.tipo_termo, t.principio_ativo, t.principio_busca, t.origem)
        .where(match_cond)
        .order_by(
            case((t.termo_busca == key, 0), else_=1),
            *_term_priority_order(),
        )
        .limit(1)
    ).mappings().one_or_none()
    return dict(row) if row else None


def get_presentations_summary(conn, term_row: dict) -> dict | None:
    """Agrega concentrações e unidades deduplicadas: por princípio (genérico/sigla) ou por marca (comercial)."""
    a = catalogo_apresentacao.c
    is_generic_or_acronym = term_row["tipo_termo"] in ("generico", "sigla")

    rows = []
    nivel = "generico"
    if not is_generic_or_acronym:
        rows = list(
            conn.execute(
                select(a.concentracao, a.unidade)
                .where(a.produto_busca == term_row["termo_busca"], a.ativa)
                .distinct()
            ).mappings()
        )
        if rows:
            nivel = "comercial"

    if not rows:
        rows = list(
            conn.execute(
                select(a.concentracao, a.unidade)
                .where(a.principio_busca == term_row["principio_busca"], a.ativa)
                .distinct()
            ).mappings()
        )
        nivel = "generico"

    if not rows:
        return None

    concentracoes = sorted({row["concentracao"] for row in rows if row["concentracao"]})
    unidades = sorted({row["unidade"] for row in rows if row["unidade"]})
    return {
        "nivel": nivel,
        "principio_ativo": term_row["principio_ativo"],
        "concentracoes": concentracoes,
        "unidades": unidades,
    }


def search_catalog(engine, phrase: str, *, limit: int = 15) -> dict:
    """Busca 100% SQL em ``catalogo_termo`` por sigla, genérico ou comercial (curadoria SADF primeiro)."""
    key = search_key(phrase)
    if len(key) < 2:
        return {"sugestoes": [], "apresentacoes": None}
    canonical = canonical_principle_key(phrase)
    t = catalogo_termo.c

    exact = (t.termo_busca == key) | (t.principio_busca == key)
    prefix = t.termo_busca.startswith(key) | t.principio_busca.startswith(key)
    if canonical and canonical != key and len(canonical) >= 2:
        exact = exact | (t.principio_busca == canonical)
        prefix = prefix | t.principio_busca.startswith(canonical)

    where_cond = exact | prefix
    if len(key) >= 3:
        where_cond = where_cond | t.termo_busca.bool_op("%>")(key) | t.principio_busca.bool_op("%>")(key)

    with engine.begin() as conn:
        if len(key) >= 3:
            conn.execute(select(func.set_config("pg_trgm.word_similarity_threshold", "0.35", True)))
        query = (
            select(
                t.termo,
                t.tipo_termo,
                t.principio_ativo,
                t.origem,
                t.comercializado,
                t.hospitalar,
            )
            .where(where_cond)
            .order_by(
                case((t.origem == "curado", 0), else_=1),
                case((exact, 0), (prefix, 1), else_=2),
                case((t.tipo_termo == "sigla", 0), (t.tipo_termo == "generico", 1), else_=2),
                t.comercializado.desc(),
                t.hospitalar.asc(),
                func.greatest(
                    func.word_similarity(key, t.termo_busca),
                    func.word_similarity(key, t.principio_busca),
                ).desc(),
                t.termo.asc(),
                t.id.asc(),
            )
            .limit(limit)
        )
        sugestoes = [dict(row) for row in conn.execute(query).mappings()]
        resolved = resolve_term(conn, phrase)
        apresentacoes = get_presentations_summary(conn, resolved) if resolved else None
        return {
            "sugestoes": sugestoes,
            "apresentacoes": apresentacoes,
            "resolvido": (
                {
                    "termo": resolved["termo"],
                    "tipo_termo": resolved["tipo_termo"],
                    "principio_ativo": resolved["principio_ativo"],
                    "origem": resolved["origem"],
                }
                if resolved
                else None
            ),
        }


class PostgresCmedCatalog(CmedCatalog):
    def __init__(self, engine):
        self.engine = engine

    def search(self, phrase: str) -> dict:
        return search_catalog(self.engine, phrase)

    def resolve_term(self, phrase: str) -> dict | None:
        with self.engine.connect() as conn:
            return resolve_term(conn, phrase)


def _cli_csv_path(raw: Path) -> Path:
    """Valida o CSV informado pelo operador na CLI antes de abri-lo."""
    try:
        path = raw.expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise SystemExit(f"Arquivo CMED não encontrado: {raw}") from exc
    if not path.is_file():
        raise SystemExit(f"O caminho informado não é um arquivo regular: {raw}")
    return path


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arquivo", type=Path)
    args = parser.parse_args()
    source = _cli_csv_path(args.arquivo)
    engine = create_engine(os.environ["DATABASE_URL"], hide_parameters=True)
    try:
        result = import_catalog(engine, source)
        print(", ".join(f"{label}={n}" for label, n in result.items()))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
