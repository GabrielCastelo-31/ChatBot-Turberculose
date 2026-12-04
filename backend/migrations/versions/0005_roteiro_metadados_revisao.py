"""Enriquece tb-v1 com vias_minimas, limitacoes_padrao, rotulos_percursos e fonte_referencia."""
import json
from alembic import op
from sqlalchemy import text

revision = "0005"
down_revision = "0004"

TB_V1_EXTRA = {
    "vias_minimas": 2,
    "rotulos_percursos": {
        "tb": "TB ativa",
        "iltb": "ILTB",
    },
    "limitacoes_padrao": [
        "Esquema, dose, interações e segurança clínica não foram avaliados neste protótipo.",
        "Prazo de validade da receita depende das diretrizes aplicáveis e da revisão profissional.",
    ],
}
TB_V1_FONTE = "Protocolo de Cuidado Farmacêutico TB/ILTB, seção 8.4.2"
TB_V1_FONTE_ANTIGA = "Feedback farmacêutico de 23/11/2026"


def upgrade():
    conn = op.get_bind()
    op.execute("ALTER TABLE roteiro_versao DISABLE TRIGGER trg_roteiro_imutavel")
    try:
        conn.execute(
            text("""
                UPDATE roteiro_versao
                SET definicao = definicao || CAST(:extra AS jsonb),
                    fonte_referencia = :fonte
                WHERE codigo = 'tb-v1'
            """),
            {"extra": json.dumps(TB_V1_EXTRA, ensure_ascii=False), "fonte": TB_V1_FONTE},
        )
    finally:
        op.execute("ALTER TABLE roteiro_versao ENABLE TRIGGER trg_roteiro_imutavel")


def downgrade():
    conn = op.get_bind()
    op.execute("ALTER TABLE roteiro_versao DISABLE TRIGGER trg_roteiro_imutavel")
    try:
        conn.execute(
            text("""
                UPDATE roteiro_versao
                SET definicao = definicao - 'vias_minimas' - 'rotulos_percursos' - 'limitacoes_padrao',
                    fonte_referencia = :fonte
                WHERE codigo = 'tb-v1'
            """),
            {"fonte": TB_V1_FONTE_ANTIGA},
        )
    finally:
        op.execute("ALTER TABLE roteiro_versao ENABLE TRIGGER trg_roteiro_imutavel")
