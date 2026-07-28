"""Application entry point — FastAPI app factory."""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.logging import setup_logging


def _check_production_secret() -> None:
    """Refuse to start in production with the default SECRET_KEY."""
    if settings.is_production:
        if settings.SECRET_KEY.startswith("change-me") or len(settings.SECRET_KEY) < 32:
            raise RuntimeError(
                "CRITICAL: Production SECRET_KEY is insecure. "
                "Generate a strong random key and set it in the environment."
            )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan: startup and shutdown events."""
    setup_logging()
    _check_production_secret()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    description="Shoe ODM Development Collaboration System",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API router
app.include_router(api_router, prefix=settings.API_V1_PREFIX)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Global exception handler — returns unified error format."""
    import logging
    logger = logging.getLogger(__name__)
    logger.exception("Unhandled exception: %s", exc)

    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "code": "INTERNAL_ERROR",
            "message": "服务器内部错误",
            "details": str(exc) if settings.DEBUG else None,
        },
    )
