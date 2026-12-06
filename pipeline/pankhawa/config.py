"""Settings, read from the environment, /etc/pankhawa/env on the VM, or a local .env."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("/etc/pankhawa/env", ".env"),
        extra="ignore",
    )

    base_dir: str = "/srv/pankhawa"
    public_base_url: str = "https://data.pankhawa.org"

    ebird_api_key: str = ""
    backup_repos: str = ""  # comma-separated restic repository URLs
    reference_override: str = ""  # REFERENCE_OVERRIDE; default <base_dir>/app/data/reference
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket: str = "pankhawa-data"

    # healthchecks.io ping URLs, one per job (ARCHITECTURE §14)
    healthcheck_url_wind: str = ""
    healthcheck_url_sightings: str = ""
    healthcheck_url_manifest: str = ""
    healthcheck_url_retention: str = ""
    healthcheck_url_backup: str = ""
    healthcheck_url_doctor: str = ""

    @property
    def base_dir_path(self) -> Path:
        return Path(self.base_dir)

    @property
    def reference_dir(self) -> Path:
        """Reference data (migrants list, regions): the checked-out repo on the VM."""
        return Path(self.reference_override or Path(self.base_dir) / "app" / "data" / "reference")

    @property
    def work_root(self) -> Path:
        return Path(self.base_dir) / "work"

    @property
    def publish_root(self) -> Path:
        return Path(self.base_dir) / "publish"

    @property
    def state_db(self) -> Path:
        return Path(self.base_dir) / "state.db"

    def healthcheck_url(self, job: str) -> str:
        return str(getattr(self, f"healthcheck_url_{job.replace('-', '_')}", ""))


def get_settings() -> Settings:
    return Settings()
