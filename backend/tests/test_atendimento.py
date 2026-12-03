from copy import deepcopy
from dataclasses import replace
from datetime import date, timedelta
import pytest
from backend.application import Atendimento, CachedRoteiroCatalog, MemoryRoteiroCatalog
from backend.domain import InputError, normalize, review
from backend.rules import Achado, GrupoDeRegras, formatar_revisao
from backend.strategy import RoteiroSpec, build_strategy, default_tb_v1_spec


class MemoryRepository:
    """Test adapter: rejected changes must not modify the saved record."""

    def __init__(self):
        self.records = {}

    def create(self, record, request_id=None):
        key = request_id or f"demo-{len(self.records) + 1}" if self.records else "demo"
        record = {**deepcopy(record), "id": key}
        self.records[key] = record
        return deepcopy(record)

    def get(self, key):
        return deepcopy(self.records[key])

    def list(self):
        return [{"id": k, "tipo": r["tipo"], "situacao": r["situacao"]} for k, r in self.records.items()]

    def change(self, key, apply, request_id=None):
        record = apply(self.get(key))
        self.records[key] = deepcopy(record)
        return record


@pytest.fixture
def service():
    return Atendimento(MemoryRepository())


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
    {"prescricao": {"emissao": "2026-02-30"}},
    {"prescricao": {"emissao": (date.today() + timedelta(days=1)).isoformat()}},
    {"prescricao": {"emissao": "20200101"}},
    {"prescricao": {"validade_profissional": "aprovado"}},
    {"tipo": "outro"}, {"situacao": "curado"}, {"desconhecido": 1},
])
def test_invalid_input_preserves_saved_record(service, change):
    visit = service.create({"tipo": "tb", "situacao": "inicio"})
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


def test_cannot_skip_steps_or_send_fields_from_another_step(service):
    service.create({"tipo": "tb", "situacao": "inicio"})
    with pytest.raises(InputError, match="Transição"):
        service.update("demo", {"etapa": "revisao"})
    with pytest.raises(InputError, match="Campos indisponíveis"):
        service.update("demo", {"etapa": "documentos", "prescricao": {"vias": 2}})


def test_partial_checklist_preserves_other_documents_and_removes_stale_pending(service):
    service.create({"tipo": "tb", "situacao": "inicio"})
    service.update("demo", {"documentos": {"foto": "presente"}})
    visit = service.update("demo", {"documentos": {"sus": "ausente"}})
    assert visit["documentos"] == {"foto": "presente", "sus": "ausente", "prescricao": "nao_informado"}
    assert not any("Documento com foto:" in item for item in visit["revisao"]["pendencias"])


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
    visit = service.update("demo", {"prescricao": {"medicamentos": [
        {"nome": "Rifampicina", "concentracao": "300 mg", "horario_prescrito": "08:00", "horario_planejado": "09:00"},
        {"nome": "Isoniazida", "concentracao": "100 mg"},
    ]}})
    assert [med["nome"] for med in visit["prescricao"]["medicamentos"]] == ["Rifampicina", "Isoniazida"]
    assert visit["opcoes"]["tipos"] == ["tb"]
    assert any("diverge" in text for text in visit["revisao"]["pendencias"])
    assert any("não comparável" in text for text in visit["revisao"]["limitacoes"])
    with pytest.raises(InputError, match="Mudança de percurso"):
        service.update("demo", {"tipo": "iltb"})
    corrected = service.update("demo", {"prescricao": {"medicamentos": [
        {"nome": "Rifampicina", "concentracao": "300 mg", "horario_prescrito": "08:00", "horario_planejado": "08:00"},
    ]}})
    assert not any("diverge" in text for text in corrected["revisao"]["pendencias"])


@pytest.mark.parametrize("medication", [
    {"nome": "Rifapentina"}, {"nome": "Rifampicina", "concentracao": "999 mg"},
])
def test_known_medications_must_match_route_and_concentration(service, medication):
    service.create({"tipo": "tb", "situacao": "inicio"})
    with pytest.raises(InputError, match="incompatível"):
        service.update("demo", {"prescricao": {"medicamentos": [medication]}})


def test_complete_documentation_does_not_claim_clinical_validation():
    record = normalize({"tipo": "iltb", "situacao": "curso", "idade": 30, "peso": 70,
                        "documentos": dict.fromkeys(["foto", "sus", "prescricao"], "presente"),
                        "prescricao": {"prescritor": "Prescritor de teste", "emissao": "2020-01-01", "vias": 2,
                                       "validade_profissional": "regular", "medicamentos": [{
                                           "nome": "Isoniazida", "forma": "Comprimido", "concentracao": "100 mg",
                                           "dose": "transcrita", "frequencia": "transcrita", "duracao": "transcrita",
                                           "horario_prescrito": "08:00", "horario_planejado": "08:00"}]}})
    result = review(record)
    assert result["pendencias"] == []
    assert len(result["limitacoes"]) == 2
    record["documentos"]["prescricao"] = "ausente"
    assert any("regular sem prescrição" in text for text in review(record)["pendencias"])
    record["prescricao"]["validade_profissional"] = "irregular"
    assert any("marcada irregular" in text for text in review(record)["pendencias"])


def test_normalize_rejects_invalid_root():
    with pytest.raises(InputError):
        normalize([])


def test_opening_options_and_list_delegate_through_facade(service):
    assert service.opening_options() == {"esquemas": {"tb": ["RHZE", "RHZ", "RH"], "iltb": ["3HP", "6H", "9H", "4R"]}}
    with pytest.raises(InputError, match="Roteiro vigente não encontrado"):
        service.opening_options("desconhecida")
    visit = service.create({"tipo": "tb", "situacao": "inicio"})
    assert service.list() == [{"id": visit["id"], "tipo": "tb", "situacao": "inicio"}]


def _hanseniase_row():
    return {
        "id": "hanseniase-v1",
        "doenca_codigo": "hanseniase",
        "versao": 1,
        "motor": "declarativo-v1",
        "status": "publicado",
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
            "travar_percurso_apos_transcricao": True,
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
        {**row, "id": 2, "codigo": "hanseniase-v1"},
        etapas_rows=[
            {"codigo": "triagem", "rotulo": "Triagem", "descricao": "Selecione a classificação operacional.", "permite_rag": False},
            {"codigo": "documentos", "rotulo": "Documentos", "descricao": "Verifique os documentos da unidade.", "permite_rag": False},
            {"codigo": "revisao", "rotulo": "Revisão", "descricao": "Revise o atendimento.", "permite_rag": True},
        ],
    )
    assert spec_from_db == spec_from_json
    assert spec_from_db.etapas[0].descricao == "Selecione a classificação operacional."
    catalog = MemoryRoteiroCatalog((default_tb_v1_spec(), spec_from_db))
    svc = Atendimento(MemoryRepository(), catalog)

    assert svc.opening_options("hanseniase") == {"esquemas": {"pb": ["PQT-U 6"], "mb": ["PQT-U 12"]}}
    with pytest.raises(InputError, match="Percurso de cuidado inválido"):
        svc.create({"doenca": "hanseniase", "tipo": "tb", "situacao": "inicio"})

    visit = svc.create({"doenca": "hanseniase", "tipo": "pb", "situacao": "inicio", "esquema": "PQT-U 6"})
    assert visit["roteiro"] == "hanseniase-v1"
    assert visit["etapa"] == "triagem"
    assert visit["documentos"] == {"foto": "nao_informado", "notificacao": "nao_informado"}
    assert any("Ficha SINAN: nao informado." in item for item in visit["revisao"]["pendencias"])
    updated = svc.update(visit["id"], {"etapa": "documentos"})
    assert updated["etapa"] == "documentos"
    updated = svc.update(visit["id"], {"documentos": {"notificacao": "presente"}, "etapa": "revisao"})
    assert not any("Ficha SINAN" in item for item in updated["revisao"]["pendencias"])


def test_existing_visit_preserves_original_roteiro_version_after_new_publication():
    v1 = default_tb_v1_spec()
    v1_archived = replace(v1, status="arquivado")
    v2 = replace(v1, id="tb-v2", versao=2, status="publicado", esquemas={"tb": ("RHZE-v2",), "iltb": ("3HP",)})
    catalog = MemoryRoteiroCatalog((v1,))
    svc = Atendimento(MemoryRepository(), catalog)
    old_visit = svc.create({"tipo": "tb", "situacao": "inicio", "esquema": "RHZE"})

    # Publica tb-v2 e arquiva tb-v1 no catálogo
    svc.catalog = MemoryRoteiroCatalog((v1_archived, v2))
    new_visit = svc.create({"tipo": "tb", "situacao": "inicio", "esquema": "RHZE-v2"})
    assert new_visit["roteiro"] == "tb-v2"

    resumed_old = svc.update(old_visit["id"], {"idade": 42})
    assert resumed_old["roteiro"] == "tb-v1"
    assert resumed_old["opcoes"]["esquemas"] == ["RHZE", "RHZ", "RH"]


def test_cached_roteiro_catalog_caches_published_only():
    v1 = default_tb_v1_spec()
    draft = replace(v1, id="tb-v2-draft", versao=2, status="rascunho")
    calls = {"get": 0, "vigente": 0}

    class SpyCatalog:
        def __init__(self):
            self.inner = MemoryRoteiroCatalog((v1, draft))

        def get(self, roteiro_id: str) -> RoteiroSpec:
            calls["get"] += 1
            return self.inner.get(roteiro_id)

        def get_vigente(self, doenca_codigo: str) -> RoteiroSpec:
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
    assert cached.get_vigente("tb") == v1
    assert calls["vigente"] == 2


def test_composite_rules_emit_structured_achados_and_factory_validates_engine():
    class RegraAlertaFake:
        def avaliar(self, record: dict) -> list[Achado]:
            return [Achado("CLIN-FAKE-01", "alerta", "Alerta simulado.", "Manual de Teste")]

    strategy = build_strategy(default_tb_v1_spec())
    record = normalize({"tipo": "tb", "situacao": "inicio"})
    achados = strategy.evaluate(record)
    assert all(isinstance(a, Achado) and a.regra_id and a.fonte for a in achados)

    grupo = GrupoDeRegras((RegraAlertaFake(),))
    assert formatar_revisao(grupo.avaliar(record)) == {"pendencias": ["Alerta simulado."], "limitacoes": []}

    invalid_spec = replace(default_tb_v1_spec(), motor="inexistente")
    with pytest.raises(ValueError, match="Motor de roteiro desconhecido"):
        build_strategy(invalid_spec)

    bad_step_record = {**record, "etapa": "inexistente", "transcrita": False}
    with pytest.raises(InputError, match="Etapa indisponível"):
        strategy.describe(bad_step_record)
