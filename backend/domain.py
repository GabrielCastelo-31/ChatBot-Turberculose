import re
from datetime import date
from .rules import formatar_revisao, montar_revisao_padrao

DOC_KEYS = ("foto", "sus", "prescricao")
DOC_STATES = {"presente", "ausente", "incompleto", "nao_informado"}
MED_KEYS = (
    "nome", "forma", "concentracao", "dose", "frequencia", "duracao",
    "horario_prescrito", "horario_planejado",
)
PRESCRIPTION_KEYS = {"prescritor", "emissao", "vias", "medicamentos", "validade_profissional"}
FIELD_KEYS = {"tipo", "situacao", "idade", "peso", "documentos", "prescricao"}


class InputError(ValueError):
    pass


def text_value(value, label, limit=120):
    if not isinstance(value, str) or len(value) > limit:
        raise InputError(f"{label}: informe texto de até {limit} caracteres.")
    if "\x00" in value or re.search(r"[\ud800-\udfff]", value):
        raise InputError(f"{label}: texto inválido.")
    return value.strip()


def optional_number(value, label, low, high, integer=False):
    if value in (None, ""):
        return None
    if isinstance(value, bool):
        raise InputError(f"{label}: valor inválido.")
    try:
        number = int(value) if integer else float(value)
    except (ValueError, TypeError, OverflowError):
        raise InputError(f"{label}: valor inválido.") from None
    if integer and (str(value).strip() != str(number)):
        raise InputError(f"{label}: informe anos completos.")
    if not low <= number <= high:
        raise InputError(f"{label}: fora do intervalo aceito ({low} a {high}).")
    return number


def normalize_medication(value, index):
    if not isinstance(value, dict) or set(value) - set(MED_KEYS):
        raise InputError(f"Medicamento {index}: estrutura inválida.")
    result = {key: text_value(value.get(key, ""), f"Medicamento {index}, {key}") for key in MED_KEYS}
    for key in ("horario_prescrito", "horario_planejado"):
        if result[key] and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", result[key]):
            raise InputError(f"Medicamento {index}: {key} deve usar HH:MM.")
    return result


def empty_prescription():
    return {
        "prescritor": "",
        "emissao": "",
        "vias": None,
        "medicamentos": [],
        "validade_profissional": "pendente",
    }


def normalize(record, *, allowed_kinds=("tb", "iltb"), checklist_keys=DOC_KEYS):
    if not isinstance(record, dict) or set(record) - FIELD_KEYS:
        raise InputError("Campos do atendimento inválidos.")
    if record.get("tipo") not in allowed_kinds:
        if tuple(allowed_kinds) == ("tb", "iltb"):
            raise InputError("Selecione TB ativa ou ILTB.")
        raise InputError("Percurso de cuidado inválido.")
    if record.get("situacao") not in ("inicio", "curso", "concluido"):
        raise InputError("Selecione a situação do tratamento.")
    documents = record.get("documentos", {})
    if not isinstance(documents, dict) or set(documents) - set(checklist_keys):
        raise InputError("Checklist documental inválido.")
    documents = {key: documents.get(key, "nao_informado") for key in checklist_keys}
    if any(not isinstance(value, str) or value not in DOC_STATES for value in documents.values()):
        raise InputError("Estado documental inválido.")
    prescription = record.get("prescricao", {})
    if not isinstance(prescription, dict) or set(prescription) - PRESCRIPTION_KEYS:
        raise InputError("Prescrição inválida.")
    meds = prescription.get("medicamentos", [])
    if not isinstance(meds, list) or len(meds) > 20:
        raise InputError("Informe até 20 medicamentos.")
    issued = prescription.get("emissao", "")
    issued = text_value(issued, "Emissão", 10)
    if issued:
        try:
            issued_date = date.fromisoformat(issued)
        except ValueError:
            raise InputError("Emissão: informe data válida no formato AAAA-MM-DD.") from None
        if issued_date.isoformat() != issued or issued_date > date.today():
            raise InputError("Emissão: data futura ou inválida.")
    copies = optional_number(prescription.get("vias"), "Vias", 0, 3, integer=True)
    validity = prescription.get("validade_profissional", "pendente")
    if validity not in ("pendente", "regular", "irregular"):
        raise InputError("Situação de validade inválida.")
    return {
        "tipo": record["tipo"], "situacao": record["situacao"],
        "idade": optional_number(record.get("idade"), "Idade", 0, 120, integer=True),
        "peso": optional_number(record.get("peso"), "Peso em kg", 0.5, 500),
        "documentos": documents,
        "prescricao": {
            "prescritor": text_value(prescription.get("prescritor", ""), "Prescritor"),
            "emissao": issued, "vias": copies,
            "medicamentos": [normalize_medication(m, i + 1) for i, m in enumerate(meds)],
            "validade_profissional": validity,
        },
    }


def review(record):
    return formatar_revisao(montar_revisao_padrao().avaliar(record))


