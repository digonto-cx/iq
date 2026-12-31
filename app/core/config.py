from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "InspireQ"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "production"

    APP_HOST: str = "127.0.0.1"
    APP_PORT: int = 8001

    SECRET_KEY: str = "dev_secret_change_me_in_production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_DAYS: int = 30

    SUPABASE_URL: str
    SUPABASE_SERVICE_ROLE_KEY: str

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()
