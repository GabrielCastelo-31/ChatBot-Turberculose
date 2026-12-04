"""Validação e interpretação local da posologia e aprazamento de concomitantes (CMED §6)."""
from __future__ import annotations
import re
from .domain import InputError, text_value
from .medicine_names import search_key

EMPTY_CONCOMITANTS = {"estado": "nao_informado", "itens": []}

CONCOMITANT_OPTIONS = {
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

# Taxonomia oficial CMED §6.2–§6.3: INTERVALO_FIXO | ROTINA_REFEICAO | CICLICO_SEMANAL | SOB_DEMANDA | CUSTOM_TEXT
FREQUENCIES: dict[str, tuple[str | None, float | None, tuple[str, ...]]] = {
    "1X_DIA": ("INTERVALO_FIXO", 1.0, ("08:00",)),
    "1X_JEJUM": ("ROTINA_REFEICAO", 1.0, ("JEJUM",)),
    "1X_DEITAR": ("ROTINA_REFEICAO", 1.0, ("AO_DEITAR",)),
    "12_12H": ("INTERVALO_FIXO", 2.0, ("08:00", "20:00")),
    "2X_REFEICAO": ("ROTINA_REFEICAO", 2.0, ("CAFE_MANHA", "JANTAR")),
    "8_8H": ("INTERVALO_FIXO", 3.0, ("06:00", "14:00", "22:00")),
    "3X_REFEICAO": ("ROTINA_REFEICAO", 3.0, ("CAFE_MANHA", "ALMOCO", "JANTAR")),
    "6_6H": ("INTERVALO_FIXO", 4.0, ("06:00", "12:00", "18:00", "00:00")),
    "SOS": ("SOB_DEMANDA", None, ()),
    "NAO_INFORMADA": (None, None, ()),
}

INPUT_KEYS = (
    "categoria",
    "entrada_original",
    "apresentacao_id",
    "concentracao",
    "quantidade_por_tomada",
    "unidade_tomada",
    "horarios",
    "frequencia",
    "texto_frequencia",
    "confirmada",
)

TIME_RE = re.compile(r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")
EXPLICIT_TIME_TOKEN_RE = re.compile(
    r"(?:^|\b)(?:[àa]s?\s+)?([01]?[0-9]|2[0-3])(?:(?::|h)([0-5][0-9])|h)(?=\b|$)",
    re.IGNORECASE,
)


def _extract_explicit_times(text: str) -> list[str]:
    cleaned = text.strip()
    matches = list(EXPLICIT_TIME_TOKEN_RE.finditer(cleaned))
    if not matches:
        return []
    remainder = EXPLICIT_TIME_TOKEN_RE.sub(" ", cleaned)
    remainder = re.sub(r"\b(?:e|as|às|a|horarios|horários|todos|os|dias|diariamente)\b", " ", remainder, flags=re.IGNORECASE)
    remainder = re.sub(r"[,;/\-–—.\s]+", "", remainder)
    if remainder:
        return []
    times: list[str] = []
    for match in matches:
        hour = int(match.group(1))
        minute = int(match.group(2) or "0")
        formatted = f"{hour:02d}:{minute:02d}"
        if formatted not in times:
            times.append(formatted)
    return times


def _is_equidistant(times: list[str]) -> bool:
    if len(times) <= 1:
        return True
    minutes = sorted(int(t[:2]) * 60 + int(t[3:]) for t in times)
    gaps = [(minutes[(i + 1) % len(minutes)] - minutes[i]) % 1440 for i in range(len(minutes))]
    return len(set(gaps)) == 1


def interpret(text: str) -> tuple[str, float | None, list[str], bool]:
    """Interpreta formas inequívocas dentro da taxonomia CMED §6.2; preserva ambíguas para confirmação."""
    value = text.casefold().strip()
    if explicit := _extract_explicit_times(value):
        kind = "INTERVALO_FIXO" if _is_equidistant(explicit) else "ROTINA_REFEICAO"
        return kind, float(len(explicit)), explicit, False

    every = re.fullmatch(r"a cada\s+(4|6|8|12|24)\s*(?:h|horas?)", value)
    interval = re.fullmatch(r"(4|6|8|12|24)\s*/\s*\1\s*h?", value)
    if match := every or interval:
        return "INTERVALO_FIXO", float(24 // int(match[1])), [], False

    normalized = search_key(text)
    if normalized in {"sos", "se necessario", "conforme necessidade", "sob demanda"}:
        return "SOB_DEMANDA", None, [], False
    if normalized in {"em jejum", "jejum", "ao acordar", "1x em jejum", "1x dia em jejum"}:
        return "ROTINA_REFEICAO", 1.0, [], False
    if normalized in {"ao deitar", "antes de dormir", "a noite ao deitar", "1x ao deitar"}:
        return "ROTINA_REFEICAO", 1.0, [], False
    if normalized in {"dias alternados", "dia sim dia nao", "a cada 48h", "48 48h"}:
        return "CICLICO_SEMANAL", 0.5, [], False
    if normalized in {"1x por semana", "1x semana", "uma vez por semana", "semanal"}:
        return "CICLICO_SEMANAL", round(1 / 7, 4), [], False
    if weekly := re.fullmatch(r"([1-6])\s*(?:x|vezes?)\s*(?:/|por\s+)?\s*semana", value):
        return "CICLICO_SEMANAL", round(int(weekly[1]) / 7, 4), [], False
    if daily := re.fullmatch(r"([1-9]|1[0-9]|2[0-4])\s*(?:x|vezes?)\s*(?:/|por\s+|ao\s+)\s*dia", value):
        return "ROTINA_REFEICAO", float(int(daily[1])), [], False

    return "CUSTOM_TEXT", None, [], True


def normalize_concomitants(value) -> dict:
    if not isinstance(value, dict) or set(value) - {"estado", "itens"}:
        raise InputError("Registro de concomitantes inválido.")
    state = value.get("estado", "nao_informado")
    items = value.get("itens", [])
    if state not in ("nao_informado", "nao_usa", "em_uso") or not isinstance(items, list) or len(items) > 40:
        raise InputError("Informe a situação e até 40 itens concomitantes.")
    if items and state != "em_uso":
        raise InputError("Marque uso concomitante para registrar itens.")

    normalized = []
    for i, item in enumerate(items, 1):
        if not isinstance(item, dict) or set(item) - set(INPUT_KEYS):
            raise InputError(f"Concomitante {i}: estrutura inválida.")
        category = item.get("categoria")
        if category not in ("medicamento", "alimento", "produto_saude"):
            raise InputError(f"Concomitante {i}: selecione a categoria.")
        raw = item.get("entrada_original", "")
        if not text_value(raw, f"Concomitante {i}: nome", 200):
            raise InputError(f"Concomitante {i}: informe o nome.")
        selected = item.get("apresentacao_id")
        if selected is not None and (type(selected) is not int or not 0 < selected < 2**63 or category != "medicamento"):
            raise InputError(f"Concomitante {i}: apresentação inválida.")
        concentration = text_value(item.get("concentracao", ""), f"Concomitante {i}: concentração")
        qty = text_value(item.get("quantidade_por_tomada", ""), f"Concomitante {i}: quantidade por tomada", 40)
        unit = text_value(item.get("unidade_tomada", ""), f"Concomitante {i}: unidade da tomada", 40)
        times = item.get("horarios", [])
        if not isinstance(times, list) or len(times) > 24 or any(
            not isinstance(t, str) or not TIME_RE.fullmatch(t) for t in times
        ):
            raise InputError(f"Concomitante {i}: informe horários no formato 24h (HH:MM).")

        code = item.get("frequencia", "NAO_INFORMADA")
        original_frequency = item.get("texto_frequencia", "")
        confirmed = item.get("confirmada", False)
        if type(confirmed) is not bool or not isinstance(code, str):
            raise InputError(f"Concomitante {i}: frequência inválida.")

        suggested_times: list[str] = []
        anchors: list[str] = []
        if code == "CUSTOM_TEXT":
            text = text_value(original_frequency, f"Concomitante {i}: frequência livre", 240)
            if not text:
                raise InputError(f"Concomitante {i}: informe a frequência relatada.")
            kind, daily, suggested_times, needs_confirmation = interpret(text)
            if needs_confirmation and not confirmed:
                raise InputError(f"Concomitante {i}: confira e confirme o texto de frequência.")
        elif code in FREQUENCIES:
            kind, daily, preset_anchors = FREQUENCIES[code]
            anchors = list(preset_anchors)
            original_frequency, confirmed = "", False
        else:
            raise InputError(f"Concomitante {i}: selecione uma frequência válida.")

        normalized.append(
            dict(
                categoria=category,
                entrada_original=raw,
                apresentacao_id=selected,
                concentracao=concentration,
                quantidade_por_tomada=qty,
                unidade_tomada=unit,
                horarios=list(dict.fromkeys(times)),
                horarios_sugeridos=suggested_times,
                ancoras_agenda=anchors,
                frequencia=code,
                texto_frequencia=original_frequency,
                confirmada=confirmed,
                tipo_aprazamento=kind,
                tomadas_por_dia=daily,
                catalogo=None,
            )
        )
    return {"estado": state, "itens": normalized}
