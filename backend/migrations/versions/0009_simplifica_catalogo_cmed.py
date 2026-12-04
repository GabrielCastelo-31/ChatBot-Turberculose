"""Simplifica catálogo CMED para busca por sigla, genérico e comercial com base curada SADF."""
from alembic import op
from sqlalchemy.dialects.postgresql import insert
from backend.adapters.catalog.cmed_curated import build_curated_terms
from backend.adapters.persistence.schema import catalogo_termo

revision = "0009"
down_revision = "0008"


def upgrade():
    op.execute("""
        CREATE TABLE catalogo_termo (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            termo text NOT NULL,
            termo_busca text NOT NULL,
            tipo_termo text NOT NULL CHECK (tipo_termo IN ('sigla', 'generico', 'comercial')),
            principio_ativo text NOT NULL,
            principio_busca text NOT NULL,
            origem text NOT NULL CHECK (origem IN ('curado', 'cmed')),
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

        ALTER TABLE concomitante DROP COLUMN IF EXISTS apresentacao_id;
        DROP TABLE IF EXISTS cmed_apresentacao, cmed_produto_substancia, cmed_produto, cmed_substancia;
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
                RAISE EXCEPTION 'A revisão anterior não preserva o catálogo simplificado ou concomitantes registrados.';
            END IF;
        END $$;
        DROP TABLE catalogo_apresentacao, catalogo_termo;
        CREATE TABLE cmed_substancia (
            chave text PRIMARY KEY,
            nome text NOT NULL,
            principio text NOT NULL
        );
        CREATE TABLE cmed_produto (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            chave text NOT NULL UNIQUE,
            nome text NOT NULL,
            tipo text NOT NULL,
            nome_busca text NOT NULL,
            substancias_busca text NOT NULL,
            texto_busca text NOT NULL
        );
        CREATE INDEX cmed_produto_trigrama ON cmed_produto USING gin (texto_busca gin_trgm_ops);
        CREATE TABLE cmed_produto_substancia (
            produto_id bigint REFERENCES cmed_produto(id),
            ordem integer CHECK (ordem > 0),
            substancia_chave text NOT NULL REFERENCES cmed_substancia(chave),
            PRIMARY KEY (produto_id, ordem)
        );
        CREATE TABLE cmed_apresentacao (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            produto_id bigint NOT NULL REFERENCES cmed_produto(id),
            chave text NOT NULL UNIQUE,
            concentracao text NOT NULL,
            forma text NOT NULL,
            via text NOT NULL,
            comercializada boolean NOT NULL,
            hospitalar boolean NOT NULL,
            ativa boolean NOT NULL,
            fontes jsonb NOT NULL
        );
        CREATE INDEX cmed_apresentacao_produto ON cmed_apresentacao(produto_id);
        ALTER TABLE concomitante ADD COLUMN apresentacao_id bigint REFERENCES cmed_apresentacao(id);
    """)
