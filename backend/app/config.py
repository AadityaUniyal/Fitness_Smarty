"""Application settings, read from environment variables (or backend/.env)."""

import os
from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEV_SECRET = "dev-only-insecure-secret-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    environment: str = "development"
    database_url: str = f"sqlite:///{BACKEND_DIR / 'smarty.db'}"
    jwt_secret: str = DEV_SECRET
    # OAuth client id for "Sign in with Google" (public, not a secret). Empty hides the button.
    google_client_id: str = ""
    # Web push reminders. Generate a key pair on your own machine (npx web-push generate-vapid-keys); the private
    # key is a secret. Both empty turns reminders off. The subject defaults to the site's address.
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = ""
    # Sign-in tokens (app/auth.py). A token works for access_token_minutes after it is issued. The app renews it
    # while it is in use (POST /api/auth/renew), but never past session_max_minutes after the person signed in, so
    # a daily user signs in once a week, as before, and a token nobody uses (a forgotten shared computer, a copy
    # taken from the device) stops working after 3 days instead of 7.
    access_token_minutes: int = Field(default=60 * 24 * 3, gt=0)
    session_max_minutes: int = Field(default=60 * 24 * 7, gt=0)
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    foods_path: Path = BACKEND_DIR / "nutrition_data" / "generated" / "foods.json"
    # Token-bucket limits on sign-in, sign-up and demo creation (see app/ratelimit.py).
    rate_limit_enabled: bool = True
    # Where rate limiting reads the caller's IP: "peer" (the TCP connection, for local runs), "cf-connecting-ip"
    # (Render, behind Cloudflare, which refuses requests that bring their own) or "xff-last" (behind a proxy
    # that appends the caller's address last). Empty picks by platform. The leftmost X-Forwarded-For entry is
    # written by the client and is never used.
    client_ip_source: str = ""
    # Optional AI meal reader (app/ai/meal_reader.py). Without a key the "Ask AI" button stays hidden. The caps
    # keep use inside Groq's free tier: requests per signed-in user per day, and for the whole server per day.
    # Read from GROQ_API_KEY, or GROQ as it is named on Render.
    groq_api_key: str = Field(default="", validation_alias=AliasChoices("groq_api_key", "groq"))
    groq_model: str = "openai/gpt-oss-20b"
    ai_reads_per_user_per_day: int = 15
    ai_reads_per_day: int = 90
    # Optional Gemini key (GEMINI_API_KEY, or GEMINI on Render): reads meal photos, and reads typed meals when
    # Groq is missing or fails. Its own caps, because photo reads cost more of the free quota than text.
    gemini_api_key: str = Field(default="", validation_alias=AliasChoices("gemini_api_key", "gemini"))
    gemini_model: str = "gemini-3.1-flash-lite"
    ai_photos_per_user_per_day: int = 8
    ai_photos_per_day: int = 100
    # Password-reset emails over SMTP (any provider: a free transactional-email tier, or Gmail with an app
    # password). Without SMTP_HOST, deployed servers turn password reset off and local runs print the link.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    mail_from: str = ""
    # Shared secret for scheduled jobs (POST /api/jobs/...), set in Render and in GitHub Actions. Empty turns the
    # job endpoints off; the app stays correct without them (targets are also made on first request each week).
    job_token: str = ""
    # The frontend's address, for links in emails.
    app_url: str = "http://localhost:5173"

    @field_validator("database_url")
    @classmethod
    def _normalise_postgres_url(cls, url: str) -> str:
        # Neon/Render hand out postgres:// URLs; SQLAlchemy needs an explicit driver.
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://") :]
        return url

    @property
    def is_production(self) -> bool:
        return self.environment.lower() in {"production", "prod"}

    @property
    def client_ip_mode(self) -> str:
        if self.client_ip_source:
            return self.client_ip_source
        if os.environ.get("RENDER") or os.environ.get("RENDER_SERVICE_ID"):
            return "cf-connecting-ip"
        return "peer"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def public_app_url(self) -> str:
        """Where links in emails point: APP_URL if set, else the first non-local CORS origin (the deployed site)."""
        if "app_url" in self.model_fields_set:
            return self.app_url
        for origin in self.cors_origin_list:
            if "localhost" not in origin and "127.0.0.1" not in origin:
                return origin
        return self.app_url

    @property
    def password_reset_enabled(self) -> bool:
        return bool(self.smtp_host and self.mail_from) or not self.is_deployed

    @property
    def is_deployed(self) -> bool:
        """Production, or anything not on a local SQLite file (a forgotten ENVIRONMENT must not mean "dev")."""
        return self.is_production or not self.database_url.startswith("sqlite")

    def check_production_safety(self) -> None:
        """Refuse to start a deployed app with development defaults."""
        if not self.is_deployed:
            return
        if self.jwt_secret == DEV_SECRET or len(self.jwt_secret) < 32:
            raise RuntimeError("Set JWT_SECRET to a random string of at least 32 characters.")
        if "*" in self.cors_origin_list:
            raise RuntimeError("CORS_ORIGINS must list explicit origins in production.")


@lru_cache
def get_settings() -> Settings:
    return Settings()
