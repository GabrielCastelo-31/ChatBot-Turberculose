from datetime import date
from uuid import uuid4

from sqlalchemy import MetaData, select
from sqlalchemy.dialects.postgresql import insert

from .application import CONTEXT
from .domain import MED_KEYS, normalize


class PostgresRepository:
    def __init__(self, engine):
        self.engine = engine
        meta = MetaData()
        meta.reflect(engine, only=["atendimento", "checklist", "prescricao", "medicamento", "evento"])
        self.visit, self.docs, self.rx, self.med, self.audit = (
            meta.tables[name] for name in ("atendimento", "checklist", "prescricao", "medicamento", "evento"))

    def _values(self, record):
        return {key: record[key] for key in ("roteiro", "tipo", "situacao", "esquema", "etapa", "idade", "peso")}

    def _event(self, conn, key, kind, request_id):
        conn.execute(self.audit.insert().values(atendimento_id=key, evento=kind, requisicao=request_id, **CONTEXT))

    def create(self, record, request_id=None):
        key = (request_id or uuid4()).hex
        with self.engine.begin() as conn:
            created = conn.scalar(insert(self.visit).values(id=key, **self._values(record))
                                  .on_conflict_do_nothing(index_elements=["id"]).returning(self.visit.c.id))
            if created is None:
                return self._load(conn, key)
            conn.execute(self.docs.insert(), [dict(atendimento_id=key, tipo=k, estado=v)
                                              for k, v in record["documentos"].items()])
            self._event(conn, key, "atendimento_criado", request_id)
        return {**record, "id": key}

    def list(self):
        v = self.visit.c
        with self.engine.connect() as conn:
            return [dict(row) for row in conn.execute(select(v.id, v.tipo, v.situacao)
                    .order_by(v.criado_em.desc(), v.id)).mappings()]

    def _load(self, conn, key, write=False):
        # O bloqueio do pai protege a leitura de todos os filhos sob READ COMMITTED.
        q = select(self.visit).where(self.visit.c.id == key).with_for_update(read=not write)
        visit = conn.execute(q).mappings().one_or_none()
        if visit is None:
            raise KeyError(key)
        record = dict(visit)
        del record["criado_em"]
        record["documentos"] = dict(conn.execute(select(self.docs.c.tipo, self.docs.c.estado)
                                      .where(self.docs.c.atendimento_id == key)).all())
        rx = conn.execute(select(self.rx).where(self.rx.c.atendimento_id == key)).mappings().one_or_none()
        record["transcrita"] = rx is not None
        prescription = normalize({"tipo": record["tipo"], "situacao": record["situacao"]})["prescricao"]
        if rx:
            prescription.update({k: rx[k] for k in ("prescritor", "vias", "validade_profissional")})
            prescription["emissao"] = rx["emissao"].isoformat() if rx["emissao"] else ""
            q = select(*(self.med.c[k] for k in MED_KEYS)).where(self.med.c.atendimento_id == key)
            prescription["medicamentos"] = [dict(row) for row in conn.execute(q.order_by(self.med.c.posicao)).mappings()]
        record["prescricao"] = prescription
        return record

    def get(self, key):
        with self.engine.begin() as conn:
            return self._load(conn, key)

    def change(self, key, apply, request_id=None):
        with self.engine.begin() as conn:
            before = self._load(conn, key, write=True)
            if request_id and conn.scalar(select(self.audit.c.id).where(
                    self.audit.c.atendimento_id == key, self.audit.c.requisicao == request_id)):
                return before
            after = apply(before)
            conn.execute(self.visit.update().where(self.visit.c.id == key).values(**self._values(after)))
            for kind, value in after["documentos"].items():
                if before["documentos"][kind] != value:
                    conn.execute(self.docs.update().where(self.docs.c.atendimento_id == key,
                                                          self.docs.c.tipo == kind).values(estado=value))
            if before["prescricao"] != after["prescricao"]:
                self._prescription(conn, key, before, after["prescricao"])
            self._event(conn, key, "atendimento_atualizado", request_id)
            return after

    def _prescription(self, conn, key, before, prescription):
        values = prescription.copy()
        meds = values.pop("medicamentos")
        values["emissao"] = date.fromisoformat(values["emissao"]) if values["emissao"] else None
        if before["transcrita"]:
            stmt = self.rx.update().where(self.rx.c.atendimento_id == key)
        else:
            stmt = self.rx.insert().values(atendimento_id=key)
        conn.execute(stmt.values(**values))
        if meds != before["prescricao"]["medicamentos"]:
            conn.execute(self.med.delete().where(self.med.c.atendimento_id == key))
            if meds:
                conn.execute(self.med.insert(), [dict(atendimento_id=key, posicao=i, **m) for i, m in enumerate(meds, 1)])
