from copy import deepcopy
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Iterable
import pytest
from backend.application.atendimento import (
    Atendimento,
    CachedRoteiroCatalog,
    roteiro_metadata,
)
from backend.application.ports import CmedCatalog, Repository, RoteiroCatalog
from backend.domain.atendimento import (
    ConflictError,
    InputError,
    compute_field_diff,
    normalize,
)
from backend.domain.diseases.tb import (
    normalize_tb_diagnosis,
    tb_diagnosis_review_profile,
)
from backend.domain.rules import Achado, GrupoDeRegras, RegraClinica, formatar_revisao
from backend.domain.strategy import EtapaSpec, RoteiroSpec, build_strategy
from backend.routers.atendimentos import Patch


def tb_v1_spec() -> RoteiroSpec:
    """Fixture de testes de TB/ILTB v1 (equivalente ao seed do PostgreSQL)."""
    rh = "Rifampicina + Isoniazida"
    rhz = rh + " + Pirazinamida"
    rhze = rhz + " + Etambutol"
    hp = "Isoniazida + Rifapentina"
    return RoteiroSpec(
        id="tb-v1",
        doenca_codigo="tb",
        versao=1,
        motor="tb",
        status="publicado",
        etapas=(
            EtapaSpec(
                "dados",
                "Dados mínimos",
                ("tipo", "situacao", "esquema", "idade", "peso"),
                False,
                "Informe idade e peso, se estiverem disponíveis.",
            ),
            EtapaSpec(
                "documentos",
                "Documentos",
                ("documentos",),
                False,
                "Qual é o estado de cada documento apresentado? A ausência permite continuar o registro.",
            ),
            EtapaSpec(
                "prescricao",
                "Prescrição",
                ("prescricao",),
                True,
                "Transcreva a prescrição e registre os horários prescrito e planejado.",
            ),
            EtapaSpec(
                "revisao",
                "Revisão",
                (),
                True,
                "Confira o registro, as pendências e as limitações da revisão.",
            ),
        ),
        percursos=("tb", "iltb"),
        checklist=(
            ("foto", "Documento com foto"),
            ("sus", "Cartão do SUS"),
            ("prescricao", "Prescrição"),
        ),
        esquemas={"tb": ("RHZE", "RHZ", "RH"), "iltb": ("3HP", "6H", "9H", "4R")},
        formas=("Comprimido", "Cápsula", "Suspensão"),
        medicamentos={
            "tb": (rhze, rhz, rh, "Rifampicina", "Isoniazida", "Pirazinamida", "Etambutol"),
            "iltb": ("Isoniazida", "Rifampicina", "Rifapentina", hp),
        },
        concentracoes={
            rhze: ("150/75/400/275 mg",),
            rhz: ("75/50/150 mg",),
            rh: ("300/150 mg", "150/75 mg", "75/50 mg"),
            "Rifampicina": ("300 mg", "20 mg/mL"),
            "Isoniazida": ("300 mg", "100 mg"),
            "Pirazinamida": ("500 mg",),
            "Etambutol": ("400 mg",),
            "Rifapentina": ("150 mg",),
            hp: ("300/300 mg",),
        },
        fonte_referencia="Protocolo de Cuidado Farmacêutico TB/ILTB, seção 8.4.2",
        vias_minimas=2,
        limitacoes_padrao=(
            "Esquema, dose, interações e segurança clínica não foram avaliados neste protótipo.",
            "Prazo de validade da receita depende das diretrizes aplicáveis e da revisão profissional.",
        ),
        rotulos_percursos={"tb": "TB ativa", "iltb": "ILTB"},
    )


class MemoryRoteiroCatalog(RoteiroCatalog):
    """Adaptador em memória da porta RoteiroCatalog exclusivamente para testes."""

    def __init__(self, specs: Iterable[RoteiroSpec]):
        self._by_id = {spec.id: spec for spec in specs}

    def get(self, roteiro_id: str) -> RoteiroSpec:
        return self._by_id[roteiro_id]

    def get_vigente(self, doenca_codigo: str | None = None) -> RoteiroSpec:
        for spec in self._by_id.values():
            if spec.status == "publicado" and (doenca_codigo is None or spec.doenca_codigo == doenca_codigo):
                return spec
        raise InputError("Roteiro vigente não encontrado para a doença informada.")


class MemoryCmedCatalog(CmedCatalog):
    """Stub em memória da porta CmedCatalog para testes unitários."""

    def __init__(self, terms: dict[str, dict] | None = None):
        self._terms = {k.lower(): v for k, v in (terms or {}).items()}

    def search(self, phrase: str) -> dict:
        resolved = self.resolve_term(phrase)
        return {"sugestoes": [resolved] if resolved else [], "apresentacoes": None, "resolvido": resolved}

    def resolve_term(self, phrase: str) -> dict | None:
        return self._terms.get(phrase.strip().lower())


class MemoryRepository(Repository):
    """Adaptador em memória com trilha de eventos e diffs idênticos ao adaptador PostgreSQL."""

    def __init__(self):
        self.records = {}
        self.events = []

    def create(self, record, request_id=None):
        key = request_id or f"demo-{len(self.records) + 1}" if self.records else "demo"
        record = {**deepcopy(record), "id": key}
        self.records[key] = record
        return deepcopy(record)

    def get(self, key):
        return deepcopy(self.records[key])

    def list(self):
        return [
            {
                "id": k,
                "tipo": r["tipo"],
                "situacao": r["situacao"],
                "etapa": r["etapa"],
                "rotulo_percurso": r["tipo"],
                "rotulo_etapa": r["etapa"],
            }
            for k, r in self.records.items()
        ]

    def corrections(self, key):
        return [
            {
                "em": ev["em"],
                "ator": ev["ator"],
                "unidade": ev["unidade"],
                "alteracao": deepcopy(ev["alteracao"]),
            }
            for ev in reversed(self.events)
            if ev["id"] == key and ev["evento"] == "atendimento_corrigido"
        ]

    def change(self, key, apply, request_id=None, *, correction=None):
        before = self.get(key)
        after = apply(before)
        fields = compute_field_diff(before, after)
        if correction and not fields:
            return before
        changes = (
            {"etapa": correction or before["etapa"], "campos": fields, "revisao": after["revisao_registro"]}
            if fields
            else None
        )
        self.records[key] = deepcopy(after)
        self.events.append({
            "id": key,
            "evento": "atendimento_corrigido" if correction else "atendimento_atualizado",
            "em": datetime.now(UTC).isoformat(),
            "ator": "teste",
            "unidade": "teste",
            "alteracao": changes,
        })
        return after


@pytest.fixture
def repo():
    return MemoryRepository()


@pytest.fixture
def service(repo):
    return Atendimento(repo, MemoryRoteiroCatalog((tb_v1_spec(),)))


@pytest.mark.parametrize("kind", ["tb", "iltb"])
def test_missing_optional_data_does_not_block_review(service, kind):
    visit = service.create({"tipo": kind, "situacao": "concluido"})
    for step in ("documentos", "prescricao", "revisao"):
        visit = service.update(visit["id"], {"etapa": step})
    assert visit["etapa"] == "revisao"
    assert visit["situacao"] == "concluido"
    assert visit["idade"] is None and visit["peso"] is None
    assert visit["revisao"]["pendencias"]
    assert any("segurança clínica não foram avaliados" in text for text in visit["revisao"]["limitacoes"])
    assert service.get(visit["id"])["etapa"] == "revisao"


@pytest.mark.parametrize("change", [
    {"idade": -1}, {"idade": 121}, {"idade": True}, {"idade": "2.5"},
    {"peso": 0}, {"peso": 501}, {"peso": "nan"}, {"peso": "inf"},
    {"peso": "abc"}, {"peso": []}, {"idade": float("inf")},
    {"documentos": []}, {"documentos": {"sus": "sim"}},
    {"documentos": {"desconhecido": "presente"}},
    {"prescricao": []}, {"prescricao": {"medicamentos": {}}},
    {"prescricao": {"medicamentos": [{}] * 21}},
    {"prescricao": {"medicamentos": [None]}},
    {"prescricao": {"medicamentos": [{"horario_prescrito": "25:00"}]}},
    {"prescricao": {"prescritor": "x" * 121}},
    {"prescricao": {"prescritor": "\x00"}},
    {"prescricao": {"prescritor": "\ud800"}},
    {"prescricao": {"emissao": "30/02/2026"}},
    {"prescricao": {"emissao": (date.today() + timedelta(days=1)).strftime("%d/%m/%Y")}},
    {"prescricao": {"emissao": "2020-01-01"}},
    {"prescricao": {"emissao": "20200101"}},
    {"prescricao": {"validade_profissional": "aprovado"}},
    {"tipo": "outro"}, {"situacao": "curado"}, {"desconhecido": 1},
])
def test_invalid_input_preserves_saved_record(service, change):
    visit = service.create({"tipo": "tb", "situacao": "inicio"})
    if "documentos" in change or "prescricao" in change:
        visit = service.update(visit["id"], {"etapa": "documentos"})
    if "prescricao" in change:
        visit = service.update(visit["id"], {"etapa": "prescricao"})
    with pytest.raises(InputError):
        service.update(visit["id"], change)
    assert service.get(visit["id"]) == visit


@pytest.mark.parametrize("payload", [None, [], {}, {"tipo": "tb"},
                                        {"tipo": "tb", "situacao": "inicio", "idade": 30}])
def test_invalid_opening(service, payload):
    with pytest.raises(InputError):
        service.create(payload)


@pytest.mark.parametrize("payload", [None, [], {}])
def test_invalid_patch(service, payload):
    service.create({"tipo": "tb", "situacao": "inicio"})
    with pytest.raises(InputError):
        service.update("demo", payload)


def test_sidebar_forward_jump_allowed_while_backward_patch_and_cross_fields_blocked(service):
    visit = service.create({"tipo": "tb", "situacao": "inicio"})
    assert visit["acoes"] == ["dados", "documentos", "prescricao", "revisao"]
    assert visit["proxima_etapa"] == "documentos"
    assert visit["etapa_atual"]["codigo"] == "dados"
    assert "etapas" not in visit and "rotulos" not in visit and "checklist" not in visit
    assert set(visit["opcoes"]) == {"tipos", "esquemas", "esquemas_por_percurso"}
    with pytest.raises(InputError, match="Campos indisponíveis"):
        service.update("demo", {"etapa": "documentos", "prescricao": {"vias": 2}})
    with pytest.raises(InputError, match="Campos indisponíveis"):
        service.update("demo", {"prescricao": {"vias": 2}})
    # Salto direto à frente permitido pelo menu lateral (RT-02); acoes reflete apenas transições válidas
    jumped = service.update("demo", {"etapa": "prescricao"})
    assert jumped["etapa"] == "prescricao"
    assert jumped["acoes"] == ["prescricao", "revisao"]
    assert jumped["proxima_etapa"] == "revisao"
    assert set(jumped["opcoes"]) == {"medicamentos", "formas"}
    # Contexto sob demanda para corrigir etapa anterior sem trafegar roteiro inteiro
    dados_ctx = service.stage_context("demo", "dados")
    assert dados_ctx["etapa"] == "dados"
    assert set(dados_ctx["opcoes"]) == {"tipos", "esquemas", "esquemas_por_percurso"}
    # Retrocesso por PATCH continua bloqueado — deve usar comando de correção US-004
    with pytest.raises(InputError, match="Transição"):
        service.update("demo", {"etapa": "dados"})
    # Etapa desconhecida rejeitada
    with pytest.raises(InputError, match="Transição"):
        service.update("demo", {"etapa": "inexistente"})


def test_partial_checklist_preserves_other_documents_and_audits_patch_diff(service, repo):
    service.create({"tipo": "tb", "situacao": "inicio"})
    service.update("demo", {"etapa": "documentos"})
    service.update("demo", {"documentos": {"foto": "presente"}})
    visit = service.update("demo", {"documentos": {"sus": "ausente"}})
    assert visit["documentos"] == {"foto": "presente", "sus": "ausente", "prescricao": "nao_informado"}
    assert not any("Documento com foto:" in item for item in visit["revisao"]["pendencias"])
    # Sobrescrita na etapa atual via PATCH também registra diff antes/depois (US-004 / US-048)
    service.update("demo", {"documentos": {"sus": "presente"}})
    last_event = repo.events[-1]
    assert last_event["evento"] == "atendimento_atualizado"
    assert last_event["alteracao"]["campos"]["documentos"]["sus"] == {"antes": "ausente", "depois": "presente"}


def test_switching_kind_clears_old_regimen_before_transcription(service):
    service.create({"tipo": "tb", "situacao": "inicio", "esquema": "RHZE"})
    visit = service.update("demo", {"tipo": "iltb"})
    assert visit["esquema"] == ""
    assert visit["opcoes"]["esquemas"] == ["3HP", "6H", "9H", "4R"]
    assert visit["opcoes"]["tipos"] == ["tb", "iltb"]
    with pytest.raises(InputError, match="Esquema incompatível"):
        service.update("demo", {"esquema": "RHZE"})


def test_transcription_locks_kind_and_preserves_medication_order(service):
    service.create({"tipo": "tb", "situacao": "curso"})
    service.update("demo", {"etapa": "prescricao"})
    visit = service.update("demo", {"prescricao": {"medicamentos": [
        {"nome": "Rifampicina", "concentracao": "300 mg", "horario_prescrito": "08:00", "horario_planejado": "09:00"},
        {"nome": "Isoniazida", "concentracao": "100 mg"},
    ]}})
    assert [med["nome"] for med in visit["prescricao"]["medicamentos"]] == ["Rifampicina", "Isoniazida"]
    assert service.stage_context("demo", "dados")["opcoes"]["tipos"] == ["tb"]
    assert any("diverge" in text for text in visit["revisao"]["pendencias"])
    assert any("não comparável" in text for text in visit["revisao"]["limitacoes"])
    with pytest.raises(InputError, match="Mudança de percurso"):
        service.correct("demo", "dados", {"tipo": "iltb"}, visit["revisao_registro"])
    corrected = service.update("demo", {"prescricao": {"medicamentos": [
        {"nome": "Rifampicina", "concentracao": "300 mg", "horario_prescrito": "08:00", "horario_planejado": "08:00"},
    ]}})
    assert not any("diverge" in text for text in corrected["revisao"]["pendencias"])


@pytest.mark.parametrize("medication", [
    {"nome": "Rifapentina"}, {"nome": "Rifampicina", "concentracao": "999 mg"},
])
def test_known_medications_must_match_route_and_concentration(service, medication):
    service.create({"tipo": "tb", "situacao": "inicio"})
    service.update("demo", {"etapa": "prescricao"})
    with pytest.raises(InputError, match="incompatível"):
        service.update("demo", {"prescricao": {"medicamentos": [medication]}})


def test_complete_documentation_does_not_claim_clinical_validation():
    spec = tb_v1_spec()
    strategy = build_strategy(spec)
    record = normalize(
        {
            "tipo": "iltb",
            "situacao": "curso",
            "idade": 30,
            "peso": 70,
            "documentos": dict.fromkeys(spec.checklist_keys, "presente"),
            "prescricao": {
                "prescritor": "Prescritor de teste",
                "emissao": "01/01/2020",
                "vias": 2,
                "validade_profissional": "regular",
                "medicamentos": [
                    {
                        "nome": "Isoniazida",
                        "forma": "Comprimido",
                        "concentracao": "100 mg",
                        "dose": "transcrita",
                        "frequencia": "transcrita",
                        "duracao": "transcrita",
                        "horario_prescrito": "08:00",
                        "horario_planejado": "08:00",
                    }
                ],
            },
        },
        allowed_kinds=spec.percursos,
        checklist_keys=spec.checklist_keys,
    )
    result = strategy.review(record)
    assert result["pendencias"] == []
    assert len(result["limitacoes"]) == 2
    record["documentos"]["prescricao"] = "ausente"
    assert any("regular sem prescrição" in text for text in strategy.review(record)["pendencias"])
    record["prescricao"]["validade_profissional"] = "irregular"
    assert any("marcada irregular" in text for text in strategy.review(record)["pendencias"])


def test_normalize_rejects_invalid_root():
    with pytest.raises(InputError):
        normalize([], allowed_kinds=("tb",), checklist_keys=("foto",))


def test_opening_options_and_list_delegate_through_facade(service):
    opening = service.opening_options()
    assert opening["codigo"] == "tb-v1"
    assert opening["doenca"] == "tb"
    assert opening["esquemas"] == {"tb": ["RHZE", "RHZ", "RH"], "iltb": ["3HP", "6H", "9H", "4R"]}
    assert [e["codigo"] for e in opening["etapas"]] == ["dados", "documentos", "prescricao", "revisao"]
    assert opening["rotulos"]["tb"] == "TB ativa"
    assert opening["checklist"][0] == {"codigo": "foto", "rotulo": "Documento com foto"}
    assert roteiro_metadata(service.catalog, "tb-v1") == opening
    with pytest.raises(InputError, match="Roteiro vigente não encontrado"):
        service.opening_options("desconhecida")
    visit = service.create({"tipo": "tb", "situacao": "inicio"})
    assert service.list()[0]["id"] == visit["id"]


def _hanseniase_row():
    return {
        "id": "hanseniase-v1",
        "doenca_codigo": "hanseniase",
        "versao": 1,
        "motor": "declarativo-v1",
        "status": "publicado",
        "fonte_referencia": "PCDT Hanseníase MS",
        "definicao": {
            "etapas": [
                {
                    "codigo": "triagem",
                    "rotulo": "Triagem",
                    "descricao": "Selecione a classificação operacional.",
                    "campos": ["tipo", "situacao", "esquema"],
                    "permite_rag": False,
                },
                {
                    "codigo": "documentos",
                    "rotulo": "Documentos",
                    "descricao": "Verifique os documentos da unidade.",
                    "campos": ["documentos"],
                    "permite_rag": False,
                },
                {
                    "codigo": "revisao",
                    "rotulo": "Revisão",
                    "descricao": "Revise o atendimento.",
                    "campos": [],
                    "permite_rag": True,
                },
            ],
            "percursos": ["pb", "mb"],
            "rotulos_percursos": {"pb": "Paucibacilar", "mb": "Multibacilar"},
            "travar_percurso_apos_transcricao": True,
            "vias_minimas": 1,
            "limitacoes_padrao": ["Avaliação clínica depende de revisão profissional."],
            "checklist": [
                {"codigo": "foto", "rotulo": "Documento com foto"},
                {"codigo": "notificacao", "rotulo": "Ficha SINAN"},
            ],
            "esquemas": {"pb": ["PQT-U 6"], "mb": ["PQT-U 12"]},
            "formas": ["Cápsula", "Comprimido"],
            "medicamentos": {"pb": ["Rifampicina", "Dapsona"], "mb": ["Rifampicina", "Dapsona", "Clofazimina"]},
            "concentracoes": {"Rifampicina": ["300 mg"], "Dapsona": ["100 mg"], "Clofazimina": ["50 mg"]},
        },
    }


def test_declarative_disease_runs_without_hardcoded_tb():
    row = _hanseniase_row()
    spec_from_json = RoteiroSpec.from_record(row)
    spec_from_db = RoteiroSpec.from_record(
        {
            **row,
            "id": 2,
            "codigo": "hanseniase-v1",
            "definicao": {k: v for k, v in row["definicao"].items() if k != "etapas"},
        },
        etapas_rows=[
            {
                "codigo": "triagem",
                "rotulo": "Triagem",
                "descricao": "Selecione a classificação operacional.",
                "campos": ["tipo", "situacao", "esquema"],
                "permite_rag": False,
            },
            {
                "codigo": "documentos",
                "rotulo": "Documentos",
                "descricao": "Verifique os documentos da unidade.",
                "campos": ["documentos"],
                "permite_rag": False,
            },
            {
                "codigo": "revisao",
                "rotulo": "Revisão",
                "descricao": "Revise o atendimento.",
                "campos": [],
                "permite_rag": True,
            },
        ],
    )
    assert spec_from_db == spec_from_json
    catalog = MemoryRoteiroCatalog((tb_v1_spec(), spec_from_db))
    svc = Atendimento(MemoryRepository(), catalog)

    opening = svc.opening_options("hanseniase")
    assert opening["esquemas"] == {"pb": ["PQT-U 6"], "mb": ["PQT-U 12"]}
    assert opening["rotulos"]["pb"] == "Paucibacilar"
    with pytest.raises(InputError, match="Percurso de cuidado inválido"):
        svc.create({"doenca": "hanseniase", "tipo": "tb", "situacao": "inicio"})

    visit = svc.create({"doenca": "hanseniase", "tipo": "pb", "situacao": "inicio", "esquema": "PQT-U 6"})
    assert visit["roteiro"] == "hanseniase-v1"
    assert visit["etapa"] == "triagem"
    updated = svc.update(visit["id"], {"etapa": "documentos"})
    assert updated["etapa"] == "documentos"
    updated = svc.update(visit["id"], {"documentos": {"notificacao": "presente"}, "etapa": "revisao"})
    assert not any("Ficha SINAN" in item for item in updated["revisao"]["pendencias"])


def test_existing_visit_preserves_original_roteiro_version_after_new_publication():
    v1 = tb_v1_spec()
    v1_archived = replace(v1, status="arquivado")
    v2 = replace(v1, id="tb-v2", versao=2, status="publicado", esquemas={"tb": ("RHZE-v2",), "iltb": ("3HP",)})
    catalog = MemoryRoteiroCatalog((v1,))
    svc = Atendimento(MemoryRepository(), catalog)
    old_visit = svc.create({"tipo": "tb", "situacao": "inicio", "esquema": "RHZE"})

    svc.catalog = MemoryRoteiroCatalog((v1_archived, v2))
    new_visit = svc.create({"tipo": "tb", "situacao": "inicio", "esquema": "RHZE-v2"})
    assert new_visit["roteiro"] == "tb-v2"

    resumed_old = svc.update(old_visit["id"], {"idade": 42})
    assert resumed_old["roteiro"] == "tb-v1"
    assert resumed_old["opcoes"]["esquemas"] == ["RHZE", "RHZ", "RH"]


def test_cached_roteiro_catalog_caches_published_only():
    v1 = tb_v1_spec()
    draft = replace(v1, id="tb-v2-draft", versao=2, status="rascunho")
    calls = {"get": 0, "vigente": 0}

    class SpyCatalog(RoteiroCatalog):
        def __init__(self):
            self.inner = MemoryRoteiroCatalog((v1, draft))

        def get(self, roteiro_id: str) -> RoteiroSpec:
            calls["get"] += 1
            return self.inner.get(roteiro_id)

        def get_vigente(self, doenca_codigo: str | None = None) -> RoteiroSpec:
            calls["vigente"] += 1
            return self.inner.get_vigente(doenca_codigo)

    cached = CachedRoteiroCatalog(SpyCatalog())
    assert cached.get("tb-v1") == v1
    assert cached.get("tb-v1") == v1
    assert calls["get"] == 1

    assert cached.get("tb-v2-draft") == draft
    assert cached.get("tb-v2-draft") == draft
    assert calls["get"] == 3

    assert cached.get_vigente("tb") == v1
    assert cached.get_vigente(None) == v1
    assert calls["vigente"] == 2


def test_composite_rules_use_spec_reference_and_factory_validates_engine():
    class RegraAlertaFake(RegraClinica):
        def avaliar(self, record: dict) -> list[Achado]:
            return [Achado("CLIN-FAKE-01", "alerta", "Alerta simulado.", "Manual de Teste")]

    spec = tb_v1_spec()
    strategy = build_strategy(spec)
    record = normalize(
        {"tipo": "tb", "situacao": "inicio"},
        allowed_kinds=spec.percursos,
        checklist_keys=spec.checklist_keys,
    )
    achados = strategy.evaluate(record)
    assert all(isinstance(a, Achado) and a.regra_id for a in achados)
    assert any(a.fonte == spec.fonte_referencia for a in achados)
    assert not any("Requisitos" in a.fonte for a in achados)

    grupo = GrupoDeRegras((RegraAlertaFake(),))
    assert formatar_revisao(grupo.avaliar(record)) == {"pendencias": ["Alerta simulado."], "limitacoes": []}

    invalid_spec = replace(spec, motor="inexistente")
    with pytest.raises(ValueError, match="Motor de roteiro desconhecido"):
        build_strategy(invalid_spec)

    bad_step_record = {**record, "etapa": "inexistente", "transcrita": False}
    with pytest.raises(InputError, match="Etapa indisponível"):
        strategy.describe(bad_step_record)


def test_correction_recalculates_without_moving_stage_and_records_history(service):
    visit = service.create({"tipo": "tb", "situacao": "inicio"})
    visit = service.update(visit["id"], {"etapa": "documentos"})
    visit = service.update(visit["id"], {"documentos": {"sus": "ausente"}, "etapa": "prescricao"})
    version = visit["revisao_registro"]
    corrected = service.correct(visit["id"], "documentos", {"documentos": {"sus": "presente"}}, version)
    assert corrected["etapa"] == "prescricao"
    assert not any("Cartão do SUS:" in item for item in corrected["revisao"]["pendencias"])
    history = service.corrections(visit["id"])
    assert len(history) == 1
    assert history[0]["alteracao"]["campos"]["documentos"]["sus"] == {"antes": "ausente", "depois": "presente"}
    # Correção sem alteração real não gera evento duplicado
    same = service.correct(visit["id"], "documentos", {"documentos": {"sus": "presente"}}, version + 1)
    assert same["revisao_registro"] == version + 1
    assert len(service.corrections(visit["id"])) == 1

    with pytest.raises(ConflictError):
        service.correct(visit["id"], "documentos", {"documentos": {"sus": "ausente"}}, version)
    with pytest.raises(InputError, match="etapa anterior"):
        service.correct(visit["id"], "prescricao", {"prescricao": {"vias": 2}}, version + 1)
    with pytest.raises(InputError, match="preserva a etapa"):
        service.correct(visit["id"], "documentos", {"etapa": "documentos"}, version + 1)
    with pytest.raises(InputError):
        service.correct(visit["id"], "documentos", [], version + 1)


@pytest.mark.parametrize("kind", ["tb", "iltb"])
def test_tb_v2_diagnosis_rules_profiles_and_compatibility_alerts(kind):
    v1 = tb_v1_spec()
    spec = replace(v1, id="tb-v2", etapas=(
        v1.etapas[0], EtapaSpec("diagnostico", "Diagnóstico", ("diagnostico",)),
        v1.etapas[1], v1.etapas[2], EtapaSpec("concomitantes", "Concomitantes", ("concomitantes",)), v1.etapas[-1],
    ))
    svc = Atendimento(MemoryRepository(), MemoryRoteiroCatalog((spec,)))
    visit = svc.create({"tipo": kind, "situacao": "inicio", "esquema": "RHZE" if kind == "tb" else "3HP"})
    visit = svc.update(visit["id"], {"etapa": "diagnostico"})
    assert any("forma clínica" in p for p in visit["revisao"]["pendencias"]) == (kind == "tb")
    assert "diagnostico_meta" in visit["opcoes"]
    assert ("diagnostico" in visit["opcoes"]) == (kind == "tb")

    data = {
        "forma": "mista", "localizacoes": ["outra"], "outra_localizacao": "Abdominal",
        "gravidade": "grave", "sensibilidade": "aguardando", "fase": "intensiva",
    }
    if kind == "iltb":
        assert visit["opcoes"]["perfil_revisao"] == "preventivo"
        with pytest.raises(InputError, match="não se aplicam"):
            svc.update(visit["id"], {"diagnostico": data})
        return

    visit = svc.update(visit["id"], {"diagnostico": data, "etapa": "revisao"})
    assert visit["opcoes"]["perfil_revisao"] == "revisao_especifica"
    assert "diagnostico" not in visit["opcoes"]
    assert any("revisão específica" in p for p in visit["revisao"]["pendencias"])
    assert any("sem resultado" in p for p in visit["revisao"]["limitacoes"])
    # Todas as fontes clínicas vêm da referência do roteiro, nunca "Requisitos US-*"
    achados = build_strategy(spec).evaluate(visit)
    assert not any("Requisitos" in a.fonte for a in achados)

    # Resistência + esquema básico dispara alerta de incompatibilidade (US-006)
    resistant = svc.correct(
        visit["id"],
        "diagnostico",
        {"diagnostico": {"sensibilidade": "resistente"}},
        visit["revisao_registro"],
    )
    assert any("Esquema básico (RHZE)" in p for p in resistant["revisao"]["pendencias"])

    # Forma meningoencefálica + esquema básico dispara alerta de forma especial
    meningo = svc.correct(
        visit["id"],
        "diagnostico",
        {"diagnostico": {"sensibilidade": "sensivel", "localizacoes": ["meningoencefalica"], "outra_localizacao": ""}},
        resistant["revisao_registro"],
    )
    assert any("Forma especial informada" in p for p in meningo["revisao"]["pendencias"])

    # Extrapulmonar pleural não grave sensível volta ao perfil básico (correção do bug US-006!)
    changed = svc.correct(
        visit["id"],
        "diagnostico",
        {"diagnostico": {"forma": "extrapulmonar", "localizacoes": ["pleural"], "gravidade": "nao_grave", "sensibilidade": "sensivel"}},
        meningo["revisao_registro"],
    )
    assert changed["opcoes"]["perfil_revisao"] == "revisao_basica"
    assert not any("revisão específica" in p for p in changed["revisao"]["pendencias"])
    assert not any("sem resultado" in p for p in changed["revisao"]["limitacoes"])


def test_tb_diagnosis_profile_concluido_without_phase():
    record = {
        "tipo": "tb",
        "situacao": "concluido",
        "diagnostico": {"forma": "pulmonar", "gravidade": "nao_grave", "sensibilidade": "sensivel", "fase": ""},
    }
    assert tb_diagnosis_review_profile(record) == "revisao_basica"


@pytest.mark.parametrize("value", [
    {"faz": "manutencao"},
    {"forma": "inválida"},
    {"forma": "pulmonar", "localizacoes": ["pleural"]},
    {"forma": "mista", "localizacoes": ["inválida"]},
    {"forma": "mista", "localizacoes": ["pleural"], "outra_localizacao": "Abdominal"},
])
def test_invalid_diagnosis(value):
    with pytest.raises(InputError):
        normalize_tb_diagnosis(value, "tb")


def test_polymorphic_diagnosis_switching_route_cmed_port_and_abc_enforcement():
    # P0 (C1): router aceita diagnóstico de outra doença (sem campos hardcoded de TB)
    patch = Patch(diagnostico={"classificacao_operacional": "mb", "grau_incapacidade": 1, "lesoes": ["placa"]})
    assert patch.diagnostico["classificacao_operacional"] == "mb"

    hans = _hanseniase_row()
    hans["definicao"]["etapas"].insert(
        1,
        {
            "codigo": "diagnostico",
            "rotulo": "Diagnóstico",
            "descricao": "Registre a classificação operacional.",
            "campos": ["diagnostico"],
            "permite_rag": False,
        },
    )
    hans_spec = RoteiroSpec.from_record(hans)
    hans_svc = Atendimento(MemoryRepository(), MemoryRoteiroCatalog((hans_spec,)))
    h_visit = hans_svc.create({"doenca": "hanseniase", "tipo": "mb", "situacao": "inicio", "esquema": "PQT-U 12"})
    h_visit = hans_svc.update(h_visit["id"], {"etapa": "diagnostico"})
    h_visit = hans_svc.update(
        h_visit["id"],
        {"diagnostico": {"classificacao_operacional": "mb", "grau_incapacidade": 1, "lesoes": ["placa"]}},
    )
    assert h_visit["diagnostico"] == {"classificacao_operacional": "mb", "grau_incapacidade": 1, "lesoes": ["placa"]}
    with pytest.raises(InputError, match="diagnóstico inválidos"):
        hans_svc.update(h_visit["id"], {"diagnostico": {"nested": {"bad": 1}}})

    # P1 (C2): enriquecimento CMED ocorre na aplicação via porta CmedCatalog (paridade Memory/Postgres)
    v1 = tb_v1_spec()
    v2 = replace(
        v1,
        id="tb-v2",
        etapas=(
            v1.etapas[0],
            EtapaSpec("diagnostico", "Diagnóstico", ("diagnostico",)),
            v1.etapas[1],
            v1.etapas[2],
            EtapaSpec("concomitantes", "Concomitantes", ("concomitantes",)),
            v1.etapas[-1],
        ),
    )
    cmed = MemoryCmedCatalog(
        {
            "glifage xr": {
                "termo": "Glifage XR",
                "tipo_termo": "comercial",
                "principio_ativo": "metformina",
                "origem": "curado",
            }
        }
    )
    svc = Atendimento(MemoryRepository(), MemoryRoteiroCatalog((v2,)), cmed=cmed)
    visit = svc.create({"tipo": "tb", "situacao": "inicio", "esquema": "RHZE"})
    visit = svc.update(visit["id"], {"etapa": "diagnostico"})
    visit = svc.update(visit["id"], {"diagnostico": {"forma": "pulmonar", "gravidade": "nao_grave", "sensibilidade": "sensivel", "fase": "intensiva"}})
    # P1 (C4): trocar percurso TB -> ILTB enviando diagnostico: {} limpa sem mesclar dados antigos
    switched = svc.correct(visit["id"], "dados", {"tipo": "iltb"}, visit["revisao_registro"])
    assert switched["tipo"] == "iltb" and switched["diagnostico"] == {}
    visit = svc.update(switched["id"], {"etapa": "concomitantes"})
    assert set(visit["opcoes"]) == {"concomitantes"}
    visit = svc.update(
        visit["id"],
        {
            "concomitantes": {
                "estado": "em_uso",
                "itens": [
                    {"categoria": "medicamento", "entrada_original": "Glifage XR", "concentracao": "500 mg", "horarios": ["08:00"]},
                    {"categoria": "medicamento", "entrada_original": "Metformina", "concentracao": "500 mg", "horarios": ["20:00"]},
                ],
            }
        },
    )
    assert visit["concomitantes"]["itens"][0]["catalogo"]["principio_ativo"] == "metformina"
    assert any("possível repetição de metformina" in p for p in visit["revisao"]["pendencias"])

    # P2 (ABC): porta incompleta falha imediatamente na instanciação
    class IncompleteCatalog(RoteiroCatalog):
        def get(self, roteiro_id: str) -> RoteiroSpec:
            raise NotImplementedError

    with pytest.raises(TypeError, match="abstract"):
        IncompleteCatalog()
