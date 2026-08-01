"""Centralized application configuration.

Defines the TrustLens AI backend configuration using Pydantic Settings,
loading values from environment variables (and a local ``.env`` file)
with validation and sensible defaults.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application-wide configuration settings.

    Values are loaded from environment variables and/or a ``.env`` file.
    Grouped by concern (application, database, security, logging, AI,
    uploads, external APIs, and feature flags).
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # ------------------------------------------------------------------
    # Application
    # ------------------------------------------------------------------
    APP_NAME: str = "TrustLens AI"
    APP_ENV: Literal["development", "staging", "production"] = "development"
    APP_DEBUG: bool = True
    APP_VERSION: str = "1.0.0"
    API_V1_PREFIX: str = "/api/v1"
    TIMEZONE: str = "UTC"

    # ------------------------------------------------------------------
    # Server
    # ------------------------------------------------------------------
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    RELOAD: bool = True
    WORKERS: int = 1

    # ------------------------------------------------------------------
    # Database — PostgreSQL
    # ------------------------------------------------------------------
    POSTGRES_USER: str = "trustlens_user"
    POSTGRES_PASSWORD: str = ""
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str = "trustlens_db"
    DATABASE_URL: str = ""

    # ------------------------------------------------------------------
    # Database — SQLite
    # ------------------------------------------------------------------
    SQLITE_DATABASE_URL: str = "sqlite+aiosqlite:///./trustlens.db"
    USE_SQLITE: bool = True

    # ------------------------------------------------------------------
    # JWT Authentication
    # ------------------------------------------------------------------
    SECRET_KEY: str = "change-this-to-a-long-random-secret-key"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    TOKEN_ISSUER: str = "trustlens-ai"

    # ------------------------------------------------------------------
    # CORS
    # ------------------------------------------------------------------
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000"
    CORS_ALLOW_CREDENTIALS: bool = True
    CORS_ALLOW_METHODS: str = "*"
    CORS_ALLOW_HEADERS: str = "*"

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    LOG_DIR: str = "./logs"
    LOG_FILE_API: str = "api.log"
    LOG_FILE_ERROR: str = "error.log"
    LOG_FILE_ENGINE: str = "engine.log"
    LOG_ROTATION_SIZE_MB: int = 10
    LOG_BACKUP_COUNT: int = 5

    # ------------------------------------------------------------------
    # AI Model Configuration
    # ------------------------------------------------------------------
    AI_MODEL_DEVICE: Literal["cpu", "cuda"] = "cpu"
    AI_MODEL_CACHE_DIR: str = "./models_cache"
    HUGGINGFACE_HUB_TOKEN: str = ""
    TRANSFORMERS_OFFLINE: bool = False

    # ------------------------------------------------------------------
    # Embedding Model
    # ------------------------------------------------------------------
    EMBEDDING_MODEL_NAME: str = "sentence-transformers/all-MiniLM-L6-v2"
    EMBEDDING_DIMENSION: int = 384
    EMBEDDING_BATCH_SIZE: int = 32

    # ------------------------------------------------------------------
    # spaCy Model
    # ------------------------------------------------------------------
    SPACY_MODEL_NAME: str = "en_core_web_sm"
    SPACY_DISABLE_PIPES: str = ""

    # ------------------------------------------------------------------
    # FAISS Vector Storage
    # ------------------------------------------------------------------
    FAISS_INDEX_PATH: str = "./storage/faiss/index.bin"
    FAISS_METADATA_PATH: str = "./storage/faiss/metadata.json"
    FAISS_INDEX_TYPE: str = "FlatL2"

    # ------------------------------------------------------------------
    # File Uploads
    # ------------------------------------------------------------------
    UPLOAD_DIR: str = "./storage/uploads"
    MAX_UPLOAD_SIZE_MB: int = 25
    ALLOWED_UPLOAD_EXTENSIONS: str = ".pdf,.png,.jpg,.jpeg,.mp3,.mp4,.wav,.docx,.txt"

    # ------------------------------------------------------------------
    # Cache
    # ------------------------------------------------------------------
    CACHE_BACKEND: Literal["memory", "redis"] = "memory"
    REDIS_URL: str = "redis://localhost:6379/0"
    CACHE_TTL_SECONDS: int = 3600

    # ------------------------------------------------------------------
    # External APIs — Evidence Retrieval
    # ------------------------------------------------------------------
    CROSSREF_API_BASE_URL: str = "https://api.crossref.org"
    CROSSREF_MAILTO: str = ""

    SEMANTIC_SCHOLAR_API_BASE_URL: str = "https://api.semanticscholar.org/graph/v1"
    SEMANTIC_SCHOLAR_API_KEY: str = ""

    ARXIV_API_BASE_URL: str = "http://export.arxiv.org/api/query"

    WIKIPEDIA_API_BASE_URL: str = "https://en.wikipedia.org/w/api.php"

    # ------------------------------------------------------------------
    # HTTP Client Settings
    # ------------------------------------------------------------------
    HTTP_TIMEOUT_SECONDS: int = 30
    HTTP_MAX_RETRIES: int = 3
    HTTP_RETRY_BACKOFF_SECONDS: int = 2
    HTTP_USER_AGENT: str = "TrustLensAI/1.0"

    # ------------------------------------------------------------------
    # Feature Flags
    # ------------------------------------------------------------------
    FEATURE_CONTENT_ENGINE: bool = True
    FEATURE_EVIDENCE_ENGINE: bool = True
    FEATURE_VERIFICATION_ENGINE: bool = True
    FEATURE_OCR: bool = True
    FEATURE_AUDIO_TRANSCRIPTION: bool = True
    FEATURE_BROWSER_EXTENSION_SUPPORT: bool = False

    # ------------------------------------------------------------------
    # Validators
    # ------------------------------------------------------------------
    @field_validator("SECRET_KEY")
    @classmethod
    def validate_secret_key(cls, value: str) -> str:
        """Ensure the JWT secret key is not left at an insecure default.

        Args:
            value: The raw ``SECRET_KEY`` value loaded from the
                environment.

        Returns:
            str: The validated secret key.

        Raises:
            ValueError: If the secret key is empty or too short to be
                considered secure.
        """
        if not value or len(value) < 16:
            raise ValueError(
                "SECRET_KEY must be set and at least 16 characters long"
            )
        return value

    @field_validator("PORT", "POSTGRES_PORT")
    @classmethod
    def validate_port(cls, value: int) -> int:
        """Ensure port numbers fall within the valid TCP range.

        Args:
            value: The port number to validate.

        Returns:
            int: The validated port number.

        Raises:
            ValueError: If the port is outside the range 1-65535.
        """
        if not 1 <= value <= 65535:
            raise ValueError("Port must be between 1 and 65535")
        return value

    # ------------------------------------------------------------------
    # Computed properties
    # ------------------------------------------------------------------
    @property
    def cors_origins_list(self) -> list[str]:
        """Parse the comma-separated CORS origins into a list.

        Returns:
            list[str]: Individual, whitespace-trimmed origin URLs.
        """
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def cors_methods_list(self) -> list[str]:
        """Parse the comma-separated CORS methods into a list.

        Returns:
            list[str]: Individual HTTP methods, or ``["*"]`` if wildcard.
        """
        if self.CORS_ALLOW_METHODS.strip() == "*":
            return ["*"]
        return [method.strip() for method in self.CORS_ALLOW_METHODS.split(",") if method.strip()]

    @property
    def cors_headers_list(self) -> list[str]:
        """Parse the comma-separated CORS headers into a list.

        Returns:
            list[str]: Individual HTTP headers, or ``["*"]`` if wildcard.
        """
        if self.CORS_ALLOW_HEADERS.strip() == "*":
            return ["*"]
        return [header.strip() for header in self.CORS_ALLOW_HEADERS.split(",") if header.strip()]

    @property
    def allowed_upload_extensions_list(self) -> list[str]:
        """Parse the comma-separated allowed upload extensions into a list.

        Returns:
            list[str]: Lower-cased file extensions, each prefixed with a
                dot (e.g. ``".pdf"``).
        """
        return [
            ext.strip().lower()
            for ext in self.ALLOWED_UPLOAD_EXTENSIONS.split(",")
            if ext.strip()
        ]

    @property
    def max_upload_size_bytes(self) -> int:
        """Compute the maximum upload size in bytes.

        Returns:
            int: ``MAX_UPLOAD_SIZE_MB`` converted to bytes.
        """
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def postgres_dsn(self) -> str:
        """Build a PostgreSQL DSN from discrete component settings.

        Returns:
            str: An ``asyncpg``-compatible PostgreSQL connection string.
        """
        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @property
    def sqlalchemy_database_uri(self) -> str:
        """Resolve the active database connection URI.

        Prefers an explicitly configured ``DATABASE_URL``. Falls back to
        SQLite when ``USE_SQLITE`` is enabled, otherwise builds a
        PostgreSQL DSN from discrete settings.

        Returns:
            str: The database connection URI to use for the SQLAlchemy
                engine.
        """
        if self.DATABASE_URL:
            return self.DATABASE_URL
        if self.USE_SQLITE:
            return self.SQLITE_DATABASE_URL
        return self.postgres_dsn

    @property
    def is_production(self) -> bool:
        """Indicate whether the application is running in production.

        Returns:
            bool: ``True`` if ``APP_ENV`` is ``"production"``.
        """
        return self.APP_ENV == "production"


@lru_cache
def get_settings() -> Settings:
    """Return a cached, singleton ``Settings`` instance.

    Using ``lru_cache`` ensures environment variables are parsed once
    and the same configuration object is reused across the application.

    Returns:
        Settings: The application's configuration singleton.
    """
    return Settings()


settings: Settings = get_settings()