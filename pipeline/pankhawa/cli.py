"""`pankhawa <job>` entry point."""

import typer

from pankhawa import __version__
from pankhawa.config import get_settings

app = typer.Typer(help="Pankhawa pipeline jobs.", no_args_is_help=True)


@app.callback()
def main() -> None:
    """Pankhawa pipeline jobs."""


@app.command()
def hello() -> None:
    """Check that the install and config work."""
    settings = get_settings()
    typer.echo(f"pankhawa {__version__} · base_dir={settings.base_dir}")


if __name__ == "__main__":
    app()
