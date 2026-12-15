"""El identificador de una ficha no acredita su propiedad."""
from unittest.mock import Mock

from fastapi import HTTPException
import pytest

from app.modelos.cliente import Cliente
from app.modelos.usuario import Usuario
from app.schemas.pedido import PedidoCreate
from app.services.pedido_service import crear_pedido


@pytest.mark.parametrize('owner', [None, 99])
def test_unowned_or_foreign_customer_is_rejected_without_writes(owner):
    customer = Cliente(id=1, nombre='Persona ficticia', email='cliente@example.com',
                       activo=True, usuario_id=owner)
    current = Usuario(id=17, nombre='Usuario ficticio', email='usuario@example.com',
                      rol='usuario', activo=True, password_hash='unused')
    session = Mock()
    session.get.return_value = customer
    payload = PedidoCreate(cliente_id=1, detalles=[{'variante_id': 1, 'cantidad': 1}])
    with pytest.raises(HTTPException) as error:
        crear_pedido(session, payload, current_user=current)
    assert error.value.status_code == 403
    assert customer.usuario_id == owner
    session.scalar.assert_not_called()
    session.add.assert_not_called()
    session.flush.assert_not_called()
    session.commit.assert_not_called()
    session.rollback.assert_called_once()
