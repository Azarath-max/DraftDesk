from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration comes from environment variables / .env."""

    app_name: str = "DraftDesk"
    database_url: str = (
        "postgresql+psycopg://draftdesk:draftdesk@localhost:5432/draftdesk"
    )
    secret_key: str = "change-me"
    access_token_expire_minutes: int = 60
    algorithm: str = "HS256"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.1-flash-lite"
    gemini_embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = 768
    # Shared secret for POST /api/v1/inbound. Empty disables the endpoint.
    inbound_webhook_secret: str = ""
    # Optional company-email allowlist: "acme.com,acme.co.uk" or a JSON array.
    # Empty means anyone may register and sign in (the demo default).
    allowed_email_domains: str = ""
    # Only enable once the API is served over HTTPS (e.g. Render/Vercel).
    enable_hsts: bool = False
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        # Vite silently moves to 5174 when 5173 is already occupied.
        "http://localhost:5174",
        "http://127.0.0.1:5174",
    ]

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @field_validator("secret_key")
    @classmethod
    def strong_secret_key(cls, value: str) -> str:
        """Refuse weak keys instead of silently signing tokens with them."""
        if value == "change-me" or len(value) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters (see .env.example)")
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> object:
        """Normalize origins.

        Environment variables must be a JSON array, e.g.
        CORS_ORIGINS=["https://x.vercel.app","https://y.vercel.app"].
        """
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("allowed_email_domains", mode="before")
    @classmethod
    def parse_allowed_email_domains(cls, value: object) -> str:
        """Accept a comma-separated string or a JSON-style array."""
        if value is None:
            return ""
        if isinstance(value, (list, tuple, set)):
            return ",".join(str(item) for item in value)
        return str(value)

    @property
    def allowed_email_domain_set(self) -> set[str]:
        """Lower-cased domains from ALLOWED_EMAIL_DOMAINS; empty means allow all."""
        raw = self.allowed_email_domains.strip()
        if not raw:
            return set()
        # Tolerate JSON arrays and stray quotes so `.env` files are forgiving.
        cleaned = raw.strip("[]").replace('"', "").replace("'", "")
        return {
            part.strip().lower().lstrip("@")
            for part in cleaned.split(",")
            if part.strip()
        }


@lru_cache
def get_settings() -> Settings:
    """Parse .env once and reuse it (cached) for the whole process."""
    return Settings()
