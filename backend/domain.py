import re
from datetime import date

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


def normalize(record):
    if not isinstance(record, dict) or set(record) - FIELD_KEYS:
        raise InputError("Campos do atendimento inválidos.")
    if record.get("tipo") not in ("tb", "iltb"):
        raise InputError("Selecione TB ativa ou ILTB.")
    if record.get("situacao") not in ("inicio", "curso", "concluido"):
        raise InputError("Selecione a situação do tratamento.")
    documents = record.get("documentos", {})
    if not isinstance(documents, dict) or set(documents) - set(DOC_KEYS):
        raise InputError("Checklist documental inválido.")
    documents = {key: documents.get(key, "nao_informado") for key in DOC_KEYS}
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
    pending = []
    limitations = [
        "Esquema, dose, interações e segurança clínica não foram avaliados neste protótipo.",
        "Prazo de validade da receita depende das diretrizes aplicáveis e da revisão profissional.",
    ]
    if record["idade"] is None or record["peso"] is None:
        limitations.append("Dose não avaliável: idade ou peso ausente.")
    for key, label in (("foto", "Documento com foto"), ("sus", "Cartão do SUS"), ("prescricao", "Prescrição")):
        if record["documentos"][key] != "presente":
            pending.append(f"{label}: {record['documentos'][key].replace('_', ' ')}.")
    p = record["prescricao"]
    for key, label in (("prescritor", "Prescritor"), ("emissao", "Data de emissão")):
        if not p[key]:
            pending.append(f"Prescrição: {label.lower()} não informado.")
    if p["vias"] is None or p["vias"] < 2:
        pending.append("Prescrição: duas vias não confirmadas.")
    if not p["medicamentos"]:
        pending.append("Prescrição: nenhum medicamento registrado.")
    for i, med in enumerate(p["medicamentos"], 1):
        for key, label in (("nome", "nome"), ("forma", "forma"), ("concentracao", "concentração"), ("dose", "dose"), ("frequencia", "frequência"), ("duracao", "duração")):
            if not med[key]:
                pending.append(f"Medicamento {i}: {label} não informado.")
        if med["horario_prescrito"] and med["horario_planejado"] and med["horario_prescrito"] != med["horario_planejado"]:
            pending.append(f"Medicamento {i}: horário planejado diverge do prescrito; revisar aprazamento.")
        elif not med["horario_prescrito"] or not med["horario_planejado"]:
            limitations.append(f"Medicamento {i}: aprazamento não comparável sem os dois horários.")
    if p["validade_profissional"] == "pendente":
        pending.append("Validade da prescrição: revisão profissional pendente.")
    elif p["validade_profissional"] == "irregular":
        pending.append("Validade da prescrição: marcada irregular pelo profissional.")
    elif record["documentos"]["prescricao"] != "presente":
        pending.append("Validade marcada regular sem prescrição presente; confirmar a conferência documental.")
    return {"pendencias": pending, "limitacoes": limitations}


