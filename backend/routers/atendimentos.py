"""Rotas HTTP de atendimentos farmacêuticos e correções auditadas."""
from typing import Annotated, Any, Literal
from uuid import UUID
from fastapi import APIRouter, Header
from pydantic import BaseModel, ConfigDict, Field
from ..application.atendimento import WriteRequest
from ..dependencies import CareServiceDep

router = APIRouter(prefix="/api/atendimentos", tags=["atendimentos"])


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Opening(Model):
    doenca: str | None = None
    tipo: str
    situacao: Literal["inicio", "curso", "concluido"]
    esquema: str = ""


class Medication(Model):
    nome: str = ""
    forma: str = ""
    concentracao: str = ""
    dose: str = ""
    frequencia: str = ""
    duracao: str = ""
    horario_prescrito: str = ""
    horario_planejado: str = ""


class Prescription(Model):
    prescritor: str = ""
    emissao: str = ""
    vias: int | str | None = None
    medicamentos: list[Medication] = []
    validade_profissional: Literal["pendente", "regular", "irregular"] = "pendente"


class Concomitant(Model):
    categoria: Literal["medicamento", "alimento", "produto_saude"]
    entrada_original: str = Field(max_length=200)
    concentracao: str = ""
    quantidade_por_tomada: str = Field(default="", max_length=40)
    unidade_tomada: str = Field(default="", max_length=40)
    horarios: list[str] = Field(default_factory=list, max_length=24)
    frequencia: str = "NAO_INFORMADA"
    texto_frequencia: str = ""
    confirmada: bool = False


class Concomitants(Model):
    estado: Literal["nao_informado", "nao_usa", "em_uso"]
    itens: list[Concomitant] = Field(default_factory=list, max_length=40)


class Answers(Model):
    tipo: str | None = None
    situacao: Literal["inicio", "curso", "concluido"] | None = None
    esquema: str | None = None
    idade: int | str | None = None
    peso: float | str | None = None
    documentos: dict[str, Literal["presente", "ausente", "incompleto", "nao_informado"]] | None = None
    prescricao: Prescription | None = None
    diagnostico: dict[str, Any] | None = None
    concomitantes: Concomitants | None = None


class Patch(Answers):
    etapa: str | None = None
    revisao_registro: int | None = Field(default=None, ge=0)


class Correction(Model):
    etapa: str = Field(min_length=1, max_length=64)
    revisao_registro: int = Field(ge=0)
    respostas: Answers


class Summary(Model):
    id: str
    tipo: str
    situacao: str


class ListItem(Summary):
    etapa: str
    rotulo_percurso: str
    rotulo_etapa: str


class StageMeta(Model):
    codigo: str
    rotulo: str
    descricao: str
    campos: list[str]
    permite_rag: bool


class StageContext(Model):
    etapa: str
    etapa_atual: StageMeta
    proxima_etapa: str | None
    campos: list[str]
    acoes: list[str]
    opcoes: dict[str, Any]


class Detail(Summary):
    roteiro: str
    esquema: str
    etapa: str
    etapa_atual: StageMeta
    proxima_etapa: str | None
    idade: int | None
    peso: float | None
    documentos: dict[str, str]
    prescricao: Prescription
    transcrita: bool
    revisao: dict[str, list[str]]
    revisao_registro: int
    diagnostico: dict[str, Any]
    concomitantes: dict[str, Any]
    campos: list[str]
    acoes: list[str]
    opcoes: dict[str, Any]


@router.get("", response_model=list[ListItem])
def list_records(service: CareServiceDep):
    return service.list()


@router.post("", status_code=201, response_model=Detail)
def create(
    payload: Opening,
    service: CareServiceDep,
    idempotency_key: Annotated[UUID | None, Header()] = None,
):
    data = payload.model_dump()
    return service.create(data, WriteRequest.from_payload(idempotency_key, data))


@router.get("/{key}", response_model=Detail)
def get(key: str, service: CareServiceDep):
    return service.get(key)


@router.get("/{key}/etapas/{step}", response_model=StageContext)
def stage_context(key: str, step: str, service: CareServiceDep):
    return service.stage_context(key, step)


@router.patch("/{key}", response_model=Detail)
def patch(
    key: str,
    payload: Patch,
    service: CareServiceDep,
    idempotency_key: Annotated[UUID | None, Header()] = None,
):
    data = payload.model_dump(exclude_unset=True, exclude={"revisao_registro"})
    stamp = WriteRequest.from_payload(idempotency_key, payload.model_dump(exclude_unset=True))
    return service.update(key, data, stamp, expected=payload.revisao_registro)


@router.post("/{key}/correcoes", response_model=Detail)
def correct(
    key: str,
    payload: Correction,
    service: CareServiceDep,
    idempotency_key: Annotated[UUID | None, Header()] = None,
):
    stamp = WriteRequest.from_payload(idempotency_key, payload.model_dump(exclude_unset=True))
    return service.correct(
        key,
        payload.etapa,
        payload.respostas.model_dump(exclude_unset=True),
        payload.revisao_registro,
        stamp,
    )


@router.get("/{key}/correcoes")
def corrections(key: str, service: CareServiceDep):
    return service.corrections(key)
