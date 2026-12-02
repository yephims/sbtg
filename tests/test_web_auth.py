"""Тесты веб-панели: аутентификация через волшебную ссылку."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.web.main import app


def test_root_redirects_to_dashboard() -> None:
    """Корень перенаправляет на дашборд."""
    client = TestClient(app)
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/dashboard"


def test_login_page_accessible() -> None:
    """Страница входа доступна без авторизации."""
    client = TestClient(app)
    response = client.get("/auth/login")
    assert response.status_code == 200


def test_magic_get_shows_confirm_form_without_consuming() -> None:
    """GET волшебной ссылки (как у превью Telegram) только показывает форму входа."""
    client = TestClient(app)
    response = client.get("/auth/magic", params={"token": "abc123"}, follow_redirects=False)
    assert response.status_code == 200
    assert 'method="post"' in response.text
    assert 'value="abc123"' in response.text
    assert "sbtg_session" not in response.headers.get("set-cookie", "")


def test_dashboard_requires_auth() -> None:
    """Дашборд требует авторизации (403 без сессии)."""
    client = TestClient(app)
    response = client.get("/dashboard", follow_redirects=False)
    assert response.status_code == 403


def test_sites_require_auth() -> None:
    """Страница объектов требует авторизации (403 без сессии)."""
    client = TestClient(app)
    response = client.get("/sites", follow_redirects=False)
    assert response.status_code == 403


def test_workers_require_auth() -> None:
    """Страница работников требует авторизации (403 без сессии)."""
    client = TestClient(app)
    response = client.get("/workers", follow_redirects=False)
    assert response.status_code == 403


def test_shifts_require_auth() -> None:
    """Страница смен требует авторизации (403 без сессии)."""
    client = TestClient(app)
    response = client.get("/shifts", follow_redirects=False)
    assert response.status_code == 403


def test_openapi_accessible() -> None:
    """OpenAPI схема доступна."""
    client = TestClient(app)
    response = client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    paths = schema["paths"]
    expected_routes = [
        "/auth/login",
        "/auth/magic",
        "/auth/logout",
        "/dashboard",
        "/sites",
        "/shifts",
        "/shifts/export",
    ]
    for route in expected_routes:
        assert route in paths, f"Route {route} not found in OpenAPI schema"
