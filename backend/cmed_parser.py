"""Parser puro da tabela CMED/Anvisa (sem dependência de banco de dados)."""
from __future__ import annotations
import csv
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from .medicine_names import principle_key, search_key

FORMS = {
    "COM LIB PROL": ("Comprimido de liberação prolongada", "Oral"),
    "COM ORODISP": ("Comprimido orodispersível", "Oral"),
    "COM MAST": ("Comprimido mastigável", "Oral"),
    "COM REV": ("Comprimido revestido", "Oral"),
    "COM": ("Comprimido", "Oral"),
    "CAP DURA": ("Cápsula dura", "Oral"),
    "CAP MOLE": ("Cápsula mole", "Oral"),
    "CAP": ("Cápsula", "Oral"),
    "XPE": ("Xarope", "Oral"),
    "SOL OR": ("Solução oral", "Oral"),
    "SUS OR": ("Suspensão oral", "Oral"),
    "SOL GOT": ("Solução em gotas", "Oral"),
    "CREM DERM": ("Creme dermatológico", "Tópica"),
    "POM DERM": ("Pomada dermatológica", "Tópica"),
    "GEL DERM": ("Gel dermatológico", "Tópica"),
    "SOL TOP": ("Solução tópica", "Tópica"),
    "PO LIOF SOL INJ": ("Pó liofilizado para solução injetável", "Parenteral"),
    "SOL INJ": ("Solução injetável", "Parenteral"),
    "SUS INJ": ("Suspensão injetável", "Parenteral"),
    "SOL OFT": ("Solução oftálmica", "Oftálmica"),
    "SUS OFT": ("Suspensão oftálmica", "Oftálmica"),
    "COL": ("Colírio", "Oftálmica"),
    "SOL NAS": ("Solução nasal", "Nasal"),
    "SPR NAS": ("Spray nasal", "Nasal"),
    "AER OR": ("Aerossol oral", "Inalatória"),
    "PO INAL": ("Pó para inalação", "Inalatória"),
    "SOL INAL": ("Solução para inalação", "Inalatória"),
    "SUP": ("Supositório", "Retal"),
    "CREM VAG": ("Creme vaginal", "Vaginal"),
    "OVL": ("Óvulo", "Vaginal"),
}
FORM_RE = re.compile(r"\b(" + "|".join(sorted(FORMS, key=len, reverse=True)) + r")\b")
PACKAGE_RE = re.compile(r"\b(?:CT|CX|FR|BG|X\s+\d)\b")
NUMBER = r"\d+(?:[,.]\d+)?"
STRENGTH = re.compile(
    rf"(?:\({NUMBER}(?:\s*\+\s*{NUMBER})+\)|{NUMBER})\s*(?:MCG|MG|G|UI|MUI|MEQ|MMOL|%|U)"
    rf"(?:\s*/\s*(?:{NUMBER}\s*)?(?:ML|G|DOSE|L))?(?![A-Z])"
)
HEADERS = {
    "SUBSTÂNCIA",
    "PRODUTO",
    "APRESENTAÇÃO",
    "TIPO DE PRODUTO (STATUS DO PRODUTO)",
    "RESTRIÇÃO HOSPITALAR",
    "REGISTRO",
    "EAN 1",
    "CÓDIGO GGREM",
    "CLASSE TERAPÊUTICA",
}


@dataclass(frozen=True)
class ParsedPresentation:
    concentracao: str
    forma: str
    via: str
    forma_reconhecida: bool
    abreviacao_desconhecida: str = ""


@dataclass(frozen=True)
class ParsedCatalog:
    products: dict[str, dict]
    unknown_abbreviations: Counter[str]


def clean(value: str | None) -> str:
    return " ".join((value or "").replace("\xa0", " ").split())


def parse_presentation(value: str) -> ParsedPresentation:
    raw = clean(value).upper()
    before_package = PACKAGE_RE.split(raw, maxsplit=1)[0].strip()
    form_match = FORM_RE.search(before_package)
    before_form = before_package[:form_match.start()] if form_match else before_package
    strength = " + ".join(clean(match.group()) for match in STRENGTH.finditer(before_form))
    if not form_match:
        remainder = STRENGTH.sub(" ", before_package)
        remainder = clean(re.sub(r"[+()]", " ", remainder))
        unknown = " ".join(remainder.split()[:3])
        return ParsedPresentation(strength, before_package, "", False, unknown)
    form, route = FORMS[form_match.group()]
    suffix = before_package[form_match.end():].strip()
    if route == "Parenteral" and re.fullmatch(r"(?:SC|IV|IM|EV)(?:\s*[/+]\s*(?:SC|IV|IM|EV))*", suffix):
        route = f"Parenteral ({suffix})"
    elif suffix:
        form = f"{form} ({suffix})"
    return ParsedPresentation(strength, form, route, True)


def presentation(value: str) -> tuple[str, str, str]:
    parsed = parse_presentation(value)
    return parsed.concentracao, parsed.forma, parsed.via


def build_substance_search_terms(substances: list[tuple[str, str]]) -> str:
    """Inclui tanto a chave normalizada completa quanto o radical ativo (DCB) na busca."""
    terms: list[str] = []
    for key, name in substances:
        for candidate in (key, principle_key(name)):
            if candidate and candidate not in terms:
                terms.append(candidate)
    return " | ".join(terms)


def read_csv(path: Path) -> ParsedCatalog:
    products: dict[str, dict] = {}
    unknown_abbreviations: Counter[str] = Counter()
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, delimiter=";")
        availability = next((field for field in reader.fieldnames or [] if field.startswith("COMERCIALIZAÇÃO ")), None)
        if not HEADERS.issubset(reader.fieldnames or ()) or not availability:
            raise ValueError("O arquivo não contém as colunas esperadas da tabela CMED.")
        for row in reader:
            name = clean(row["PRODUTO"])
            if not name or not row["APRESENTAÇÃO"]:
                continue
            kind = clean(row["TIPO DE PRODUTO (STATUS DO PRODUTO)"])
            ordered_substances: list[tuple[str, str]] = []
            seen_keys: set[str] = set()
            for part in (row["SUBSTÂNCIA"] or "").split(";"):
                substance = clean(part)
                if not substance:
                    continue
                s_key = search_key(substance)
                if s_key and s_key not in seen_keys:
                    seen_keys.add(s_key)
                    ordered_substances.append((s_key, substance))
            product_key = "|".join([search_key(name), search_key(kind), *sorted(seen_keys)])
            product = products.setdefault(
                product_key,
                {
                    "nome": name,
                    "tipo": kind,
                    "substancias": ordered_substances,
                    "apresentacoes": {},
                },
            )
            raw = clean(row["APRESENTAÇÃO"])
            parsed = parse_presentation(raw)
            if not parsed.forma_reconhecida and parsed.abreviacao_desconhecida:
                unknown_abbreviations[parsed.abreviacao_desconhecida] += 1
            key = "|".join([
                product_key,
                parsed.concentracao.casefold(),
                parsed.forma.casefold(),
                parsed.via.casefold(),
            ])
            clinical = product["apresentacoes"].setdefault(
                key,
                {
                    "concentracao": parsed.concentracao,
                    "forma": parsed.forma,
                    "via": parsed.via,
                    "comercializada": False,
                    "hospitalar": True,
                    "ativa": True,
                    "fontes": [],
                },
            )
            clinical["comercializada"] |= search_key(row[availability] or "") == "sim"
            clinical["hospitalar"] &= search_key(row["RESTRIÇÃO HOSPITALAR"] or "") != "nao"
            clinical["fontes"].append(
                {
                    "apresentacao": raw,
                    "registro": clean(row["REGISTRO"]),
                    "ean": clean(row["EAN 1"]),
                    "ggrem": clean(row["CÓDIGO GGREM"]),
                    "classe": clean(row["CLASSE TERAPÊUTICA"]),
                }
            )
    if not products:
        raise ValueError("A tabela CMED não contém produtos importáveis.")
    return ParsedCatalog(products=products, unknown_abbreviations=unknown_abbreviations)
