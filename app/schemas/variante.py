from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

TallaPermitida = Literal["36", "37", "38", "39", "40"]
ColorPermitido = Literal["negro", "blanco", "rojo"]


class VarianteCreate(BaseModel):
    # El SKU y el ID los genera PostgreSQL; no se aceptan en la petición.
    model_config = ConfigDict(extra="forbid")

    producto_id: int = Field(..., gt=0)
    talla: TallaPermitida
    color: ColorPermitido
    stock: int = Field(default=0, ge=0, strict=True)
    activo: bool = True


class VarianteUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stock: int | None = Field(default=None, ge=0, strict=True)
    activo: bool | None = Field(default=None, strict=True)

    @field_validator("stock", "activo")
    @classmethod
    def rechazar_nulos_explicitos(cls, valor):
        # Omitir un campo conserva su valor; enviar null no es una actualización válida.
        if valor is None:
            raise ValueError("El campo no admite null")
        return valor


class VarianteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    producto_id: int
    sku: str
    talla: TallaPermitida
    color: ColorPermitido
    stock: int
    activo: bool