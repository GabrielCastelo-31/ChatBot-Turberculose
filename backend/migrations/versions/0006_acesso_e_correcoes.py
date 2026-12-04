"""Contas profissionais, escopo dos atendimentos e histórico de correções."""
from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade():
    op.execute("""
        CREATE TABLE unidade (
            codigo text PRIMARY KEY CHECK (codigo ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
            nome text NOT NULL
        );
        CREATE TABLE conta_profissional (
            id uuid PRIMARY KEY,
            login text NOT NULL UNIQUE,
            unidade_id text NOT NULL REFERENCES unidade(codigo),
            senha_hash text NOT NULL,
            papel text NOT NULL CHECK (papel IN ('farmaceutico', 'admin', 'admin_mestre')),
            estado text NOT NULL CHECK (estado IN ('pendente', 'aprovada', 'rejeitada', 'revogada')),
            politica_lida text,
            falhas integer NOT NULL DEFAULT 0,
            bloqueado_ate timestamptz,
            criado_em timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX conta_unidade_estado ON conta_profissional (unidade_id, estado);
        CREATE TABLE sessao_profissional (
            id uuid PRIMARY KEY,
            conta_id uuid NOT NULL REFERENCES conta_profissional(id) ON DELETE CASCADE,
            refresh_jti text NOT NULL,
            expira_em timestamptz NOT NULL
        );
        CREATE INDEX sessao_conta ON sessao_profissional (conta_id);
        CREATE INDEX sessao_expiracao ON sessao_profissional (expira_em);
        CREATE TABLE evento_conta (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            conta_id uuid NOT NULL REFERENCES conta_profissional(id),
            autor_id uuid REFERENCES conta_profissional(id),
            unidade_id text NOT NULL REFERENCES unidade(codigo),
            acao text NOT NULL,
            alteracao jsonb NOT NULL DEFAULT '{}'::jsonb,
            em timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX evento_conta_alvo ON evento_conta (conta_id, id);
        ALTER TABLE atendimento
            ADD COLUMN unidade_id text REFERENCES unidade(codigo),
            ADD COLUMN criado_por uuid REFERENCES conta_profissional(id),
            ADD COLUMN requisicao_criacao uuid,
            ADD COLUMN assinatura_criacao text,
            ADD COLUMN revisao_registro integer NOT NULL DEFAULT 0;
        CREATE INDEX atendimento_unidade_criado ON atendimento (unidade_id, criado_em);
        CREATE UNIQUE INDEX atendimento_requisicao_criacao
            ON atendimento (unidade_id, criado_por, requisicao_criacao);
        ALTER TABLE evento
            ADD COLUMN conta_id uuid REFERENCES conta_profissional(id),
            ADD COLUMN unidade_id text REFERENCES unidade(codigo),
            ADD COLUMN alteracao jsonb,
            ADD COLUMN assinatura text;
        DROP INDEX evento_requisicao;
        CREATE UNIQUE INDEX evento_requisicao
            ON evento (atendimento_id, conta_id, requisicao) WHERE requisicao IS NOT NULL;
    """)


def downgrade():
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM conta_profissional) OR EXISTS (SELECT 1 FROM evento WHERE conta_id IS NOT NULL) THEN
                RAISE EXCEPTION 'A revisão anterior não preserva contas e auditoria. Restaure uma cópia pré-migração.';
            END IF;
        END $$;
        DROP INDEX evento_requisicao;
        CREATE UNIQUE INDEX evento_requisicao ON evento (atendimento_id, requisicao) WHERE requisicao IS NOT NULL;
        ALTER TABLE evento DROP COLUMN assinatura, DROP COLUMN alteracao, DROP COLUMN unidade_id, DROP COLUMN conta_id;
        ALTER TABLE atendimento DROP COLUMN revisao_registro, DROP COLUMN assinatura_criacao,
            DROP COLUMN requisicao_criacao, DROP COLUMN criado_por, DROP COLUMN unidade_id;
        DROP TABLE evento_conta, sessao_profissional, conta_profissional, unidade;
    """)
