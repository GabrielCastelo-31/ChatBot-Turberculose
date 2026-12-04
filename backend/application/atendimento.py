from __future__ import annotations
import json
from dataclasses import dataclass
from hashlib import sha256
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
from .ports import CmedCatalog, Repository, RoteiroCatalog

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


class CachedRoteiroCatalog(RoteiroCatalog):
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
    return {
        "codigo": spec.id,
        "doenca": spec.doenca_codigo,
        "esquemas": spec.opening_regimens(),
        **spec.metadata_payload(),
    }


def opening_options(catalog: RoteiroCatalog, doenca: str | None = None) -> dict:
    code = text_value(doenca, "Doença") if doenca is not None else DEFAULT_DISEASE
    return opening_metadata(catalog.get_vigente(code))


def roteiro_metadata(catalog: RoteiroCatalog, roteiro_id: str) -> dict:
    code = text_value(roteiro_id, "Roteiro", 64)
    return opening_metadata(catalog.get(code))


class Atendimento:
    """Facade dos casos de uso do atendimento farmacêutico."""

    def __init__(
        self,
        repository: Repository,
        catalog: RoteiroCatalog,
        cmed: CmedCatalog | None = None,
    ):
        self.repo = repository
        self.catalog = catalog
        self.cmed = cmed

    def _strategy(self, roteiro_id: str) -> RoteiroStrategy:
        return build_strategy(self.catalog.get(roteiro_id))

    def _detail(self, record: dict) -> dict:
        active = self._strategy(record["roteiro"])
        return {
            **record,
            "revisao": active.review(record),
            **active.describe(record),
        }

    def _enrich_concomitants(self, concomitants: dict) -> dict:
        if self.cmed is None:
            return concomitants
        enriched_items = []
        for item in concomitants["itens"]:
            resolved = (
                self.cmed.resolve_term(item["entrada_original"])
                if item["categoria"] == "medicamento"
                else None
            )
            enriched_items.append(
                {
                    **item,
                    "catalogo": (
                        {
                            "termo": resolved["termo"],
                            "tipo_termo": resolved["tipo_termo"],
                            "principio_ativo": resolved["principio_ativo"],
                            "origem": resolved["origem"],
                        }
                        if resolved
                        else None
                    ),
                }
            )
        return {**concomitants, "itens": enriched_items}

    def opening_options(self, doenca: str | None = None) -> dict:
        return opening_options(self.catalog, doenca)

    def stage_context(self, key: str, step: str) -> dict:
        """Retorna exclusivamente campos e opções necessários para uma etapa específica."""
        record = self.repo.get(key)
        active = self._strategy(record["roteiro"])
        return {"etapa": step, **active.describe(record, step=step)}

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
            route_changed = "tipo" in payload and payload["tipo"] != before["tipo"]
            for field in ("documentos", "prescricao"):
                if isinstance(payload.get(field), dict):
                    merged[field] = {**before[field], **payload[field]}
            if route_changed:
                if "esquema" not in payload:
                    merged["esquema"] = ""
                raw_diag = payload.get("diagnostico", {})
                merged["diagnostico"] = dict(raw_diag) if isinstance(raw_diag, dict) else raw_diag
            elif isinstance(payload.get("diagnostico"), dict):
                merged["diagnostico"] = {**before["diagnostico"], **payload["diagnostico"]}
            if "diagnostico" in payload:
                merged["diagnostico"] = strategy.normalize_field("diagnostico", merged["diagnostico"], merged)
            if "concomitantes" in payload:
                normalized_conc = strategy.normalize_field("concomitantes", merged["concomitantes"], merged)
                merged["concomitantes"] = self._enrich_concomitants(normalized_conc)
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
