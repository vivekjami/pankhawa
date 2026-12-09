"""`pankhawa <job>` entry point."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any, cast

import typer

from pankhawa import __version__
from pankhawa import outlook_job as outlook_mod
from pankhawa import wind_job as wind_mod
from pankhawa.config import Settings, get_settings
from pankhawa.ingest.http import Http, UrllibHttp
from pankhawa.jobs import JobContext, Pinger, run_job
from pankhawa.publish import retention as retention_mod
from pankhawa.publish.r2 import R2Publisher, S3Client, make_client
from pankhawa.state import State

app = typer.Typer(help="Pankhawa pipeline jobs.", no_args_is_help=True)

DryRun = typer.Option(False, "--dry-run", help="Process but upload and delete nothing.")


@app.callback()
def main() -> None:
    """Pankhawa pipeline jobs."""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )


def r2_client(settings: Settings) -> S3Client | None:
    if not (settings.r2_account_id and settings.r2_access_key_id and settings.r2_secret_access_key):
        return None
    return make_client(
        settings.r2_account_id, settings.r2_access_key_id, settings.r2_secret_access_key
    )


def make_http() -> Http:
    # Few retries per request: a throttled mirror should fail over quickly (ADR-011).
    return UrllibHttp(retries=2)


def publisher_for(settings: Settings, state: State, dry_run: bool) -> R2Publisher | None:
    client = r2_client(settings)
    if client is None:
        return None
    return R2Publisher(client, settings.r2_bucket, state, settings.publish_root, dry_run)


def open_state(settings: Settings) -> State:
    settings.state_db.parent.mkdir(parents=True, exist_ok=True)
    return State(settings.state_db)


@app.command()
def hello() -> None:
    """Check that the install and config work."""
    settings = get_settings()
    typer.echo(f"pankhawa {__version__} · base_dir={settings.base_dir}")


@app.command()
def wind(dry_run: bool = DryRun) -> None:
    """Ingest the newest ECMWF (or overdue GFS) run, encode wind frames and publish them."""
    settings = get_settings()
    state = open_state(settings)
    run_job(
        "wind",
        wind_mod.wind_job(make_http()),
        settings,
        state,
        publisher_for(settings, state, dry_run),
        dry_run=dry_run,
    )


@app.command()
def outlook(dry_run: bool = DryRun) -> None:
    """Score the next three nights for migration from the newest 00/12 UTC ECMWF run."""
    settings = get_settings()
    state = open_state(settings)
    run_job(
        "outlook",
        outlook_mod.outlook_job(make_http(), settings.reference_dir / "outlook_mask.png"),
        settings,
        state,
        publisher_for(settings, state, dry_run),
        dry_run=dry_run,
    )


@app.command("wind-backfill")
def wind_backfill(
    days: int = typer.Option(30, help="How many days of past frames to build."),
    dry_run: bool = DryRun,
) -> None:
    """Build the scrubber's past (steps 0 and 3 of every cycle). Run once at first deploy."""
    settings = get_settings()
    state = open_state(settings)
    run_job(
        "wind-backfill",
        wind_mod.backfill_job(make_http(), days),
        settings,
        state,
        publisher_for(settings, state, dry_run),
        dry_run=dry_run,
    )


@app.command()
def sightings(dry_run: bool = DryRun) -> None:
    """Daily migrant sightings from eBird, snapped to 0.5 degree cells (A§12.1)."""
    from pankhawa import sightings_job as sj
    from pankhawa.ingest.ebird import EBird

    settings = get_settings()
    state = open_state(settings)
    ref = settings.reference_dir
    client = EBird(UrllibHttp(retries=3), settings.ebird_api_key)
    run_job(
        "sightings",
        sj.sightings_job(client, ref / "migrants.csv", ref / "ebird_regions.txt"),
        settings,
        state,
        publisher_for(settings, state, dry_run),
        dry_run=dry_run,
    )


@app.command()
def backup(dry_run: bool = DryRun) -> None:
    """Weekly restic snapshot of state.db and the env file to two repositories (A§15)."""
    from pathlib import Path

    from pankhawa import backup as backup_mod

    settings = get_settings()
    state = open_state(settings)

    def job(ctx: JobContext) -> dict[str, Any]:
        repos = [r.strip() for r in settings.backup_repos.split(",") if r.strip()]
        if dry_run:
            typer.echo(f"would back up to {len(repos)} repositories")
            return {"dryRun": True}
        return backup_mod.run_backup(
            settings.state_db, ctx.work_dir, repos, [Path("/etc/pankhawa/env")]
        )

    run_job("backup", job, settings, state, None, dry_run=dry_run, updates_manifest=False)


@app.command()
def retention(dry_run: bool = DryRun) -> None:
    """Delete expired files from R2 and the VM (ARCHITECTURE §7.5)."""
    settings = get_settings()
    state = open_state(settings)
    client = r2_client(settings)

    def job(ctx: JobContext) -> dict[str, Any]:
        now = datetime.now(UTC)
        protected: frozenset[str] = frozenset()
        manifest = settings.publish_root / "v1" / "manifest.json"
        if manifest.exists():
            m = json.loads(manifest.read_text())
            protected = frozenset(
                f"v1/wind/{f['run']}/{g}/{lv}/{f['valid']}.png"
                for f in m["wind"]["frames"]
                for g in ("r25", "g1")
                for lv in m["wind"]["levels"]
            )
        r2_doomed: list[str] = []
        if client is not None:
            keys = retention_mod.list_r2_keys(client, settings.r2_bucket)
            # the outlook the site shows keeps its reasons tiles, however old
            run = m.get("outlook", {}).get("latestRun") if manifest.exists() else None
            if run:
                protected |= {k for k in keys if k.startswith(f"v1/outlook/{run}/")}
            r2_doomed = retention_mod.plan_r2(keys, now, protected)
        local_doomed = retention_mod.plan_local(settings.base_dir_path, now)
        for k in r2_doomed:
            typer.echo(f"r2 delete {k}")
        for p in local_doomed:
            typer.echo(f"local delete {p}")
        if not dry_run:
            if client is not None:
                retention_mod.delete_r2(client, settings.r2_bucket, r2_doomed, state)
            retention_mod.delete_local(local_doomed)
        return {"r2Deleted": len(r2_doomed), "localDeleted": len(local_doomed), "dryRun": dry_run}

    publisher = (
        R2Publisher(client, settings.r2_bucket, state, settings.publish_root, dry_run)
        if client
        else None
    )
    run_job("retention", job, settings, state, publisher, dry_run=dry_run, updates_manifest=False)


@app.command()
def doctor() -> None:
    """Check disk, timers, job freshness and R2 (P1-OPS-02). Exits 1 on any warning."""
    from pankhawa import doctor as doc

    settings = get_settings()
    state = open_state(settings)
    client = r2_client(settings)
    base = settings.base_dir_path
    findings = [
        doc.check_disk(base if base.exists() else base.parent),
        *doc.check_jobs(state, datetime.now(UTC)),
        doc.check_stuck(state),
        *doc.check_timers(),
        doc.check_r2(
            None
            if client is None
            else (lambda: cast(Any, client).head_bucket(Bucket=settings.r2_bucket))
        ),
    ]
    for f in findings:
        typer.echo(f.line())
    bad = [f for f in findings if not f.ok]
    pinger = Pinger(settings)
    pinger.ping("doctor", "/fail" if bad else "")
    if bad:
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
