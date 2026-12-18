from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "TaskFlow API"
    database_url: str = "postgresql+asyncpg://taskflow:taskflow@localhost:5432/taskflow"
    redis_url: str = "redis://localhost:6379/0"
    mongo_url: str = "mongodb://localhost:27017"
    mongo_db: str = "taskflow"
    jwt_secret: str = "change-me-in-production-use-32-plus-chars"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    cache_ttl_seconds: int = 60


@lru_cache
def get_settings() -> Settings:
    return Settings()
