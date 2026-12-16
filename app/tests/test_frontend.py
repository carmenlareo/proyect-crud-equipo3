"""Static UI delivery must preserve API routes and keep private files outside it."""
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def web_client(monkeypatch):
    monkeypatch.setenv("CACHE_ENABLED", "false")
    monkeypatch.setenv("WS_ENABLED", "false")
    with TestClient(app) as client:
        yield client


@pytest.mark.parametrize("path,content_type,marker", [
    ("/interfaz/", "text/html", 'id="login-form"'),
    ("/interfaz/css/styles.css", "text/css", "--color-sage"),
    ("/interfaz/js/api.js", "text/javascript", "requestApi"),
    ("/interfaz/js/catalogo.js", "text/javascript", "createCatalogController"),
    ("/interfaz/js/pedidos.js", "text/javascript", "createOrdersController"),
    ("/interfaz/js/realtime.js", "text/javascript", "createRealtimeController"),
    ("/interfaz/js/app.js", "text/javascript", '"/auth/login"'),
])
def test_ui_resources_are_served(web_client, path, content_type, marker):
    response = web_client.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith(content_type)
    assert marker in response.text


def test_ui_directory_redirect_preserves_relative_resources(web_client):
    response = web_client.get("/interfaz", follow_redirects=False)
    assert response.status_code in (307, 308)
    assert response.headers["location"].endswith("/interfaz/")


def test_api_is_available_alongside_ui(web_client):
    assert web_client.get("/health").json() == {"status": "ok"}
    schema = web_client.get("/openapi.json")
    assert schema.status_code == 200
    assert "/auth/login" in schema.json()["paths"]
    assert "/auth/me" in schema.json()["paths"]


@pytest.mark.parametrize("path", [
    "/interfaz/.env",
    "/interfaz/%2e%2e/.env",
    "/interfaz/%2e%2e/app/config/settings.py",
    "/interfaz/scripts/create_local_admin.py",
])
def test_ui_does_not_publish_private_files(web_client, path):
    assert web_client.get(path).status_code == 404
