import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from pankhawa.cli import app


def test_hello() -> None:
    result = CliRunner().invoke(app, ["hello"])
    assert result.exit_code == 0
    assert "pankhawa" in result.stdout


def test_retention_dry_run_without_credentials(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BASE_DIR", str(tmp_path))
    raw = tmp_path / "raw"
    raw.mkdir()
    old = raw / "old.grib2"
    old.write_text("x")
    os.utime(old, (0, 0))
    result = CliRunner().invoke(app, ["retention", "--dry-run"])
    assert result.exit_code == 0, result.output
    assert f"local delete {old}" in result.output
    assert old.exists()  # dry run keeps it
    result = CliRunner().invoke(app, ["retention"])
    assert result.exit_code == 0, result.output
    assert not old.exists()


class NothingPublished:
    def exists(self, url: str) -> bool:
        return False

    def get(self, url: str, byte_range: tuple[int, int | None] | None = None) -> bytes:
        raise AssertionError("no download expected")


def test_wind_dry_run_with_nothing_published(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BASE_DIR", str(tmp_path))
    monkeypatch.setattr("pankhawa.cli.make_http", lambda: NothingPublished())
    result = CliRunner().invoke(app, ["wind", "--dry-run"])
    assert result.exit_code == 0, result.output


def test_wind_backfill_dry_run_downloads_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BASE_DIR", str(tmp_path))
    monkeypatch.setattr("pankhawa.cli.make_http", lambda: NothingPublished())
    result = CliRunner().invoke(app, ["wind-backfill", "--days", "2", "--dry-run"])
    assert result.exit_code == 0, result.output
