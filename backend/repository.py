from uuid import UUID, uuid4
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from .access_repository import require_approved
from .cmed import find_presentations
from .domain import (
    MED_KEYS,
    ConflictError,
    InputError,
    compute_field_diff,
    empty_prescription,
    format_br_date,
    parse_br_date,
)
from .schema import (
    atendimento,
    checklist,
    concomitante,
    doenca,
    evento,
    medicamento,
    prescricao,
    roteiro_etapa,
    roteiro_versao,
)
from .strategy import RoteiroSpec


class PostgresRoteiroCatalog:
    """Adaptador PostgreSQL (SQLAlchemy Core) da porta RoteiroCatalog."""

    def __init__(self, engine):
        self.engine = engine

    def _load_spec(self, conn, row) -> RoteiroSpec:
        etapas_rows = [
            dict(item)
            for item in conn.execute(
                select(
                    roteiro_etapa.c.codigo,
                    roteiro_etapa.c.rotulo,
                    roteiro_etapa.c.descricao,
                    roteiro_etapa.c.permite_rag,
                )
                .where(roteiro_etapa.c.roteiro_versao_id == row["id"])
                .order_by(roteiro_etapa.c.ordem)
            ).mappings()
        ]
        return RoteiroSpec.from_record(dict(row), etapas_rows)

    def get(self, roteiro_id: str) -> RoteiroSpec:
        with self.engine.connect() as conn:
            q = (
                select(roteiro_versao, doenca.c.codigo.label("doenca_codigo"))
                .join(doenca, roteiro_versao.c.doenca_id == doenca.c.id)
                .where(roteiro_versao.c.codigo == roteiro_id)
            )
            row = conn.execute(q).mappings().one_or_none()
            if row is None:
                raise KeyError(roteiro_id)
            return self._load_spec(conn, row)

    def get_vigente(self, doenca_codigo: str | None = None) -> RoteiroSpec:
        with self.engine.connect() as conn:
            q = (
                select(roteiro_versao, doenca.c.codigo.label("doenca_codigo"))
                .join(doenca, roteiro_versao.c.doenca_id == doenca.c.id)
                .where(
                    roteiro_versao.c.status == "publicado",
                    doenca.c.ativa.is_(True),
                )
                .order_by(doenca.c.id)
            )
            if doenca_codigo is not None:
                q = q.where(doenca.c.codigo == doenca_codigo)
            row = conn.execute(q.limit(1)).mappings().one_or_none()
            if row is None:
                raise InputError("Roteiro vigente não encontrado para a doença informada.")
            return self._load_spec(conn, row)


class PostgresRepository:
    """Adaptador PostgreSQL (SQLAlchemy Core) da porta Repository.

    Usa chaves primárias numéricas (`bigint`) internamente e expõe apenas
    `codigo_publico` (UUID) na fronteira do domínio/API.
    """

    def __init__(self, engine, actor):
        self.engine = engine
        self.actor = actor
        self.visit = atendimento
        self.docs = checklist
        self.rx = prescricao
        self.med = medicamento
        self.audit = evento

    def _parse_public_id(self, key: str) -> UUID:
        try:
            return UUID(str(key))
        except (ValueError, AttributeError):
            raise KeyError(key) from None

    def _check_actor(self, conn):
        require_approved(conn, self.actor, {"farmaceutico", "admin"})

    def _values(self, record):
        return {
            **{
                key: record[key]
                for key in (
                    "tipo", "situacao", "esquema", "etapa", "idade", "peso", "diagnostico", "revisao_registro",
                )
            },
            "estado_concomitantes": record["concomitantes"]["estado"],
        }

    def _roteiro_db_id(self, conn, roteiro_codigo: str) -> int:
        rv_id = conn.scalar(
            select(roteiro_versao.c.id).where(roteiro_versao.c.codigo == roteiro_codigo)
        )
        if rv_id is None:
            raise KeyError(roteiro_codigo)
        return rv_id

    def _event(self, conn, visit_db_id, kind, request=None, change=None):
        conn.execute(
            self.audit.insert().values(
                atendimento_id=visit_db_id,
                evento=kind,
                requisicao=request.id if request else None,
                assinatura=request.signature if request else None,
                ator=str(self.actor.id),
                unidade=self.actor.unidade_id,
                conta_id=self.actor.id,
                unidade_id=self.actor.unidade_id,
                alteracao=change,
            )
        )

    def create(self, record, request_id=None):
        public_id = uuid4()
        v = self.visit.c
        with self.engine.begin() as conn:
            self._check_actor(conn)
            rv_id = self._roteiro_db_id(conn, record["roteiro"])
            statement = insert(self.visit).values(
                codigo_publico=public_id,
                roteiro_versao_id=rv_id,
                unidade_id=self.actor.unidade_id,
                criado_por=self.actor.id,
                requisicao_criacao=request_id.id if request_id else None,
                assinatura_criacao=request_id.signature if request_id else None,
                **self._values(record),
            )
            if request_id:
                statement = statement.on_conflict_do_nothing(
                    index_elements=[v.unidade_id, v.criado_por, v.requisicao_criacao],
                )
            created_id = conn.scalar(statement.returning(v.id))
            if created_id is None:
                original = conn.execute(
                    select(v.codigo_publico, v.assinatura_criacao).where(
                        v.unidade_id == self.actor.unidade_id,
                        v.criado_por == self.actor.id,
                        v.requisicao_criacao == request_id.id,
                    )
                ).one()
                if original.assinatura_criacao != request_id.signature:
                    raise ConflictError("A chave de reenvio já foi usada para outra abertura.")
                _, loaded = self._load(conn, original.codigo_publico)
                return loaded
            conn.execute(
                self.docs.insert(),
                [dict(atendimento_id=created_id, tipo=k, estado=value) for k, value in record["documentos"].items()],
            )
            self._event(conn, created_id, "atendimento_criado")
        return {**record, "id": public_id.hex}

    def list(self):
        v = self.visit.c
        with self.engine.begin() as conn:
            self._check_actor(conn)
            rows = conn.execute(
                select(v.codigo_publico, v.tipo, v.situacao, v.etapa, roteiro_versao.c.definicao)
                .join(roteiro_versao, roteiro_versao.c.id == v.roteiro_versao_id)
                .where(v.unidade_id == self.actor.unidade_id)
                .order_by(v.criado_em.desc(), v.id)
            ).mappings()
            result = []
            for row in rows:
                definicao = row["definicao"]
                step_labels = {item["codigo"]: item["rotulo"] for item in definicao.get("etapas", [])}
                result.append(
                    {
                        "id": row["codigo_publico"].hex,
                        "tipo": row["tipo"],
                        "situacao": row["situacao"],
                        "etapa": row["etapa"],
                        "rotulo_percurso": definicao.get("rotulos_percursos", {}).get(row["tipo"], row["tipo"]),
                        "rotulo_etapa": step_labels.get(row["etapa"], row["etapa"]),
                    }
                )
            return result

    def _load(self, conn, public_id: UUID, write=False) -> tuple[int, dict]:
        # O bloqueio exclusivo da linha de atendimento protege os filhos sob READ COMMITTED.
        q = (
            select(self.visit, roteiro_versao.c.codigo.label("roteiro"))
            .join(roteiro_versao, self.visit.c.roteiro_versao_id == roteiro_versao.c.id)
            .where(self.visit.c.codigo_publico == public_id, self.visit.c.unidade_id == self.actor.unidade_id)
            .with_for_update(of=self.visit, read=not write)
        )
        visit = conn.execute(q).mappings().one_or_none()
        if visit is None:
            raise KeyError(public_id.hex)
        visit_db_id = visit["id"]
        record = dict(visit)
        record["id"] = visit["codigo_publico"].hex
        for internal in (
            "criado_em", "codigo_publico", "roteiro_versao_id", "unidade_id", "criado_por",
            "requisicao_criacao", "assinatura_criacao", "estado_concomitantes",
        ):
            del record[internal]
        record["documentos"] = dict(
            conn.execute(
                select(self.docs.c.tipo, self.docs.c.estado).where(self.docs.c.atendimento_id == visit_db_id)
            ).all()
        )
        rx = conn.execute(
            select(self.rx).where(self.rx.c.atendimento_id == visit_db_id)
        ).mappings().one_or_none()
        record["transcrita"] = rx is not None
        prescription = empty_prescription()
        if rx:
            prescription.update({k: rx[k] for k in ("prescritor", "vias", "validade_profissional")})
            prescription["emissao"] = format_br_date(rx["emissao"]) if rx["emissao"] else ""
            q = select(*(self.med.c[k] for k in MED_KEYS)).where(self.med.c.atendimento_id == visit_db_id)
            prescription["medicamentos"] = [dict(row) for row in conn.execute(q.order_by(self.med.c.posicao)).mappings()]
        record["prescricao"] = prescription
        items = conn.execute(
            select(concomitante.c.apresentacao_id, concomitante.c.registro)
            .where(concomitante.c.atendimento_id == visit_db_id)
            .order_by(concomitante.c.posicao)
        )
        record["concomitantes"] = {
            "estado": visit["estado_concomitantes"],
            "itens": [{**row.registro, "apresentacao_id": row.apresentacao_id} for row in items],
        }
        return visit_db_id, record

    def get(self, key):
        public_id = self._parse_public_id(key)
        with self.engine.begin() as conn:
            self._check_actor(conn)
            visit_db_id, record = self._load(conn, public_id)
            self._event(conn, visit_db_id, "atendimento_consultado")
            return record

    def corrections(self, key):
        public_id = self._parse_public_id(key)
        e = self.audit.c
        with self.engine.begin() as conn:
            self._check_actor(conn)
            visit_db_id, _ = self._load(conn, public_id)
            self._event(conn, visit_db_id, "correcoes_consultadas")
            q = (
                select(e.em, e.ator, e.unidade, e.alteracao)
                .where(e.atendimento_id == visit_db_id, e.evento == "atendimento_corrigido")
                .order_by(e.id.desc())
            )
            return [dict(row) for row in conn.execute(q).mappings()]

    def change(self, key, apply, request_id=None, *, correction=None):
        public_id = self._parse_public_id(key)
        kind = "atendimento_corrigido" if correction else "atendimento_atualizado"
        with self.engine.begin() as conn:
            self._check_actor(conn)
            visit_db_id, before = self._load(conn, public_id, write=True)
            if request_id:
                prior = conn.execute(
                    select(self.audit.c.assinatura, self.audit.c.evento).where(
                        self.audit.c.atendimento_id == visit_db_id,
                        self.audit.c.conta_id == self.actor.id,
                        self.audit.c.requisicao == request_id.id,
                    )
                ).one_or_none()
                if prior:
                    if prior.assinatura != request_id.signature or prior.evento != kind:
                        raise ConflictError("A chave de reenvio já foi usada para outra alteração.")
                    return before
            after = apply(before)
            if before["concomitantes"] != after["concomitantes"]:
                self._concomitants(conn, visit_db_id, before["concomitantes"], after["concomitantes"])
            fields = compute_field_diff(before, after)
            if correction and not fields:
                return before
            changes = (
                {"etapa": correction or before["etapa"], "campos": fields, "revisao": after["revisao_registro"]}
                if fields
                else None
            )
            conn.execute(self.visit.update().where(self.visit.c.id == visit_db_id).values(**self._values(after)))
            for kind_doc, value in after["documentos"].items():
                if before["documentos"].get(kind_doc) != value:
                    conn.execute(
                        insert(self.docs)
                        .values(atendimento_id=visit_db_id, tipo=kind_doc, estado=value)
                        .on_conflict_do_update(index_elements=["atendimento_id", "tipo"], set_={"estado": value})
                    )
            if before["prescricao"] != after["prescricao"]:
                self._prescription(conn, visit_db_id, before, after["prescricao"])
            self._event(conn, visit_db_id, kind, request_id, changes)
            return after

    def _concomitants(self, conn, visit_db_id, before, after):
        existing = {item["apresentacao_id"]: item["catalogo"] for item in before["itens"] if item["apresentacao_id"]}
        selected = {item["apresentacao_id"] for item in after["itens"] if item["apresentacao_id"]}
        if missing := selected - existing.keys():
            existing.update(find_presentations(conn, missing))
            if missing - existing.keys():
                raise InputError("Apresentação indisponível. Selecione novamente ou registre manualmente.")
        rows = []
        for i, item in enumerate(after["itens"], 1):
            item["catalogo"] = existing.get(item["apresentacao_id"])
            stored = {key: value for key, value in item.items() if key != "apresentacao_id"}
            rows.append(
                dict(atendimento_id=visit_db_id, posicao=i, apresentacao_id=item["apresentacao_id"], registro=stored)
            )
        if before != after:
            conn.execute(concomitante.delete().where(concomitante.c.atendimento_id == visit_db_id))
            if rows:
                conn.execute(concomitante.insert(), rows)

    def _prescription(self, conn, visit_db_id: int, before, prescription):
        values = prescription.copy()
        meds = values.pop("medicamentos")
        values["emissao"] = parse_br_date(values["emissao"]) if values["emissao"] else None
        if before["transcrita"]:
            stmt = self.rx.update().where(self.rx.c.atendimento_id == visit_db_id)
        else:
            stmt = self.rx.insert().values(atendimento_id=visit_db_id)
        conn.execute(stmt.values(**values))
        if meds != before["prescricao"]["medicamentos"]:
            conn.execute(self.med.delete().where(self.med.c.atendimento_id == visit_db_id))
            if meds:
                conn.execute(
                    self.med.insert(),
                    [dict(atendimento_id=visit_db_id, posicao=i, **m) for i, m in enumerate(meds, 1)],
                )
