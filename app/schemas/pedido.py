from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

from app.schemas.detalle_pedido import DetallePedidoCreate, DetallePedidoOut

EstadoPedido = Literal["pendiente", "completado", "cancelado"]


class PedidoCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cliente_id: int = Field(..., gt=0, strict=True)
    detalles: list[DetallePedidoCreate] = Field(..., min_length=1)

    @field_validator("detalles")
    @classmethod
    def agrupar_variantes(
        cls, detalles: list[DetallePedidoCreate]
    ) -> list[DetallePedidoCreate]:
        cantidades: dict[int, int] = {}
        for detalle in detalles:
            cantidades[detalle.variante_id] = (
                cantidades.get(detalle.variante_id, 0) + detalle.cantidad
            )
        # Validar también la suma y bloquear filas en un orden común a los pedidos.
        return [
            DetallePedidoCreate(variante_id=variante_id, cantidad=cantidades[variante_id])
            for variante_id in sorted(cantidades)
        ]


class PedidoUpdateEstado(BaseModel):
    model_config = ConfigDict(extra="forbid")

    estado: EstadoPedido


class ClientePedidoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nombre: str


class PedidoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    cliente_id: int
    cliente: ClientePedidoOut
    fecha_creacion: datetime
    estado: EstadoPedido
    detalles: list[DetallePedidoOut] = Field(default_factory=list)

    @computed_field
    @property
    def total(self) -> Decimal:
        return sum((detalle.subtotal for detalle in self.detalles), Decimal("0.00")).quantize(
            Decimal("0.01")
        )


class PedidoPagina(BaseModel):
    items: list[PedidoOut]
    total: int = Field(ge=0)
    skip: int = Field(ge=0)
    limit: int = Field(ge=1, le=200)
