from typing import Callable, Protocol

from .domain import FIELD_KEYS, InputError, normalize, review, text_value
from .strategy import STRATEGIES

CONTEXT = {"ator": "profissional-demo", "unidade": "unidade-demo"}


class Repository(Protocol):
    def create(self, record: dict, request_id=None) -> dict: ...
    def get(self, key: str) -> dict: ...
    def list(self) -> list[dict]: ...
    def change(self, key: str, apply: Callable[[dict], dict], request_id=None) -> dict: ...


def detail(record):
    return {**record, "contexto_demo": CONTEXT, "revisao": review(record),
            **STRATEGIES[record["roteiro"]].describe(record)}


class Atendimento:
    def __init__(self, repository: Repository):
        self.repo = repository

    def create(self, payload, request_id=None):
        if not isinstance(payload, dict) or set(payload) - {"tipo", "situacao", "esquema"}:
            raise InputError("Selecione tipo de cuidado e situação do tratamento.")
        record = normalize({k: payload[k] for k in ("tipo", "situacao") if k in payload})
        record.update(roteiro="tb-v1", etapa="dados", esquema=text_value(payload.get("esquema", ""), "Esquema"), transcrita=False)
        STRATEGIES[record["roteiro"]].validate(record, {}, record)
        return detail(self.repo.create(record, request_id))

    def get(self, key):
        return detail(self.repo.get(key))

    def update(self, key, payload, request_id=None):
        if not isinstance(payload, dict) or not payload or set(payload) - FIELD_KEYS - {"etapa", "esquema"}:
            raise InputError("Campos de atualização inválidos.")

        def apply(before):
            merged = {**before, **payload}
            for field in ("documentos", "prescricao"):
                if isinstance(payload.get(field), dict):
                    merged[field] = {**before[field], **payload[field]}
            if merged["tipo"] != before["tipo"] and "esquema" not in payload:
                merged["esquema"] = ""
            merged.update(normalize({k: merged[k] for k in FIELD_KEYS}))
            merged["esquema"] = text_value(merged["esquema"], "Esquema")
            STRATEGIES[before["roteiro"]].validate(before, payload, merged)
            merged["transcrita"] = before["transcrita"] or merged["prescricao"] != normalize(
                {"tipo": merged["tipo"], "situacao": merged["situacao"]})["prescricao"]
            return merged

        return detail(self.repo.change(key, apply, request_id))
