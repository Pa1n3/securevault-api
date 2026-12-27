"""Input the database cannot store must be refused with a 4xx error, not a 500."""
import json

import pytest

from tests.conftest import PASSWORD

# PostgreSQL text cannot hold a null character. A lone surrogate is half of a
# Unicode pair, which JSON can express but UTF-8 cannot.
UNSTORABLE = [pytest.param("a\x00b", id="null"), pytest.param("a\ud800b", id="surrogate")]


def send(client, method, url, body, headers=None):
    # json.dumps writes both characters as \u escapes, as an attacker would.
    return client.request(method, url, content=json.dumps(body), headers={
        **(headers or {}), "Content-Type": "application/json"
    })


@pytest.mark.parametrize("text", UNSTORABLE)
@pytest.mark.parametrize("url, body, field", [
    ("/users/register", {"username": "carol", "email": "carol@example.com"}, "password"),
    ("/users/login", {"password": PASSWORD}, "username"),
    ("/users/login", {"username": "alice"}, "password"),
    ("/users/reset-password", {"new_password": PASSWORD, "confirm_password": PASSWORD}, "token"),
    ("/users/reset-password", {"token": "t", "confirm_password": PASSWORD}, "new_password"),
    ("/notes/", {"content": "text"}, "title"),
    ("/notes/", {"title": "title"}, "content"),
])
def test_unstorable_text_is_rejected(client, alice, url, body, field, text):
    value = text * 4  # long enough to pass the minimum password length
    assert send(client, "POST", url, {**body, field: value}, alice).status_code == 422


@pytest.mark.parametrize("text", UNSTORABLE)
@pytest.mark.parametrize("field", ["title", "content"])
def test_unstorable_text_is_rejected_in_note_updates(client, alice, field, text):
    client.post("/notes/", headers=alice, json={"title": "t", "content": "c"})

    assert send(client, "PUT", "/notes/1", {field: text}, alice).status_code == 422


def test_email_longer_than_the_column_is_rejected(client):
    email = "carol@" + "a" * 50 + "." + "b" * 50 + ".com"
    body = {"username": "carol", "email": email, "password": PASSWORD}

    assert client.post("/users/register", json=body).status_code == 422


def test_validation_errors_do_not_repeat_the_input(client):
    body = {"username": "carol", "email": "carol@example.com", "password": "short"}
    response = client.post("/users/register", json=body)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "password"]
    assert "short" not in json.dumps([error.get("input") for error in response.json()["detail"]])
