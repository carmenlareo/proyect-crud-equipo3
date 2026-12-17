from sqlalchemy import BigInteger, Boolean, CheckConstraint, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.config.config import Base


class Usuario(Base):
    __tablename__ = "usuarios"
    __table_args__ = (
        CheckConstraint(
            "email = lower(btrim(email)) AND email <> ''",
            name="usuarios_email_check",
        ),
        CheckConstraint(
            "btrim(nombre) <> ''",
            name="usuarios_nombre_check",
        ),
        CheckConstraint(
            "btrim(password_hash) <> ''",
            name="usuarios_password_hash_check",
        ),
        CheckConstraint(
            "rol IN ('usuario', 'admin')",
            name="usuarios_rol_check",
        ),
        Index("ix_usuarios_rol_activo", "rol", "activo"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True, nullable=False)
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    rol: Mapped[str] = mapped_column(String(20), nullable=False, default="usuario")
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)