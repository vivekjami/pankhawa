"""Settings, read from the environment, /etc/pankhawa/env on the VM, or a local .env."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("/etc/pankhawa/env", ".env"),
        extra="ignore",
    )

    base_dir: str = "/srv/pankhawa"
    public_base_url: str = "https://data.pankhawa.org"

    ebird_api_key: str = ""
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket: str = "pankhawa-data"


def get_settings() -> Settings:
    return Settings()
