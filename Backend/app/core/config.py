"""
Core Configuration Module - GrobsAI Backend
"""
import json
import os
from typing import Annotated, Any, List, Optional
from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode
from functools import lru_cache


# Placeholder values shipped in .env.example. Refuse to boot in production with these.
_PLACEHOLDER_MARKERS = ("change-this", "change-in-production", "your-", "dev-secret")


class Settings(BaseSettings):
    # Base Directory
    BASE_DIR: str = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    # Application
    APP_NAME: str = "GrobsAI Backend"
    APP_VERSION: str = "1.0.0"
    APP_URL: str = "http://localhost:5173"
    DEBUG: bool = False
    ENVIRONMENT: str = "development"

    # API
    API_V1_PREFIX: str = "/api"
    # Expose /docs, /redoc and /openapi.json. Defaults to off in production (see validate_for_production).
    ENABLE_DOCS: Optional[bool] = None

    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # Database
    SQLALCHEMY_DATABASE_URL: str = "sqlite:///./grobs.db"

    @property
    def database_url(self) -> str:
        if self.SQLALCHEMY_DATABASE_URL.startswith("sqlite:///./"):
            db_path = os.path.join(self.BASE_DIR, self.SQLALCHEMY_DATABASE_URL.replace("sqlite:///./", ""))
            return f"sqlite:///{db_path}"
        return self.SQLALCHEMY_DATABASE_URL

    DATABASE_POOL_SIZE: int = 5
    DATABASE_MAX_OVERFLOW: int = 10

    # Security
    SECRET_KEY: Optional[str] = None
    REFRESH_SECRET_KEY: Optional[str] = None
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # CORS — accepts a JSON list ('["https://a.com"]') or a comma-separated string ("https://a.com,https://b.com")
    CORS_ORIGINS: Annotated[List[str], NoDecode] = ["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:5174"]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: Any) -> List[str]:
        if isinstance(value, str):
            value = value.strip()
            if value.startswith("["):
                value = json.loads(value)
            else:
                value = [v for v in value.split(",")]
        return [str(v).strip().rstrip("/") for v in value if str(v).strip()]

    # Rate Limiting (per client IP, per process)
    RATE_LIMIT_PER_MINUTE: int = 300
    # Stricter limit for credential endpoints (login, register, password reset)
    AUTH_RATE_LIMIT_PER_MINUTE: int = 10
    RATE_LIMIT_CALLS: int = 100
    RATE_LIMIT_WINDOW: int = 60  # 1 minute

    # Cache Settings
    CACHE_MAX_SIZE: int = 100
    CACHE_TTL: int = 3600  # 1 hour
    REDIS_URL: Optional[str] = None

    # File Storage
    UPLOAD_DIR: str = "uploads"

    @property
    def upload_path(self) -> str:
        path = os.path.join(self.BASE_DIR, self.UPLOAD_DIR)
        os.makedirs(path, exist_ok=True)
        return path

    MAX_FILE_SIZE_MB: int = 10
    ALLOWED_FILE_TYPES: List[str] = ["application/pdf"]
    SKIP_LLM_PARSING: bool = False

    # Cloud Storage
    STORAGE_PROVIDER: str = "local"
    AWS_S3_BUCKET: Optional[str] = None
    AWS_S3_REGION: Optional[str] = None
    GCS_BUCKET: Optional[str] = None

    # LLM Providers
    LLM_PROVIDER: str = "google"
    OPENAI_API_KEY: Optional[str] = None
    ANTHROPIC_API_KEY: Optional[str] = None
    GEMINI_API_KEY: Optional[str] = None
    HUGGINGFACE_API_KEY: Optional[str] = None

    # LLM Models
    OPENAI_MODEL: str = "gpt-4o"
    ANTHROPIC_MODEL: str = "claude-3-5-sonnet-20241022"
    GEMINI_MODEL: str = "gemini-2.0-flash"

    # Embedding
    EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    EMBEDDING_PROVIDER: str = "huggingface"

    # Job APIs
    ADZUNA_APP_ID: Optional[str] = None
    ADZUNA_API_KEY: Optional[str] = None
    JOOBLE_API_KEY: Optional[str] = None
    THEIRSTACK_API_KEY: Optional[str] = None

    # Vector Database
    VECTOR_DB_PROVIDER: str = "chroma"
    PINECONE_API_KEY: Optional[str] = None
    PINECONE_ENVIRONMENT: Optional[str] = None
    WEAVIATE_URL: Optional[str] = None
    WEAVIATE_API_KEY: Optional[str] = None
    CHROMA_PERSIST_DIR: str = "chroma_db"

    @property
    def chroma_persist_path(self) -> str:
        path = os.path.join(self.BASE_DIR, self.CHROMA_PERSIST_DIR)
        os.makedirs(path, exist_ok=True)
        return path

    # Celery
    CELERY_BROKER_URL: str = "redis://127.0.0.1:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://127.0.0.1:6379/0"
    CELERY_TASK_TRACK_STARTED: bool = True
    CELERY_TASK_TIME_LIMIT: int = 3600  # 1 hour

    # Email
    SMTP_HOST: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    SMTP_FROM_EMAIL: str = "noreply@grobsai.com"
    SMTP_FROM_NAME: str = "GrobsAI"

    # Stripe
    STRIPE_API_KEY: Optional[str] = None
    STRIPE_SECRET_KEY: Optional[str] = None
    STRIPE_WEBHOOK_SECRET: Optional[str] = None

    # Encryption
    RESUME_ENCRYPTION_KEY: Optional[str] = None
    ENCRYPTION_KEY: Optional[str] = None

    # Logging — set LOG_FILE to an empty string to log to stdout only (recommended in containers)
    LOG_LEVEL: str = "INFO"
    LOG_FILE: str = "backend.log"

    @property
    def log_file_path(self) -> Optional[str]:
        if not self.LOG_FILE:
            return None
        return os.path.join(self.BASE_DIR, self.LOG_FILE)

    LOG_FORMAT: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"


    # Monitoring
    SENTRY_DSN: Optional[str] = None

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() == "production"

    @property
    def docs_enabled(self) -> bool:
        if self.ENABLE_DOCS is not None:
            return self.ENABLE_DOCS
        return not self.is_production

    def validate_for_production(self) -> None:
        """Fail fast on unsafe configuration when ENVIRONMENT=production."""
        if not self.is_production:
            return
        errors: List[str] = []

        def _is_placeholder(value: Optional[str]) -> bool:
            return not value or any(m in value.lower() for m in _PLACEHOLDER_MARKERS)

        if _is_placeholder(self.SECRET_KEY) or len(self.SECRET_KEY or "") < 32:
            errors.append("SECRET_KEY must be set to a random value of at least 32 characters")
        if _is_placeholder(self.REFRESH_SECRET_KEY) or len(self.REFRESH_SECRET_KEY or "") < 32:
            errors.append("REFRESH_SECRET_KEY must be set to a random value of at least 32 characters")
        elif self.REFRESH_SECRET_KEY == self.SECRET_KEY:
            errors.append("REFRESH_SECRET_KEY must differ from SECRET_KEY")
        if self.ENCRYPTION_KEY:
            try:
                from cryptography.fernet import Fernet
                Fernet(self.ENCRYPTION_KEY.encode())
            except Exception:
                errors.append("ENCRYPTION_KEY must be a valid Fernet key (Fernet.generate_key())")
        else:
            errors.append("ENCRYPTION_KEY must be set (generate with Fernet.generate_key())")
        if self.DEBUG:
            errors.append("DEBUG must be false")
        if "*" in self.CORS_ORIGINS:
            errors.append("CORS_ORIGINS must list explicit origins, not '*'")
        if not self.REDIS_URL:
            errors.append("REDIS_URL must be set (used for refresh-token storage shared across workers)")
        if self.SQLALCHEMY_DATABASE_URL.startswith("sqlite"):
            errors.append("SQLALCHEMY_DATABASE_URL must point to a server database (e.g. PostgreSQL), not SQLite")

        if errors:
            raise RuntimeError(
                "Refusing to start with unsafe production configuration:\n  - " + "\n  - ".join(errors)
            )

    model_config = {
        "env_file": os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), ".env"),
        "case_sensitive": True,
        "extra": "ignore"
    }


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

# Fail fast (API, Celery workers and Alembic all import this module)
settings.validate_for_production()


def config(key: str, default=None):
    return getattr(settings, key, default)
