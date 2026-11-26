"""Identifica a repetição de uma gravação cuja resposta se perdeu."""
from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade():
    op.execute("ALTER TABLE evento ADD COLUMN requisicao uuid")
    op.execute("CREATE UNIQUE INDEX evento_requisicao ON evento (atendimento_id, requisicao) WHERE requisicao IS NOT NULL")


def downgrade():
    op.execute("ALTER TABLE evento DROP COLUMN requisicao")
