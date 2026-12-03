from datetime import date
from uuid import UUID, uuid4
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from .application import CONTEXT
from .domain import MED_KEYS, InputError, empty_prescription
from .schema import (
    atendimento,
    checklist,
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

    def get_vigente(self, doenca_codigo: str) -> RoteiroSpec:
        with self.engine.connect() as conn:
            q = (
                select(roteiro_versao, doenca.c.codigo.label("doenca_codigo"))
                .join(doenca, roteiro_versao.c.doenca_id == doenca.c.id)
                .where(
                    doenca.c.codigo == doenca_codigo,
                    roteiro_versao.c.status == "publicado",
                    doenca.c.ativa.is_(True),
                )
            )
            row = conn.execute(q).mappings().one_or_none()
            if row is None:
                raise InputError("Roteiro vigente não encontrado para a doença informada.")
            return self._load_spec(conn, row)


class PostgresRepository:
    """Adaptador PostgreSQL (SQLAlchemy Core) da porta Repository.

    Usa chaves primárias numéricas (`bigint`) internamente e expõe apenas
    `codigo_publico` (UUID) na fronteira do domínio/API.
    """

    def __init__(self, engine):
        self.engine = engine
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

    def _values(self, record):
        return {key: record[key] for key in ("tipo", "situacao", "esquema", "etapa", "idade", "peso")}

    def _roteiro_db_id(self, conn, roteiro_codigo: str) -> int:
        rv_id = conn.scalar(
            select(roteiro_versao.c.id).where(roteiro_versao.c.codigo == roteiro_codigo)
        )
        if rv_id is None:
            raise KeyError(roteiro_codigo)
        return rv_id

    def _event(self, conn, visit_db_id: int, kind: str, request_id):
        conn.execute(
            self.audit.insert().values(
                atendimento_id=visit_db_id, evento=kind, requisicao=request_id, **CONTEXT
            )
        )

    def create(self, record, request_id=None):
        public_id = request_id or uuid4()
        with self.engine.begin() as conn:
            rv_id = self._roteiro_db_id(conn, record["roteiro"])
            created_id = conn.scalar(
                insert(self.visit)
                .values(codigo_publico=public_id, roteiro_versao_id=rv_id, **self._values(record))
                .on_conflict_do_nothing(index_elements=["codigo_publico"])
                .returning(self.visit.c.id)
            )
            if created_id is None:
                _, loaded = self._load(conn, public_id)
                return loaded
            conn.execute(
                self.docs.insert(),
                [dict(atendimento_id=created_id, tipo=k, estado=v) for k, v in record["documentos"].items()],
            )
            self._event(conn, created_id, "atendimento_criado", request_id)
        return {**record, "id": public_id.hex}

    def list(self):
        v = self.visit.c
        with self.engine.connect() as conn:
            return [
                {"id": row["codigo_publico"].hex, "tipo": row["tipo"], "situacao": row["situacao"]}
                for row in conn.execute(
                    select(v.codigo_publico, v.tipo, v.situacao).order_by(v.criado_em.desc(), v.id)
                ).mappings()
            ]

    def _load(self, conn, public_id: UUID, write=False) -> tuple[int, dict]:
        # O bloqueio exclusivo da linha de atendimento protege os filhos sob READ COMMITTED.
        q = (
            select(self.visit, roteiro_versao.c.codigo.label("roteiro"))
            .join(roteiro_versao, self.visit.c.roteiro_versao_id == roteiro_versao.c.id)
            .where(self.visit.c.codigo_publico == public_id)
            .with_for_update(of=self.visit, read=not write)
        )
        visit = conn.execute(q).mappings().one_or_none()
        if visit is None:
            raise KeyError(public_id.hex)
        visit_db_id = visit["id"]
        record = dict(visit)
        record["id"] = visit["codigo_publico"].hex
        for internal in ("criado_em", "codigo_publico", "roteiro_versao_id"):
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
            prescription["emissao"] = rx["emissao"].isoformat() if rx["emissao"] else ""
            q = select(*(self.med.c[k] for k in MED_KEYS)).where(self.med.c.atendimento_id == visit_db_id)
            prescription["medicamentos"] = [dict(row) for row in conn.execute(q.order_by(self.med.c.posicao)).mappings()]
        record["prescricao"] = prescription
        return visit_db_id, record

    def get(self, key):
        public_id = self._parse_public_id(key)
        with self.engine.begin() as conn:
            _, record = self._load(conn, public_id)
            return record

    def change(self, key, apply, request_id=None):
        public_id = self._parse_public_id(key)
        with self.engine.begin() as conn:
            visit_db_id, before = self._load(conn, public_id, write=True)
            if request_id and conn.scalar(
                select(self.audit.c.id).where(
                    self.audit.c.atendimento_id == visit_db_id,
                    self.audit.c.requisicao == request_id,
                )
            ):
                return before
            after = apply(before)
            conn.execute(
                self.visit.update().where(self.visit.c.id == visit_db_id).values(**self._values(after))
            )
            for kind, value in after["documentos"].items():
                if before["documentos"].get(kind) != value:
                    conn.execute(
                        self.docs.update()
                        .where(self.docs.c.atendimento_id == visit_db_id, self.docs.c.tipo == kind)
                        .values(estado=value)
                    )
            if before["prescricao"] != after["prescricao"]:
                self._prescription(conn, visit_db_id, before, after["prescricao"])
            self._event(conn, visit_db_id, "atendimento_atualizado", request_id)
            return after

    def _prescription(self, conn, visit_db_id: int, before, prescription):
        values = prescription.copy()
        meds = values.pop("medicamentos")
        values["emissao"] = date.fromisoformat(values["emissao"]) if values["emissao"] else None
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
