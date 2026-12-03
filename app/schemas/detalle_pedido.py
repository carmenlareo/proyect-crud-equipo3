from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class DetallePedidoCreate(BaseModel):
    variante_id: int = Field(..., gt=0)
    cantidad: int = Field(..., gt=0)


class DetallePedidoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    pedido_id: int
    variante_id: int
    cantidad: int
    precio_unitario: Decimal