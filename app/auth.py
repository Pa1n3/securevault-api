import hashlib
import os
import secrets
import bcrypt
import jwt

from datetime import datetime, timedelta, timezone
from jwt.exceptions import InvalidTokenError
from dotenv import load_dotenv
from fastapi import HTTPException, Security, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from app.database import execute_query

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY is not set in .env file. Server cannot start.")
# HS256 needs a key of at least 32 bytes. A short one can be guessed offline from
# any token, and whoever has the key can log in as anyone.
if len(SECRET_KEY.encode('utf-8')) < 32:
    raise RuntimeError("SECRET_KEY must be at least 32 bytes long. Server cannot start.")
ALGORITHM = os.getenv("ALGORITHM", "HS256")  # fallback to HS256 if .env fails
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))

security = HTTPBearer()


# ─── Password Functions ───────────────────────────────────────

def hash_password(password: str) -> str:
    password_bytes = password.encode('utf-8')
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password_bytes, salt).decode('utf-8')


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(
        plain_password.encode('utf-8'),
        hashed_password.encode('utf-8')
    )


# Login checks against this when the username does not exist, so that both cases
# take the same time. It is the hash of a random value nobody knows.
DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(32))


# ─── Reset Tokens ─────────────────────────────────────────────

def hash_reset_token(token: str) -> str:
    """Only this hash is stored, so a leaked database holds no usable tokens.

    A fast hash is enough here. bcrypt slows down guessing of weak passwords,
    but a token is 32 random bytes and cannot be guessed.
    """
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


# ─── JWT Functions ────────────────────────────────────────────

def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token"
        )


# ─── Dependencies ─────────────────────────────────────────────

def get_current_user(credentials: HTTPAuthorizationCredentials = Security(security)):
    token = credentials.credentials
    payload = decode_token(token)

    user_id = payload.get("user_id")
    if not user_id:
        raise HTTPException(status_code=401, detail="Invalid token payload")

    user = execute_query(
        "SELECT id, username, email, role, token_version FROM users WHERE id = %s",
        (user_id,),
        fetch='one'
    )

    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    # A password reset raises the version, which logs out every older token
    if payload.get("token_version") != user[4]:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    return {"id": user[0], "username": user[1], "email": user[2], "role": user[3]}


def require_admin(current_user: dict = Security(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    return current_user
