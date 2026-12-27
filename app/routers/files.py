import os
import uuid
from fastapi import APIRouter, UploadFile, File, Depends, HTTPException
from app.database import execute_query
from app.auth import get_current_user
from app.schemas import can_be_stored

router = APIRouter(prefix="/files", tags=["Files"])

UPLOAD_DIR = "uploads"
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB
MAX_FILENAME_LENGTH = 255  # same length as the filename column
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".pdf", ".txt"}

# The first bytes that real files of each type start with
FILE_SIGNATURES = {
    ".jpg": b"\xff\xd8\xff",
    ".jpeg": b"\xff\xd8\xff",
    ".png": b"\x89PNG\r\n\x1a\n",
    ".pdf": b"%PDF-",
}


def content_matches_extension(contents: bytes, ext: str) -> bool:
    if ext in FILE_SIGNATURES:
        return contents.startswith(FILE_SIGNATURES[ext])

    # Text files have no signature, so require valid UTF-8 without null bytes.
    try:
        return "\x00" not in contents.decode("utf-8")
    except UnicodeDecodeError:
        return False


@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user)
):
    # The original name is stored in the database, so it has to fit there
    if len(file.filename) > MAX_FILENAME_LENGTH or not can_be_stored(file.filename):
        raise HTTPException(status_code=400, detail="Invalid filename")

    # Check extension
    _, ext = os.path.splitext(file.filename)
    if ext.lower() not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"File type not allowed. Allowed: {ALLOWED_EXTENSIONS}"
        )
    
    # Read one byte past the limit: enough to know the file is too large without
    # loading all of it into memory
    contents = await file.read(MAX_FILE_SIZE + 1)
    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail="File too large (max 5MB)")
    
    # The client chooses the filename, so the extension alone proves nothing
    if not content_matches_extension(contents, ext.lower()):
        raise HTTPException(status_code=400, detail="File content does not match its extension")
    
    # Generate safe filename 
    safe_filename = f"{uuid.uuid4().hex}{ext}"
    filepath = os.path.join(UPLOAD_DIR, safe_filename)
    
    # Save file. Git ignores the uploads folder, so a fresh clone does not have it.
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    with open(filepath, "wb") as f:
        f.write(contents)
    
    # Save record to DB
    record = execute_query(
        """
        INSERT INTO files (user_id, filename, filepath, filesize)
        VALUES (%s, %s, %s, %s)
        RETURNING id, filename, filesize
        """,
        (current_user["id"], file.filename, filepath, len(contents)),
        fetch='one'
    )
    
    return {
        "id": record[0],
        "original_name": record[1],
        "size": record[2],
        "saved_as": safe_filename
    }


@router.get("/")
def get_my_files(current_user: dict = Depends(get_current_user)):
    files = execute_query(
        "SELECT id, filename, filesize, uploaded_at FROM files WHERE user_id = %s",
        (current_user["id"],),
        fetch='all'
    )
    return [{"id": f[0], "filename": f[1], "size": f[2], "uploaded": str(f[3])} 
            for f in files]