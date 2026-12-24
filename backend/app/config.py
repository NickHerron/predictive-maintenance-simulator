from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PMS_",
        env_file=str(ROOT / ".env"),
        extra="ignore",
    )

    database_url: str = f"sqlite:///{DATA_DIR / 'maintenance.db'}"
    plant_timezone: str = "America/Chicago"
    sim_seed: int = 42
    history_hours: int = 48
    sample_minutes: int = 1
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return Settings()
