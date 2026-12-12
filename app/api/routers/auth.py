from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.api.dependencies import get_session, require_roles
from app.modelos.usuario import Usuario
from app.schemas.auth import TokenResponse, UsuarioResponse
from app.services.auth_service import authenticate_user, create_access_token

router = APIRouter(prefix="/auth", tags=["Autenticación"])


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Iniciar sesión y obtener token JWT",
    responses={
        401: {
            "description": "Email o contraseña incorrectos, o usuario inactivo",
        }
    },
)
def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: Annotated[Session, Depends(get_session)],
) -> TokenResponse:
    """Autentica al usuario por email (`username`) y contraseña y devuelve un JWT Bearer."""
    user = authenticate_user(db, email=form_data.username, password=form_data.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email o contraseña incorrectos",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(subject=user.id, rol=user.rol)
    return TokenResponse(access_token=access_token, token_type="bearer")


@router.get(
    "/me",
    response_model=UsuarioResponse,
    summary="Obtener perfil del usuario autenticado",
    responses={
        401: {
            "description": "Token ausente, inválido o expirado",
        },
        403: {
            "description": "Rol sin permiso para acceder al recurso",
        },
    },
)
def read_current_user(
    current_user: Annotated[Usuario, Depends(require_roles("admin", "usuario"))],
) -> Usuario:
    """Devuelve los datos del usuario autenticado mediante el token Bearer."""
    return current_user