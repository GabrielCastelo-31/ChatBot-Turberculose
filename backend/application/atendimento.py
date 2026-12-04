from __future__ import annotations
import json
from dataclasses import dataclass
from hashlib import sha256
from typing import Callable, Iterable, Protocol
from uuid import UUID
from ..domain.atendimento import (
    FIELD_KEYS,
    ConflictError,
    InputError,
    empty_prescription,
    normalize,
    text_value,
)
from ..domain.concomitants import EMPTY_CONCOMITANTS
from ..domain.strategy import RoteiroSpec, RoteiroStrategy, build_strategy

DEFAULT_DISEASE = "tb"


@dataclass(frozen=True)
class WriteRequest:
    id: UUID
    signature: str

    @classmethod
    def from_payload(cls, key, payload):
        if key is None:
            return None
        digest = sha256(json.dumps(payload, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
        return cls(key, digest)


class Repository(Protocol):
    def create(self, record: dict, request_id=None) -> dict: ...
    def get(self, key: str) -> dict: ...
    def list(self) -> list[dict]: ...
    def change(self, key: str, apply: Callable[[dict], dict], request_id=None, *, correction=None) -> dict: ...
    def corrections(self, key: str) -> list[dict]: ...


class RoteiroCatalog(Protocol):
    def get(self, roteiro_id: str) -> RoteiroSpec: ...
    def get_vigente(self, doenca_codigo: str | None = None) -> RoteiroSpec: ...


class MemoryRoteiroCatalog:
    """Adaptador em memória de catálogo de roteiros para testes e composição isolada."""

    def __init__(self, specs: Iterable[RoteiroSpec]):
        self._by_id = {spec.id: spec for spec in specs}

    def get(self, roteiro_id: str) -> RoteiroSpec:
        return self._by_id[roteiro_id]

    def get_vigente(self, doenca_codigo: str | None = None) -> RoteiroSpec:
        for spec in self._by_id.values():
            if spec.status == "publicado" and (doenca_codigo is None or spec.doenca_codigo == doenca_codigo):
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

    def get_vigente(self, doenca_codigo: str | None = None) -> RoteiroSpec:
        spec = self._inner.get_vigente(doenca_codigo)
        if spec.status == "publicado":
            self._cache[spec.id] = spec
        return spec


def opening_metadata(spec: RoteiroSpec) -> dict:
    return {"doenca": spec.doenca_codigo, "esquemas": spec.opening_regimens(), **spec.metadata_payload()}


def opening_options(catalog: RoteiroCatalog, doenca: str | None = None) -> dict:
    code = text_value(doenca, "Doença") if doenca is not None else DEFAULT_DISEASE
    return opening_metadata(catalog.get_vigente(code))


class Atendimento:
    """Facade dos casos de uso do atendimento farmacêutico."""

    def __init__(self, repository: Repository, catalog: RoteiroCatalog):
        self.repo = repository
        self.catalog = catalog

    def _strategy(self, roteiro_id: str) -> RoteiroStrategy:
        return build_strategy(self.catalog.get(roteiro_id))

    def _detail(self, record: dict) -> dict:
        active = self._strategy(record["roteiro"])
        return {
            **record,
            "revisao": active.review(record),
            **active.describe(record),
        }

    def opening_options(self, doenca: str | None = None) -> dict:
        return opening_options(self.catalog, doenca)

    def list(self) -> list[dict]:
        return self.repo.list()

    def create(self, payload, request_id=None):
        if not isinstance(payload, dict) or set(payload) - {"doenca", "tipo", "situacao", "esquema"}:
            raise InputError("Selecione tipo de cuidado e situação do tratamento.")
        raw_doenca = payload.get("doenca")
        code = text_value(raw_doenca, "Doença") if raw_doenca is not None else DEFAULT_DISEASE
        spec = self.catalog.get_vigente(code)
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
            diagnostico={},
            concomitantes=EMPTY_CONCOMITANTS,
            revisao_registro=0,
        )
        strategy.validate(record, {}, record)
        return self._detail(self.repo.create(record, request_id))

    def get(self, key):
        return self._detail(self.repo.get(key))

    def update(self, key, payload, request_id=None, *, expected=None):
        return self._write(key, payload, request_id, expected)

    def correct(self, key, step, payload, expected, request_id=None):
        if not isinstance(payload, dict):
            raise InputError("Campos de atualização inválidos.")
        if "etapa" in payload:
            raise InputError("A correção preserva a etapa atual.")
        return self._write(key, payload, request_id, expected, step)

    def corrections(self, key):
        return self.repo.corrections(key)

    def _write(self, key, payload, request_id, expected, correction=None):
        additional = {"etapa", "esquema", "diagnostico", "concomitantes"}
        if not isinstance(payload, dict) or not payload or set(payload) - FIELD_KEYS - additional:
            raise InputError("Campos de atualização inválidos.")

        def apply(before):
            if expected is not None and before["revisao_registro"] != expected:
                raise ConflictError("O atendimento foi atualizado. Recarregue antes de alterar.")
            spec = self.catalog.get(before["roteiro"])
            strategy = build_strategy(spec)
            merged = {**before, **payload}
            for field in ("documentos", "prescricao", "diagnostico"):
                if isinstance(payload.get(field), dict):
                    merged[field] = {**before[field], **payload[field]}
            if merged["tipo"] != before["tipo"]:
                if "esquema" not in payload:
                    merged["esquema"] = ""
                if "diagnostico" not in payload:
                    merged["diagnostico"] = {}
            if "diagnostico" in payload:
                merged["diagnostico"] = strategy.normalize_field("diagnostico", merged["diagnostico"], merged)
            if "concomitantes" in payload:
                merged["concomitantes"] = strategy.normalize_field("concomitantes", merged["concomitantes"], merged)
            merged.update(
                normalize(
                    {k: merged[k] for k in FIELD_KEYS},
                    allowed_kinds=spec.percursos,
                    checklist_keys=spec.checklist_keys,
                )
            )
            merged["esquema"] = text_value(merged["esquema"], "Esquema")
            if correction:
                strategy.validate_correction(before, correction, payload, merged)
            else:
                strategy.validate(before, payload, merged)
            merged["transcrita"] = before["transcrita"] or merged["prescricao"] != empty_prescription()
            merged["revisao_registro"] += 1
            return merged

        return self._detail(self.repo.change(key, apply, request_id, correction=correction))
