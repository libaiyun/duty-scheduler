from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://duty:duty@localhost:5432/duty"
    jwt_secret: str = "dev-secret-change-me"
    jwt_algorithm: str = "HS256"
    jwt_access_minutes: int = 120
    jwt_refresh_days: int = 14
    tz: str = "Asia/Shanghai"
    wx_appid: str = ""
    wx_appsecret: str = ""
    anyservice_service_name: str = "duty-scheduler"
    scheduler_enabled: bool = True


settings = Settings()
