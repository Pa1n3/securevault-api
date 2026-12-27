"""Forgot password and reset password."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from app.database import execute_query
from app.routers import users
from tests.conftest import PASSWORD

NEW_PASSWORD = "a-brand-new-password"


def forgot(client, email):
    return client.post("/users/forgot-password", json={"email": email})


def reset(client, token, password=NEW_PASSWORD, confirm=None):
    return client.post("/users/reset-password", json={
        "token": token, "new_password": password, "confirm_password": confirm or password,
    })


def can_login(client, password):
    response = client.post("/users/login", json={"username": "alice", "password": password})
    return response.status_code == 200


@pytest.fixture
def token(client, alice, monkeypatch):
    """Request a reset for alice, with a token value the test knows."""
    monkeypatch.setattr(users.secrets, "token_urlsafe", lambda length: "known-reset-token")
    assert forgot(client, "alice@example.com").status_code == 200
    return "known-reset-token"


def test_forgot_password_does_not_reveal_accounts(client, alice):
    known = forgot(client, "alice@example.com")
    unknown = forgot(client, "nobody@example.com")

    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json()


def test_token_is_not_printed_by_default(token, capsys, client):
    forgot(client, "alice@example.com")

    assert token not in capsys.readouterr().out


def test_token_is_printed_in_dev_mode(token, capsys, client, monkeypatch):
    monkeypatch.setattr(users, "DEV_MODE", True)
    forgot(client, "alice@example.com")

    assert token in capsys.readouterr().out


def test_fourth_reset_request_in_a_minute_is_blocked(client):
    statuses = [forgot(client, "nobody@example.com").status_code for _ in range(4)]

    assert statuses == [200, 200, 200, 429]


def test_sixth_reset_attempt_in_a_minute_is_blocked(client):
    statuses = [reset(client, "guessed-token").status_code for _ in range(6)]

    assert statuses == [400] * 5 + [429]


def test_token_is_not_stored_in_plain_text(client, token):
    stored = execute_query("SELECT token FROM password_resets", fetch="one")[0]

    assert stored != token
    # Someone who steals the table cannot use the stored value as a token.
    assert reset(client, stored).status_code == 400


def test_reset_changes_the_password(client, token):
    assert reset(client, token).status_code == 200

    assert can_login(client, NEW_PASSWORD)
    assert not can_login(client, PASSWORD)


def test_token_works_only_once(client, token):
    assert reset(client, token).status_code == 200

    assert reset(client, token, "attacker-password").status_code == 400
    assert not can_login(client, "attacker-password")


def test_token_works_only_once_when_used_at_the_same_moment(client, token, monkeypatch):
    # Hold both requests at the hashing step, after each has seen a valid token.
    both_checked = Barrier(2, timeout=10)
    real_hash = users.hash_password

    def hash_when_both_arrive(password):
        both_checked.wait()
        return real_hash(password)

    monkeypatch.setattr(users, "hash_password", hash_when_both_arrive)
    passwords = ["first-new-password", "second-new-password"]
    with ThreadPoolExecutor(2) as pool:
        statuses = list(pool.map(lambda p: reset(client, token, p).status_code, passwords))

    assert sorted(statuses) == [200, 400]
    assert can_login(client, passwords[statuses.index(200)])
    assert not can_login(client, passwords[statuses.index(400)])


def test_token_lasts_ten_minutes(token):
    lifetime = execute_query(
        "SELECT EXTRACT(EPOCH FROM expires_at - created_at) FROM password_resets", fetch="one"
    )[0]

    assert lifetime == pytest.approx(600, abs=1)


def test_expired_token_is_rejected(client, token):
    execute_query("UPDATE password_resets SET expires_at = NOW() - INTERVAL '1 second'")

    assert reset(client, token).status_code == 400
    assert can_login(client, PASSWORD)


def test_reset_logs_out_existing_sessions(client, alice, bob, token):
    assert client.get("/users/me", headers=alice).status_code == 200

    assert reset(client, token).status_code == 200

    # Someone who stole the old login must not keep access. Bob is unaffected.
    assert client.get("/users/me", headers=alice).status_code == 401
    assert client.get("/users/me", headers=bob).status_code == 200


def test_reset_cancels_other_reset_links(client, alice, bob, monkeypatch):
    tokens = iter(["older-link", "newer-link", "bobs-link"])
    monkeypatch.setattr(users.secrets, "token_urlsafe", lambda length: next(tokens))
    for name in ["alice", "alice", "bob"]:
        forgot(client, f"{name}@example.com")

    assert reset(client, "newer-link").status_code == 200
    assert reset(client, "older-link", "attacker-password").status_code == 400
    assert not can_login(client, "attacker-password")
    assert reset(client, "bobs-link").status_code == 200


def test_password_over_72_bytes_is_rejected(client, token):
    # bcrypt ignores everything after 72 bytes. The Georgian letter is 3 bytes.
    for password in ["x" * 73, "ა" * 25]:
        assert reset(client, token, password).status_code == 422
        assert client.post("/users/register", json={
            "username": "carol", "email": "carol@example.com", "password": password,
        }).status_code == 422

    assert reset(client, token, "ა" * 24).status_code == 200


def test_unknown_token_is_rejected(client, token):
    assert reset(client, "some-other-token").status_code == 400


def test_mismatched_passwords_are_rejected(client, token):
    assert reset(client, token, confirm="something-different").status_code == 400
    assert can_login(client, PASSWORD)
