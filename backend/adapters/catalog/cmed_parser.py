"""Parser puro da tabela CMED/Anvisa para carga em banco (ETL offline, sem leitura em runtime)."""
from __future__ import annotations
import csv
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from ...domain.medicine_names import principle_key, search_key
from .cmed_curated import canonical_principle_key

# Abreviação Anvisa -> (Forma expandida, Via inferida, Unidade posológica amigável)
FORMS: dict[str, tuple[str, str, str]] = {
    "COM LIB PROL": ("Comprimido de liberação prolongada", "Oral", "comprimido"),
    "COM ORODISP": ("Comprimido orodispersível", "Oral", "comprimido"),
    "COM MAST": ("Comprimido mastigável", "Oral", "comprimido"),
    "COM REV": ("Comprimido revestido", "Oral", "comprimido"),
    "COM": ("Comprimido", "Oral", "comprimido"),
    "DRG": ("Drágea", "Oral", "drágea"),
    "CAP DURA": ("Cápsula dura", "Oral", "cápsula"),
    "CAP MOLE": ("Cápsula mole", "Oral", "cápsula"),
    "CAP": ("Cápsula", "Oral", "cápsula"),
    "GRAN": ("Granulado", "Oral", "sachê"),
    "PO EFEV": ("Pó efervescente", "Oral", "sachê"),
    "XPE": ("Xarope", "Oral", "mL"),
    "SOL OR": ("Solução oral", "Oral", "mL"),
    "SUS OR": ("Suspensão oral", "Oral", "mL"),
    "SOL GOT": ("Solução em gotas", "Oral", "gota"),
    "CREM DERM": ("Creme dermatológico", "Tópica", "g"),
    "POM DERM": ("Pomada dermatológica", "Tópica", "g"),
    "GEL DERM": ("Gel dermatológico", "Tópica", "g"),
    "SOL TOP": ("Solução tópica", "Tópica", "mL"),
    "PO LIOF SOL INJ": ("Pó liofilizado para solução injetável", "Parenteral", "mL"),
    "SOL INJ": ("Solução injetável", "Parenteral", "mL"),
    "SUS INJ": ("Suspensão injetável", "Parenteral", "mL"),
    "SOL OFT": ("Solução oftálmica", "Oftálmica", "gota"),
    "SUS OFT": ("Suspensão oftálmica", "Oftálmica", "gota"),
    "COL": ("Colírio", "Oftálmica", "gota"),
    "SOL NAS": ("Solução nasal", "Nasal", "jato"),
    "SPR NAS": ("Spray nasal", "Nasal", "jato"),
    "AER OR": ("Aerossol oral", "Inalatória", "jato"),
    "PO INAL": ("Pó para inalação", "Inalatória", "jato"),
    "SOL INAL": ("Solução para inalação", "Inalatória", "jato"),
    "ADES": ("Adesivo transdérmico", "Transdérmica", "adesivo"),
    "SUP": ("Supositório", "Retal", "supositório"),
    "CREM VAG": ("Creme vaginal", "Vaginal", "g"),
    "OVL": ("Óvulo", "Vaginal", "óvulo"),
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
    "RESTRIÇÃO HOSPITALAR",
}


@dataclass(frozen=True)
class ParsedPresentation:
    concentracao: str
    unidade: str
    forma: str
    via: str
    forma_reconhecida: bool
    abreviacao_desconhecida: str = ""


@dataclass(frozen=True)
class ParsedCatalog:
    terms: list[dict]
    presentations: list[dict]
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
        return ParsedPresentation(strength, "", before_package, "", False, unknown)
    form, route, unit = FORMS[form_match.group()]
    suffix = before_package[form_match.end():].strip()
    if route == "Parenteral" and re.fullmatch(r"(?:SC|IV|IM|EV)(?:\s*[/+]\s*(?:SC|IV|IM|EV))*", suffix):
        route = f"Parenteral ({suffix})"
    elif suffix:
        form = f"{form} ({suffix})"
    return ParsedPresentation(strength, unit, form, route, True)


def presentation(value: str) -> tuple[str, str, str]:
    parsed = parse_presentation(value)
    return parsed.concentracao, parsed.forma, parsed.via


def _clean_principle_from_csv(raw_substance: str) -> tuple[str, str]:
    parts: list[str] = []
    for raw_part in (raw_substance or "").split(";"):
        part = clean(raw_part)
        if not part:
            continue
        stem = principle_key(part)
        if stem and stem not in parts:
            parts.append(stem)
    if not parts:
        return "", ""
    display = " + ".join(parts)
    return display, canonical_principle_key(display)


def _display_generic(principle: str) -> str:
    return " + ".join(part.strip().capitalize() for part in principle.split("+") if part.strip())


def read_csv(path: Path) -> ParsedCatalog:
    terms_by_key: dict[tuple[str, str], dict] = {}
    presentations_by_key: dict[tuple[str, str, str, str], dict] = {}
    unknown_abbreviations: Counter[str] = Counter()

    # O caminho vem apenas do operador da CLI de importação (validado em ``cmed._cli_csv_path``)
    # ou de testes; a API nunca repassa entrada de usuário para esta função.
    with path.open(encoding="utf-8-sig", newline="") as source:  # NOSONAR
        reader = csv.DictReader(source, delimiter=";")
        availability = next((field for field in reader.fieldnames or [] if field.startswith("COMERCIALIZAÇÃO ")), None)
        if not HEADERS.issubset(reader.fieldnames or ()) or not availability:
            raise ValueError("O arquivo não contém as colunas esperadas da tabela CMED.")
        for row in reader:
            name = clean(row["PRODUTO"])
            raw_pres = clean(row["APRESENTAÇÃO"])
            if not name or not raw_pres:
                continue
            principle_display, principle_search = _clean_principle_from_csv(row["SUBSTÂNCIA"] or "")
            if not principle_search:
                continue

            commercialized = search_key(row[availability] or "") == "sim"
            hospital_only = search_key(row["RESTRIÇÃO HOSPITALAR"] or "") != "nao"

            generic_label = _display_generic(principle_display)
            generic_key = search_key(generic_label)
            if generic_key:
                g_row = terms_by_key.setdefault(
                    (generic_key, "generico"),
                    {
                        "termo": generic_label,
                        "termo_busca": generic_key,
                        "tipo_termo": "generico",
                        "principio_ativo": principle_display,
                        "principio_busca": principle_search,
                        "origem": "cmed",
                        "comercializado": False,
                        "hospitalar": True,
                    },
                )
                g_row["comercializado"] |= commercialized
                g_row["hospitalar"] &= hospital_only

            product_key = search_key(name)
            if product_key and product_key != generic_key:
                c_row = terms_by_key.setdefault(
                    (product_key, "comercial"),
                    {
                        "termo": name,
                        "termo_busca": product_key,
                        "tipo_termo": "comercial",
                        "principio_ativo": principle_display,
                        "principio_busca": principle_search,
                        "origem": "cmed",
                        "comercializado": False,
                        "hospitalar": True,
                    },
                )
                c_row["comercializado"] |= commercialized
                c_row["hospitalar"] &= hospital_only

            parsed = parse_presentation(raw_pres)
            if not parsed.forma_reconhecida and parsed.abreviacao_desconhecida:
                unknown_abbreviations[parsed.abreviacao_desconhecida] += 1
            if parsed.concentracao or parsed.unidade:
                pres_key = (principle_search, product_key, parsed.concentracao, parsed.unidade)
                presentations_by_key.setdefault(
                    pres_key,
                    {
                        "principio_busca": principle_search,
                        "produto_busca": product_key,
                        "concentracao": parsed.concentracao,
                        "unidade": parsed.unidade,
                        "forma": parsed.forma,
                        "via": parsed.via,
                        "ativa": True,
                    },
                )

    if not terms_by_key:
        raise ValueError("A tabela CMED não contém produtos importáveis.")
    return ParsedCatalog(
        terms=list(terms_by_key.values()),
        presentations=list(presentations_by_key.values()),
        unknown_abbreviations=unknown_abbreviations,
    )
