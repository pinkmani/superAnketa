# Настройки основного сервиса.
# MONGO_URL и DB_NAME читаются из окружения.
# В Docker Compose их задаёт docker-compose.yml.
# Без переменных остаются значения для запуска рядом с локальной MongoDB.

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    mongo_url: str = "mongodb://localhost:27017"
    db_name: str = "surveys"


settings = Settings()
