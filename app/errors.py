from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address


# ─── 404 Handler ─────────────────────────────────────────────

async def not_found_handler(request: Request, exc):
    # This runs for every 404, including ones raised inside a route such as
    # "Note not found". Starlette uses "Not Found" when no route matched.
    message = "Route not found" if exc.detail == "Not Found" else exc.detail
    return JSONResponse(
        status_code=404,
        content={
            "error": "not_found",
            "message": message
        }
    )


# ─── 422 Handler ─────────────────────────────────────────────

async def validation_error_handler(request: Request, exc: RequestValidationError):
    # FastAPI's default reply repeats the rejected input, which can be a password.
    errors = [
        {"type": e["type"], "loc": e["loc"], "msg": e["msg"]} for e in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": errors})


# ─── 500 Handler ─────────────────────────────────────────────

async def server_error_handler(request: Request, exc):
    return JSONResponse(
        status_code=500,
        content={
            "error": "server_error",
            "message": "Something went wrong"
        }
    )


limiter = Limiter(key_func=get_remote_address)
