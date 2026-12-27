"""Login, registration, JWT checks and rate limits."""
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
import pytest

from app.database import execute_query
from tests.conftest import PASSWORD


def login(client, username, password):
    return client.post("/users/login", json={"username": username, "password": password})


def make_token(key=os.environ["SECRET_KEY"], algorithm="HS256", minutes=5, **claims):
    payload = {"user_id": 1, "token_version": 0, "exp": datetime.now(timezone.utc) + timedelta(minutes=minutes)}
    return jwt.encode({**payload, **claims}, key, algorithm=algorithm)


def get_me(client, token):
    return client.get("/users/me", headers={"Authorization": f"Bearer {token}"})


def test_login_returns_a_working_token(client, alice):
    response = login(client, "alice", PASSWORD)

    assert response.status_code == 200
    assert get_me(client, response.json()["access_token"]).json()["username"] == "alice"


def test_profile_shows_only_the_expected_fields(client, alice):
    profile = client.get("/users/me", headers=alice).json()

    assert profile == {"id": 1, "username": "alice", "email": "alice@example.com", "role": "user"}


def test_wrong_username_and_wrong_password_look_the_same(client, alice):
    wrong_password = login(client, "alice", "not-the-password")
    wrong_username = login(client, "nobody", "not-the-password")

    assert wrong_password.status_code == wrong_username.status_code == 401
    assert wrong_password.json() == wrong_username.json()


def test_unknown_username_still_runs_bcrypt(client, alice, monkeypatch):
    # bcrypt is most of the login time. Skipping it for unknown usernames would
    # make those replies faster and reveal which usernames exist. Counting calls
    # is reliable where measuring time is not.
    hashes_checked = []
    real_checkpw = bcrypt.checkpw

    def counting_checkpw(password, hashed):
        hashes_checked.append(hashed)
        return real_checkpw(password, hashed)

    monkeypatch.setattr(bcrypt, "checkpw", counting_checkpw)
    login(client, "alice", "not-the-password")
    login(client, "nobody", "not-the-password")

    assert len(hashes_checked) == 2
    # "$2b$12$": the same cost factor means the same amount of work.
    assert hashes_checked[0][:7] == hashes_checked[1][:7]


def test_password_is_stored_as_a_bcrypt_hash(client, alice):
    stored = execute_query("SELECT password FROM users WHERE username = 'alice'", fetch="one")[0]

    assert stored.startswith("$2b$")
    assert PASSWORD not in stored


def test_sixth_login_in_a_minute_is_blocked(client, alice):
    statuses = [login(client, "alice", "wrong-password").status_code for _ in range(5)]
    assert statuses == [401] * 5

    # Even the correct password is refused once the limit is reached.
    assert login(client, "alice", PASSWORD).status_code == 429


def test_sixth_registration_in_a_minute_is_blocked(client):
    statuses = [
        client.post("/users/register", json={
            "username": f"user{i}", "email": f"user{i}@example.com", "password": PASSWORD,
        }).status_code
        for i in range(6)
    ]

    assert statuses == [200] * 5 + [429]


@pytest.mark.parametrize("key, starts", [
    ("", False),
    ("your-secret-key-here", False),  # the example value from older versions
    ("k" * 31, False),
    ("k" * 32, True),
])
def test_app_refuses_to_start_with_a_weak_secret_key(key, starts):
    # The key is checked on import, so each case needs a new Python process.
    result = subprocess.run(
        [sys.executable, "-c", "import app.auth"],
        env={**os.environ, "SECRET_KEY": key}, capture_output=True, text=True
    )

    assert (result.returncode == 0) is starts
    if not starts:
        assert "SECRET_KEY" in result.stderr


def test_request_without_a_token_is_rejected(client):
    assert client.get("/users/me").status_code == 401


def test_make_token_builds_tokens_the_api_accepts(client, alice):
    # Proves the rejections below are caused by the one thing each token changes.
    assert get_me(client, make_token()).status_code == 200


@pytest.mark.parametrize("token", [
    pytest.param(make_token(minutes=-1), id="expired"),
    pytest.param(make_token(key="another-key-that-is-at-least-32-bytes!!"), id="wrong key"),
    pytest.param(make_token(key=None, algorithm="none"), id="alg none"),
    pytest.param("not-a-jwt", id="garbage"),
])
def test_bad_tokens_are_rejected(client, alice, token):
    assert get_me(client, token).status_code == 401


@pytest.mark.filterwarnings("ignore::jwt.warnings.InsecureKeyLengthWarning")
def test_algorithm_is_pinned(client, alice):
    # Signed with the real key, so only the algorithm check can reject it.
    assert get_me(client, make_token(algorithm="HS512")).status_code == 401
