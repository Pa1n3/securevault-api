"""Admin-only endpoints."""
import pytest

from app.database import execute_query

ADMIN_ENDPOINTS = ["/users/all", "/notes/admin/all"]


@pytest.mark.parametrize("url", ADMIN_ENDPOINTS)
def test_admin_is_allowed(client, admin, url):
    assert client.get(url, headers=admin).status_code == 200


@pytest.mark.parametrize("url", ADMIN_ENDPOINTS)
def test_normal_user_is_forbidden(client, alice, url):
    assert client.get(url, headers=alice).status_code == 403


@pytest.mark.parametrize("url", ADMIN_ENDPOINTS)
def test_anonymous_is_rejected(client, url):
    assert client.get(url).status_code == 401


def test_demoted_admin_loses_access_immediately(client, admin):
    # The token still says "admin", but the role is read from the database.
    execute_query("UPDATE users SET role = 'user' WHERE username = 'boss'")

    assert client.get("/users/all", headers=admin).status_code == 403


def test_user_cannot_register_as_admin(client):
    response = client.post("/users/register", json={
        "username": "mallory", "email": "mallory@example.com",
        "password": "long-enough-password", "role": "admin",
    })

    assert response.json()["role"] == "user"


def test_user_list_does_not_include_password_hashes(client, admin):
    assert "password" not in client.get("/users/all", headers=admin).json()[0]
