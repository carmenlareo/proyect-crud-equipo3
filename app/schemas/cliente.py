from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class ClienteBase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nombre: str = Field(..., min_length=1, max_length=120)
    email: EmailStr = Field(..., max_length=254)
    telefono: str | None = Field(default=None, max_length=30)
    activo: bool = True

    @field_validator("nombre")
    @classmethod
    def validar_nombre(cls, v: str) -> str:
        limpio = v.strip()
        if not limpio:
            raise ValueError("El nombre no puede estar vacío")
        return limpio

    @field_validator("email")
    @classmethod
    def normalizar_email(cls, v: EmailStr) -> str:
        return str(v).strip().lower()

    @field_validator("telefono")
    @classmethod
    def validar_telefono(cls, v: str | None) -> str | None:
        if v is None:
            return None
        limpio = v.strip()
        if not limpio:
            raise ValueError("El teléfono no puede contener solo espacios")
        return limpio


class ClienteCreate(ClienteBase):
    pass


class ClienteUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nombre: str | None = Field(default=None, min_length=1, max_length=120)
    email: EmailStr | None = Field(default=None, max_length=254)
    telefono: str | None = Field(default=None, max_length=30)
    activo: bool | None = None

    @field_validator("nombre", "email", "activo", mode="before")
    @classmethod
    def rechazar_nulos_explicitos(cls, valor):
        if valor is None:
            raise ValueError("El campo no puede ser null")
        return valor

    @field_validator("nombre")
    @classmethod
    def validar_nombre(cls, v: str | None) -> str | None:
        if v is None:
            return None
        limpio = v.strip()
        if not limpio:
            raise ValueError("El nombre no puede estar vacío")
        return limpio

    @field_validator("email")
    @classmethod
    def normalizar_email(cls, v: EmailStr | None) -> str | None:
        if v is None:
            return None
        return str(v).strip().lower()

    @field_validator("telefono")
    @classmethod
    def validar_telefono(cls, v: str | None) -> str | None:
        if v is None:
            return None
        limpio = v.strip()
        if not limpio:
            raise ValueError("El teléfono no puede contener solo espacios")
        return limpio


class ClienteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nombre: str
    email: str
    telefono: str | None
    activo: bool
    usuario_id: int | None = None