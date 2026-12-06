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
