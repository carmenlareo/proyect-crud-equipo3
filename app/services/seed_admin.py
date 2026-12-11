import os
from sqlalchemy.orm import Session

from app.modelos.usuario import Usuario
from app.services.auth_service import hash_password


def ensure_initial_admin(db: Session) -> Usuario | None:
    """Crea el usuario admin inicial desde variables de entorno si no existe."""
    raw_email = (os.getenv("ADMIN_EMAIL") or "").strip().lower()
    raw_password = os.getenv("ADMIN_PASSWORD") or ""
    raw_nombre = (os.getenv("ADMIN_NOMBRE") or "Administrador").strip()

    if not raw_email or not raw_password:
        return None

    existing = db.query(Usuario).filter(Usuario.email == raw_email).first()
    if existing is not None:
        return existing

    admin = Usuario(
        email=raw_email,
        nombre=raw_nombre or "Administrador",
        password_hash=hash_password(raw_password),
        rol="admin",
        activo=True,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    return admin