from typer.testing import CliRunner

from pankhawa.cli import app


def test_hello() -> None:
    result = CliRunner().invoke(app, ["hello"])
    assert result.exit_code == 0
    assert "pankhawa" in result.stdout
