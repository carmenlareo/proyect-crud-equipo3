from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ProductoBase(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=150)
    marca: str | None = Field(default=None, max_length=80)
    descripcion: str | None = None
    precio: Decimal = Field(..., gt=0, max_digits=10, decimal_places=2)
    activo: bool = True

    @field_validator("nombre")
    @classmethod
    def validar_nombre(cls, v: str) -> str:
        limpio = v.strip()
        if not limpio:
            raise ValueError("El nombre del producto no puede estar vacío")
        return limpio

    @field_validator("precio")
    @classmethod
    def validar_precio(cls, v: Decimal) -> Decimal:
        if v.is_nan() or v <= 0:
            raise ValueError("El precio debe ser mayor que 0")
        return v


class ProductoCreate(ProductoBase):
    pass


class ProductoUpdate(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=150)
    marca: str | None = Field(default=None, max_length=80)
    descripcion: str | None = None
    precio: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    activo: bool | None = None

    @field_validator("nombre")
    @classmethod
    def validar_nombre(cls, v: str | None) -> str:
        if v is None:
            raise ValueError("El nombre no puede ser nulo")
        limpio = v.strip()
        if not limpio:
            raise ValueError("El nombre del producto no puede estar vacío")
        return limpio

    @field_validator("precio")
    @classmethod
    def validar_precio(cls, v: Decimal | None) -> Decimal:
        if v is None:
            raise ValueError("El precio no puede ser nulo")
        if v.is_nan() or v <= 0:
            raise ValueError("El precio debe ser mayor que 0")
        return v

    @field_validator("activo")
    @classmethod
    def validar_activo(cls, v: bool | None) -> bool:
        if v is None:
            raise ValueError("El estado activo no puede ser nulo")
        return v


class ProductoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nombre: str
    marca: str | None
    descripcion: str | None
    precio: Decimal
    activo: bool