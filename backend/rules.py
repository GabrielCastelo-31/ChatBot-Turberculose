"""Regras clínicas e documentais componíveis (padrão Composite)."""
from dataclasses import dataclass
from typing import Literal, Protocol

DEFAULT_CHECKLIST_ITEMS = (
    ("foto", "Documento com foto"),
    ("sus", "Cartão do SUS"),
    ("prescricao", "Prescrição"),
)
MED_REQUIRED_FIELDS = (
    ("nome", "nome"),
    ("forma", "forma"),
    ("concentracao", "concentração"),
    ("dose", "dose"),
    ("frequencia", "frequência"),
    ("duracao", "duração"),
)


@dataclass(frozen=True)
class Achado:
    regra_id: str
    tipo: Literal["pendencia", "limitacao", "alerta"]
    mensagem: str
    fonte: str = ""


class RegraClinica(Protocol):
    def avaliar(self, record: dict) -> list[Achado]: ...


class GrupoDeRegras:
    """Composite que agrega regras folha ou subgrupos sob a mesma interface."""

    def __init__(self, regras: list[RegraClinica] | tuple[RegraClinica, ...]):
        self.regras = tuple(regras)

    def avaliar(self, record: dict) -> list[Achado]:
        achados: list[Achado] = []
        for regra in self.regras:
            achados.extend(regra.avaliar(record))
        return achados


class RegraLimitacoesPrototipo:
    def avaliar(self, record: dict) -> list[Achado]:
        return [
            Achado(
                regra_id="PROTO-ESCOPO-01",
                tipo="limitacao",
                mensagem="Esquema, dose, interações e segurança clínica não foram avaliados neste protótipo.",
                fonte="Requisitos v0.2 (RT-02)",
            ),
            Achado(
                regra_id="PROTO-VALIDADE-01",
                tipo="limitacao",
                mensagem="Prazo de validade da receita depende das diretrizes aplicáveis e da revisão profissional.",
                fonte="Protocolo de Cuidado Farmacêutico TB/ILTB, seção 8.4.2",
            ),
        ]


class RegraDadosAntropometricos:
    def avaliar(self, record: dict) -> list[Achado]:
        if record["idade"] is None or record["peso"] is None:
            return [
                Achado(
                    regra_id="CLIN-ANTROP-01",
                    tipo="limitacao",
                    mensagem="Dose não avaliável: idade ou peso ausente.",
                    fonte="Requisitos v0.2 (US-005 / RT-02)",
                )
            ]
        return []


class RegraChecklistDocumentos:
    def __init__(self, itens: tuple[tuple[str, str], ...] = DEFAULT_CHECKLIST_ITEMS):
        self.itens = itens

    def avaliar(self, record: dict) -> list[Achado]:
        achados: list[Achado] = []
        for key, label in self.itens:
            estado = record["documentos"].get(key, "nao_informado")
            if estado != "presente":
                achados.append(
                    Achado(
                        regra_id=f"DOC-CHECKLIST-{key.upper()}",
                        tipo="pendencia",
                        mensagem=f"{label}: {estado.replace('_', ' ')}.",
                        fonte="Requisitos v0.2 (US-003)",
                    )
                )
        return achados


class RegraCabecalhoPrescricao:
    def avaliar(self, record: dict) -> list[Achado]:
        p = record["prescricao"]
        achados: list[Achado] = []
        for key, label in (("prescritor", "Prescritor"), ("emissao", "Data de emissão")):
            if not p[key]:
                achados.append(
                    Achado(
                        regra_id=f"RX-{key.upper()}",
                        tipo="pendencia",
                        mensagem=f"Prescrição: {label.lower()} não informado.",
                        fonte="Requisitos v0.2 (US-012)",
                    )
                )
        if p["vias"] is None or p["vias"] < 2:
            achados.append(
                Achado(
                    regra_id="RX-VIAS",
                    tipo="pendencia",
                    mensagem="Prescrição: duas vias não confirmadas.",
                    fonte="Etapas do Assistente de Dispensação",
                )
            )
        if not p["medicamentos"]:
            achados.append(
                Achado(
                    regra_id="RX-SEM-MEDICAMENTOS",
                    tipo="pendencia",
                    mensagem="Prescrição: nenhum medicamento registrado.",
                    fonte="Requisitos v0.2 (US-012)",
                )
            )
        return achados


class RegraItensMedicamentos:
    def avaliar(self, record: dict) -> list[Achado]:
        achados: list[Achado] = []
        for i, med in enumerate(record["prescricao"]["medicamentos"], 1):
            for key, label in MED_REQUIRED_FIELDS:
                if not med[key]:
                    achados.append(
                        Achado(
                            regra_id=f"RX-MED-{key.upper()}",
                            tipo="pendencia",
                            mensagem=f"Medicamento {i}: {label} não informado.",
                            fonte="Requisitos v0.2 (US-012)",
                        )
                    )
            if med["horario_prescrito"] and med["horario_planejado"]:
                if med["horario_prescrito"] != med["horario_planejado"]:
                    achados.append(
                        Achado(
                            regra_id="RX-MED-APRAZAMENTO-DIVERGENTE",
                            tipo="pendencia",
                            mensagem=f"Medicamento {i}: horário planejado diverge do prescrito; revisar aprazamento.",
                            fonte="Requisitos v0.2 (US-012)",
                        )
                    )
            else:
                achados.append(
                    Achado(
                        regra_id="RX-MED-APRAZAMENTO-NAO-AVALIAVEL",
                        tipo="limitacao",
                        mensagem=f"Medicamento {i}: aprazamento não comparável sem os dois horários.",
                        fonte="Requisitos v0.2 (US-012 / RT-02)",
                    )
                )
        return achados


class RegraValidadePrescricao:
    def __init__(self, prescricao_doc_key: str = "prescricao"):
        self.prescricao_doc_key = prescricao_doc_key

    def avaliar(self, record: dict) -> list[Achado]:
        validade = record["prescricao"]["validade_profissional"]
        if validade == "pendente":
            return [
                Achado(
                    regra_id="RX-VALIDADE-PENDENTE",
                    tipo="pendencia",
                    mensagem="Validade da prescrição: revisão profissional pendente.",
                    fonte="Protocolo de Cuidado Farmacêutico TB/ILTB, seção 8.4.2",
                )
            ]
        if validade == "irregular":
            return [
                Achado(
                    regra_id="RX-VALIDADE-IRREGULAR",
                    tipo="pendencia",
                    mensagem="Validade da prescrição: marcada irregular pelo profissional.",
                    fonte="Protocolo de Cuidado Farmacêutico TB/ILTB, seção 8.4.2",
                )
            ]
        if (
            self.prescricao_doc_key in record["documentos"]
            and record["documentos"][self.prescricao_doc_key] != "presente"
        ):
            return [
                Achado(
                    regra_id="RX-VALIDADE-SEM-PRESCRICAO",
                    tipo="pendencia",
                    mensagem="Validade marcada regular sem prescrição presente; confirmar a conferência documental.",
                    fonte="Requisitos v0.2 (US-003 / US-012)",
                )
            ]
        return []


def montar_revisao_padrao(
    checklist_itens: tuple[tuple[str, str], ...] = DEFAULT_CHECKLIST_ITEMS,
) -> GrupoDeRegras:
    pilar_limitacoes = GrupoDeRegras((RegraLimitacoesPrototipo(), RegraDadosAntropometricos()))
    pilar_documental = GrupoDeRegras(
        (
            RegraChecklistDocumentos(checklist_itens),
            RegraCabecalhoPrescricao(),
            RegraItensMedicamentos(),
            RegraValidadePrescricao(),
        )
    )
    return GrupoDeRegras((pilar_limitacoes, pilar_documental))


def formatar_revisao(achados: list[Achado]) -> dict[str, list[str]]:
    pendencias = [a.mensagem for a in achados if a.tipo in ("pendencia", "alerta")]
    limitacoes = [a.mensagem for a in achados if a.tipo == "limitacao"]
    return {"pendencias": pendencias, "limitacoes": limitacoes}
