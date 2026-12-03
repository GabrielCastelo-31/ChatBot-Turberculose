"""DER inicial do atendimento farmacêutico."""
from alembic import op

revision = "0001"
down_revision = None


def upgrade():
    op.execute("""
        CREATE TABLE atendimento (
            id varchar(32) PRIMARY KEY,
            criado_em timestamptz NOT NULL DEFAULT now(),
            roteiro text NOT NULL CHECK (roteiro = 'tb-v1'),
            tipo text NOT NULL CHECK (tipo IN ('tb','iltb')),
            situacao text NOT NULL CHECK (situacao IN ('inicio','curso','concluido')),
            esquema varchar(120) NOT NULL,
            etapa text NOT NULL CHECK (etapa IN ('dados','documentos','prescricao','revisao')),
            idade integer CHECK (idade BETWEEN 0 AND 120),
            peso double precision CHECK (peso BETWEEN 0.5 AND 500)
        );
        CREATE TABLE checklist (
            atendimento_id varchar(32) REFERENCES atendimento,
            tipo text CHECK (tipo IN ('foto','sus','prescricao')),
            estado text NOT NULL CHECK (estado IN ('presente','ausente','incompleto','nao_informado')),
            PRIMARY KEY (atendimento_id,tipo)
        );
        CREATE TABLE prescricao (
            atendimento_id varchar(32) PRIMARY KEY REFERENCES atendimento,
            prescritor varchar(120) NOT NULL,
            emissao date,
            vias integer CHECK (vias BETWEEN 0 AND 3),
            validade_profissional text NOT NULL CHECK (validade_profissional IN ('regular','irregular','pendente'))
        );
        CREATE TABLE medicamento (
            atendimento_id varchar(32) REFERENCES prescricao,
            posicao integer CHECK (posicao BETWEEN 1 AND 20),
            nome varchar(120) NOT NULL, forma varchar(120) NOT NULL,
            concentracao varchar(120) NOT NULL, dose varchar(120) NOT NULL,
            frequencia varchar(120) NOT NULL, duracao varchar(120) NOT NULL,
            horario_prescrito varchar(5) NOT NULL, horario_planejado varchar(5) NOT NULL,
            PRIMARY KEY (atendimento_id,posicao)
        );
        CREATE TABLE evento (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            atendimento_id varchar(32) NOT NULL REFERENCES atendimento,
            evento text NOT NULL, em timestamptz NOT NULL DEFAULT now(),
            ator text NOT NULL, unidade text NOT NULL
        );
    """)


def downgrade():
    op.execute("DROP TABLE evento, medicamento, prescricao, checklist, atendimento")
