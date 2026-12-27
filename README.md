# SecureVault API

[![Tests](https://github.com/Pa1n3/securevault-api/actions/workflows/tests.yml/badge.svg)](https://github.com/Pa1n3/securevault-api/actions/workflows/tests.yml)

A notes and file storage REST API built with Python and FastAPI, demonstrating secure authentication, role-based access control, and real-world security implementations. Built as a portfolio project showcasing backend development and security engineering skills.

---

## Features

- **JWT Authentication** — secure token-based auth with expiry
- **Role-Based Access Control** — user and admin roles with protected routes
- **Password Security** — bcrypt hashing, reset flow with expiring tokens that are stored hashed
- **IDOR Protection** — ownership verification on all resource access
- **Rate Limiting** — brute force protection on authentication endpoints
- **File Upload** — extension whitelisting, content checks, size limits, UUID-safe filenames
- **Input Validation** — schema-level validation on all incoming data
- **Error Handling** — custom JSON responses that hide internal details and never repeat passwords

---

## Tech Stack

| Layer | Technology |
|---|---|
| Language | Python 3.11+ |
| Framework | FastAPI |
| Database | PostgreSQL |
| Authentication | JWT (PyJWT) |
| Password Hashing | bcrypt |
| Rate Limiting | SlowAPI |
| Validation | Pydantic |

---

## Security Implementations

| Vulnerability | Implementation |
|---|---|
| SQL Injection | Parameterized queries throughout |
| Brute Force | Rate limiting per IP — 5/minute on login, registration and password reset, 3/minute on reset requests |
| IDOR | Ownership check on every resource query |
| Weak Passwords | Minimum length of 8 characters, maximum 72 bytes (the bcrypt limit) |
| Plaintext Passwords | bcrypt hashing — never stored in plaintext |
| Privilege Escalation | Role verification on every admin route |
| Unsafe File Upload | Extension whitelist, file signature check, 5MB limit + UUID filename generation |
| Info Leakage | Same login error and response time for a wrong username or password |
| Token Forgery | JWT signature verification + algorithm pinning |
| Unlimited Reset | One-time use tokens with 10 minute expiry, stored as SHA-256 hashes |
| Stolen Sessions | A password reset logs out every session and cancels other reset links |

---

## Project Structure

```
securevault-api/
├── app/
│   ├── main.py          # app entry point, middleware
│   ├── database.py      # PostgreSQL connection + query executor
│   ├── models.py        # table definitions
│   ├── schemas.py       # request/response validation
│   ├── auth.py          # JWT + password logic
│   ├── errors.py        # custom exception handlers + rate limiter
│   └── routers/
│       ├── users.py     # auth endpoints
│       ├── notes.py     # notes CRUD
│       └── files.py     # file upload
├── tests/
├── .github/workflows/  # runs the tests on GitHub
├── Dockerfile
├── compose.yaml        # API + PostgreSQL for local use
├── SECURITY.md         # attacks, defenses and known limits
├── uploads/
├── .env
├── requirements.txt
└── requirements-dev.txt   # adds pytest and httpx
```

---

## Run with Docker

This starts the API and PostgreSQL together, with nothing else to install.

1. Copy `.env.example` to `.env` and set `SECRET_KEY` to a random value of at least 32 bytes. `DATABASE_URL` is not used by Docker.
2. Start it:

```bash
docker compose up --build
```

API docs are at `http://127.0.0.1:8000/docs`. To stop it and delete its data, run `docker compose down --volumes`.

---

## Installation

**1. Clone the repository**
```bash
git clone https://github.com/Pa1n3/securevault-api
cd securevault-api
```

**2. Create virtual environment**
```bash
python -m venv venv
venv\Scripts\activate        # Windows
source venv/bin/activate     # Linux/Mac
```

**3. Install dependencies**
```bash
pip install -r requirements.txt
```

**4. Configure environment**
```bash
cp .env.example .env
# Edit .env with your database credentials and secret key
```

Reset tokens are not emailed yet. To try the reset flow locally, set `DEV_MODE=true` and the token is printed to the server log. Leave it off everywhere else.

**5. Set up PostgreSQL**
```sql
CREATE USER vaultuser WITH PASSWORD 'yourpassword';
CREATE DATABASE securevault OWNER vaultuser;
```

**6. Run the server**
```bash
uvicorn app.main:app --reload
```

API docs available at: `http://127.0.0.1:8000/docs`

---

## Running the Tests

The tests use a real PostgreSQL database, because the ownership and token expiry rules are enforced in SQL. They empty its tables, so give them a separate one. The name must end in `_test`.

```sql
CREATE DATABASE securevault_test OWNER vaultuser;
```

Add it to `.env`:

```
TEST_DATABASE_URL=postgresql://vaultuser:yourpassword@localhost/securevault_test
```

```bash
pip install -r requirements-dev.txt
pytest
```

---

## API Endpoints

### Authentication
| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST | `/users/register` | No | Create account |
| POST | `/users/login` | No | Get JWT token |
| GET | `/users/me` | Yes | Your profile |
| POST | `/users/forgot-password` | No | Request reset token |
| POST | `/users/reset-password` | No | Reset with token |
| GET | `/users/all` | Admin | All users |

### Notes
| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST | `/notes/` | Yes | Create note |
| GET | `/notes/` | Yes | Your notes |
| GET | `/notes/{id}` | Yes | Single note (owner only) |
| PUT | `/notes/{id}` | Yes | Update note, all fields optional |
| DELETE | `/notes/{id}` | Yes | Delete note |
| GET | `/notes/admin/all` | Admin | All notes |

### Files
| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST | `/files/upload` | Yes | Upload file |
| GET | `/files/` | Yes | Your files |

---

## Security Notes

This project was built with a security-first mindset. Every feature was designed by first asking: *"How could this be exploited?"*

Key decisions:
- Rate limits apply to login, registration and the password reset endpoints, not globally, to avoid blocking normal use
- Reset tokens are single-use and expire in 10 minutes — preventing token reuse attacks
- File uploads use UUID-generated names — preventing path traversal via filename manipulation
- Login gives the same error in the same time for a wrong username or password, and forgot-password always gives the same reply. Registration still reveals taken names
- The accepted JWT algorithm comes from server settings, never from the token — preventing algorithm confusion attacks

---

## Author

**Sandro** — IT Specialist & Backend Developer  
Focused on building secure APIs and systems with Python.

---
