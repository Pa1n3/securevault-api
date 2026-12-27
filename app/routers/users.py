from fastapi import APIRouter, BackgroundTasks, HTTPException, Depends
from app.errors import limiter 
from fastapi import Request
from app.schemas import UserRegister, UserLogin, UserResponse, TokenResponse, ForgotPassword,ResetPassword
from app.database import execute_query
import os
import secrets

from app.auth import (
    DUMMY_PASSWORD_HASH,
    hash_password, verify_password, hash_reset_token,
    create_access_token,
    get_current_user, require_admin
)

router = APIRouter(prefix="/users", tags=["Users"])

# Off unless explicitly enabled, so a missing setting is the safe setting.
DEV_MODE = os.getenv("DEV_MODE", "false").strip().lower() == "true"


@router.post("/register", response_model=UserResponse)
@limiter.limit("5/minute")
def register(request: Request, data: UserRegister):
    # Check if username or email already exists

    existing = execute_query(
        "SELECT id FROM users WHERE username = %s OR email = %s",
        (data.username, data.email),
        fetch='one'
    )
    
    if existing:
        raise HTTPException(status_code=400, detail="Username or email already taken")
    
    # Hash the password
    hashed = hash_password(data.password)
    
    # Insert new user
    user = execute_query(
        """
        INSERT INTO users (username, email, password)
        VALUES (%s, %s, %s)
        RETURNING id, username, email, role
        """,
        (data.username, data.email, hashed),
        fetch='one'
    )
    
    return {
        "id": user[0],
        "username": user[1],
        "email": user[2],
        "role": user[3]
    }


@router.post("/login", response_model=TokenResponse)
@limiter.limit("5/minute")
def login(request:Request , data: UserLogin):
    # Find user
    
    user = execute_query(
        "SELECT id, username, password, role, token_version FROM users WHERE username = %s",
        (data.username,),
        fetch='one'
    )
    
    # IMPORTANT: Always say "Invalid credentials" never "User not found"
    # Telling attackers which field is wrong is an info leak
    # Always run bcrypt, even for unknown usernames. Skipping it would make the
    # reply much faster and reveal which usernames exist.
    password_hash = user[2] if user else DUMMY_PASSWORD_HASH
    password_ok = verify_password(data.password, password_hash)
    if not user or not password_ok:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    # Create JWT
    token = create_access_token({
        "sub": user[1],
        "user_id": user[0],
        "role": user[3],
        "token_version": user[4]
    })
    
    return {"access_token": token}


@router.get("/me", response_model=UserResponse)
def get_me(current_user: dict = Depends(get_current_user)):
    """Get your own profile"""
    return current_user

def save_reset_token(user_id: int):
    token = secrets.token_urlsafe(32)

    execute_query("""
        INSERT INTO password_resets(user_id, token, expires_at)
        VALUES (%s, %s, NOW() + INTERVAL '10 minutes')
    """, (user_id, hash_reset_token(token)))

    # A real deployment would email the token here. Anyone who can read the
    # logs could use a logged token to take over the account.
    if DEV_MODE:
        print(f"DEV ONLY - Reset token: {token}")


@router.post("/forgot-password")
@limiter.limit("3/minute")
def create_token(request: Request, data: ForgotPassword, background_tasks: BackgroundTasks):
    user = execute_query(
        "SELECT id FROM users WHERE email = %s",
        (data.email,),
        fetch='one'
    )

    # Respond the same way whether or not the account exists. A different
    # status or message would let anyone test which emails are registered.
    # The token is saved after the reply is sent, so the time matches too.
    if user:
        background_tasks.add_task(save_reset_token, user[0])

    return {"message": "If this email exists, a reset link has been sent"}


@router.post("/reset-password")
@limiter.limit("5/minute")
def reset_password(request: Request, data: ResetPassword):

    # Step 1 — check passwords match first (no DB needed)
    if data.new_password != data.confirm_password:
        raise HTTPException(400, "Passwords do not match")

    token_hash = hash_reset_token(data.token)

    # Step 2 — reject bad tokens early, before the slow password hash
    valid = execute_query(
        """SELECT 1
           FROM password_resets
           WHERE token = %s
           AND used = false
           AND expires_at > NOW()""",
        (token_hash,),
        fetch='one'
    )

    if not valid:
        raise HTTPException(400, "Invalid or expired token")

    # Step 3 — hash new password
    hashed = hash_password(data.new_password)

    # Step 4 — in one statement, so all of it happens or none of it:
    #   - use up this token and every other reset token of the same user
    #   - change the password
    #   - raise token_version, which logs out all existing sessions
    # If two requests arrive together, the second waits for the first, then
    # finds used = true and changes nothing.
    updated = execute_query(
        """
        WITH claimed AS (
            UPDATE password_resets SET used = true
            WHERE used = false AND user_id = (
                SELECT user_id FROM password_resets
                WHERE token = %s AND used = false AND expires_at > NOW()
            )
            RETURNING user_id
        )
        UPDATE users SET password = %s, token_version = token_version + 1
        WHERE id IN (SELECT user_id FROM claimed)
        RETURNING users.id
        """,
        (token_hash, hashed),
        fetch='one'
    )

    if not updated:
        raise HTTPException(400, "Invalid or expired token")

    return {"message": "Password reset successful"}
@router.get("/all")
def get_all_users(admin: dict = Depends(require_admin)):
    """Admin only — see all users"""
    users = execute_query(
        "SELECT id, username, email, role, created_at FROM users",
        fetch='all'
    )
    return [{"id": u[0], "username": u[1], "email": u[2], 
             "role": u[3], "created_at": str(u[4])} for u in users]

