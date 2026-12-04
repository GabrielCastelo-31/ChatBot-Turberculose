"""Adaptador PostgreSQL (SQLAlchemy Core) da porta AccessRepository."""
from __future__ import annotations
from dataclasses import asdict
from datetime import datetime, timedelta
from uuid import UUID
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from ...application.ports import AccessRepository
from ...domain.access import (
    ADMIN_ROLES,
    CLINICAL_ROLES,
    PROFILE_COLUMNS,
    AccessError,
    AccountCredentials,
    Professional,
)
from ...domain.atendimento import ConflictError, InputError
from .schema import (
    atendimento,
    conta_profissional,
    evento,
    evento_conta,
    sessao_profissional,
    unidade,
)


def _event(conn, target: Professional, actor: Professional | None, action: str, change: dict | None = None):
    conn.execute(
        evento_conta.insert().values(
            conta_id=target.id,
            autor_id=actor.id if actor else None,
            unidade_id=target.unidade_id,
            acao=action,
            alteracao=change or {},
        )
    )


def require_approved(conn, actor: Professional, roles: set[str] | frozenset[str], *, lock: bool = True) -> Professional:
    c = conta_profissional.c
    query = select(conta_profissional).where(c.id == actor.id)
    row = conn.execute(query.with_for_update(read=True) if lock else query).mappings().one_or_none()
    if not row or row["estado"] != "aprovada" or row["papel"] not in roles:
        raise AccessError(403, "Acesso profissional indisponível para este perfil.")
    current = Professional.from_row(dict(row))
    if current != actor:
        raise AccessError(403, "Seu acesso foi atualizado. Entre novamente.")
    return current


class PostgresAccessRepository(AccessRepository):
    """Persistência PostgreSQL para contas profissionais, sessões JWT e eventos administrativos."""

    def __init__(self, engine):
        self.engine = engine

    def list_units(self) -> list[dict]:
        with self.engine.connect() as conn:
            return [dict(row) for row in conn.execute(select(unidade).order_by(unidade.c.nome)).mappings()]

    def add_unit(self, code: str, name: str) -> None:
        with self.engine.begin() as conn:
            conn.execute(insert(unidade).values(codigo=code, nome=name).on_conflict_do_nothing())

    def create_account(
        self,
        profile: Professional,
        senha_hash: str,
        *,
        privacy_version: str,
    ) -> bool:
        with self.engine.begin() as conn:
            if conn.scalar(select(unidade.c.codigo).where(unidade.c.codigo == profile.unidade_id)) is None:
                raise InputError("Selecione uma unidade cadastrada.")
            created = conn.scalar(
                insert(conta_profissional)
                .values(**asdict(profile), senha_hash=senha_hash)
                .on_conflict_do_nothing(index_elements=["login"])
                .returning(conta_profissional.c.id)
            )
            if not created:
                return False
            _event(
                conn,
                profile,
                profile,
                "solicitacao",
                {"unidade": profile.unidade_id, "politica": privacy_version},
            )
            _event(conn, profile, profile, "ciencia_privacidade", {"versao": privacy_version})
            return True

    def bootstrap_master(self, profile: Professional, senha_hash: str) -> None:
        with self.engine.begin() as conn:
            conn.execute(select(func.pg_advisory_xact_lock(90601)))
            if conn.scalar(select(conta_profissional.c.id).where(conta_profissional.c.papel == "admin_mestre")):
                raise ConflictError("Já existe uma conta de administrador mestre.")
            if conn.scalar(select(unidade.c.codigo).where(unidade.c.codigo == profile.unidade_id)) is None:
                raise InputError("Cadastre a unidade antes de inicializar a conta mestre.")
            if conn.scalar(select(conta_profissional.c.id).where(conta_profissional.c.login == profile.login)):
                raise ConflictError("O identificador já está em uso.")
            conn.execute(conta_profissional.insert().values(**asdict(profile), senha_hash=senha_hash))
            _event(conn, profile, profile, "inicializacao_mestre")

    def get_credentials(self, login: str) -> AccountCredentials | None:
        c = conta_profissional.c
        with self.engine.connect() as conn:
            row = conn.execute(select(conta_profissional).where(c.login == login)).mappings().one_or_none()
        if row is None:
            return None
        return AccountCredentials(
            profile=Professional.from_row(dict(row)),
            senha_hash=row["senha_hash"],
            falhas=row["falhas"],
            bloqueado_ate=row["bloqueado_ate"],
        )

    def record_failed_login(
        self,
        account_id: UUID,
        now: datetime,
        lock_duration: timedelta,
        max_failures: int,
    ) -> None:
        c = conta_profissional.c
        with self.engine.begin() as conn:
            row = conn.execute(
                select(c.falhas, c.bloqueado_ate).where(c.id == account_id).with_for_update()
            ).mappings().one_or_none()
            if row is None:
                return
            if row["bloqueado_ate"] is not None and row["bloqueado_ate"] > now:
                return
            failures = 1 if row["bloqueado_ate"] else row["falhas"] + 1
            conn.execute(
                conta_profissional.update()
                .where(c.id == account_id)
                .values(
                    falhas=failures,
                    bloqueado_ate=now + lock_duration if failures >= max_failures else None,
                )
            )

    def complete_login(
        self,
        account_id: UUID,
        session_id: UUID,
        refresh_jti: str,
        now: datetime,
        expires_at: datetime,
    ) -> tuple[Professional, bool]:
        c = conta_profissional.c
        s = sessao_profissional.c
        with self.engine.begin() as conn:
            row = conn.execute(
                select(conta_profissional).where(c.id == account_id).with_for_update()
            ).mappings().one()
            profile = Professional.from_row(dict(row))
            if row["bloqueado_ate"] is not None and row["bloqueado_ate"] > now:
                return profile, False
            conn.execute(
                conta_profissional.update().where(c.id == account_id).values(falhas=0, bloqueado_ate=None)
            )
            if profile.estado != "aprovada":
                conn.execute(sessao_profissional.delete().where(s.conta_id == account_id))
                return profile, False
            conn.execute(sessao_profissional.delete().where((s.expira_em <= now) | (s.conta_id == account_id)))
            conn.execute(
                sessao_profissional.insert().values(
                    id=session_id,
                    conta_id=account_id,
                    refresh_jti=refresh_jti,
                    expira_em=expires_at,
                )
            )
            return profile, True

    def get_session_account(self, session_id: UUID, account_id: UUID, now: datetime) -> Professional | None:
        s = sessao_profissional.c
        c = conta_profissional.c
        with self.engine.connect() as conn:
            row = conn.execute(
                select(conta_profissional)
                .join(sessao_profissional, s.conta_id == c.id)
                .where(s.id == session_id, s.conta_id == account_id, s.expira_em > now)
            ).mappings().one_or_none()
        if row is None:
            return None
        return Professional.from_row(dict(row))

    def rotate_session(
        self,
        session_id: UUID,
        account_id: UUID,
        expected_refresh_jti: str,
        new_refresh_jti: str,
        now: datetime,
    ) -> Professional | None:
        s = sessao_profissional.c
        c = conta_profissional.c
        with self.engine.begin() as conn:
            sess = conn.execute(
                select(sessao_profissional)
                .where(s.id == session_id, s.conta_id == account_id)
                .with_for_update()
            ).mappings().one_or_none()
            if sess is None:
                return None
            if sess["expira_em"] <= now:
                conn.execute(sessao_profissional.delete().where(s.id == session_id))
                return None
            if sess["refresh_jti"] != expected_refresh_jti:
                # Reuso de refresh token rotacionado: derruba todas as sessões da conta.
                conn.execute(sessao_profissional.delete().where(s.conta_id == account_id))
                return None
            row = conn.execute(select(conta_profissional).where(c.id == account_id)).mappings().one_or_none()
            if row is None or row["estado"] != "aprovada":
                conn.execute(sessao_profissional.delete().where(s.conta_id == account_id))
                return None
            conn.execute(
                sessao_profissional.update()
                .where(s.id == session_id)
                .values(refresh_jti=new_refresh_jti)
            )
            return Professional.from_row(dict(row))

    def delete_session(self, session_id: UUID) -> None:
        with self.engine.begin() as conn:
            conn.execute(sessao_profissional.delete().where(sessao_profissional.c.id == session_id))

    def acknowledge_privacy(self, actor: Professional, version: str) -> None:
        c = conta_profissional.c
        with self.engine.begin() as conn:
            row = conn.execute(
                select(conta_profissional).where(c.id == actor.id).with_for_update()
            ).mappings().one_or_none()
            if row is None:
                raise AccessError(403, "Acesso profissional indisponível para este perfil.")
            current = Professional.from_row(dict(row))
            if current.estado != "aprovada" or current.papel not in CLINICAL_ROLES:
                raise AccessError(403, "A conta não está habilitada para registrar ciência assistencial.")
            if current != actor:
                raise AccessError(403, "Seu acesso foi atualizado. Entre novamente.")
            if current.politica_lida != version:
                conn.execute(
                    conta_profissional.update().where(c.id == actor.id).values(politica_lida=version)
                )
                _event(conn, current, current, "ciencia_privacidade", {"versao": version})

    def list_accounts(self, actor: Professional) -> list[dict]:
        c = conta_profissional.c
        with self.engine.begin() as conn:
            require_approved(conn, actor, ADMIN_ROLES)
            query = select(*(c[key] for key in PROFILE_COLUMNS), unidade.c.nome.label("unidade")).join(
                unidade, unidade.c.codigo == c.unidade_id,
            )
            if actor.papel == "admin":
                query = query.where(c.unidade_id == actor.unidade_id, c.papel == "farmaceutico")
            return [dict(row) for row in conn.execute(query.order_by(c.criado_em.desc(), c.login)).mappings()]

    def apply_account_review(self, actor: Professional, target_id: UUID, decide) -> None:
        c = conta_profissional.c
        with self.engine.begin() as conn:
            rows = conn.execute(
                select(conta_profissional)
                .where(c.id.in_([actor.id, target_id]))
                .order_by(c.id)
                .with_for_update()
            ).mappings()
            profiles = {row["id"]: Professional.from_row(dict(row)) for row in rows}
            current_actor = require_approved(conn, actor, ADMIN_ROLES, lock=False)
            target = profiles.get(target_id)
            decision = decide(current_actor, target)
            if decision is None or target is None:
                return
            field, old, new = decision
            action_name = "papel" if field == "papel" else {
                "aprovada": "aprovar",
                "rejeitada": "rejeitar",
                "revogada": "revogar",
            }[new]
            conn.execute(conta_profissional.update().where(c.id == target.id).values({field: new}))
            conn.execute(sessao_profissional.delete().where(sessao_profissional.c.conta_id == target.id))
            _event(conn, target, current_actor, action_name, {field: {"antes": old, "depois": new}})

    def assign_legacy_visit(self, actor: Professional, public_id: UUID, unit: str) -> None:
        a = atendimento.c
        with self.engine.begin() as conn:
            require_approved(conn, actor, {"admin_mestre"})
            if conn.scalar(select(unidade.c.codigo).where(unidade.c.codigo == unit)) is None:
                raise InputError("Unidade inexistente.")
            row = conn.execute(
                select(a.id, a.unidade_id).where(a.codigo_publico == public_id).with_for_update()
            ).one_or_none()
            if row is None:
                raise KeyError(public_id)
            if row.unidade_id == unit:
                return
            if row.unidade_id is not None:
                raise ConflictError("O atendimento já foi vinculado a uma unidade.")
            conn.execute(atendimento.update().where(a.id == row.id).values(unidade_id=unit))
            conn.execute(
                evento.insert().values(
                    atendimento_id=row.id,
                    evento="atendimento_vinculado",
                    ator=str(actor.id),
                    conta_id=actor.id,
                    unidade=unit,
                    unidade_id=unit,
                    alteracao={"unidade": {"antes": None, "depois": unit}},
                )
            )
