from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator


MAX_CANTIDAD = 2_147_483_647


class DetallePedidoCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    variante_id: int = Field(..., gt=0, strict=True)
    cantidad: int = Field(..., gt=0, le=MAX_CANTIDAD, strict=True)


class VariantePedidoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    producto: str
    sku: str
    talla: str
    color: str

    @field_validator("producto", mode="before")
    @classmethod
    def extraer_nombre_producto(cls, valor):
        return getattr(valor, "nombre", valor)


class DetallePedidoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    pedido_id: int
    variante_id: int
    variante: VariantePedidoOut
    cantidad: int
    precio_unitario: Decimal

    @computed_field
    @property
    def subtotal(self) -> Decimal:
        return (self.precio_unitario * self.cantidad).quantize(Decimal("0.01"))
