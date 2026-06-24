from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = Field("postgresql://oj_user:oj_secret_password@postgres:5432/online_judge", alias="DATABASE_URL")
    redis_url: str = Field("redis://redis:6379", alias="REDIS_URL")
    rabbitmq_url: str = Field("amqp://oj_rabbit:oj_rabbit_password@rabbitmq:5672/", alias="RABBITMQ_URL")
    judge_queue_name: str = Field("submission_queue", alias="JUDGE_QUEUE_NAME")
    result_queue_name: str = Field("result_queue", alias="RESULT_QUEUE_NAME")
    secret_key: str = Field("change-me", alias="SECRET_KEY")
    algorithm: str = Field("HS256", alias="ALGORITHM")
    access_token_expire_minutes: int = Field(60, alias="ACCESS_TOKEN_EXPIRE_MINUTES")
    frontend_origin: str = Field("http://localhost:3000", alias="FRONTEND_ORIGIN")
    rate_limit_submissions_per_minute: int = Field(20, alias="RATE_LIMIT_SUBMISSIONS_PER_MINUTE")

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
