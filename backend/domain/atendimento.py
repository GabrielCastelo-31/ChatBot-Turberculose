"""Validações genéricas de domínio, estruturas base e cálculo de diff auditável."""
import re
from datetime import date, datetime

DOC_STATES = {"presente", "ausente", "incompleto", "nao_informado"}
MED_KEYS = (
    "nome", "forma", "concentracao", "dose", "frequencia", "duracao",
    "horario_prescrito", "horario_planejado",
)
PRESCRIPTION_KEYS = {"prescritor", "emissao", "vias", "medicamentos", "validade_profissional"}
FIELD_KEYS = {"tipo", "situacao", "idade", "peso", "documentos", "prescricao"}
AUDITED_FIELDS = (
    "tipo", "situacao", "esquema", "idade", "peso",
    "documentos", "prescricao", "diagnostico", "concomitantes",
)


class InputError(ValueError):
    pass


class ConflictError(ValueError):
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


def parse_br_date(value: str) -> date:
    if not re.fullmatch(r"\d{2}/\d{2}/\d{4}", value):
        raise InputError("Emissão: informe data válida no formato dd/mm/aaaa.")
    try:
        parsed = datetime.strptime(value, "%d/%m/%Y").date()
    except ValueError:
        raise InputError("Emissão: informe data válida no formato dd/mm/aaaa.") from None
    if parsed.strftime("%d/%m/%Y") != value or parsed > date.today():
        raise InputError("Emissão: data futura ou inválida.")
    return parsed


def format_br_date(value: date) -> str:
    return value.strftime("%d/%m/%Y")


def normalize_medication(value, index):
    if not isinstance(value, dict) or set(value) - set(MED_KEYS):
        raise InputError(f"Medicamento {index}: estrutura inválida.")
    result = {key: text_value(value.get(key, ""), f"Medicamento {index}, {key}") for key in MED_KEYS}
    for key in ("horario_prescrito", "horario_planejado"):
        if result[key] and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", result[key]):
            raise InputError(f"Medicamento {index}: {key} deve usar formato 24h (HH:MM).")
    return result


def empty_prescription():
    return {
        "prescritor": "",
        "emissao": "",
        "vias": None,
        "medicamentos": [],
        "validade_profissional": "pendente",
    }


def normalize(record, *, allowed_kinds, checklist_keys):
    if not isinstance(record, dict) or set(record) - FIELD_KEYS:
        raise InputError("Campos do atendimento inválidos.")
    if record.get("tipo") not in allowed_kinds:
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
    issued = text_value(prescription.get("emissao", ""), "Emissão", 10)
    if issued:
        parse_br_date(issued)
    copies = optional_number(prescription.get("vias"), "Vias", 0, 3, integer=True)
    validity = prescription.get("validade_profissional", "pendente")
    if validity not in ("pendente", "regular", "irregular"):
        raise InputError("Situação de validade inválida.")
    return {
        "tipo": record["tipo"],
        "situacao": record["situacao"],
        "idade": optional_number(record.get("idade"), "Idade", 0, 120, integer=True),
        "peso": optional_number(record.get("peso"), "Peso em kg", 0.5, 500),
        "documentos": documents,
        "prescricao": {
            "prescritor": text_value(prescription.get("prescritor", ""), "Prescritor"),
            "emissao": issued,
            "vias": copies,
            "medicamentos": [normalize_medication(m, i + 1) for i, m in enumerate(meds)],
            "validade_profissional": validity,
        },
    }


def compute_field_diff(before: dict, after: dict, fields: tuple[str, ...] = AUDITED_FIELDS) -> dict:
    """Calcula diferenças estruturadas antes/depois para trilha de auditoria (US-004/US-048)."""
    result = {}
    for key in fields:
        old = before.get(key)
        new = after.get(key)
        if old == new:
            continue
        if isinstance(old, dict) and isinstance(new, dict):
            sub = {
                field: {"antes": old.get(field), "depois": new.get(field)}
                for field in sorted(old.keys() | new.keys())
                if old.get(field) != new.get(field)
            }
            if sub:
                result[key] = sub
        else:
            result[key] = {"antes": old, "depois": new}
    return result
