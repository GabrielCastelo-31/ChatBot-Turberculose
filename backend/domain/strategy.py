"""Motor de roteiros versionados: especificações imutáveis, State, Strategy e Factory."""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from .atendimento import InputError, text_value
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

    def to_payload(self) -> dict:
        return {
            "codigo": self.codigo,
            "rotulo": self.rotulo,
            "descricao": self.descricao,
            "campos": list(self.campos),
            "permite_rag": self.permite_rag,
        }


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
            "etapas": [e.to_payload() for e in self.etapas],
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
        etapas_json = definicao.get("etapas") or []
        etapas_por_codigo = {item["codigo"]: item for item in etapas_json}
        if etapas_rows:
            etapas = tuple(
                EtapaSpec(
                    codigo=e["codigo"],
                    rotulo=e.get("rotulo") or etapas_por_codigo[e["codigo"]]["rotulo"],
                    campos=tuple(
                        e["campos"]
                        if "campos" in e and e["campos"] is not None
                        else etapas_por_codigo[e["codigo"]]["campos"]
                    ),
                    permite_rag=bool(e["permite_rag"]),
                    descricao=e.get("descricao", etapas_por_codigo.get(e["codigo"], {}).get("descricao", "")),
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
                for e in etapas_json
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

    @property
    def next_step(self) -> str | None:
        return self.all_steps[self.index + 1] if self.index + 1 < len(self.all_steps) else None

    def allowed_actions(self) -> list[str]:
        """Retorna exclusivamente as transições permitidas por PATCH a partir desta etapa."""
        return list(self.all_steps[self.index:])

    def validate_transition(self, change: dict, target_step: str) -> None:
        if set(change) - {"etapa"} - set(self.spec.campos):
            raise InputError("Campos indisponíveis na etapa atual.")
        if target_step not in self.all_steps[self.index:]:
            raise InputError("Transição de etapa indisponível.")


class RoteiroStrategy(ABC):
    """Interface explícita (Strategy) para motores de execução de roteiros clínicos."""

    spec: RoteiroSpec

    @abstractmethod
    def describe(self, record: dict, *, step: str | None = None) -> dict: ...

    @abstractmethod
    def normalize_field(self, field: str, value, merged: dict): ...

    @abstractmethod
    def validate(self, before: dict, change: dict, after: dict) -> None: ...

    @abstractmethod
    def validate_correction(self, before: dict, step: str, change: dict, after: dict) -> None: ...

    @abstractmethod
    def evaluate(self, record: dict) -> list[Achado]: ...

    @abstractmethod
    def review(self, record: dict) -> dict[str, list[str]]: ...


def _normalize_generic_diagnosis(value) -> dict:
    if not isinstance(value, dict) or len(value) > 30:
        raise InputError("Dados do diagnóstico inválidos.")
    cleaned: dict = {}
    for raw_key, item in value.items():
        key = text_value(raw_key, "Campo de diagnóstico", 64)
        if not key:
            raise InputError("Dados do diagnóstico inválidos.")
        if isinstance(item, str):
            cleaned[key] = text_value(item, f"Diagnóstico ({key})", 200)
        elif isinstance(item, (bool, int, float)) or item is None:
            cleaned[key] = item
        elif isinstance(item, list) and len(item) <= 30:
            cleaned[key] = [
                text_value(entry, f"Diagnóstico ({key})", 120)
                if isinstance(entry, str)
                else entry
                for entry in item
            ]
            if any(not isinstance(entry, (str, bool, int, float)) for entry in cleaned[key]):
                raise InputError("Dados do diagnóstico inválidos.")
        else:
            raise InputError("Dados do diagnóstico inválidos.")
    return cleaned


class DeclarativeStrategy(RoteiroStrategy):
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

    def _allowed_kinds(self, record: dict) -> list[str]:
        kind = record["tipo"]
        locked = self.spec.travar_percurso_apos_transcricao and record["transcrita"]
        return [kind] if locked else list(self.spec.percursos)

    def normalize_field(self, field: str, value, merged: dict):
        if field == "concomitantes":
            return normalize_concomitants(value)
        if field == "diagnostico":
            return _normalize_generic_diagnosis(value)
        return value

    def describe(self, record: dict, *, step: str | None = None) -> dict:
        """Retorna apenas os dados e opções necessários para a etapa solicitada/atual."""
        state = self._state_for(step or record["etapa"])
        kind = record["tipo"]
        fields = set(state.fields)
        opcoes: dict = {}

        if fields & {"tipo", "esquema"}:
            tipos = self._allowed_kinds(record)
            opcoes["tipos"] = tipos
            opcoes["esquemas"] = list(self.spec.esquemas.get(kind, ()))
            opcoes["esquemas_por_percurso"] = {
                percurso: list(self.spec.esquemas.get(percurso, ()))
                for percurso in tipos
            }
        if "documentos" in fields:
            opcoes["checklist"] = [{"codigo": k, "rotulo": v} for k, v in self.spec.checklist]
        if "prescricao" in fields:
            med_names = self.spec.medicamentos.get(kind, ())
            opcoes["medicamentos"] = {n: list(self.spec.concentracoes.get(n, ())) for n in med_names}
            opcoes["formas"] = list(self.spec.formas)
        if "concomitantes" in fields:
            opcoes["concomitantes"] = {**CONCOMITANT_OPTIONS, **self.spec.concomitantes}

        return {
            "etapa_atual": state.spec.to_payload(),
            "proxima_etapa": state.next_step,
            "campos": state.fields,
            "acoes": state.allowed_actions(),
            "opcoes": opcoes,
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
        if after["tipo"] not in self._allowed_kinds(before):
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
