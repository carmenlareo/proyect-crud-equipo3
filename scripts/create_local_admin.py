"""Crear una cuenta inicial de administración desde la terminal."""

import os
from getpass import getpass
from pathlib import Path

from dotenv import load_dotenv


def main():
    # Leer el .env situado en la raíz del proyecto.
    project_root = Path(__file__).resolve().parents[1]
    load_dotenv(project_root / ".env")

    # Importar después de cargar la configuración.
    from sqlalchemy import select

    from app.config.config import SessionLocal
    from app.config.settings import settings
    from app.modelos.usuario import Usuario
    from app.services.seed_admin import ensure_initial_admin

    print(f"Base de datos de destino: {settings.DB_NAME}")
    print(f"Servidor: {settings.DB_HOST}:{settings.DB_PORT}")

    email = input("Correo de la cuenta: ").strip().lower()
    nombre = input("Nombre: ").strip()

    if not email or not nombre:
        print("El correo y el nombre son obligatorios.")
        return

    with SessionLocal() as db:
        existing = db.scalar(
            select(Usuario).where(Usuario.email == email)
        )

        if existing is not None:
            print("La cuenta ya existe. No se modifica.")
            print(f"Rol: {existing.rol}")
            print(f"Activa: {existing.activo}")
            return

        password = getpass("Contraseña nueva: ")
        confirmation = getpass("Repite la contraseña: ")

        if password != confirmation:
            print("Las contraseñas no coinciden. No se crea la cuenta.")
            return

        if len(password) < 12:
            print("Usa una contraseña de al menos 12 caracteres.")
            return

        if len(password.encode("utf-8")) > 72:
            print("La contraseña supera el límite de 72 bytes de bcrypt.")
            return

        # Estas variables existen solo en este proceso.
        os.environ["ADMIN_EMAIL"] = email
        os.environ["ADMIN_NOMBRE"] = nombre
        os.environ["ADMIN_PASSWORD"] = password

        try:
            account = ensure_initial_admin(db)

            if account is None:
                print("No se ha podido preparar la cuenta.")
                return

            print("Cuenta disponible.")
            print(f"Rol: {account.rol}")
            print(f"Activa: {account.activo}")
        finally:
            os.environ.pop("ADMIN_EMAIL", None)
            os.environ.pop("ADMIN_NOMBRE", None)
            os.environ.pop("ADMIN_PASSWORD", None)


if __name__ == "__main__":
    main()