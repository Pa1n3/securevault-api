"""Shared test setup.

The tests run against a real PostgreSQL database, because the ownership and
token expiry rules are part of the SQL. A stubbed database would not notice if
"AND user_id = %s" were removed from a query.
"""
import os

import pytest
from dotenv import load_dotenv
from psycopg2.extensions import parse_dsn

load_dotenv()

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
if not TEST_DATABASE_URL:
    pytest.exit("Set TEST_DATABASE_URL to an empty PostgreSQL database.", returncode=1)

# Every test empties the tables, so refuse to touch anything but a test database.
if not parse_dsn(TEST_DATABASE_URL).get("dbname", "").endswith("_test"):
    pytest.exit("The TEST_DATABASE_URL database name must end in '_test'.", returncode=1)

# The app reads its settings on import, so set them before importing it.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["SECRET_KEY"] = "test-secret-key-that-is-at-least-32-bytes"
os.environ["ALGORITHM"] = "HS256"
os.environ["DEV_MODE"] = "false"

from fastapi.testclient import TestClient  # noqa: E402

from app.database import execute_query  # noqa: E402
from app.errors import limiter  # noqa: E402
from app.main import app  # noqa: E402

PASSWORD = "correct-horse-battery"


@pytest.fixture(scope="session")
def running_app():
    # "with" runs the lifespan, which creates the tables.
    with TestClient(app):
        yield app


@pytest.fixture
def client(running_app):
    """A client with an empty database and fresh rate limit counters."""
    execute_query("TRUNCATE users, notes, files, password_resets RESTART IDENTITY CASCADE")
    limiter.reset()
    return TestClient(running_app)


@pytest.fixture
def make_user(client):
    """Register a user, log in, and return the headers that authenticate them."""
    def _make_user(username, role="user"):
        response = client.post("/users/register", json={
            "username": username,
            "email": f"{username}@example.com",
            "password": PASSWORD,
        })
        assert response.status_code == 200

        # The API has no way to create an admin, so set the role directly.
        if role != "user":
            execute_query("UPDATE users SET role = %s WHERE username = %s", (role, username))

        response = client.post("/users/login", json={"username": username, "password": PASSWORD})
        assert response.status_code == 200
        limiter.reset()  # logins made during setup must not use up the test's limit
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return _make_user


@pytest.fixture
def alice(make_user):
    return make_user("alice")


@pytest.fixture
def bob(make_user):
    return make_user("bob")


@pytest.fixture
def admin(make_user):
    return make_user("boss", role="admin")
