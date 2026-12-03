"""Roteiros versionados, PKs bigint internas com UUID público, descrição de etapas e triggers."""
import json
from alembic import op
from sqlalchemy import text

revision = "0004"
down_revision = "0003"

TB_V1_DEFINICAO = {
    "etapas": [
        {
            "codigo": "dados",
            "rotulo": "Dados mínimos",
            "descricao": "Informe idade e peso, se estiverem disponíveis.",
            "campos": ["tipo", "situacao", "esquema", "idade", "peso"],
            "permite_rag": False,
        },
        {
            "codigo": "documentos",
            "rotulo": "Documentos",
            "descricao": "Qual é o estado de cada documento apresentado? A ausência permite continuar o registro.",
            "campos": ["documentos"],
            "permite_rag": False,
        },
        {
            "codigo": "prescricao",
            "rotulo": "Prescrição",
            "descricao": "Transcreva a prescrição e registre os horários prescrito e planejado.",
            "campos": ["prescricao"],
            "permite_rag": True,
        },
        {
            "codigo": "revisao",
            "rotulo": "Revisão",
            "descricao": "Confira o registro, as pendências e as limitações da revisão.",
            "campos": [],
            "permite_rag": True,
        },
    ],
    "percursos": ["tb", "iltb"],
    "travar_percurso_apos_transcricao": True,
    "checklist": [
        {"codigo": "foto", "rotulo": "Documento com foto"},
        {"codigo": "sus", "rotulo": "Cartão do SUS"},
        {"codigo": "prescricao", "rotulo": "Prescrição"},
    ],
    "esquemas": {
        "tb": ["RHZE", "RHZ", "RH"],
        "iltb": ["3HP", "6H", "9H", "4R"],
    },
    "formas": ["Comprimido", "Cápsula", "Suspensão"],
    "medicamentos": {
        "tb": [
            "Rifampicina + Isoniazida + Pirazinamida + Etambutol",
            "Rifampicina + Isoniazida + Pirazinamida",
            "Rifampicina + Isoniazida",
            "Rifampicina",
            "Isoniazida",
            "Pirazinamida",
            "Etambutol",
        ],
        "iltb": [
            "Isoniazida",
            "Rifampicina",
            "Rifapentina",
            "Isoniazida + Rifapentina",
        ],
    },
    "concentracoes": {
        "Rifampicina + Isoniazida + Pirazinamida + Etambutol": ["150/75/400/275 mg"],
        "Rifampicina + Isoniazida + Pirazinamida": ["75/50/150 mg"],
        "Rifampicina + Isoniazida": ["300/150 mg", "150/75 mg", "75/50 mg"],
        "Rifampicina": ["300 mg", "20 mg/mL"],
        "Isoniazida": ["300 mg", "100 mg"],
        "Pirazinamida": ["500 mg"],
        "Etambutol": ["400 mg"],
        "Rifapentina": ["150 mg"],
        "Isoniazida + Rifapentina": ["300/300 mg"],
    },
}


def upgrade():
    op.execute("""
        CREATE TABLE doenca (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            codigo text NOT NULL UNIQUE
                CONSTRAINT ck_doenca_codigo_slug CHECK (codigo ~ '^[a-z0-9]+(?:-[a-z0-9]+)*$'),
            nome text NOT NULL,
            ativa boolean NOT NULL DEFAULT true
        );
        CREATE TABLE roteiro_versao (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            codigo text NOT NULL UNIQUE
                CONSTRAINT ck_roteiro_codigo_slug CHECK (codigo ~ '^[a-z0-9]+(?:-[a-z0-9]+)*$'),
            doenca_id bigint NOT NULL REFERENCES doenca(id),
            versao integer NOT NULL CONSTRAINT ck_roteiro_versao_positiva CHECK (versao >= 1),
            motor text NOT NULL,
            status text NOT NULL CONSTRAINT ck_roteiro_status CHECK (status IN ('rascunho','publicado','arquivado')),
            vigente_desde timestamptz,
            publicado_por text,
            fonte_referencia text,
            definicao jsonb NOT NULL,
            criado_em timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_roteiro_doenca_versao UNIQUE (doenca_id, versao)
        );
        CREATE UNIQUE INDEX uq_roteiro_vigente_por_doenca
            ON roteiro_versao (doenca_id)
            WHERE status = 'publicado';
        CREATE TABLE roteiro_etapa (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            roteiro_versao_id bigint NOT NULL REFERENCES roteiro_versao(id),
            codigo text NOT NULL,
            rotulo text NOT NULL,
            descricao text NOT NULL DEFAULT '',
            ordem integer NOT NULL CONSTRAINT ck_roteiro_etapa_ordem CHECK (ordem >= 1),
            permite_rag boolean NOT NULL DEFAULT false,
            CONSTRAINT uq_roteiro_etapa_codigo UNIQUE (roteiro_versao_id, codigo),
            CONSTRAINT uq_roteiro_etapa_ordem UNIQUE (roteiro_versao_id, ordem)
        );
        CREATE OR REPLACE FUNCTION impedir_alteracao_roteiro_publicado()
        RETURNS trigger AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                IF OLD.status = 'publicado' THEN
                    RAISE EXCEPTION 'Roteiro publicado não pode ser removido.';
                END IF;
                RETURN OLD;
            END IF;
            IF OLD.status = 'publicado' AND (
                NEW.codigo IS DISTINCT FROM OLD.codigo
                OR NEW.definicao IS DISTINCT FROM OLD.definicao
                OR NEW.motor IS DISTINCT FROM OLD.motor
                OR NEW.doenca_id IS DISTINCT FROM OLD.doenca_id
                OR NEW.versao IS DISTINCT FROM OLD.versao
            ) THEN
                RAISE EXCEPTION 'Roteiro publicado é imutável; crie uma nova versão.';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        CREATE TRIGGER trg_roteiro_imutavel
            BEFORE UPDATE OR DELETE ON roteiro_versao
            FOR EACH ROW
            EXECUTE FUNCTION impedir_alteracao_roteiro_publicado();
    """)

    conn = op.get_bind()
    doenca_id = conn.scalar(
        text("INSERT INTO doenca (codigo, nome, ativa) VALUES ('tb', 'Tuberculose e ILTB', true) RETURNING id")
    )
    roteiro_id = conn.scalar(
        text("""
            INSERT INTO roteiro_versao (
                codigo, doenca_id, versao, motor, status, vigente_desde,
                publicado_por, fonte_referencia, definicao
            )
            VALUES (
                'tb-v1', :doenca_id, 1, 'tb', 'publicado', now(),
                'sistema-migracao', 'Feedback farmacêutico de 23/11/2026', CAST(:definicao AS jsonb)
            )
            RETURNING id
        """),
        {"doenca_id": doenca_id, "definicao": json.dumps(TB_V1_DEFINICAO, ensure_ascii=False)},
    )
    for ordem, etapa in enumerate(TB_V1_DEFINICAO["etapas"], start=1):
        conn.execute(
            text("""
                INSERT INTO roteiro_etapa (roteiro_versao_id, codigo, rotulo, descricao, ordem, permite_rag)
                VALUES (:roteiro_versao_id, :codigo, :rotulo, :descricao, :ordem, :permite_rag)
            """),
            {
                "roteiro_versao_id": roteiro_id,
                "codigo": etapa["codigo"],
                "rotulo": etapa["rotulo"],
                "descricao": etapa["descricao"],
                "ordem": ordem,
                "permite_rag": etapa["permite_rag"],
            },
        )

    # Migra atendimento e filhos para PK interna bigint + codigo_publico uuid + FK única para roteiro_versao(id)
    op.execute("""
        ALTER TABLE atendimento
            ADD COLUMN id_novo bigint GENERATED ALWAYS AS IDENTITY,
            ADD COLUMN codigo_publico uuid,
            ADD COLUMN roteiro_versao_id bigint;
        UPDATE atendimento a
            SET codigo_publico = a.id::uuid,
                roteiro_versao_id = rv.id
            FROM roteiro_versao rv
            WHERE rv.codigo = a.roteiro;
        ALTER TABLE atendimento
            ALTER COLUMN codigo_publico SET NOT NULL,
            ALTER COLUMN roteiro_versao_id SET NOT NULL,
            ADD CONSTRAINT uq_atendimento_codigo_publico UNIQUE (codigo_publico),
            ADD CONSTRAINT fk_atendimento_roteiro_versao FOREIGN KEY (roteiro_versao_id) REFERENCES roteiro_versao(id),
            DROP CONSTRAINT IF EXISTS atendimento_roteiro_check,
            DROP CONSTRAINT IF EXISTS atendimento_tipo_check,
            DROP CONSTRAINT IF EXISTS atendimento_etapa_check;

        ALTER TABLE checklist ADD COLUMN atendimento_id_novo bigint;
        UPDATE checklist c SET atendimento_id_novo = a.id_novo FROM atendimento a WHERE a.id = c.atendimento_id;

        ALTER TABLE prescricao ADD COLUMN atendimento_id_novo bigint;
        UPDATE prescricao p SET atendimento_id_novo = a.id_novo FROM atendimento a WHERE a.id = p.atendimento_id;

        ALTER TABLE medicamento ADD COLUMN atendimento_id_novo bigint;
        UPDATE medicamento m SET atendimento_id_novo = a.id_novo FROM atendimento a WHERE a.id = m.atendimento_id;

        ALTER TABLE evento ADD COLUMN atendimento_id_novo bigint;
        UPDATE evento e SET atendimento_id_novo = a.id_novo FROM atendimento a WHERE a.id = e.atendimento_id;

        DROP INDEX IF EXISTS evento_requisicao;
        ALTER TABLE evento DROP CONSTRAINT IF EXISTS evento_atendimento_id_fkey;
        ALTER TABLE medicamento DROP CONSTRAINT IF EXISTS medicamento_atendimento_id_fkey;
        ALTER TABLE medicamento DROP CONSTRAINT IF EXISTS medicamento_pkey;
        ALTER TABLE prescricao DROP CONSTRAINT IF EXISTS prescricao_atendimento_id_fkey;
        ALTER TABLE prescricao DROP CONSTRAINT IF EXISTS prescricao_pkey;
        ALTER TABLE checklist DROP CONSTRAINT IF EXISTS checklist_atendimento_id_fkey;
        ALTER TABLE checklist DROP CONSTRAINT IF EXISTS checklist_pkey;
        ALTER TABLE checklist DROP CONSTRAINT IF EXISTS checklist_tipo_check;
        ALTER TABLE atendimento DROP CONSTRAINT IF EXISTS atendimento_pkey;

        ALTER TABLE atendimento DROP COLUMN id, DROP COLUMN roteiro;
        ALTER TABLE atendimento RENAME COLUMN id_novo TO id;
        ALTER TABLE atendimento ADD PRIMARY KEY (id);

        ALTER TABLE checklist DROP COLUMN atendimento_id;
        ALTER TABLE checklist RENAME COLUMN atendimento_id_novo TO atendimento_id;
        ALTER TABLE checklist ALTER COLUMN atendimento_id SET NOT NULL;
        ALTER TABLE checklist
            ADD PRIMARY KEY (atendimento_id, tipo),
            ADD CONSTRAINT checklist_atendimento_id_fkey FOREIGN KEY (atendimento_id) REFERENCES atendimento(id);

        ALTER TABLE prescricao DROP COLUMN atendimento_id;
        ALTER TABLE prescricao RENAME COLUMN atendimento_id_novo TO atendimento_id;
        ALTER TABLE prescricao ALTER COLUMN atendimento_id SET NOT NULL;
        ALTER TABLE prescricao
            ADD PRIMARY KEY (atendimento_id),
            ADD CONSTRAINT prescricao_atendimento_id_fkey FOREIGN KEY (atendimento_id) REFERENCES atendimento(id);

        ALTER TABLE medicamento DROP COLUMN atendimento_id;
        ALTER TABLE medicamento RENAME COLUMN atendimento_id_novo TO atendimento_id;
        ALTER TABLE medicamento ALTER COLUMN atendimento_id SET NOT NULL;
        ALTER TABLE medicamento
            ADD PRIMARY KEY (atendimento_id, posicao),
            ADD CONSTRAINT medicamento_atendimento_id_fkey FOREIGN KEY (atendimento_id) REFERENCES prescricao(atendimento_id),
            ADD CONSTRAINT ck_medicamento_horario_prescrito
                CHECK (horario_prescrito = '' OR horario_prescrito ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'),
            ADD CONSTRAINT ck_medicamento_horario_planejado
                CHECK (horario_planejado = '' OR horario_planejado ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$');

        CREATE OR REPLACE FUNCTION normalizar_textos_medicamento()
        RETURNS trigger AS $$
        BEGIN
            NEW.nome := btrim(NEW.nome);
            NEW.forma := btrim(NEW.forma);
            NEW.concentracao := btrim(NEW.concentracao);
            NEW.dose := btrim(NEW.dose);
            NEW.frequencia := btrim(NEW.frequencia);
            NEW.duracao := btrim(NEW.duracao);
            NEW.horario_prescrito := btrim(NEW.horario_prescrito);
            NEW.horario_planejado := btrim(NEW.horario_planejado);
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        CREATE TRIGGER trg_medicamento_btrim
            BEFORE INSERT OR UPDATE ON medicamento
            FOR EACH ROW
            EXECUTE FUNCTION normalizar_textos_medicamento();

        ALTER TABLE evento DROP COLUMN atendimento_id;
        ALTER TABLE evento RENAME COLUMN atendimento_id_novo TO atendimento_id;
        ALTER TABLE evento ALTER COLUMN atendimento_id SET NOT NULL;
        ALTER TABLE evento
            ADD CONSTRAINT evento_atendimento_id_fkey FOREIGN KEY (atendimento_id) REFERENCES atendimento(id);
        CREATE UNIQUE INDEX evento_requisicao
            ON evento (atendimento_id, requisicao)
            WHERE requisicao IS NOT NULL;
    """)


def downgrade():
    op.execute("""
        DROP TRIGGER IF EXISTS trg_medicamento_btrim ON medicamento;
        DROP FUNCTION IF EXISTS normalizar_textos_medicamento();
        ALTER TABLE medicamento
            DROP CONSTRAINT IF EXISTS ck_medicamento_horario_prescrito,
            DROP CONSTRAINT IF EXISTS ck_medicamento_horario_planejado;

        ALTER TABLE atendimento
            ADD COLUMN id_antigo varchar(32),
            ADD COLUMN roteiro text;
        UPDATE atendimento a
            SET id_antigo = replace(a.codigo_publico::text, '-', ''),
                roteiro = rv.codigo
            FROM roteiro_versao rv
            WHERE rv.id = a.roteiro_versao_id;

        ALTER TABLE checklist ADD COLUMN atendimento_id_antigo varchar(32);
        UPDATE checklist c SET atendimento_id_antigo = a.id_antigo FROM atendimento a WHERE a.id = c.atendimento_id;

        ALTER TABLE prescricao ADD COLUMN atendimento_id_antigo varchar(32);
        UPDATE prescricao p SET atendimento_id_antigo = a.id_antigo FROM atendimento a WHERE a.id = p.atendimento_id;

        ALTER TABLE medicamento ADD COLUMN atendimento_id_antigo varchar(32);
        UPDATE medicamento m SET atendimento_id_antigo = a.id_antigo FROM atendimento a WHERE a.id = m.atendimento_id;

        ALTER TABLE evento ADD COLUMN atendimento_id_antigo varchar(32);
        UPDATE evento e SET atendimento_id_antigo = a.id_antigo FROM atendimento a WHERE a.id = e.atendimento_id;

        DROP INDEX IF EXISTS evento_requisicao;
        ALTER TABLE evento DROP CONSTRAINT IF EXISTS evento_atendimento_id_fkey;
        ALTER TABLE medicamento DROP CONSTRAINT IF EXISTS medicamento_atendimento_id_fkey;
        ALTER TABLE medicamento DROP CONSTRAINT IF EXISTS medicamento_pkey;
        ALTER TABLE prescricao DROP CONSTRAINT IF EXISTS prescricao_atendimento_id_fkey;
        ALTER TABLE prescricao DROP CONSTRAINT IF EXISTS prescricao_pkey;
        ALTER TABLE checklist DROP CONSTRAINT IF EXISTS checklist_atendimento_id_fkey;
        ALTER TABLE checklist DROP CONSTRAINT IF EXISTS checklist_pkey;
        ALTER TABLE atendimento DROP CONSTRAINT IF EXISTS fk_atendimento_roteiro_versao;
        ALTER TABLE atendimento DROP CONSTRAINT IF EXISTS uq_atendimento_codigo_publico;
        ALTER TABLE atendimento DROP CONSTRAINT IF EXISTS atendimento_pkey;

        ALTER TABLE atendimento DROP COLUMN id, DROP COLUMN codigo_publico, DROP COLUMN roteiro_versao_id;
        ALTER TABLE atendimento RENAME COLUMN id_antigo TO id;
        ALTER TABLE atendimento
            ALTER COLUMN id SET NOT NULL,
            ALTER COLUMN roteiro SET NOT NULL,
            ADD PRIMARY KEY (id),
            ADD CONSTRAINT atendimento_roteiro_check CHECK (roteiro = 'tb-v1'),
            ADD CONSTRAINT atendimento_tipo_check CHECK (tipo IN ('tb','iltb')),
            ADD CONSTRAINT atendimento_etapa_check CHECK (etapa IN ('dados','documentos','prescricao','revisao'));

        ALTER TABLE checklist DROP COLUMN atendimento_id;
        ALTER TABLE checklist RENAME COLUMN atendimento_id_antigo TO atendimento_id;
        ALTER TABLE checklist ALTER COLUMN atendimento_id SET NOT NULL;
        ALTER TABLE checklist
            ADD PRIMARY KEY (atendimento_id, tipo),
            ADD CONSTRAINT checklist_atendimento_id_fkey FOREIGN KEY (atendimento_id) REFERENCES atendimento(id),
            ADD CONSTRAINT checklist_tipo_check CHECK (tipo IN ('foto','sus','prescricao'));

        ALTER TABLE prescricao DROP COLUMN atendimento_id;
        ALTER TABLE prescricao RENAME COLUMN atendimento_id_antigo TO atendimento_id;
        ALTER TABLE prescricao ALTER COLUMN atendimento_id SET NOT NULL;
        ALTER TABLE prescricao
            ADD PRIMARY KEY (atendimento_id),
            ADD CONSTRAINT prescricao_atendimento_id_fkey FOREIGN KEY (atendimento_id) REFERENCES atendimento(id);

        ALTER TABLE medicamento DROP COLUMN atendimento_id;
        ALTER TABLE medicamento RENAME COLUMN atendimento_id_antigo TO atendimento_id;
        ALTER TABLE medicamento ALTER COLUMN atendimento_id SET NOT NULL;
        ALTER TABLE medicamento
            ADD PRIMARY KEY (atendimento_id, posicao),
            ADD CONSTRAINT medicamento_atendimento_id_fkey FOREIGN KEY (atendimento_id) REFERENCES prescricao(atendimento_id);

        ALTER TABLE evento DROP COLUMN atendimento_id;
        ALTER TABLE evento RENAME COLUMN atendimento_id_antigo TO atendimento_id;
        ALTER TABLE evento ALTER COLUMN atendimento_id SET NOT NULL;
        ALTER TABLE evento
            ADD CONSTRAINT evento_atendimento_id_fkey FOREIGN KEY (atendimento_id) REFERENCES atendimento(id);
        CREATE UNIQUE INDEX evento_requisicao
            ON evento (atendimento_id, requisicao)
            WHERE requisicao IS NOT NULL;

        DROP TRIGGER IF EXISTS trg_roteiro_imutavel ON roteiro_versao;
        DROP FUNCTION IF EXISTS impedir_alteracao_roteiro_publicado();
        DROP TABLE roteiro_etapa, roteiro_versao, doenca;
    """)
