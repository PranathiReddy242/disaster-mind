from pathlib import Path
from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BASE_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(BASE_DIR / ".env"), str(ROOT_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Disaster Mind"
    APP_ENV: str = "development"
    API_V1_PREFIX: str = "/api/v1"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    DATABASE_URL: str = Field(..., description="Runtime PostgreSQL URL (least privilege app role)")
    MIGRATION_DATABASE_URL: str | None = None

    JWT_SECRET_KEY: str = Field(..., min_length=32)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    PASSWORD_RESET_EXPIRE_MINUTES: int = 30

    DEMO_ADMIN_EMAIL: str = "admin.demo@disastermind.org"
    DEMO_ADMIN_PASSWORD: str = "DemoAdmin#2026!"
    DEMO_RESPONDER_EMAIL: str = "responder.demo@disastermind.org"
    DEMO_RESPONDER_PASSWORD: str = "DemoResponder#2026!"
    DEMO_CITIZEN_EMAIL: str = "citizen.demo@disastermind.org"
    DEMO_CITIZEN_PASSWORD: str = "DemoCitizen#2026!"

    UPLOAD_DIR: str = str(BASE_DIR / "uploads")
    MAX_UPLOAD_SIZE_BYTES: int = 5 * 1024 * 1024

    USGS_EARTHQUAKE_FEED_URL: str = (
        "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson"
    )
    GDACS_API_URL: str = "https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH"
    OSRM_BASE_URL: str = "https://router.project-osrm.org"
    NOMINATIM_BASE_URL: str = "https://nominatim.openstreetmap.org"
    NOMINATIM_USER_AGENT: str = "DisasterMind-DecisionSupport/1.0"

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def upload_path(self) -> Path:
        p = Path(self.UPLOAD_DIR)
        if not p.is_absolute():
            p = ROOT_DIR / p
        p.mkdir(parents=True, exist_ok=True)
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()
