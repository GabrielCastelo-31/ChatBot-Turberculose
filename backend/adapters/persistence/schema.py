"""Esquema relacional declarativo em SQLAlchemy Core para o adaptador PostgreSQL."""
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    MetaData,
    Numeric,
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
    Column("campos", JSONB, nullable=False, server_default=text("'[]'::jsonb")),
    Column("ordem", Integer, nullable=False),
    Column("permite_rag", Boolean, nullable=False, server_default=text("false")),
    UniqueConstraint("roteiro_versao_id", "codigo", name="uq_roteiro_etapa_codigo"),
    UniqueConstraint("roteiro_versao_id", "ordem", name="uq_roteiro_etapa_ordem"),
    CheckConstraint("ordem >= 1", name="ck_roteiro_etapa_ordem"),
    CheckConstraint("jsonb_typeof(campos) = 'array'", name="ck_roteiro_etapa_campos_array"),
)

atendimento = Table(
    "atendimento",
    metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    Column("codigo_publico", UUID(as_uuid=True), nullable=False, unique=True),
    Column("criado_em", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("roteiro_versao_id", BigInteger, ForeignKey("roteiro_versao.id"), nullable=False),
    Column("unidade_id", Text, ForeignKey("unidade.codigo")),
    Column("criado_por", UUID(as_uuid=True), ForeignKey("conta_profissional.id")),
    Column("requisicao_criacao", UUID(as_uuid=True)),
    Column("assinatura_criacao", Text),
    Column("revisao_registro", Integer, nullable=False, server_default=text("0")),
    Column("diagnostico", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("estado_concomitantes", Text, nullable=False, server_default=text("'nao_informado'")),
    Column("tipo", Text, nullable=False),
    Column("situacao", Text, nullable=False),
    Column("esquema", String(120), nullable=False),
    Column("etapa", Text, nullable=False),
    Column("idade", Integer),
    Column("peso", Numeric(5, 2)),
    ForeignKeyConstraint(
        ["roteiro_versao_id", "etapa"],
        ["roteiro_etapa.roteiro_versao_id", "roteiro_etapa.codigo"],
        name="fk_atendimento_roteiro_etapa",
    ),
    CheckConstraint(
        "estado_concomitantes IN ('nao_informado', 'nao_usa', 'em_uso')",
        name="atendimento_estado_concomitantes_check",
    ),
    CheckConstraint("situacao IN ('inicio','curso','concluido')", name="atendimento_situacao_check"),
    CheckConstraint("idade BETWEEN 0 AND 120", name="atendimento_idade_check"),
    CheckConstraint("peso BETWEEN 0.5 AND 500", name="atendimento_peso_check"),
    Index("atendimento_unidade_criado", "unidade_id", "criado_em"),
    Index("atendimento_roteiro_versao_idx", "roteiro_versao_id"),
    Index("atendimento_criado_por_idx", "criado_por"),
    Index(
        "atendimento_requisicao_criacao",
        "unidade_id",
        "criado_por",
        "requisicao_criacao",
        unique=True,
        postgresql_where=text("requisicao_criacao IS NOT NULL"),
    ),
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
    Column("conta_id", UUID(as_uuid=True), ForeignKey("conta_profissional.id")),
    Column("unidade_id", Text, ForeignKey("unidade.codigo")),
    Column("alteracao", JSONB),
    Column("assinatura", Text),
    Index("evento_atendimento_id_idx", "atendimento_id", text("id DESC")),
    Index("evento_conta_idx", "conta_id"),
    Index(
        "evento_requisicao",
        "atendimento_id",
        "conta_id",
        "requisicao",
        unique=True,
        postgresql_where=text("requisicao IS NOT NULL"),
    ),
)

unidade = Table(
    "unidade",
    metadata,
    Column("codigo", Text, primary_key=True),
    Column("nome", Text, nullable=False),
    CheckConstraint("codigo ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name="unidade_codigo_check"),
)

conta_profissional = Table(
    "conta_profissional",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("login", Text, nullable=False, unique=True),
    Column("unidade_id", Text, ForeignKey("unidade.codigo"), nullable=False),
    Column("senha_hash", Text, nullable=False),
    Column("papel", Text, nullable=False),
    Column("estado", Text, nullable=False),
    Column("politica_lida", Text),
    Column("falhas", Integer, nullable=False, server_default=text("0")),
    Column("bloqueado_ate", DateTime(timezone=True)),
    Column("criado_em", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("papel IN ('farmaceutico', 'admin', 'admin_mestre')", name="conta_profissional_papel_check"),
    CheckConstraint(
        "estado IN ('pendente', 'aprovada', 'rejeitada', 'revogada')",
        name="conta_profissional_estado_check",
    ),
    Index("conta_unidade_estado", "unidade_id", "estado"),
)

sessao_profissional = Table(
    "sessao_profissional",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("conta_id", UUID(as_uuid=True), ForeignKey("conta_profissional.id", ondelete="CASCADE"), nullable=False),
    Column("refresh_jti", Text, nullable=False),
    Column("expira_em", DateTime(timezone=True), nullable=False),
    Index("sessao_conta", "conta_id"),
    Index("sessao_expiracao", "expira_em"),
)

evento_conta = Table(
    "evento_conta",
    metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    Column("conta_id", UUID(as_uuid=True), ForeignKey("conta_profissional.id"), nullable=False),
    Column("autor_id", UUID(as_uuid=True), ForeignKey("conta_profissional.id")),
    Column("unidade_id", Text, ForeignKey("unidade.codigo"), nullable=False),
    Column("acao", Text, nullable=False),
    Column("alteracao", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("em", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Index("evento_conta_alvo", "conta_id", "id"),
)

catalogo_termo = Table(
    "catalogo_termo",
    metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    Column("termo", Text, nullable=False),
    Column("termo_busca", Text, nullable=False),
    Column("tipo_termo", Text, nullable=False),
    Column("principio_ativo", Text, nullable=False),
    Column("principio_busca", Text, nullable=False),
    Column("origem", Text, nullable=False),
    Column("comercializado", Boolean, nullable=False, server_default=text("true")),
    Column("hospitalar", Boolean, nullable=False, server_default=text("false")),
    CheckConstraint("tipo_termo IN ('sigla', 'generico', 'comercial')", name="catalogo_termo_tipo_termo_check"),
    CheckConstraint("origem IN ('curado', 'cmed')", name="catalogo_termo_origem_check"),
    Index("catalogo_termo_unico", "termo_busca", "tipo_termo", unique=True),
    Index("catalogo_termo_prefixo", "termo_busca", postgresql_ops={"termo_busca": "text_pattern_ops"}),
    Index("catalogo_termo_principio", "principio_busca", postgresql_ops={"principio_busca": "text_pattern_ops"}),
    Index("catalogo_termo_trgm", "termo_busca", postgresql_using="gin",
          postgresql_ops={"termo_busca": "gin_trgm_ops"}),
    Index("catalogo_termo_principio_trgm", "principio_busca", postgresql_using="gin",
          postgresql_ops={"principio_busca": "gin_trgm_ops"}),
)

catalogo_apresentacao = Table(
    "catalogo_apresentacao",
    metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    Column("principio_busca", Text, nullable=False),
    Column("produto_busca", Text, nullable=False, server_default=text("''")),
    Column("concentracao", Text, nullable=False),
    Column("unidade", Text, nullable=False),
    Column("forma", Text, nullable=False),
    Column("via", Text, nullable=False),
    Column("ativa", Boolean, nullable=False, server_default=text("true")),
    Index(
        "catalogo_apresentacao_unica",
        "principio_busca",
        "produto_busca",
        "concentracao",
        "unidade",
        unique=True,
    ),
    Index("catalogo_apresentacao_principio", "principio_busca"),
    Index("catalogo_apresentacao_produto", "produto_busca"),
)

concomitante = Table(
    "concomitante",
    metadata,
    Column("atendimento_id", BigInteger, ForeignKey("atendimento.id"), primary_key=True),
    Column("posicao", Integer, primary_key=True),
    Column("registro", JSONB, nullable=False),
    CheckConstraint("posicao BETWEEN 1 AND 40", name="concomitante_posicao_check"),
)
