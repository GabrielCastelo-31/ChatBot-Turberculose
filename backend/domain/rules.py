"""Regras clínicas e documentais componíveis (padrão Composite), sem acoplamento a doença específica."""
from dataclasses import dataclass
from typing import Literal, Protocol
from .medicine_names import extract_principles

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


class RegraLimitacoesConfiguradas:
    """Emite as limitações declaradas na versão do roteiro (vindo do PostgreSQL)."""

    def __init__(self, limitacoes: tuple[str, ...], fonte: str = ""):
        self.limitacoes = limitacoes
        self.fonte = fonte

    def avaliar(self, record: dict) -> list[Achado]:
        return [
            Achado(
                regra_id=f"ROTEIRO-LIMITACAO-{i:02d}",
                tipo="limitacao",
                mensagem=mensagem,
                fonte=self.fonte,
            )
            for i, mensagem in enumerate(self.limitacoes, start=1)
        ]


class RegraDadosAntropometricos:
    def __init__(self, fonte: str = ""):
        self.fonte = fonte

    def avaliar(self, record: dict) -> list[Achado]:
        if record["idade"] is None or record["peso"] is None:
            return [
                Achado(
                    regra_id="CLIN-ANTROP-01",
                    tipo="limitacao",
                    mensagem="Dose não avaliável: idade ou peso ausente.",
                    fonte=self.fonte,
                )
            ]
        return []


class RegraChecklistDocumentos:
    def __init__(self, itens: tuple[tuple[str, str], ...]):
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
                    )
                )
        return achados


class RegraCabecalhoPrescricao:
    def __init__(self, vias_minimas: int = 2):
        self.vias_minimas = vias_minimas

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
                    )
                )
        if self.vias_minimas > 0 and (p["vias"] is None or p["vias"] < self.vias_minimas):
            msg = (
                "Prescrição: duas vias não confirmadas."
                if self.vias_minimas == 2
                else f"Prescrição: mínimo de {self.vias_minimas} via(s) não confirmado."
            )
            achados.append(Achado(regra_id="RX-VIAS", tipo="pendencia", mensagem=msg))
        if not p["medicamentos"]:
            achados.append(
                Achado(
                    regra_id="RX-SEM-MEDICAMENTOS",
                    tipo="pendencia",
                    mensagem="Prescrição: nenhum medicamento registrado.",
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
                        )
                    )
            if med["horario_prescrito"] and med["horario_planejado"]:
                if med["horario_prescrito"] != med["horario_planejado"]:
                    achados.append(
                        Achado(
                            regra_id="RX-MED-APRAZAMENTO-DIVERGENTE",
                            tipo="pendencia",
                            mensagem=f"Medicamento {i}: horário planejado diverge do prescrito; revisar aprazamento.",
                        )
                    )
            else:
                achados.append(
                    Achado(
                        regra_id="RX-MED-APRAZAMENTO-NAO-AVALIAVEL",
                        tipo="limitacao",
                        mensagem=f"Medicamento {i}: aprazamento não comparável sem os dois horários.",
                    )
                )
        return achados


class RegraValidadePrescricao:
    def __init__(self, prescricao_doc_key: str = "prescricao", fonte: str = ""):
        self.prescricao_doc_key = prescricao_doc_key
        self.fonte = fonte

    def avaliar(self, record: dict) -> list[Achado]:
        validade = record["prescricao"]["validade_profissional"]
        if validade == "pendente":
            return [
                Achado(
                    regra_id="RX-VALIDADE-PENDENTE",
                    tipo="pendencia",
                    mensagem="Validade da prescrição: revisão profissional pendente.",
                    fonte=self.fonte,
                )
            ]
        if validade == "irregular":
            return [
                Achado(
                    regra_id="RX-VALIDADE-IRREGULAR",
                    tipo="pendencia",
                    mensagem="Validade da prescrição: marcada irregular pelo profissional.",
                    fonte=self.fonte,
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
                )
            ]
        return []


class RegraConcomitantes:
    """Revisa preenchimento, identificação por princípio ativo e duplicidades (US-008)."""

    def __init__(self, fonte: str = ""):
        self.fonte = fonte

    def avaliar(self, record: dict) -> list[Achado]:
        concomitants = record.get("concomitantes", {"estado": "nao_informado", "itens": []})
        if concomitants["estado"] == "nao_informado":
            return [
                Achado(
                    "CONC-SITUACAO",
                    "pendencia",
                    "Confirme a situação de uso concomitante.",
                    self.fonte,
                )
            ]
        if concomitants["estado"] == "nao_usa":
            return []
        if not concomitants["itens"]:
            return [
                Achado(
                    "CONC-ITENS",
                    "pendencia",
                    "Registre os itens de uso concomitante.",
                    self.fonte,
                )
            ]
        seen: dict[str, str] = {}
        for med in record["prescricao"]["medicamentos"]:
            for principle in extract_principles(med.get("nome", "")):
                seen.setdefault(principle, "prescrição")

        findings: list[Achado] = []
        for i, item in enumerate(concomitants["itens"], 1):
            label = f"Concomitante {i}"
            if item["categoria"] == "medicamento":
                catalog = item.get("catalogo") or {}
                principio_ativo = catalog.get("principio_ativo", "")
                substances = catalog.get("substancias", [])
                if principio_ativo:
                    principles = sorted(extract_principles(principio_ativo))
                elif substances:
                    principles = sorted({s["principio"] for s in substances if s.get("principio")})
                else:
                    findings.append(
                        Achado(
                            "CONC-IDENTIFICAR",
                            "limitacao",
                            f"{label}: princípio ativo pendente de confirmação no catálogo.",
                            self.fonte,
                        )
                    )
                    principles = sorted(extract_principles(item.get("entrada_original", "")))
                for principle in principles:
                    if principle in seen:
                        findings.append(
                            Achado(
                                "CONC-REPETICAO",
                                "alerta",
                                f"{label}: possível repetição de {principle} com {seen[principle]}.",
                                self.fonte,
                            )
                        )
                    else:
                        seen[principle] = label.lower()
                if not item.get("concentracao") and not (item.get("catalogo") or {}).get("concentracao"):
                    findings.append(
                        Achado(
                            "CONC-CONCENTRACAO",
                            "pendencia",
                            f"{label}: concentração não informada.",
                            self.fonte,
                        )
                    )
            if not item.get("horarios") and not item.get("horarios_sugeridos") and item.get("tipo_aprazamento") != "SOB_DEMANDA":
                findings.append(
                    Achado(
                        "CONC-HORARIO",
                        "pendencia",
                        f"{label}: horários não informados.",
                        self.fonte,
                    )
                )
        findings.append(
            Achado(
                "CONC-INTERACOES-PENDENTE",
                "limitacao",
                "Verificação automatizada de interações medicamentosas e alimentares depende da matriz clínica aprovada; revisar interações profissionalmente.",
                self.fonte,
            )
        )
        return findings


def montar_revisao_padrao(
    *,
    checklist_itens: tuple[tuple[str, str], ...],
    vias_minimas: int = 2,
    limitacoes_padrao: tuple[str, ...] = (),
    fonte_referencia: str = "",
    prescricao_doc_key: str = "prescricao",
) -> GrupoDeRegras:
    pilar_limitacoes = GrupoDeRegras(
        (
            RegraLimitacoesConfiguradas(limitacoes_padrao, fonte=fonte_referencia),
            RegraDadosAntropometricos(fonte=fonte_referencia),
        )
    )
    pilar_documental = GrupoDeRegras(
        (
            RegraChecklistDocumentos(checklist_itens),
            RegraCabecalhoPrescricao(vias_minimas=vias_minimas),
            RegraItensMedicamentos(),
            RegraValidadePrescricao(prescricao_doc_key=prescricao_doc_key, fonte=fonte_referencia),
        )
    )
    return GrupoDeRegras((pilar_limitacoes, pilar_documental))


def formatar_revisao(achados: list[Achado]) -> dict[str, list[str]]:
    pendencias = [a.mensagem for a in achados if a.tipo in ("pendencia", "alerta")]
    limitacoes = [a.mensagem for a in achados if a.tipo == "limitacao"]
    return {"pendencias": pendencias, "limitacoes": limitacoes}
