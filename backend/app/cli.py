"""Comandos de mantenimiento.

python -m app.cli seed                      # datos iniciales (idempotente)
python -m app.cli create-admin <usuario>    # crea un administrador (pide contraseña)
python -m app.cli reset-password <usuario>  # restablece una contraseña
python -m app.cli kicad-sync                # descarga e indexa las bibliotecas de KiCad
"""

import argparse
import getpass
import sys

from sqlalchemy import select

from app.core.db import SessionLocal
from app.core.security import hash_password
from app.models import Role, User
from app.seed.run import run_seed


def _ask_password() -> str:
    pw = getpass.getpass("Contraseña: ")
    if len(pw) < 8:
        sys.exit("La contraseña debe tener al menos 8 caracteres")
    if pw != getpass.getpass("Repite la contraseña: "):
        sys.exit("Las contraseñas no coinciden")
    return pw


def main() -> None:
    parser = argparse.ArgumentParser(prog="kapsul")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("seed")
    sub.add_parser("kicad-sync")
    p_admin = sub.add_parser("create-admin")
    p_admin.add_argument("username")
    p_reset = sub.add_parser("reset-password")
    p_reset.add_argument("username")
    args = parser.parse_args()

    with SessionLocal() as db:
        if args.cmd == "kicad-sync":
            from app.kicad.library import LibraryError, sync

            try:
                result = sync(db)
            except LibraryError as e:
                sys.exit(str(e))
            print(f"Listo: {result['symbols']} símbolos y {result['footprints']} footprints.")
        elif args.cmd == "seed":
            run_seed(db)
            print("Datos iniciales listos.")
        elif args.cmd == "create-admin":
            run_seed(db)
            if db.scalar(select(User).where(User.username == args.username)):
                sys.exit("Ese usuario ya existe")
            role = db.scalar(select(Role).where(Role.name == "admin"))
            db.add(
                User(
                    username=args.username,
                    display_name=args.username,
                    password_hash=hash_password(_ask_password()),
                    role=role,
                )
            )
            db.commit()
            print(f"Administrador '{args.username}' creado.")
        elif args.cmd == "reset-password":
            user = db.scalar(select(User).where(User.username == args.username))
            if user is None:
                sys.exit("Usuario no encontrado")
            user.password_hash = hash_password(_ask_password())
            db.commit()
            print("Contraseña actualizada.")


if __name__ == "__main__":
    main()
