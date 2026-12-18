"""Cria o primeiro admin mestre após as migrações do PostgreSQL."""
import os
from sqlalchemy import create_engine, select
from ..adapters.auth.password import Argon2PasswordHasher
from ..adapters.persistence.access_repository import PostgresAccessRepository
from ..adapters.persistence.schema import conta_profissional
from ..application.access import AccessService
from ..domain.atendimento import ConflictError


def master_exists(engine) -> bool:
    with engine.connect() as connection:
        return connection.scalar(select(conta_profissional.c.id).where(
            conta_profissional.c.papel == "admin_mestre",
        ).limit(1)) is not None


def main() -> None:
    login = os.getenv("TB_BOOTSTRAP_ADMIN_LOGIN")
    password = os.getenv("TB_BOOTSTRAP_ADMIN_PASSWORD")
    unit = os.getenv("TB_BOOTSTRAP_ADMIN_UNIT_CODE")
    unit_name = os.getenv("TB_BOOTSTRAP_ADMIN_UNIT_NAME")
    if not any((login, password, unit, unit_name)):
        return
    if not (login and password and unit and unit_name):
        raise SystemExit("Preencha as quatro variáveis TB_BOOTSTRAP_ADMIN_*.")

    engine = create_engine(os.environ["DATABASE_URL"], hide_parameters=True)
    try:
        if master_exists(engine):
            return
        access = AccessService(PostgresAccessRepository(engine), None, hasher=Argon2PasswordHasher())
        access.add_unit(unit, unit_name)
        try:
            access.bootstrap(login, password, unit.strip())
        except ConflictError:
            if not master_exists(engine):
                raise
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
