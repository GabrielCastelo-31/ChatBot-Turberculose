"""Módulo vertical de Tuberculose e ILTB (estratégia e regras clínicas determinísticas)."""
from ..atendimento import InputError, text_value
from ..rules import Achado, GrupoDeRegras, RegraClinica
from ..strategy import DeclarativeStrategy

DEFAULT_TB_DIAGNOSIS_CONFIG = {
    "opcoes": {
        "forma": ["pulmonar", "extrapulmonar", "mista"],
        "gravidade": ["nao_grave", "grave"],
        "sensibilidade": ["sensivel", "resistente", "aguardando", "nao_realizado", "indisponivel"],
        "fase": ["intensiva", "manutencao"],
        "localizacoes": [
            "pleural", "ganglionar", "osteoarticular",
            "meningoencefalica", "pericardica", "cutanea", "outra",
        ],
    },
    "percursos_sem_diagnostico": ["iltb"],
    "formas_com_localizacao": ["extrapulmonar", "mista"],
    "localizacao_livre": "outra",
    "localizacoes_especiais": ["meningoencefalica", "osteoarticular"],
    "esquemas_basicos": ["RHZE", "RHZ", "RH"],
}


def resolve_tb_diagnosis_config(config: dict | None) -> dict:
    if not config:
        return DEFAULT_TB_DIAGNOSIS_CONFIG
    merged = {**DEFAULT_TB_DIAGNOSIS_CONFIG, **config}
    merged["opcoes"] = {**DEFAULT_TB_DIAGNOSIS_CONFIG["opcoes"], **config.get("opcoes", {})}
    return merged


def normalize_tb_diagnosis(value, kind: str, config: dict | None = None) -> dict:
    cfg = resolve_tb_diagnosis_config(config)
    options = cfg["opcoes"]
    allowed_keys = set(options.keys()) | {"outra_localizacao"}
    if not isinstance(value, dict) or set(value) - allowed_keys:
        raise InputError("Dados do diagnóstico inválidos.")
    if kind in cfg["percursos_sem_diagnostico"]:
        if any(value.values()):
            raise InputError("Forma, gravidade, sensibilidade e fase de TB ativa não se aplicam ao percurso preventivo.")
        return {}
    result: dict = {}
    for field in ("forma", "gravidade", "sensibilidade", "fase"):
        choice = value.get(field, "")
        if choice != "" and choice not in options[field]:
            raise InputError("Selecione uma opção válida para o diagnóstico e a fase.")
        result[field] = choice
    locations = value.get("localizacoes", [])
    other = text_value(value.get("outra_localizacao", ""), "Outra localização")
    allowed_locations = options["localizacoes"]
    if (
        not isinstance(locations, list)
        or len(locations) > len(allowed_locations)
        or any(location not in allowed_locations for location in locations)
    ):
        raise InputError("Selecione localizações válidas.")
    if result["forma"] not in cfg["formas_com_localizacao"] and (locations or other):
        raise InputError("Informe localização extrapulmonar apenas para a forma extrapulmonar ou mista.")
    free_loc = cfg["localizacao_livre"]
    if other and free_loc not in locations:
        raise InputError("Selecione Outra localização para registrar a descrição.")
    return {
        **result,
        "localizacoes": [location for location in allowed_locations if location in locations],
        "outra_localizacao": other,
    }


def tb_diagnosis_review_profile(record: dict, config: dict | None = None) -> str:
    cfg = resolve_tb_diagnosis_config(config)
    if record["tipo"] in cfg["percursos_sem_diagnostico"]:
        return "preventivo"
    diagnosis = record.get("diagnostico") or {}
    locations = set(diagnosis.get("localizacoes", []))
    special = set(cfg["localizacoes_especiais"])
    if (
        diagnosis.get("gravidade") == "grave"
        or diagnosis.get("sensibilidade") == "resistente"
        or bool(locations & special)
    ):
        return "revisao_especifica"
    forma = diagnosis.get("forma", "")
    needs_location = forma in cfg["formas_com_localizacao"]
    location_ok = (
        not needs_location
        or (bool(locations) and (cfg["localizacao_livre"] not in locations or bool(diagnosis.get("outra_localizacao"))))
    )
    phase_ok = bool(diagnosis.get("fase")) or record["situacao"] == "concluido"
    if (
        forma
        and location_ok
        and diagnosis.get("gravidade") == "nao_grave"
        and diagnosis.get("sensibilidade") == "sensivel"
        and phase_ok
    ):
        return "revisao_basica"
    return "revisao_dependente_dos_dados"


class RegraDiagnosticoTB(RegraClinica):
    """Regras determinísticas de diagnóstico, fase e compatibilidade de esquema em TB/ILTB (US-006)."""

    def __init__(self, config: dict | None = None, fonte: str = ""):
        self.config = resolve_tb_diagnosis_config(config)
        self.fonte = fonte

    def avaliar(self, record: dict) -> list[Achado]:
        if record["tipo"] in self.config["percursos_sem_diagnostico"]:
            return []
        diagnosis = record.get("diagnostico") or {}
        missing = [
            label
            for field, label in (
                ("forma", "forma clínica"),
                ("gravidade", "gravidade"),
                ("sensibilidade", "sensibilidade"),
            )
            if not diagnosis.get(field)
        ]
        if record["situacao"] != "concluido" and not diagnosis.get("fase"):
            missing.append("fase do tratamento")
        locations = diagnosis.get("localizacoes", [])
        free_loc = self.config["localizacao_livre"]
        if diagnosis.get("forma") in self.config["formas_com_localizacao"] and (
            not locations or (free_loc in locations and not diagnosis.get("outra_localizacao"))
        ):
            missing.append("localização extrapulmonar")

        findings: list[Achado] = []
        if missing:
            findings.append(
                Achado(
                    "TB-DIAG-DADOS",
                    "pendencia",
                    f"Diagnóstico e fase: falta registrar {', '.join(missing)}.",
                    self.fonte,
                )
            )
        if diagnosis.get("sensibilidade") in ("aguardando", "nao_realizado", "indisponivel"):
            findings.append(
                Achado(
                    "TB-DIAG-SENS",
                    "limitacao",
                    "Sensibilidade sem resultado disponível para esta revisão.",
                    self.fonte,
                )
            )
        profile = tb_diagnosis_review_profile(record, self.config)
        if profile == "revisao_especifica":
            findings.append(
                Achado(
                    "TB-DIAG-REVISAO",
                    "alerta",
                    "O diagnóstico informado requer revisão específica pela equipe assistencial.",
                    self.fonte,
                )
            )
            esquema = record.get("esquema", "")
            basic = set(self.config["esquemas_basicos"])
            if esquema in basic and diagnosis.get("sensibilidade") == "resistente":
                findings.append(
                    Achado(
                        "TB-DIAG-ESQUEMA-RESISTENCIA",
                        "alerta",
                        f"Esquema básico ({esquema}) informado com sensibilidade resistente; confirmar esquema especial com a equipe.",
                        self.fonte,
                    )
                )
            elif esquema in basic and set(locations) & set(self.config["localizacoes_especiais"]):
                findings.append(
                    Achado(
                        "TB-DIAG-ESQUEMA-ESPECIAL",
                        "alerta",
                        f"Forma especial informada com esquema {esquema}; verificar duração e conduta diferenciadas com a equipe.",
                        self.fonte,
                    )
                )
        return findings


class TuberculosisStrategy(DeclarativeStrategy):
    """Motor específico de TB/ILTB, composto sobre a definição versionada do PostgreSQL."""

    @property
    def _diagnosis_config(self) -> dict:
        return resolve_tb_diagnosis_config(self.spec.diagnostico)

    def _build_rules(self) -> RegraClinica:
        rules: list[RegraClinica] = [super()._build_rules()]
        if "diagnostico" in self._states:
            rules.append(RegraDiagnosticoTB(self._diagnosis_config, fonte=self.spec.fonte_referencia))
        return GrupoDeRegras(rules)

    def normalize_field(self, field: str, value, merged: dict):
        if field == "diagnostico":
            return normalize_tb_diagnosis(value, merged["tipo"], self._diagnosis_config)
        return super().normalize_field(field, value, merged)

    def describe(self, record: dict, *, step: str | None = None) -> dict:
        result = super().describe(record, step=step)
        state = self._state_for(step or record["etapa"])
        if "diagnostico" in state.fields:
            cfg = self._diagnosis_config
            if record["tipo"] not in cfg["percursos_sem_diagnostico"]:
                result["opcoes"]["diagnostico"] = {k: list(v) for k, v in cfg["opcoes"].items()}
            result["opcoes"]["diagnostico_meta"] = {
                "percursos_sem_diagnostico": list(cfg["percursos_sem_diagnostico"]),
                "formas_com_localizacao": list(cfg["formas_com_localizacao"]),
                "localizacao_livre": cfg["localizacao_livre"],
            }
            result["opcoes"]["perfil_revisao"] = tb_diagnosis_review_profile(record, cfg)
        elif "diagnostico" in self._states and state.next_step is None:
            cfg = self._diagnosis_config
            result["opcoes"]["diagnostico_meta"] = {
                "percursos_sem_diagnostico": list(cfg["percursos_sem_diagnostico"]),
                "formas_com_localizacao": list(cfg["formas_com_localizacao"]),
                "localizacao_livre": cfg["localizacao_livre"],
            }
            result["opcoes"]["perfil_revisao"] = tb_diagnosis_review_profile(record, cfg)
        return result
