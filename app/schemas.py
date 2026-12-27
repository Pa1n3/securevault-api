from pydantic import AfterValidator, BaseModel, EmailStr, Field
from typing import Annotated, Optional


def can_be_stored(value: str) -> bool:
    """PostgreSQL text must be valid UTF-8 and cannot contain a null character."""
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return "\x00" not in value


def check_text(value: str) -> str:
    if not can_be_stored(value):
        raise ValueError("Contains characters that are not allowed")
    return value


# Use this instead of str for text sent by a client. Without the check, such
# text reaches the database driver and becomes a 500 error.
Text = Annotated[str, AfterValidator(check_text)]


def check_new_password(value: str) -> str:
    # bcrypt ignores everything after 72 bytes, so refuse it instead of silently
    # storing a weaker password. This counts bytes: "a" is 1, a Georgian letter is 3.
    if len(value.encode("utf-8")) > 72:
        raise ValueError("Password must be at most 72 bytes")
    return value


NewPassword = Annotated[Text, Field(min_length=8), AfterValidator(check_new_password)]


# ─── User Schemas ─────────────────────────────────────────────

class UserRegister(BaseModel):
    username: str = Field(
        min_length= 3,
        max_length = 30,
        pattern= "^[a-zA-Z0-9_]+$",
    )
    email: EmailStr = Field(max_length=100)  # same length as the email column
    password: NewPassword


class UserLogin(BaseModel):
    username: Text
    password: Text

class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    role: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ─── Note Schemas ─────────────────────────────────────────────

# Same length as the title column. Without it, a longer title is a database error.
MAX_TITLE_LENGTH = 200


class NoteCreate(BaseModel):
    title: Text = Field(max_length=MAX_TITLE_LENGTH)
    content: Text
    is_private: bool = True


class NoteUpdate(BaseModel):
    # "Optional" only allows null. The default is what lets a field be left out.
    title: Optional[Text] = Field(default=None, max_length=MAX_TITLE_LENGTH)
    content: Optional[Text] = None
    is_private: Optional[bool] = None


class NoteResponse(BaseModel):
    id: int
    user_id: int
    title: str
    content: str
    is_private: bool    
# ─── Password Schemas ─────────────────────────────────────────────

class ForgotPassword(BaseModel):
    email : EmailStr
class ResetPassword(BaseModel):  
    token: Text
    new_password: NewPassword
    confirm_password: Text
