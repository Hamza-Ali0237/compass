"""Application settings, loaded from the environment.

We keep configuration in one place so the rest of the app never reads
os.environ directly. Sensitive values stay in .env (see .env.example).
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="COMPASS_", env_file=".env", extra="ignore"
    )

    # Origins allowed to call the API, comma separated.
    cors_origins: str = "http://localhost:3000"

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]


settings = Settings()
