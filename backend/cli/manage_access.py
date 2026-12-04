"""Provisionamento local por operadores autorizados da instituição."""
import argparse
import os
from getpass import getpass
from uuid import UUID
from sqlalchemy import create_engine
from ..adapters.auth.password import Argon2PasswordHasher
from ..adapters.persistence.access_repository import PostgresAccessRepository
from ..application.access import AccessService
from ..domain.access import AccessError
from ..domain.atendimento import ConflictError, InputError


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    unit = commands.add_parser("unidade")
    unit.add_argument("codigo")
    unit.add_argument("nome")
    master = commands.add_parser("mestre")
    master.add_argument("login")
    master.add_argument("unidade")
    legacy = commands.add_parser("vincular")
    legacy.add_argument("atendimento", type=UUID)
    legacy.add_argument("unidade")
    legacy.add_argument("login_mestre")
    args = parser.parse_args()
    engine = create_engine(os.environ["DATABASE_URL"], hide_parameters=True)
    access = AccessService(PostgresAccessRepository(engine), None, hasher=Argon2PasswordHasher())
    try:
        if args.command == "unidade":
            access.add_unit(args.codigo, args.nome)
        elif args.command == "mestre":
            password = getpass("Senha da conta mestre: ")
            if password != getpass("Repita a senha: "):
                raise InputError("As senhas divergem.")
            access.bootstrap(args.login, password, args.unidade)
        else:
            actor = access.authenticate_master(args.login_mestre, getpass("Senha da conta mestre: "))
            access.assign_legacy(actor, args.atendimento, args.unidade)
        print("Operação concluída.")
    except (AccessError, ConflictError, InputError) as error:
        parser.exit(1, f"{error}\n")
    except KeyError:
        parser.exit(1, "Atendimento inexistente.\n")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
