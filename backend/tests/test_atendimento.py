from copy import deepcopy
from datetime import date, timedelta

import pytest

from backend.application import Atendimento
from backend.domain import InputError, normalize, review


class MemoryRepository:
    """Test adapter: rejected changes must not modify the saved record."""

    def __init__(self):
        self.records = {}

    def create(self, record, request_id=None):
        record = {**deepcopy(record), "id": "demo"}
        self.records["demo"] = record
        return deepcopy(record)

    def get(self, key):
        return deepcopy(self.records[key])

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
                        "prescricao": {"prescritor": "Profissional fictício", "emissao": "2020-01-01", "vias": 2,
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
