"""Application core configuration using Pydantic Settings."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    APP_ENV: str = "development"
    APP_NAME: str = "ShoeODM"
    API_V1_PREFIX: str = "/api/v1"
    DEBUG: bool = False

    # Security
    SECRET_KEY: str = "change-me-to-a-random-secret-key-at-least-32-chars"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30  # 30 minutes
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30  # 30 days
    JWT_ALGORITHM: str = "HS256"

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.lower() == "production"

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/shoeodm"

    # CORS
    CORS_ORIGINS: list[str] = ["http://localhost:5173", "http://localhost:3000"]

    # Storage
    STORAGE_LOCAL_PATH: str = "./storage"

    # Timezone
    TIMEZONE: str = "Asia/Shanghai"

    # Logging
    LOG_LEVEL: str = "INFO"

    @property
    def PROJECT_ROOT(self) -> Path:
        return Path(__file__).resolve().parent.parent.parent

    @property
    def STORAGE_PATH(self) -> Path:
        path = Path(self.STORAGE_LOCAL_PATH)
        if not path.is_absolute():
            path = self.PROJECT_ROOT.parent / path
        path.mkdir(parents=True, exist_ok=True)
        return path


settings = Settings()
