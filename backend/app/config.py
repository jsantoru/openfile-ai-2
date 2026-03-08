from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://app:app@db:5432/chessgap"
    cors_origins: str = "http://localhost:5173"
    stockfish_path: str = "/usr/games/stockfish"
    stockfish_depth: int = 15

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()