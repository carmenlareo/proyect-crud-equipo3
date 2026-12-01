from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, ForeignKey, Integer, Numeric, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.config.config import Base

if TYPE_CHECKING:
    from app.modelos.pedido import Pedido
    from app.modelos.variante import Variante


class DetallePedido(Base):
    __tablename__ = "detalles_pedido"
    __table_args__ = (
        UniqueConstraint("pedido_id", "variante_id", name="uq_detalle_variante"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, index=True)
    pedido_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("pedidos.id", ondelete="RESTRICT"),
        nullable=False,
    )
    variante_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("variantes.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    cantidad: Mapped[int] = mapped_column(Integer, nullable=False)
    precio_unitario: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)

    pedido: Mapped["Pedido"] = relationship(back_populates="detalles")
    variante: Mapped["Variante"] = relationship(back_populates="detalles_pedido")