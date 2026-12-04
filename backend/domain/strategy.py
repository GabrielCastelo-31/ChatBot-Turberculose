"""Motor de roteiros versionados: especificações imutáveis, State, Strategy e Factory."""
from dataclasses import dataclass, field
from typing import Protocol
from .atendimento import InputError
from .concomitants import CONCOMITANT_OPTIONS, normalize_concomitants
from .rules import (
    Achado,
    GrupoDeRegras,
    RegraClinica,
    RegraConcomitantes,
    formatar_revisao,
    montar_revisao_padrao,
)


@dataclass(frozen=True)
class EtapaSpec:
    codigo: str
    rotulo: str
    campos: tuple[str, ...]
    permite_rag: bool = False
    descricao: str = ""


@dataclass(frozen=True)
class RoteiroSpec:
    id: str
    doenca_codigo: str
    versao: int
    motor: str
    status: str
    etapas: tuple[EtapaSpec, ...]
    percursos: tuple[str, ...]
    checklist: tuple[tuple[str, str], ...]
    esquemas: dict[str, tuple[str, ...]]
    formas: tuple[str, ...]
    medicamentos: dict[str, tuple[str, ...]]
    concentracoes: dict[str, tuple[str, ...]]
    travar_percurso_apos_transcricao: bool = True
    fonte_referencia: str = ""
    vias_minimas: int = 2
    limitacoes_padrao: tuple[str, ...] = ()
    rotulos_percursos: dict[str, str] = field(default_factory=dict)
    diagnostico: dict = field(default_factory=dict)
    concomitantes: dict = field(default_factory=dict)
    rotulos: dict[str, str] = field(default_factory=dict)

    @property
    def initial_step(self) -> str:
        return self.etapas[0].codigo

    @property
    def checklist_keys(self) -> tuple[str, ...]:
        return tuple(key for key, _ in self.checklist)

    def opening_regimens(self) -> dict[str, list[str]]:
        return {percurso: list(self.esquemas.get(percurso, ())) for percurso in self.percursos}

    def metadata_payload(self) -> dict:
        return {
            "etapas": [
                {
                    "codigo": e.codigo,
                    "rotulo": e.rotulo,
                    "descricao": e.descricao,
                    "campos": list(e.campos),
                    "permite_rag": e.permite_rag,
                }
                for e in self.etapas
            ],
            "checklist": [{"codigo": k, "rotulo": v} for k, v in self.checklist],
            "rotulos": {
                **self.rotulos,
                **self.rotulos_percursos,
                **{e.codigo: e.rotulo for e in self.etapas},
            },
        }

    @classmethod
    def from_record(cls, row: dict, etapas_rows: list[dict] | None = None) -> "RoteiroSpec":
        definicao = row["definicao"]
        etapas_por_codigo = {item["codigo"]: item for item in definicao["etapas"]}
        if etapas_rows:
            etapas = tuple(
                EtapaSpec(
                    codigo=e["codigo"],
                    rotulo=e.get("rotulo") or etapas_por_codigo[e["codigo"]]["rotulo"],
                    campos=tuple(etapas_por_codigo[e["codigo"]]["campos"]),
                    permite_rag=bool(e["permite_rag"]),
                    descricao=e.get("descricao", etapas_por_codigo[e["codigo"]].get("descricao", "")),
                )
                for e in etapas_rows
            )
        else:
            etapas = tuple(
                EtapaSpec(
                    codigo=e["codigo"],
                    rotulo=e["rotulo"],
                    campos=tuple(e["campos"]),
                    permite_rag=bool(e.get("permite_rag", False)),
                    descricao=e.get("descricao", ""),
                )
                for e in definicao["etapas"]
            )
        return cls(
            id=str(row.get("codigo") or row["id"]),
            doenca_codigo=row["doenca_codigo"],
            versao=row["versao"],
            motor=row["motor"],
            status=row["status"],
            etapas=etapas,
            percursos=tuple(definicao["percursos"]),
            checklist=tuple((item["codigo"], item["rotulo"]) for item in definicao["checklist"]),
            esquemas={k: tuple(v) for k, v in definicao["esquemas"].items()},
            formas=tuple(definicao["formas"]),
            medicamentos={k: tuple(v) for k, v in definicao["medicamentos"].items()},
            concentracoes={k: tuple(v) for k, v in definicao["concentracoes"].items()},
            travar_percurso_apos_transcricao=bool(definicao.get("travar_percurso_apos_transcricao", True)),
            fonte_referencia=str(row.get("fonte_referencia") or ""),
            vias_minimas=int(definicao.get("vias_minimas", 2)),
            limitacoes_padrao=tuple(definicao.get("limitacoes_padrao", ())),
            rotulos_percursos={str(k): str(v) for k, v in definicao.get("rotulos_percursos", {}).items()},
            diagnostico=dict(definicao.get("diagnostico", {})),
            concomitantes=dict(definicao.get("concomitantes", {})),
            rotulos={str(k): str(v) for k, v in definicao.get("rotulos", {}).items()},
        )


class StepState:
    """Estado de uma etapa dentro da máquina de estados do roteiro (padrão State)."""

    def __init__(self, spec: EtapaSpec, index: int, all_steps: tuple[str, ...]):
        self.spec = spec
        self.index = index
        self.all_steps = all_steps

    @property
    def fields(self) -> list[str]:
        return list(self.spec.campos)

    def allowed_actions(self) -> list[str]:
        return list(self.all_steps)

    def validate_transition(self, change: dict, target_step: str) -> None:
        if set(change) - {"etapa"} - set(self.spec.campos):
            raise InputError("Campos indisponíveis na etapa atual.")
        if target_step not in self.all_steps[self.index:]:
            raise InputError("Transição de etapa indisponível.")


class RoteiroStrategy(Protocol):
    spec: RoteiroSpec

    def describe(self, record: dict) -> dict: ...
    def normalize_field(self, field: str, value, merged: dict): ...
    def validate(self, before: dict, change: dict, after: dict) -> None: ...
    def validate_correction(self, before: dict, step: str, change: dict, after: dict) -> None: ...
    def evaluate(self, record: dict) -> list[Achado]: ...
    def review(self, record: dict) -> dict[str, list[str]]: ...


class DeclarativeStrategy:
    """Estratégia base dirigida pela definição versionada do roteiro (Strategy + State)."""

    def __init__(self, spec: RoteiroSpec):
        self.spec = spec
        step_codes = tuple(etapa.codigo for etapa in spec.etapas)
        self._states = {
            etapa.codigo: StepState(etapa, index, step_codes)
            for index, etapa in enumerate(spec.etapas)
        }
        self._rules = self._build_rules()

    def _build_rules(self) -> RegraClinica:
        rules: list[RegraClinica] = [
            montar_revisao_padrao(
                checklist_itens=self.spec.checklist,
                vias_minimas=self.spec.vias_minimas,
                limitacoes_padrao=self.spec.limitacoes_padrao,
                fonte_referencia=self.spec.fonte_referencia,
            )
        ]
        if "concomitantes" in self._states:
            rules.append(RegraConcomitantes(fonte=self.spec.fonte_referencia))
        return GrupoDeRegras(rules)

    def _state_for(self, step: str) -> StepState:
        state = self._states.get(step)
        if state is None:
            raise InputError("Etapa indisponível no roteiro.")
        return state

    def normalize_field(self, field: str, value, merged: dict):
        if field == "concomitantes":
            return normalize_concomitants(value)
        if field == "diagnostico":
            if not isinstance(value, dict):
                raise InputError("Dados do diagnóstico inválidos.")
            return value
        return value

    def describe(self, record: dict) -> dict:
        state = self._state_for(record["etapa"])
        kind = record["tipo"]
        locked = self.spec.travar_percurso_apos_transcricao and record["transcrita"]
        tipos = [kind] if locked else list(self.spec.percursos)
        med_names = self.spec.medicamentos.get(kind, ())
        opcoes: dict = {
            "esquemas": list(self.spec.esquemas.get(kind, ())),
            "esquemas_por_percurso": self.spec.opening_regimens(),
            "medicamentos": {n: list(self.spec.concentracoes.get(n, ())) for n in med_names},
            "formas": list(self.spec.formas),
            "tipos": tipos,
        }
        if "concomitantes" in self._states:
            opcoes["concomitantes"] = {**CONCOMITANT_OPTIONS, **self.spec.concomitantes}
        return {
            "campos": state.fields,
            "acoes": state.allowed_actions(),
            "opcoes": opcoes,
            **self.spec.metadata_payload(),
        }

    def validate(self, before: dict, change: dict, after: dict) -> None:
        self._state_for(before["etapa"]).validate_transition(change, after["etapa"])
        self._validate_content(before, after)

    def validate_correction(self, before: dict, step: str, change: dict, after: dict) -> None:
        origin = self._state_for(step)
        current = self._state_for(before["etapa"])
        if origin.index >= current.index or set(change) - set(origin.fields):
            raise InputError("Selecione respostas de uma etapa anterior para corrigir.")
        self._validate_content(before, after)

    def _validate_content(self, before: dict, after: dict) -> None:
        allowed = self.describe(before)
        if after["tipo"] not in allowed["opcoes"]["tipos"]:
            raise InputError("Mudança de percurso após transcrição requer definição farmacêutica.")
        regimens = self.spec.esquemas.get(after["tipo"], ())
        if after["esquema"] and after["esquema"] not in regimens:
            raise InputError("Esquema incompatível com o percurso.")
        med_names = self.spec.medicamentos.get(after["tipo"], ())
        for med in after["prescricao"]["medicamentos"]:
            name = med["nome"]
            if name in self.spec.concentracoes:
                if name not in med_names:
                    raise InputError("Medicamento incompatível com o percurso.")
                if med["concentracao"] and med["concentracao"] not in self.spec.concentracoes[name]:
                    raise InputError("Concentração incompatível com o medicamento.")

    def evaluate(self, record: dict) -> list[Achado]:
        return self._rules.avaliar(record)

    def review(self, record: dict) -> dict[str, list[str]]:
        return formatar_revisao(self.evaluate(record))


def _register_default_engines() -> dict[str, type[DeclarativeStrategy]]:
    from .diseases.tb import TuberculosisStrategy

    return {
        "declarativo-v1": DeclarativeStrategy,
        "tb": TuberculosisStrategy,
    }


ENGINES: dict[str, type[DeclarativeStrategy]] = _register_default_engines()


def build_strategy(spec: RoteiroSpec) -> RoteiroStrategy:
    """Factory que resolve o motor compatível com a versão do roteiro."""
    engine_cls = ENGINES.get(spec.motor)
    if engine_cls is None:
        raise ValueError(f"Motor de roteiro desconhecido: {spec.motor}")
    return engine_cls(spec)
