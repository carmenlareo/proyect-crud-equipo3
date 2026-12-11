from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.modelos.usuario import Usuario
from app.services.auth_service import authenticate_user, create_access_token, hash_password


def _build_test_session() -> Session:
    from app.config.settings import settings

    test_url = (
        f"postgresql+psycopg://{settings.DB_USER}:{settings.DB_PASSWORD}"
        f"@{settings.DB_HOST}:{settings.DB_PORT}/zapateria_test"
    )
    engine = create_engine(test_url, pool_pre_ping=True)
    SessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        class_=Session,
    )
    return SessionLocal()


def crear_admin_si_no_existe(
    db: Session,
    email: str,
    password: str,
    nombre: str = "Administrador Inicial",
) -> Usuario:
    email_limpio = email.strip().lower()
    existing = db.query(Usuario).filter(Usuario.email == email_limpio).first()
    if existing is not None:
        return existing

    admin = Usuario(
        email=email_limpio,
        nombre=nombre,
        password_hash=hash_password(password),
        rol="admin",
        activo=True,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    return admin


def test_alta_inicial_admin_es_idempotente_y_permite_login(client: TestClient):
    email_raw = "Admin.Inicial@zapateria.com"
    password = "ClaveSeguraTest123!"

    db = _build_test_session()
    try:
        # 1. Alta inicial: normaliza email, hashea password y marca rol='admin' y activo=True
        admin_1 = crear_admin_si_no_existe(db, email=email_raw, password=password)
        assert admin_1.id is not None
        assert admin_1.email == "admin.inicial@zapateria.com"
        assert admin_1.rol == "admin"
        assert admin_1.activo is True
        assert admin_1.password_hash != password
        assert admin_1.password_hash.startswith("$2")

        # 2. Idempotencia: segunda llamada no duplica el registro
        admin_2 = crear_admin_si_no_existe(db, email=email_raw, password=password)
        assert admin_2.id == admin_1.id
        total = (
            db.query(Usuario)
            .filter(Usuario.email == "admin.inicial@zapateria.com")
            .count()
        )
        assert total == 1

        # 3. Verificación de autenticación y generación de token
        assert authenticate_user(db, email=email_raw, password=password) is not None
        assert authenticate_user(db, email=email_raw, password="MalPassword123!") is None
        token_directo = create_access_token(subject=admin_1.id, rol=admin_1.rol)
        assert isinstance(token_directo, str) and len(token_directo) > 0
    finally:
        db.close()

    # 4. Flujo HTTP completo con TestClient contra zapateria_test
    login_resp = client.post(
        "/auth/login",
        data={"username": email_raw, "password": password},
    )


    assert login_resp.status_code == 200
    token_data = login_resp.json()
    assert "access_token" in token_data
    assert token_data.get("token_type", "bearer").lower() == "bearer"

    me_resp = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {token_data['access_token']}"},
    )
    assert me_resp.status_code == 200
    me_data = me_resp.json()
    assert me_data["email"] == "admin.inicial@zapateria.com"
    assert me_data["rol"] == "admin"