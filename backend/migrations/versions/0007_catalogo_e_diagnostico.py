"""Catálogo CMED compartilhado e dados versionados de diagnóstico e concomitantes."""
from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade():
    op.execute("""
        CREATE EXTENSION IF NOT EXISTS pg_trgm;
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
        ALTER TABLE atendimento
            ADD COLUMN diagnostico jsonb NOT NULL DEFAULT '{}'::jsonb,
            ADD COLUMN estado_concomitantes text NOT NULL DEFAULT 'nao_informado'
                CHECK (estado_concomitantes IN ('nao_informado', 'nao_usa', 'em_uso'));
        CREATE TABLE concomitante (
            atendimento_id bigint REFERENCES atendimento(id),
            posicao integer CHECK (posicao BETWEEN 1 AND 40),
            apresentacao_id bigint REFERENCES cmed_apresentacao(id),
            registro jsonb NOT NULL,
            PRIMARY KEY (atendimento_id, posicao)
        );
    """)


def downgrade():
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM concomitante)
                OR EXISTS (SELECT 1 FROM atendimento WHERE diagnostico <> '{}' OR estado_concomitantes <> 'nao_informado')
                OR EXISTS (SELECT 1 FROM cmed_apresentacao) THEN
                RAISE EXCEPTION 'A revisão anterior não preserva catálogo e dados clínicos novos. Restaure uma cópia pré-migração.';
            END IF;
        END $$;
        DROP TABLE concomitante, cmed_apresentacao, cmed_produto_substancia, cmed_produto, cmed_substancia;
        ALTER TABLE atendimento DROP COLUMN estado_concomitantes, DROP COLUMN diagnostico;
    """)
    # pg_trgm pode ser compartilhada com outros módulos do mesmo banco.
