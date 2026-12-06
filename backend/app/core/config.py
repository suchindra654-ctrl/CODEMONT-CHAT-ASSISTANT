
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    APP_NAME: str = "VoltKart AI Assistant"

    DATABASE_URL: str = "sqlite:///./voltkart.db"

    UPLOAD_DIR: str = "uploads"

    MAX_FILE_SIZE: int = 20 * 1024 * 1024

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore"
    )


settings = Settings()
