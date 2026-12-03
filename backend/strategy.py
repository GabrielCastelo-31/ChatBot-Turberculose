"""Motor de roteiros versionados: especificações imutáveis, State, Strategy e Factory."""
from dataclasses import dataclass
from typing import Protocol
from .domain import InputError
from .rules import Achado, RegraClinica, formatar_revisao, montar_revisao_padrao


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

    @property
    def initial_step(self) -> str:
        return self.etapas[0].codigo

    @property
    def checklist_keys(self) -> tuple[str, ...]:
        return tuple(key for key, _ in self.checklist)

    def opening_regimens(self) -> dict[str, list[str]]:
        return {percurso: list(self.esquemas.get(percurso, ())) for percurso in self.percursos}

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
        return list(self.all_steps[:min(self.index + 2, len(self.all_steps))])

    def validate_transition(self, change: dict, target_step: str) -> None:
        if "etapa" in change and set(change) - {"etapa"} - set(self.spec.campos):
            raise InputError("Campos indisponíveis na etapa atual.")
        if target_step not in self.allowed_actions():
            raise InputError("Transição de etapa indisponível.")


class RoteiroStrategy(Protocol):
    spec: RoteiroSpec

    def describe(self, record: dict) -> dict: ...
    def validate(self, before: dict, change: dict, after: dict) -> None: ...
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
        return montar_revisao_padrao(self.spec.checklist)

    def _state_for(self, step: str) -> StepState:
        state = self._states.get(step)
        if state is None:
            raise InputError("Etapa indisponível no roteiro.")
        return state

    def describe(self, record: dict) -> dict:
        state = self._state_for(record["etapa"])
        kind = record["tipo"]
        locked = self.spec.travar_percurso_apos_transcricao and record["transcrita"]
        tipos = [kind] if locked else list(self.spec.percursos)
        med_names = self.spec.medicamentos.get(kind, ())
        return {
            "campos": state.fields,
            "acoes": state.allowed_actions(),
            "opcoes": {
                "esquemas": list(self.spec.esquemas.get(kind, ())),
                "medicamentos": {n: list(self.spec.concentracoes.get(n, ())) for n in med_names},
                "formas": list(self.spec.formas),
                "tipos": tipos,
            },
        }

    def validate(self, before: dict, change: dict, after: dict) -> None:
        self._state_for(before["etapa"]).validate_transition(change, after["etapa"])
        allowed = self.describe(before)
        if after["tipo"] not in allowed["opcoes"]["tipos"]:
            raise InputError("Mudança de percurso após transcrição requer definição farmacêutica.")
        regimens = self.spec.esquemas.get(after["tipo"], ())
        if after["esquema"] and after["esquema"] not in regimens:
            raise InputError("Esquema incompatível com o percurso.")
        # Preserva o texto livre da API anterior; opções conhecidas devem ser compatíveis.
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


class TuberculosisStrategy(DeclarativeStrategy):
    """Motor específico de TB/ILTB; ponto de extensão para regras clínicas determinísticas."""


ENGINES: dict[str, type[DeclarativeStrategy]] = {
    "declarativo-v1": DeclarativeStrategy,
    "tb": TuberculosisStrategy,
}


def build_strategy(spec: RoteiroSpec) -> RoteiroStrategy:
    """Factory que resolve o motor compatível com a versão do roteiro."""
    engine_cls = ENGINES.get(spec.motor)
    if engine_cls is None:
        raise ValueError(f"Motor de roteiro desconhecido: {spec.motor}")
    return engine_cls(spec)


def default_tb_v1_spec() -> RoteiroSpec:
    """Fixture canônica de TB/ILTB v1 para testes em memória sem banco."""
    rh = "Rifampicina + Isoniazida"
    rhz = rh + " + Pirazinamida"
    rhze = rhz + " + Etambutol"
    hp = "Isoniazida + Rifapentina"
    return RoteiroSpec(
        id="tb-v1",
        doenca_codigo="tb",
        versao=1,
        motor="tb",
        status="publicado",
        etapas=(
            EtapaSpec(
                "dados",
                "Dados mínimos",
                ("tipo", "situacao", "esquema", "idade", "peso"),
                False,
                "Informe idade e peso, se estiverem disponíveis.",
            ),
            EtapaSpec(
                "documentos",
                "Documentos",
                ("documentos",),
                False,
                "Qual é o estado de cada documento apresentado? A ausência permite continuar o registro.",
            ),
            EtapaSpec(
                "prescricao",
                "Prescrição",
                ("prescricao",),
                True,
                "Transcreva a prescrição e registre os horários prescrito e planejado.",
            ),
            EtapaSpec(
                "revisao",
                "Revisão",
                (),
                True,
                "Confira o registro, as pendências e as limitações da revisão.",
            ),
        ),
        percursos=("tb", "iltb"),
        checklist=(
            ("foto", "Documento com foto"),
            ("sus", "Cartão do SUS"),
            ("prescricao", "Prescrição"),
        ),
        esquemas={"tb": ("RHZE", "RHZ", "RH"), "iltb": ("3HP", "6H", "9H", "4R")},
        formas=("Comprimido", "Cápsula", "Suspensão"),
        medicamentos={
            "tb": (rhze, rhz, rh, "Rifampicina", "Isoniazida", "Pirazinamida", "Etambutol"),
            "iltb": ("Isoniazida", "Rifampicina", "Rifapentina", hp),
        },
        concentracoes={
            rhze: ("150/75/400/275 mg",),
            rhz: ("75/50/150 mg",),
            rh: ("300/150 mg", "150/75 mg", "75/50 mg"),
            "Rifampicina": ("300 mg", "20 mg/mL"),
            "Isoniazida": ("300 mg", "100 mg"),
            "Pirazinamida": ("500 mg",),
            "Etambutol": ("400 mg",),
            "Rifapentina": ("150 mg",),
            hp: ("300/300 mg",),
        },
    )
