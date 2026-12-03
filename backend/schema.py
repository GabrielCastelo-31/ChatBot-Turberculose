"""Esquema relacional declarativo em SQLAlchemy Core para o adaptador PostgreSQL."""
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Double,
    ForeignKey,
    Identity,
    Index,
    Integer,
    MetaData,
    PrimaryKeyConstraint,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID

metadata = MetaData()

doenca = Table(
    "doenca",
    metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    Column("codigo", Text, nullable=False, unique=True),
    Column("nome", Text, nullable=False),
    Column("ativa", Boolean, nullable=False, server_default=text("true")),
    CheckConstraint("codigo ~ '^[a-z0-9]+(?:-[a-z0-9]+)*$'", name="ck_doenca_codigo_slug"),
)

roteiro_versao = Table(
    "roteiro_versao",
    metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    Column("codigo", Text, nullable=False, unique=True),
    Column("doenca_id", BigInteger, ForeignKey("doenca.id"), nullable=False),
    Column("versao", Integer, nullable=False),
    Column("motor", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("vigente_desde", DateTime(timezone=True)),
    Column("publicado_por", Text),
    Column("fonte_referencia", Text),
    Column("definicao", JSONB, nullable=False),
    Column("criado_em", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("codigo ~ '^[a-z0-9]+(?:-[a-z0-9]+)*$'", name="ck_roteiro_codigo_slug"),
    CheckConstraint("versao >= 1", name="ck_roteiro_versao_positiva"),
    CheckConstraint("status IN ('rascunho','publicado','arquivado')", name="ck_roteiro_status"),
    UniqueConstraint("doenca_id", "versao", name="uq_roteiro_doenca_versao"),
    Index(
        "uq_roteiro_vigente_por_doenca",
        "doenca_id",
        unique=True,
        postgresql_where=text("status = 'publicado'"),
    ),
)

roteiro_etapa = Table(
    "roteiro_etapa",
    metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    Column("roteiro_versao_id", BigInteger, ForeignKey("roteiro_versao.id"), nullable=False),
    Column("codigo", Text, nullable=False),
    Column("rotulo", Text, nullable=False),
    Column("descricao", Text, nullable=False, server_default=text("''")),
    Column("ordem", Integer, nullable=False),
    Column("permite_rag", Boolean, nullable=False, server_default=text("false")),
    UniqueConstraint("roteiro_versao_id", "codigo", name="uq_roteiro_etapa_codigo"),
    UniqueConstraint("roteiro_versao_id", "ordem", name="uq_roteiro_etapa_ordem"),
    CheckConstraint("ordem >= 1", name="ck_roteiro_etapa_ordem"),
)

atendimento = Table(
    "atendimento",
    metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    Column("codigo_publico", UUID(as_uuid=True), nullable=False, unique=True),
    Column("criado_em", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("roteiro_versao_id", BigInteger, ForeignKey("roteiro_versao.id"), nullable=False),
    Column("tipo", Text, nullable=False),
    Column("situacao", Text, nullable=False),
    Column("esquema", String(120), nullable=False),
    Column("etapa", Text, nullable=False),
    Column("idade", Integer),
    Column("peso", Double),
    CheckConstraint("situacao IN ('inicio','curso','concluido')", name="atendimento_situacao_check"),
    CheckConstraint("idade BETWEEN 0 AND 120", name="atendimento_idade_check"),
    CheckConstraint("peso BETWEEN 0.5 AND 500", name="atendimento_peso_check"),
)

checklist = Table(
    "checklist",
    metadata,
    Column("atendimento_id", BigInteger, ForeignKey("atendimento.id"), nullable=False),
    Column("tipo", Text, nullable=False),
    Column("estado", Text, nullable=False),
    PrimaryKeyConstraint("atendimento_id", "tipo"),
    CheckConstraint(
        "estado IN ('presente','ausente','incompleto','nao_informado')",
        name="checklist_estado_check",
    ),
)

prescricao = Table(
    "prescricao",
    metadata,
    Column("atendimento_id", BigInteger, ForeignKey("atendimento.id"), primary_key=True),
    Column("prescritor", String(120), nullable=False),
    Column("emissao", Date),
    Column("vias", Integer),
    Column("validade_profissional", Text, nullable=False),
    CheckConstraint("vias BETWEEN 0 AND 3", name="prescricao_vias_check"),
    CheckConstraint(
        "validade_profissional IN ('regular','irregular','pendente')",
        name="prescricao_validade_profissional_check",
    ),
)

medicamento = Table(
    "medicamento",
    metadata,
    Column("atendimento_id", BigInteger, ForeignKey("prescricao.atendimento_id"), nullable=False),
    Column("posicao", Integer, nullable=False),
    Column("nome", String(120), nullable=False),
    Column("forma", String(120), nullable=False),
    Column("concentracao", String(120), nullable=False),
    Column("dose", String(120), nullable=False),
    Column("frequencia", String(120), nullable=False),
    Column("duracao", String(120), nullable=False),
    Column("horario_prescrito", String(5), nullable=False),
    Column("horario_planejado", String(5), nullable=False),
    PrimaryKeyConstraint("atendimento_id", "posicao"),
    CheckConstraint("posicao BETWEEN 1 AND 20", name="medicamento_posicao_check"),
    CheckConstraint(
        "horario_prescrito = '' OR horario_prescrito ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'",
        name="ck_medicamento_horario_prescrito",
    ),
    CheckConstraint(
        "horario_planejado = '' OR horario_planejado ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'",
        name="ck_medicamento_horario_planejado",
    ),
)

evento = Table(
    "evento",
    metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    Column("atendimento_id", BigInteger, ForeignKey("atendimento.id"), nullable=False),
    Column("evento", Text, nullable=False),
    Column("em", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("ator", Text, nullable=False),
    Column("unidade", Text, nullable=False),
    Column("requisicao", UUID(as_uuid=True)),
    Index(
        "evento_requisicao",
        "atendimento_id",
        "requisicao",
        unique=True,
        postgresql_where=text("requisicao IS NOT NULL"),
    ),
)
