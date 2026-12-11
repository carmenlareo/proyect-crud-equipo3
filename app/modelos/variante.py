from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, FetchedValue, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.config.config import Base

if TYPE_CHECKING:
    from app.modelos.detalle_pedido import DetallePedido
    from app.modelos.producto import Producto


class Variante(Base):
    __tablename__ = "variantes"
    __table_args__ = (
        UniqueConstraint("producto_id", "talla", "color", name="uq_variante"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, index=True)
    producto_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("productos.id", ondelete="RESTRICT"),
        nullable=False,
    )
    # El trigger de PostgreSQL genera el valor durante el INSERT.
    sku: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, server_default=FetchedValue()
    )
    talla: Mapped[str] = mapped_column(String(10), nullable=False)
    color: Mapped[str] = mapped_column(String(50), nullable=False)
    stock: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    producto: Mapped["Producto"] = relationship(back_populates="variantes")
    detalles_pedido: Mapped[list["DetallePedido"]] = relationship(
        back_populates="variante"
    )
