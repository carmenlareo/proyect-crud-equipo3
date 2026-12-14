from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

TallaPermitida = Literal["36", "37", "38", "39", "40"]
ColorPermitido = Literal["negro", "blanco", "rojo"]
MAX_STOCK = 2_147_483_647  # Límite de INTEGER en PostgreSQL.


class VarianteCreate(BaseModel):
    # El SKU y el ID los genera PostgreSQL; no se aceptan en la petición.
    model_config = ConfigDict(extra="forbid")

    producto_id: int = Field(..., gt=0)
    talla: TallaPermitida
    color: ColorPermitido
    stock: int = Field(default=0, ge=0, le=MAX_STOCK, strict=True)
    activo: bool = True


class VarianteUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    activo: bool | None = Field(default=None, strict=True)

    @field_validator("activo")
    @classmethod
    def rechazar_nulos_explicitos(cls, valor):
        # Omitir un campo conserva su valor; enviar null no es una actualización válida.
        if valor is None:
            raise ValueError("El campo no admite null")
        return valor


class ReposicionStock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cantidad: int = Field(..., gt=0, le=MAX_STOCK, strict=True,
                          description="Unidades que se suman al stock actual.")


class AjusteStock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cantidad: int = Field(..., ge=-MAX_STOCK, le=MAX_STOCK, strict=True,
                          description="Variación del stock: positiva suma; negativa resta. Nunca cero.")

    @field_validator("cantidad")
    @classmethod
    def rechazar_cero(cls, valor: int) -> int:
        if valor == 0:
            raise ValueError("El ajuste no puede ser cero")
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