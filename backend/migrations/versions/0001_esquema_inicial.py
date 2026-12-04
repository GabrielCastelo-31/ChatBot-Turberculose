"""Esquema inicial consolidado: acesso, roteiros versionados (tb-v1), atendimento, auditoria e triggers."""
import json
from alembic import op
from sqlalchemy import text

revision = "0001"
down_revision = None

TB_V1_ETAPAS = [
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
]

TB_V1_DEFINICAO = {
    "percursos": ["tb", "iltb"],
    "rotulos_percursos": {
        "tb": "TB ativa",
        "iltb": "ILTB",
    },
    "travar_percurso_apos_transcricao": True,
    "vias_minimas": 2,
    "limitacoes_padrao": [
        "Esquema, dose, interações e segurança clínica não foram avaliados neste protótipo.",
        "Prazo de validade da receita depende das diretrizes aplicáveis e da revisão profissional.",
    ],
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
        CREATE EXTENSION IF NOT EXISTS vector;
        CREATE EXTENSION IF NOT EXISTS pg_trgm;

        -- Governança e acesso profissional
        CREATE TABLE unidade (
            codigo text PRIMARY KEY
                CONSTRAINT unidade_codigo_check CHECK (codigo ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
            nome text NOT NULL
        );

        CREATE TABLE conta_profissional (
            id uuid PRIMARY KEY,
            login text NOT NULL UNIQUE,
            unidade_id text NOT NULL REFERENCES unidade(codigo),
            senha_hash text NOT NULL,
            papel text NOT NULL
                CONSTRAINT conta_profissional_papel_check CHECK (papel IN ('farmaceutico', 'admin', 'admin_mestre')),
            estado text NOT NULL
                CONSTRAINT conta_profissional_estado_check CHECK (estado IN ('pendente', 'aprovada', 'rejeitada', 'revogada')),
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

        -- Doenças e roteiros clínicos versionados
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
            campos jsonb NOT NULL DEFAULT '[]'::jsonb
                CONSTRAINT ck_roteiro_etapa_campos_array CHECK (jsonb_typeof(campos) = 'array'),
            ordem integer NOT NULL CONSTRAINT ck_roteiro_etapa_ordem CHECK (ordem >= 1),
            permite_rag boolean NOT NULL DEFAULT false,
            CONSTRAINT uq_roteiro_etapa_codigo UNIQUE (roteiro_versao_id, codigo),
            CONSTRAINT uq_roteiro_etapa_ordem UNIQUE (roteiro_versao_id, ordem)
        );

        CREATE OR REPLACE FUNCTION impedir_alteracao_roteiro_publicado()
        RETURNS trigger AS $$
        BEGIN
            IF OLD.status IN ('publicado', 'arquivado') THEN
                IF TG_OP = 'DELETE' THEN
                    RAISE EXCEPTION 'Roteiro publicado ou arquivado não pode ser removido.';
                END IF;
                IF (to_jsonb(OLD) - 'status') IS DISTINCT FROM (to_jsonb(NEW) - 'status')
                    OR (OLD.status = 'arquivado' AND NEW.status <> 'arquivado')
                    OR NEW.status = 'rascunho' THEN
                    RAISE EXCEPTION 'Roteiro publicado ou arquivado é imutável; crie uma nova versão.';
                END IF;
            END IF;
            IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;

        CREATE TRIGGER trg_roteiro_imutavel
            BEFORE UPDATE OR DELETE ON roteiro_versao
            FOR EACH ROW
            EXECUTE FUNCTION impedir_alteracao_roteiro_publicado();

        CREATE OR REPLACE FUNCTION impedir_alteracao_etapa_roteiro_imutavel()
        RETURNS trigger AS $$
        DECLARE
            target_id bigint;
            parent_status text;
        BEGIN
            target_id := CASE WHEN TG_OP = 'DELETE' THEN OLD.roteiro_versao_id ELSE NEW.roteiro_versao_id END;
            SELECT status INTO parent_status FROM roteiro_versao WHERE id = target_id;
            IF parent_status IN ('publicado', 'arquivado') THEN
                RAISE EXCEPTION 'Etapas de roteiro publicado ou arquivado são imutáveis; crie uma nova versão.';
            END IF;
            IF TG_OP = 'DELETE' THEN
                RETURN OLD;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;

        CREATE TRIGGER trg_roteiro_etapa_imutavel
            BEFORE INSERT OR UPDATE OR DELETE ON roteiro_etapa
            FOR EACH ROW
            EXECUTE FUNCTION impedir_alteracao_etapa_roteiro_imutavel();

        -- Atendimentos, documentos, prescrições, concomitantes e trilha de auditoria
        CREATE TABLE atendimento (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            codigo_publico uuid NOT NULL UNIQUE,
            criado_em timestamptz NOT NULL DEFAULT now(),
            roteiro_versao_id bigint NOT NULL REFERENCES roteiro_versao(id),
            unidade_id text REFERENCES unidade(codigo),
            criado_por uuid REFERENCES conta_profissional(id),
            requisicao_criacao uuid,
            assinatura_criacao text,
            revisao_registro integer NOT NULL DEFAULT 0,
            diagnostico jsonb NOT NULL DEFAULT '{}'::jsonb,
            estado_concomitantes text NOT NULL DEFAULT 'nao_informado'
                CONSTRAINT atendimento_estado_concomitantes_check
                CHECK (estado_concomitantes IN ('nao_informado', 'nao_usa', 'em_uso')),
            tipo text NOT NULL,
            situacao text NOT NULL
                CONSTRAINT atendimento_situacao_check CHECK (situacao IN ('inicio','curso','concluido')),
            esquema varchar(120) NOT NULL,
            etapa text NOT NULL,
            idade integer CONSTRAINT atendimento_idade_check CHECK (idade BETWEEN 0 AND 120),
            peso numeric(5, 2) CONSTRAINT atendimento_peso_check CHECK (peso BETWEEN 0.5 AND 500),
            CONSTRAINT fk_atendimento_roteiro_etapa
                FOREIGN KEY (roteiro_versao_id, etapa)
                REFERENCES roteiro_etapa (roteiro_versao_id, codigo)
        );
        CREATE INDEX atendimento_unidade_criado ON atendimento (unidade_id, criado_em);
        CREATE INDEX atendimento_roteiro_versao_idx ON atendimento (roteiro_versao_id);
        CREATE INDEX atendimento_criado_por_idx ON atendimento (criado_por);
        CREATE UNIQUE INDEX atendimento_requisicao_criacao
            ON atendimento (unidade_id, criado_por, requisicao_criacao)
            WHERE requisicao_criacao IS NOT NULL;

        CREATE TABLE checklist (
            atendimento_id bigint NOT NULL REFERENCES atendimento(id),
            tipo text NOT NULL,
            estado text NOT NULL
                CONSTRAINT checklist_estado_check
                CHECK (estado IN ('presente','ausente','incompleto','nao_informado')),
            PRIMARY KEY (atendimento_id, tipo)
        );

        CREATE TABLE prescricao (
            atendimento_id bigint PRIMARY KEY REFERENCES atendimento(id),
            prescritor varchar(120) NOT NULL,
            emissao date,
            vias integer CONSTRAINT prescricao_vias_check CHECK (vias BETWEEN 0 AND 3),
            validade_profissional text NOT NULL
                CONSTRAINT prescricao_validade_profissional_check
                CHECK (validade_profissional IN ('regular','irregular','pendente'))
        );

        CREATE TABLE medicamento (
            atendimento_id bigint NOT NULL REFERENCES prescricao(atendimento_id),
            posicao integer NOT NULL CONSTRAINT medicamento_posicao_check CHECK (posicao BETWEEN 1 AND 20),
            nome varchar(120) NOT NULL,
            forma varchar(120) NOT NULL,
            concentracao varchar(120) NOT NULL,
            dose varchar(120) NOT NULL,
            frequencia varchar(120) NOT NULL,
            duracao varchar(120) NOT NULL,
            horario_prescrito varchar(5) NOT NULL
                CONSTRAINT ck_medicamento_horario_prescrito
                CHECK (horario_prescrito = '' OR horario_prescrito ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'),
            horario_planejado varchar(5) NOT NULL
                CONSTRAINT ck_medicamento_horario_planejado
                CHECK (horario_planejado = '' OR horario_planejado ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'),
            PRIMARY KEY (atendimento_id, posicao)
        );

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

        CREATE TABLE concomitante (
            atendimento_id bigint NOT NULL REFERENCES atendimento(id),
            posicao integer NOT NULL CONSTRAINT concomitante_posicao_check CHECK (posicao BETWEEN 1 AND 40),
            registro jsonb NOT NULL,
            PRIMARY KEY (atendimento_id, posicao)
        );

        CREATE TABLE evento (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            atendimento_id bigint NOT NULL REFERENCES atendimento(id),
            evento text NOT NULL,
            em timestamptz NOT NULL DEFAULT now(),
            ator text NOT NULL,
            unidade text NOT NULL,
            requisicao uuid,
            conta_id uuid REFERENCES conta_profissional(id),
            unidade_id text REFERENCES unidade(codigo),
            alteracao jsonb,
            assinatura text
        );
        CREATE INDEX evento_atendimento_id_idx ON evento (atendimento_id, id DESC);
        CREATE INDEX evento_conta_idx ON evento (conta_id);
        CREATE UNIQUE INDEX evento_requisicao
            ON evento (atendimento_id, conta_id, requisicao)
            WHERE requisicao IS NOT NULL;
    """)

    # Seed inicial: doença TB/ILTB e roteiro tb-v1 criado em rascunho e publicado após inserir etapas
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
                'tb-v1', :doenca_id, 1, 'tb', 'rascunho', now(),
                'sistema-migracao', 'Protocolo de Cuidado Farmacêutico TB/ILTB, seção 8.4.2', CAST(:definicao AS jsonb)
            )
            RETURNING id
        """),
        {"doenca_id": doenca_id, "definicao": json.dumps(TB_V1_DEFINICAO, ensure_ascii=False)},
    )
    for ordem, etapa in enumerate(TB_V1_ETAPAS, start=1):
        conn.execute(
            text("""
                INSERT INTO roteiro_etapa (roteiro_versao_id, codigo, rotulo, descricao, campos, ordem, permite_rag)
                VALUES (:roteiro_versao_id, :codigo, :rotulo, :descricao, CAST(:campos AS jsonb), :ordem, :permite_rag)
            """),
            {
                "roteiro_versao_id": roteiro_id,
                "codigo": etapa["codigo"],
                "rotulo": etapa["rotulo"],
                "descricao": etapa["descricao"],
                "campos": json.dumps(etapa["campos"], ensure_ascii=False),
                "ordem": ordem,
                "permite_rag": etapa["permite_rag"],
            },
        )
    conn.execute(text("UPDATE roteiro_versao SET status = 'publicado' WHERE id = :id"), {"id": roteiro_id})


def downgrade():
    op.execute("""
        DROP TRIGGER IF EXISTS trg_medicamento_btrim ON medicamento;
        DROP FUNCTION IF EXISTS normalizar_textos_medicamento();
        DROP TRIGGER IF EXISTS trg_roteiro_etapa_imutavel ON roteiro_etapa;
        DROP FUNCTION IF EXISTS impedir_alteracao_etapa_roteiro_imutavel();
        DROP TRIGGER IF EXISTS trg_roteiro_imutavel ON roteiro_versao;
        DROP FUNCTION IF EXISTS impedir_alteracao_roteiro_publicado();
        DROP TABLE IF EXISTS
            evento,
            concomitante,
            medicamento,
            prescricao,
            checklist,
            atendimento,
            roteiro_etapa,
            roteiro_versao,
            doenca,
            evento_conta,
            sessao_profissional,
            conta_profissional,
            unidade;
    """)
