"""Authentication endpoint placeholder.

This is a DEVELOPMENT-ONLY placeholder. A full authentication system
with token refresh, password hashing, and user management will be
implemented later.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.config import settings

router = APIRouter(tags=["auth"])


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


@router.post("/auth/login", response_model=TokenResponse)
async def login(body: LoginRequest) -> TokenResponse:
    """DEV placeholder: always returns a dummy token.

    DO NOT use in production. This will be replaced with real
    authentication in a future phase.
    """
    if settings.APP_ENV.lower() not in {"development", "test"}:
        raise HTTPException(status_code=404, detail="Not found")

    if body.username == "admin" and body.password == "admin":
        return TokenResponse(
            access_token="dev-dummy-token-do-not-use-in-production",
            token_type="bearer",
        )
    raise HTTPException(status_code=401, detail="Invalid credentials")
