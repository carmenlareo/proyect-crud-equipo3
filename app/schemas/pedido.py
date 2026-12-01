from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.detalle_pedido import DetallePedidoCreate, DetallePedidoOut

EstadoPedido = Literal["pendiente", "completado", "cancelado"]


class PedidoCreate(BaseModel):
    cliente_id: int = Field(..., gt=0)
    detalles: list[DetallePedidoCreate] = Field(..., min_length=1)

    @field_validator("detalles")
    @classmethod
    def validar_variantes_unicas(
        cls, v: list[DetallePedidoCreate]
    ) -> list[DetallePedidoCreate]:
        ids = [item.variante_id for item in v]
        if len(ids) != len(set(ids)):
            raise ValueError("No se puede repetir la misma variante en el pedido")
        return v


class PedidoUpdateEstado(BaseModel):
    estado: EstadoPedido


class PedidoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    cliente_id: int
    fecha_creacion: datetime
    estado: EstadoPedido
    detalles: list[DetallePedidoOut] = []