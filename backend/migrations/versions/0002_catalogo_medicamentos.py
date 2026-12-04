"""Catálogo de medicamentos 100% PostgreSQL (curadoria SADF + fallback CMED)."""
from alembic import op
from sqlalchemy.dialects.postgresql import insert
from backend.adapters.catalog.cmed_curated import build_curated_terms
from backend.adapters.persistence.schema import catalogo_termo

revision = "0002"
down_revision = "0001"


def upgrade():
    op.execute("""
        CREATE TABLE catalogo_termo (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            termo text NOT NULL,
            termo_busca text NOT NULL,
            tipo_termo text NOT NULL
                CONSTRAINT catalogo_termo_tipo_termo_check CHECK (tipo_termo IN ('sigla', 'generico', 'comercial')),
            principio_ativo text NOT NULL,
            principio_busca text NOT NULL,
            origem text NOT NULL
                CONSTRAINT catalogo_termo_origem_check CHECK (origem IN ('curado', 'cmed')),
            comercializado boolean NOT NULL DEFAULT true,
            hospitalar boolean NOT NULL DEFAULT false
        );
        CREATE UNIQUE INDEX catalogo_termo_unico ON catalogo_termo (termo_busca, tipo_termo);
        CREATE INDEX catalogo_termo_prefixo ON catalogo_termo (termo_busca text_pattern_ops);
        CREATE INDEX catalogo_termo_principio ON catalogo_termo (principio_busca text_pattern_ops);
        CREATE INDEX catalogo_termo_trgm ON catalogo_termo USING gin (termo_busca gin_trgm_ops);
        CREATE INDEX catalogo_termo_principio_trgm ON catalogo_termo USING gin (principio_busca gin_trgm_ops);

        CREATE TABLE catalogo_apresentacao (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            principio_busca text NOT NULL,
            produto_busca text NOT NULL DEFAULT '',
            concentracao text NOT NULL,
            unidade text NOT NULL,
            forma text NOT NULL,
            via text NOT NULL,
            ativa boolean NOT NULL DEFAULT true
        );
        CREATE UNIQUE INDEX catalogo_apresentacao_unica
            ON catalogo_apresentacao (principio_busca, produto_busca, concentracao, unidade);
        CREATE INDEX catalogo_apresentacao_principio ON catalogo_apresentacao (principio_busca);
        CREATE INDEX catalogo_apresentacao_produto ON catalogo_apresentacao (produto_busca);
    """)

    conn = op.get_bind()
    curated = build_curated_terms()
    for start in range(0, len(curated), 200):
        batch = curated[start:start + 200]
        stmt = insert(catalogo_termo).values(batch).on_conflict_do_nothing(
            index_elements=["termo_busca", "tipo_termo"]
        )
        conn.execute(stmt)


def downgrade():
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM concomitante)
                OR EXISTS (SELECT 1 FROM catalogo_apresentacao) THEN
                RAISE EXCEPTION 'A revisão anterior não preserva o catálogo de apresentações ou concomitantes registrados.';
            END IF;
        END $$;
        DROP TABLE catalogo_apresentacao, catalogo_termo;
    """)
