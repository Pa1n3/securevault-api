"""The app itself: metadata and error handlers."""
from fastapi.testclient import TestClient

from app.database import execute_query
from app.models import create_tables


def test_app_keeps_its_title(client):
    assert client.get("/openapi.json").json()["info"]["title"] == "SecureVault API"


def test_old_api_key_column_is_removed_on_startup(client):
    execute_query("ALTER TABLE users ADD COLUMN api_key VARCHAR(64)")
    create_tables()

    assert execute_query(
        "SELECT 1 FROM information_schema.columns WHERE table_name = 'users' AND column_name = 'api_key'",
        fetch="one"
    ) is None


def test_unknown_route_uses_custom_404(client):
    response = client.get("/does-not-exist")

    assert response.status_code == 404
    assert response.json() == {"error": "not_found", "message": "Route not found"}


def test_404_raised_by_a_route_keeps_its_message(client, alice):
    response = client.get("/notes/999", headers=alice)

    assert response.status_code == 404
    assert response.json() == {"error": "not_found", "message": "Note not found"}


def test_unexpected_error_does_not_leak_details(running_app, client, alice, monkeypatch):
    def broken_query(*args, **kwargs):
        raise RuntimeError("connection to db-internal-host failed")

    monkeypatch.setattr("app.routers.notes.execute_query", broken_query)
    response = TestClient(running_app, raise_server_exceptions=False).get("/notes/", headers=alice)

    assert response.status_code == 500
    assert response.json() == {"error": "server_error", "message": "Something went wrong"}
