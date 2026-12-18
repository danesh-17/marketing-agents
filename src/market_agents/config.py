from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-5-5"
    # Forced tool-calling structured output is not supported by newer models, so default to json_schema.
    structured_method: str = "json_schema"

    admin_api_key: str = ""
    data_dir: Path = Path("data/workspaces")

    max_upload_mb: int = 10
    max_images_per_product: int = 10
    max_images_analyzed_per_run: int = 6
    max_workers: int = 4
    posts_per_platform: int = 2
    max_attempts: int = 3


@lru_cache
def get_settings() -> Settings:
    return Settings()
