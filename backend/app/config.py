from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/config.py -> repo root is two levels up from app/
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    database_url: str
    jwt_secret: str
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    admin_phone: str
    admin_password: str
    max_radius_km: float = 50
    # Browser origins allowed to call the API from another site, comma-separated, e.g.
    # "https://blood-frontend.onrender.com,http://localhost:8080". Kept as a string
    # because pydantic-settings expects JSON for list fields; see cors_origin_list.
    cors_origins: str = "http://localhost:5173,http://localhost:8080"

    @property
    def cors_origin_list(self) -> list[str]:
        """cors_origins split into a list. Spaces, empty entries and trailing slashes
        are dropped: browsers send the origin without one, so "https://x.com/" would
        never match."""
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()