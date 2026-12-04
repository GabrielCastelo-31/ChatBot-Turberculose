"""Chaves textuais e normalização de radicais ativos (DCB) para busca e revisão."""
import re
from unicodedata import normalize

INORGANIC_STEMS = frozenset({
    "acetato",
    "aluminio",
    "bicarbonato",
    "calcio",
    "carbonato",
    "citrato",
    "cloreto",
    "ferro",
    "fosfato",
    "gluconato",
    "hidroxido",
    "litio",
    "magnesio",
    "nitrato",
    "potassio",
    "prata",
    "sodio",
    "sulfato",
    "zinco",
})

SALT_PREFIX_RE = re.compile(
    r"^(?:\d+\s+)?(?:"
    r"acetato|benzoato|besilato|bromidrato|brometo|citrato|cloridrato|dipropionato|"
    r"estearato|estolato|etilsuccinato|fosfato(?:\s+dissodico|\s+sodico)?|fumarato|"
    r"furoato|gluconato|hemifumarato|hemitartarato|lactato|maleato|mesilato|nitrato|"
    r"oxalato|palmitato|pamoato|propionato|succinato|sulfato|tartarato|tosilato|valerato"
    r")\s+de\s+"
)

SALT_SUFFIX_RE = re.compile(
    r"\s+(?:"
    r"monoidratad[oa]|di\s*hidratad[oa]|tri\s*hidratad[oa]|hemi\s*hidratad[oa]|"
    r"hemidratad[oa]|sesqui\s*hidratad[oa]|hidratad[oa]|anidr[oa]|"
    r"dissodic[oa]|sodic[oa]|potassic[oa]|calcic[oa]|magnesic[oa]|micronizad[oa]|"
    r"dietilamonio|resinato|desoproxila|alafenamida|base|"
    r"de\s+sodio|de\s+potassio|de\s+calcio"
    r")$"
)

# Aplicada apenas a chaves de ``search_key`` (tokens alfanuméricos separados por um único espaço);
# espaços literais evitam quantificadores sobrepostos e backtracking super-linear.
DOSE_SUFFIX_RE = re.compile(
    r" \d+(?: \d+)? ?(?:mcg|mg|g|ui|mui|meq|mmol|ml|l|u)(?: (?:ml|g|l|dose))?$"
)

# Equivalências nominais explícitas adicionais. A composição original CMED permanece visível.
PRINCIPLES: dict[str, str] = {
    "dipirona": "dipirona",
    "metamizol": "dipirona",
}


def search_key(value: str) -> str:
    folded = normalize("NFKD", value).encode("ascii", errors="ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", folded))


def principle_key(name: str) -> str:
    key = search_key(name)
    if not key:
        return ""
    if key in PRINCIPLES:
        return PRINCIPLES[key]
    stem = key
    while True:
        updated = DOSE_SUFFIX_RE.sub("", stem, count=1).strip()
        if updated == stem or len(updated) < 4:
            break
        stem = updated
    while True:
        updated = SALT_PREFIX_RE.sub("", stem, count=1).strip()
        if updated == stem or len(updated) < 4 or updated in INORGANIC_STEMS:
            break
        stem = updated
    while True:
        updated = SALT_SUFFIX_RE.sub("", stem, count=1).strip()
        if updated == stem or len(updated) < 4 or updated in INORGANIC_STEMS:
            break
        stem = updated
    return PRINCIPLES.get(stem, stem)


def extract_principles(name: str) -> list[str]:
    """Extrai radicais normalizados de medicamentos simples ou associações separadas por '+'."""
    found: list[str] = []
    # ``principle_key`` normaliza espaços via ``search_key``; não é preciso consumi-los no split.
    for part in re.split(r"[+;]", name or ""):
        radical = principle_key(part)
        if radical and radical not in found:
            found.append(radical)
    return found
