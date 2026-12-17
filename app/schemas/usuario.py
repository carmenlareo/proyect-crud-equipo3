from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class UsuarioBase(BaseModel):
    email: EmailStr = Field(..., max_length=254)
    nombre: str = Field(..., min_length=1, max_length=120)
    rol: str = Field(default="usuario", min_length=1, max_length=20)
    activo: bool = True

    @field_validator("email")
    @classmethod
    def normalizar_email(cls, v: EmailStr) -> str:
        return str(v).strip().lower()

    @field_validator("nombre")
    @classmethod
    def validar_nombre(cls, v: str) -> str:
        limpio = v.strip()
        if not limpio:
            raise ValueError("El nombre no puede estar vacío")
        return limpio

    @field_validator("rol")
    @classmethod
    def normalizar_rol(cls, v: str) -> str:
        rol_limpio = v.strip().lower()
        if rol_limpio not in {"usuario", "admin"}:
            raise ValueError("El rol debe ser 'usuario' o 'admin'")
        return rol_limpio


class UsuarioCreate(UsuarioBase):
    password: str = Field(..., min_length=8, max_length=128)


class UsuarioUpdate(BaseModel):
    email: EmailStr | None = Field(default=None, max_length=254)
    nombre: str | None = Field(default=None, min_length=1, max_length=120)
    password: str | None = Field(default=None, min_length=8, max_length=128)
    rol: str | None = Field(default=None, min_length=1, max_length=20)
    activo: bool | None = None

    @field_validator("email")
    @classmethod
    def normalizar_email(cls, v: EmailStr | None) -> str | None:
        if v is None:
            return None
        return str(v).strip().lower()

    @field_validator("nombre")
    @classmethod
    def validar_nombre(cls, v: str | None) -> str | None:
        if v is None:
            return None
        limpio = v.strip()
        if not limpio:
            raise ValueError("El nombre no puede estar vacío")
        return limpio

    @field_validator("rol")
    @classmethod
    def normalizar_rol(cls, v: str | None) -> str | None:
        if v is None:
            return None
        rol_limpio = v.strip().lower()
        if rol_limpio not in {"usuario", "admin"}:
            raise ValueError("El rol debe ser 'usuario' o 'admin'")
        return rol_limpio


class UsuarioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    nombre: str
    rol: str
    activo: bool