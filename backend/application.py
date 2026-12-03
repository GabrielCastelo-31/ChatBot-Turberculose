from typing import Callable, Iterable, Protocol
from .domain import FIELD_KEYS, InputError, empty_prescription, normalize, text_value
from .strategy import RoteiroSpec, RoteiroStrategy, build_strategy, default_tb_v1_spec

CONTEXT = {"ator": "profissional-demo", "unidade": "unidade-demo"}


class Repository(Protocol):
    def create(self, record: dict, request_id=None) -> dict: ...
    def get(self, key: str) -> dict: ...
    def list(self) -> list[dict]: ...
    def change(self, key: str, apply: Callable[[dict], dict], request_id=None) -> dict: ...


class RoteiroCatalog(Protocol):
    def get(self, roteiro_id: str) -> RoteiroSpec: ...
    def get_vigente(self, doenca_codigo: str) -> RoteiroSpec: ...


class MemoryRoteiroCatalog:
    """Adaptador em memória de catálogo de roteiros para testes e composição isolada."""

    def __init__(self, specs: Iterable[RoteiroSpec]):
        self._by_id = {spec.id: spec for spec in specs}

    def get(self, roteiro_id: str) -> RoteiroSpec:
        return self._by_id[roteiro_id]

    def get_vigente(self, doenca_codigo: str) -> RoteiroSpec:
        for spec in self._by_id.values():
            if spec.doenca_codigo == doenca_codigo and spec.status == "publicado":
                return spec
        raise InputError("Roteiro vigente não encontrado para a doença informada.")


class CachedRoteiroCatalog:
    """Decorator que cacheia em memória apenas versões publicadas (imutáveis) de roteiros."""

    def __init__(self, inner: RoteiroCatalog):
        self._inner = inner
        self._cache: dict[str, RoteiroSpec] = {}

    def get(self, roteiro_id: str) -> RoteiroSpec:
        cached = self._cache.get(roteiro_id)
        if cached is not None:
            return cached
        spec = self._inner.get(roteiro_id)
        if spec.status == "publicado":
            self._cache[roteiro_id] = spec
        return spec

    def get_vigente(self, doenca_codigo: str) -> RoteiroSpec:
        spec = self._inner.get_vigente(doenca_codigo)
        if spec.status == "publicado":
            self._cache[spec.id] = spec
        return spec


class Atendimento:
    """Facade dos casos de uso do atendimento farmacêutico."""

    def __init__(self, repository: Repository, catalog: RoteiroCatalog | None = None):
        self.repo = repository
        self.catalog = catalog or MemoryRoteiroCatalog((default_tb_v1_spec(),))

    def _strategy(self, roteiro_id: str) -> RoteiroStrategy:
        return build_strategy(self.catalog.get(roteiro_id))

    def _detail(self, record: dict, strategy: RoteiroStrategy | None = None) -> dict:
        active = strategy or self._strategy(record["roteiro"])
        return {
            **record,
            "contexto_demo": CONTEXT,
            "revisao": active.review(record),
            **active.describe(record),
        }

    def opening_options(self, doenca: str = "tb") -> dict:
        spec = self.catalog.get_vigente(text_value(doenca, "Doença"))
        return {"esquemas": spec.opening_regimens()}

    def list(self) -> list[dict]:
        return self.repo.list()

    def create(self, payload, request_id=None):
        if not isinstance(payload, dict) or set(payload) - {"doenca", "tipo", "situacao", "esquema"}:
            raise InputError("Selecione tipo de cuidado e situação do tratamento.")
        doenca = text_value(payload.get("doenca", "tb"), "Doença")
        spec = self.catalog.get_vigente(doenca)
        strategy = build_strategy(spec)
        record = normalize(
            {k: payload[k] for k in ("tipo", "situacao") if k in payload},
            allowed_kinds=spec.percursos,
            checklist_keys=spec.checklist_keys,
        )
        record.update(
            roteiro=spec.id,
            etapa=spec.initial_step,
            esquema=text_value(payload.get("esquema", ""), "Esquema"),
            transcrita=False,
        )
        strategy.validate(record, {}, record)
        return self._detail(self.repo.create(record, request_id), strategy)

    def get(self, key):
        return self._detail(self.repo.get(key))

    def update(self, key, payload, request_id=None):
        if not isinstance(payload, dict) or not payload or set(payload) - FIELD_KEYS - {"etapa", "esquema"}:
            raise InputError("Campos de atualização inválidos.")

        def apply(before):
            spec = self.catalog.get(before["roteiro"])
            strategy = build_strategy(spec)
            merged = {**before, **payload}
            for field in ("documentos", "prescricao"):
                if isinstance(payload.get(field), dict):
                    merged[field] = {**before[field], **payload[field]}
            if merged["tipo"] != before["tipo"] and "esquema" not in payload:
                merged["esquema"] = ""
            merged.update(
                normalize(
                    {k: merged[k] for k in FIELD_KEYS},
                    allowed_kinds=spec.percursos,
                    checklist_keys=spec.checklist_keys,
                )
            )
            merged["esquema"] = text_value(merged["esquema"], "Esquema")
            strategy.validate(before, payload, merged)
            merged["transcrita"] = before["transcrita"] or merged["prescricao"] != empty_prescription()
            return merged

        return self._detail(self.repo.change(key, apply, request_id))
