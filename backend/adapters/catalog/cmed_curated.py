"""Base farmacêutica curada (origem: SADF Chatbot) para seed inicial no PostgreSQL.

Nunca é consultada a partir de CSV em runtime: os dados abaixo são gravados na
tabela ``catalogo_termo`` (origem='curado') pela migração Alembic e mantidos
exclusivamente no banco de dados.
"""
from __future__ import annotations
from ...domain.medicine_names import extract_principles, search_key

# Nome comercial (Brasil) -> princípio ativo limpo (curadoria farmacêutica do SADF).
CURATED_BRANDS: dict[str, str] = {
    # Hipoglicemiantes
    "Glifage": "metformina",
    "Glifage XR": "metformina",
    "Glucoformin": "metformina",
    "Dimefor": "metformina",
    "Glucophage": "metformina",
    "Daonil": "glibenclamida",
    "Euglucon": "glibenclamida",
    "Diamicron": "gliclazida",
    "Amaryl": "glimepirida",
    "Ozempic": "semaglutida",
    "Rybelsus": "semaglutida",
    "Victoza": "liraglutida",
    "Saxenda": "liraglutida",
    "Trulicity": "dulaglutida",
    "Forxiga": "dapagliflozina",
    "Jardiance": "empagliflozina",
    "Glifozin": "dapagliflozina",
    "Januvia": "sitagliptina",
    "Galvus": "vildagliptina",
    "Trayenta": "linagliptina",
    "Lantus": "insulina",
    "Toujeo": "insulina",
    "Tresiba": "insulina",
    "Levemir": "insulina",
    "Humalog": "insulina",
    "Novorapid": "insulina",
    "Apidra": "insulina",
    "Humulin": "insulina",
    "Novolin": "insulina",
    # Estatinas
    "Crestor": "rosuvastatina",
    "Vivacor": "rosuvastatina",
    "Plenance": "rosuvastatina",
    "Lipitor": "atorvastatina",
    "Citalor": "atorvastatina",
    "Atorvix": "atorvastatina",
    "Zocor": "sinvastatina",
    "Sinvascor": "sinvastatina",
    "Clinfar": "sinvastatina",
    "Mevacor": "lovastatina",
    "Lescol": "fluvastatina",
    "Lipless": "pravastatina",
    "Pravacol": "pravastatina",
    "Livalo": "pitavastatina",
    # IBPs / antiácidos
    "Losec": "omeprazol",
    "Peprazol": "omeprazol",
    "Gaviz": "omeprazol",
    "Nexium": "esomeprazol",
    "Pantozol": "pantoprazol",
    "Zurcal": "pantoprazol",
    "Pariet": "rabeprazol",
    "Lanzol": "lansoprazol",
    "Prazol": "lansoprazol",
    "Famox": "famotidina",
    # Anti-hipertensivos
    "Renitec": "enalapril",
    "Vasopril": "enalapril",
    "Capoten": "captopril",
    "Zestril": "lisinopril",
    "Tryzan": "losartana",
    "Cozaar": "losartana",
    "Aradois": "losartana",
    "Corus": "losartana",
    "Diovan": "valsartana",
    "Micardis": "telmisartana",
    "Atacand": "candesartana",
    "Norvasc": "anlodipino",
    "Amlodil": "anlodipino",
    "Pressat": "anlodipino",
    "Adalat": "nifedipino",
    "Dilacoron": "verapamil",
    "Cardizem": "diltiazem",
    "Balcor": "diltiazem",
    "Higroton": "clortalidona",
    "Lasix": "furosemida",
    "Aldactone": "espironolactona",
    "Hidromed": "hidroclorotiazida",
    "Clorana": "hidroclorotiazida",
    "Atenol": "atenolol",
    "Angipress": "atenolol",
    "Seloken": "metoprolol",
    "Selozok": "metoprolol",
    "Lopressor": "metoprolol",
    "Concardio": "bisoprolol",
    "Coreg": "carvedilol",
    "Divelol": "carvedilol",
    "Inderal": "propranolol",
    "Rebaten": "nadolol",
    "Aldomet": "metildopa",
    "Atensina": "clonidina",
    # Anticoagulantes / antiagregantes
    "Marevan": "varfarina",
    "Coumadin": "varfarina",
    "Marcoumar": "femprocumona",
    "Pradaxa": "dabigatrana",
    "Xarelto": "rivaroxabana",
    "Eliquis": "apixabana",
    "Lixiana": "edoxabana",
    "Clexane": "enoxaparina",
    "Heptar": "enoxaparina",
    "Plavix": "clopidogrel",
    "Iscover": "clopidogrel",
    "Brilinta": "ticagrelor",
    # Antiarrítmicos / cardiotônicos
    "Cordarone": "amiodarona",
    "Ancoron": "amiodarona",
    "Atlansil": "amiodarona",
    "Multaq": "dronedarona",
    "Lanoxin": "digoxina",
    "Sotacor": "sotalol",
    # Anticonvulsivantes
    "Tegretol": "carbamazepina",
    "Tegretard": "carbamazepina",
    "Gardenal": "fenobarbital",
    "Fenocris": "fenobarbital",
    "Hidantal": "fenitoína",
    "Fenital": "fenitoína",
    "Trileptal": "oxcarbazepina",
    "Oxcarb": "oxcarbazepina",
    "Depakene": "ácido valproico",
    "Depakote": "divalproato de sódio",
    "Lamictal": "lamotrigina",
    "Neurontin": "gabapentina",
    "Lyrica": "pregabalina",
    "Keppra": "levetiracetam",
    "Topamax": "topiramato",
    # Imunossupressores
    "Prograf": "tacrolimo",
    "Tacroz": "tacrolimo",
    "Advagraf": "tacrolimo",
    "Sandimmun": "ciclosporina",
    "Sandimmun Neoral": "ciclosporina",
    "Sigmasporin": "ciclosporina",
    "Cellcept": "micofenolato de mofetila",
    "Myfortic": "micofenolato de sódio",
    "Imuran": "azatioprina",
    "Rapamune": "sirolimo",
    "Certican": "everolimo",
    # Outros clinicamente relevantes
    "Novalgina": "dipirona",
    "Anador": "dipirona",
    "Dipimed": "dipirona",
    "Rifaldin": "rifampicina",
    "Rifocina": "rifampicina",
    "Seroquel": "quetiapina",
    "Quetros": "quetiapina",
    "Jarsin": "erva-de-são-joão",
    "Iperisan": "erva-de-são-joão",
    "Daforin": "fluoxetina",
    "Prozac": "fluoxetina",
}

# Siglas farmacológicas curadas (PCDT HIV 2024, PCDT Hepatite C e prática clínica).
CURATED_ACRONYMS: dict[str, str] = {
    "AAS": "ácido acetilsalicílico",
    "HCTZ": "hidroclorotiazida",
    "AZT": "zidovudina",
    "ZDV": "zidovudina",
    "3TC": "lamivudina",
    "ABC": "abacavir",
    "TDF": "tenofovir",
    "TAF": "tenofovir",
    "FTC": "entricitabina",
    "EFV": "efavirenz",
    "EFZ": "efavirenz",
    "NVP": "nevirapina",
    "ETR": "etravirina",
    "RPV": "rilpivirina",
    "ATV": "atazanavir",
    "DRV": "darunavir",
    "LPV": "lopinavir",
    "RTV": "ritonavir",
    "COBI": "cobicistate",
    "RAL": "raltegravir",
    "DTG": "dolutegravir",
    "EVG": "elvitegravir",
    "BIC": "bictegravir",
    "MVC": "maraviroque",
    "TDF/3TC": "tenofovir + lamivudina",
    "TDF/FTC": "tenofovir + entricitabina",
    "ABC/3TC": "abacavir + lamivudina",
    "DTG/3TC": "dolutegravir + lamivudina",
    "DTG/ABC/3TC": "dolutegravir + abacavir + lamivudina",
    "BIC/TAF/FTC": "bictegravir + tenofovir + entricitabina",
    "ATV/r": "atazanavir + ritonavir",
    "DRV/r": "darunavir + ritonavir",
    "LPV/r": "lopinavir + ritonavir",
    "SOF": "sofosbuvir",
    "DCV": "daclatasvir",
    "SOF/DCV": "sofosbuvir + daclatasvir",
    "SOF/VEL": "sofosbuvir + velpatasvir",
    "SOF/LDV": "sofosbuvir + ledipasvir",
    "GLE/PIB": "glecaprevir + pibrentasvir",
    "RBV": "ribavirina",
}


def canonical_principle_key(principle: str) -> str:
    """Chave canônica estável para princípio ativo simples ou associação ('a + b')."""
    parts = extract_principles(principle)
    if parts:
        return " + ".join(sorted(dict.fromkeys(parts)))
    return search_key(principle)


def _display_generic(principle: str) -> str:
    return " + ".join(part.strip().capitalize() for part in principle.split("+") if part.strip())


def build_curated_terms() -> list[dict]:
    """Gera as linhas iniciais de ``catalogo_termo`` (origem='curado')."""
    rows_by_key: dict[tuple[str, str], dict] = {}

    def register(term: str, kind: str, principle: str) -> None:
        term_key = search_key(term)
        principle_search = canonical_principle_key(principle)
        if not term_key or not principle_search:
            return
        rows_by_key.setdefault(
            (term_key, kind),
            {
                "termo": term,
                "termo_busca": term_key,
                "tipo_termo": kind,
                "principio_ativo": principle.strip().lower(),
                "principio_busca": principle_search,
                "origem": "curado",
                "comercializado": True,
                "hospitalar": False,
            },
        )

    for acronym, principle in CURATED_ACRONYMS.items():
        register(acronym, "sigla", principle)
        register(_display_generic(principle), "generico", principle)

    for brand, principle in CURATED_BRANDS.items():
        register(brand, "comercial", principle)
        register(_display_generic(principle), "generico", principle)

    return list(rows_by_key.values())
