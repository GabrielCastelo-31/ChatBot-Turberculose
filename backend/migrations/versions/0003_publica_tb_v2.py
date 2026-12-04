"""Publica o roteiro tb-v2 (diagnóstico e concomitantes), arquivando tb-v1 de forma imutável."""
import json
from alembic import op
from sqlalchemy import text

revision = "0003"
down_revision = "0002"

NEW_STEPS = {
    "diagnostico": {
        "codigo": "diagnostico",
        "rotulo": "Diagnóstico e fase",
        "descricao": "Registre o diagnóstico, a localização, a sensibilidade e a fase informados no atendimento.",
        "campos": ["diagnostico"],
        "permite_rag": False,
    },
    "concomitantes": {
        "codigo": "concomitantes",
        "rotulo": "Concomitantes",
        "descricao": "Registre medicamentos, alimentos e produtos de saúde usados concomitantemente.",
        "campos": ["concomitantes"],
        "permite_rag": False,
    },
}

DIAGNOSIS_DEFINITION = {
    "opcoes": {
        "forma": ["pulmonar", "extrapulmonar", "mista"],
        "gravidade": ["nao_grave", "grave"],
        "sensibilidade": ["sensivel", "resistente", "aguardando", "nao_realizado", "indisponivel"],
        "fase": ["intensiva", "manutencao"],
        "localizacoes": [
            "pleural", "ganglionar", "osteoarticular",
            "meningoencefalica", "pericardica", "cutanea", "outra",
        ],
    },
    "percursos_sem_diagnostico": ["iltb"],
    "formas_com_localizacao": ["extrapulmonar", "mista"],
    "localizacao_livre": "outra",
    "localizacoes_especiais": ["meningoencefalica", "osteoarticular"],
    "esquemas_basicos": ["RHZE", "RHZ", "RH"],
}

CONCOMITANT_DEFINITION = {
    "estados": ["nao_informado", "nao_usa", "em_uso"],
    "categorias": ["medicamento", "alimento", "produto_saude"],
    "frequencias": [
        "NAO_INFORMADA",
        "1X_DIA",
        "1X_JEJUM",
        "1X_DEITAR",
        "12_12H",
        "2X_REFEICAO",
        "8_8H",
        "3X_REFEICAO",
        "6_6H",
        "SOS",
        "CUSTOM_TEXT",
    ],
}

V2_LABELS = {
    "pulmonar": "Pulmonar",
    "extrapulmonar": "Extrapulmonar",
    "mista": "Pulmonar e extrapulmonar",
    "nao_grave": "Não grave",
    "grave": "Grave",
    "sensivel": "Sensível",
    "resistente": "Resistente",
    "aguardando": "Aguardando resultado",
    "nao_realizado": "Exame não realizado",
    "indisponivel": "Resultado indisponível",
    "intensiva": "Intensiva",
    "manutencao": "Manutenção",
    "pleural": "Pleura",
    "ganglionar": "Gânglios",
    "osteoarticular": "Ossos e articulações",
    "meningoencefalica": "Meningoencefálica",
    "pericardica": "Pericárdio",
    "cutanea": "Pele",
    "outra": "Outra",
    "preventivo": "Percurso preventivo",
    "revisao_especifica": "Revisão específica do percurso",
    "revisao_basica": "Revisão do percurso de TB sensível",
    "revisao_dependente_dos_dados": "Revisão conforme os dados disponíveis",
    "nao_usa": "Não usa",
    "em_uso": "Em uso",
    "medicamento": "Medicamento",
    "alimento": "Alimento",
    "produto_saude": "Produto de saúde",
    "NAO_INFORMADA": "Não informada",
    "1X_DIA": "1x/dia (24/24h)",
    "1X_JEJUM": "1x/dia (em jejum)",
    "1X_DEITAR": "1x/dia (ao deitar)",
    "12_12H": "2x/dia (12/12h)",
    "2X_REFEICAO": "2x/dia (café e jantar)",
    "8_8H": "3x/dia (8/8h)",
    "3X_REFEICAO": "3x/dia (café, almoço e jantar)",
    "6_6H": "4x/dia (6/6h)",
    "SOS": "Se necessário (SOS)",
    "CUSTOM_TEXT": "Outra frequência",
    "INTERVALO_FIXO": "Intervalo fixo (relógio)",
    "ROTINA_REFEICAO": "Rotina / refeições",
    "CICLICO_SEMANAL": "Cíclico / semanal",
    "SOB_DEMANDA": "Sob demanda (SOS)",
}


def upgrade():
    conn = op.get_bind()
    row = conn.execute(text("""
        SELECT id, doenca_id, definicao, fonte_referencia FROM roteiro_versao
        WHERE codigo = 'tb-v1' AND status = 'publicado' FOR UPDATE
    """)).mappings().one()
    base_steps = [
        dict(step)
        for step in conn.execute(text("""
            SELECT codigo, rotulo, descricao, campos, permite_rag
            FROM roteiro_etapa
            WHERE roteiro_versao_id = :id
            ORDER BY ordem
        """), {"id": row["id"]}).mappings()
    ]
    v2_steps = [
        step
        for base in base_steps
        for step in (
            [NEW_STEPS["concomitantes"], base]
            if base["codigo"] == "revisao"
            else [base, NEW_STEPS["diagnostico"]]
            if base["codigo"] == "dados"
            else [base]
        )
    ]
    definition = {
        **dict(row["definicao"]),
        "diagnostico": DIAGNOSIS_DEFINITION,
        "concomitantes": CONCOMITANT_DEFINITION,
        "rotulos": {**row["definicao"].get("rotulos", {}), **V2_LABELS},
        "limitacoes_padrao": [
            "Adequação do esquema, dose e interações ainda exigem avaliação profissional.",
            "Prazo de validade da receita depende das diretrizes aplicáveis e da revisão profissional.",
        ],
    }

    conn.execute(text("UPDATE roteiro_versao SET status = 'arquivado' WHERE id = :old"), {"old": row["id"]})
    new_id = conn.scalar(text("""
        INSERT INTO roteiro_versao
            (codigo, doenca_id, versao, motor, status, definicao, fonte_referencia, vigente_desde)
        VALUES ('tb-v2', :doenca_id, 2, 'tb', 'rascunho', CAST(:definicao AS jsonb), :fonte, now())
        RETURNING id
    """), {
        "doenca_id": row["doenca_id"],
        "fonte": row["fonte_referencia"],
        "definicao": json.dumps(definition, ensure_ascii=False),
    })
    for ordem, step in enumerate(v2_steps, start=1):
        conn.execute(
            text("""
                INSERT INTO roteiro_etapa (roteiro_versao_id, codigo, rotulo, descricao, campos, ordem, permite_rag)
                VALUES (:id, :codigo, :rotulo, :descricao, CAST(:campos AS jsonb), :ordem, :permite_rag)
            """),
            {
                "id": new_id,
                "codigo": step["codigo"],
                "rotulo": step["rotulo"],
                "descricao": step["descricao"],
                "campos": json.dumps(step["campos"], ensure_ascii=False),
                "ordem": ordem,
                "permite_rag": step["permite_rag"],
            },
        )
    conn.execute(text("UPDATE roteiro_versao SET status = 'publicado' WHERE id = :id"), {"id": new_id})


def downgrade():
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM atendimento a
                JOIN roteiro_versao r ON a.roteiro_versao_id = r.id
                WHERE r.codigo = 'tb-v2'
            ) THEN
                RAISE EXCEPTION 'Há atendimentos em tb-v2. Restaure uma cópia pré-migração.';
            END IF;
        END $$;
    """)
    op.execute("ALTER TABLE roteiro_etapa DISABLE TRIGGER trg_roteiro_etapa_imutavel")
    op.execute("ALTER TABLE roteiro_versao DISABLE TRIGGER trg_roteiro_imutavel")
    try:
        op.execute("""
            DELETE FROM roteiro_etapa
            WHERE roteiro_versao_id = (SELECT id FROM roteiro_versao WHERE codigo = 'tb-v2');
            DELETE FROM roteiro_versao WHERE codigo = 'tb-v2';
            UPDATE roteiro_versao SET status = 'publicado' WHERE codigo = 'tb-v1';
        """)
    finally:
        op.execute("ALTER TABLE roteiro_versao ENABLE TRIGGER trg_roteiro_imutavel")
        op.execute("ALTER TABLE roteiro_etapa ENABLE TRIGGER trg_roteiro_etapa_imutavel")
