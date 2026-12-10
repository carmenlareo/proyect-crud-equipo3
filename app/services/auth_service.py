# app/services/auth_service.py
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt
from jwt.exceptions import PyJWTError
from sqlalchemy.orm import Session

from app.config.settings import settings
from app.modelos.usuario import Usuario


def hash_password(plain_password: str) -> str:
    """Genera un salt aleatorio y devuelve el hash bcrypt de la contraseña."""
    password_bytes = plain_password.encode("utf-8")
    salt = bcrypt.gensalt()
    hashed_bytes = bcrypt.hashpw(password_bytes, salt)
    return hashed_bytes.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Comprueba si una contraseña coincide con su hash (que ya incluye su salt)."""
    password_bytes = plain_password.encode("utf-8")
    hashed_bytes = hashed_password.encode("utf-8")
    return bcrypt.checkpw(password_bytes, hashed_bytes)


def create_access_token(
    subject: str | int,
    rol: str,
    expires_delta: timedelta | None = None,
) -> str:
    """Crea un JWT firmado con sujeto (sub), rol y expiración (exp)."""
    expire = datetime.now(timezone.utc) + (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    payload: dict[str, Any] = {
        "sub": str(subject),
        "rol": rol,
        "exp": expire,
    }
    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


def decode_access_token(token: str) -> dict[str, Any] | None:
    """Decodifica y valida un JWT; devuelve el payload o None si no es válido."""
    try:
        return jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except PyJWTError:
        return None


def authenticate_user(db: Session, email: str, password: str) -> Usuario | None:
    """Valida email, estado activo y contraseña; devuelve el Usuario o None."""
    email_limpio = email.strip().lower()
    user = db.query(Usuario).filter(Usuario.email == email_limpio).first()
    if user is None or not user.activo:
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user