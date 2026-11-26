"""Roteiro documental TB/ILTB v1. Opções de transcrição do feedback de 23/11/2026."""
from .domain import InputError

STEPS = ("dados", "documentos", "prescricao", "revisao")
FIELDS = {
    "dados": ["tipo", "situacao", "esquema", "idade", "peso"],
    "documentos": ["documentos"],
    "prescricao": ["prescricao"],
    "revisao": [],
}
RH = "Rifampicina + Isoniazida"
RHZ = RH + " + Pirazinamida"
RHZE = RHZ + " + Etambutol"
HP = "Isoniazida + Rifapentina"
CONCENTRATIONS = {
    RHZE: ["150/75/400/275 mg"], RHZ: ["75/50/150 mg"],
    RH: ["300/150 mg", "150/75 mg", "75/50 mg"],
    "Rifampicina": ["300 mg", "20 mg/mL"], "Isoniazida": ["300 mg", "100 mg"],
    "Pirazinamida": ["500 mg"], "Etambutol": ["400 mg"],
    "Rifapentina": ["150 mg"], HP: ["300/300 mg"],
}
REGIMENS = {"tb": ["RHZE", "RHZ", "RH"], "iltb": ["3HP", "6H", "9H", "4R"]}
NAMES = {"tb": [RHZE, RHZ, RH, "Rifampicina", "Isoniazida", "Pirazinamida", "Etambutol"],
         "iltb": ["Isoniazida", "Rifampicina", "Rifapentina", HP]}


class Tuberculosis:
    def describe(self, record):
        step = record["etapa"]
        index = STEPS.index(step)
        return {
            "campos": FIELDS[step],
            "acoes": list(STEPS[:min(index + 2, len(STEPS))]),
            "opcoes": {"esquemas": REGIMENS[record["tipo"]],
                       "medicamentos": {n: CONCENTRATIONS[n] for n in NAMES[record["tipo"]]},
                       "formas": ["Comprimido", "Cápsula", "Suspensão"],
                       "tipos": [record["tipo"]] if record["transcrita"] else ["tb", "iltb"]},
        }

    def validate(self, before, change, after):
        if "etapa" in change and set(change) - {"etapa"} - set(FIELDS[before["etapa"]]):
            raise InputError("Campos indisponíveis na etapa atual.")
        allowed = self.describe(before)
        if after["etapa"] not in allowed["acoes"]:
            raise InputError("Transição de etapa indisponível.")
        if after["tipo"] not in allowed["opcoes"]["tipos"]:
            raise InputError("Mudança de percurso após transcrição requer definição farmacêutica.")
        if after["esquema"] and after["esquema"] not in REGIMENS[after["tipo"]]:
            raise InputError("Esquema incompatível com o percurso.")
        # Preserve o texto livre da API anterior. Opções conhecidas devem ser compatíveis.
        for med in after["prescricao"]["medicamentos"]:
            name = med["nome"]
            if name in CONCENTRATIONS:
                if name not in NAMES[after["tipo"]]:
                    raise InputError("Medicamento incompatível com o percurso.")
                if med["concentracao"] and med["concentracao"] not in CONCENTRATIONS[name]:
                    raise InputError("Concentração incompatível com o medicamento.")


STRATEGIES = {"tb-v1": Tuberculosis()}
