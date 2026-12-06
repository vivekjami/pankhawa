"""Wind jobs: ingest -> process -> publish (ARCHITECTURE §7, P1-WIND-04 and P1-WIND-05).

``process_run`` is the shared core: fetch the needed steps of one run, turn every step into
PNG frames for R25 and G1, write the run's ``meta.json`` and report what was produced so the
job runner can upload it and the manifest builder can list it.
"""

from __future__ import annotations

import logging
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from pankhawa.ingest import ecmwf, gfs
from pankhawa.ingest.http import Http
from pankhawa.jobs import JobContext
from pankhawa.process import grib, wind

log = logging.getLogger("pankhawa.wind")

ECMWF_MODEL = "ECMWF IFS HRES (open data)"
GFS_MODEL = "NOAA GFS 0.25 deg (open data)"
# A run counts as overdue after 9 h; then we try GFS for it (ARCHITECTURE §6.2).
FALLBACK_AFTER = timedelta(hours=9)
BACKFILL_STEPS = [0, 3]  # "best available analysis" frames: steps 0 and 3 of each run

AnyRun = ecmwf.Run | gfs.Run


@dataclass(frozen=True)
class Source:
    name: str  # "ifs" | "gfs"
    model: str


IFS = Source("ifs", ECMWF_MODEL)
GFS = Source("gfs", GFS_MODEL)


def source_of(run: AnyRun) -> Source:
    return IFS if isinstance(run, ecmwf.Run) else GFS


def fetch_run(run: AnyRun, raw_dir: Path, http: Http, steps: list[int] | None) -> list[Path]:
    if isinstance(run, ecmwf.Run):
        return ecmwf.fetch(run, raw_dir, http, steps=steps)
    return gfs.fetch(run, raw_dir, http, steps=steps)


def process_run(
    ctx: JobContext,
    run: AnyRun,
    raw_dir: Path,
    http: Http,
    steps: list[int] | None = None,
) -> dict[str, Any]:
    """Fetch ``steps`` (default: all of the run's steps) and write frames under publish_dir."""
    steps = steps if steps is not None else run.steps
    paths = fetch_run(run, raw_dir, http, steps)
    frames_meta: dict[str, dict[str, Any]] = {}
    frames: list[dict[str, Any]] = []
    for step, path in zip(steps, paths, strict=True):
        valid = run.base + timedelta(hours=step)
        ranges, written = wind.process_frame(
            grib.read_wind(path), run.run_id, valid, ctx.publish_dir
        )
        frames_meta[wind.stamp(valid)] = ranges
        frames.append({"valid": wind.stamp(valid), "run": run.run_id, "step": step})
        for w in written:
            ctx.add_output(w)
    meta = wind.write_meta(
        wind.build_meta(run.run_id, source_of(run).model, frames_meta), ctx.publish_dir
    )
    ctx.add_output(meta)
    return {"input": run.run_id, "frames": frames, "source": source_of(run).name}


# ---- choosing which run to process ---------------------------------------------------------


def cycles_between(start: datetime, end: datetime) -> list[datetime]:
    """Every 00/06/12/18 UTC cycle in [start, end], oldest first."""
    t = start.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    t -= timedelta(hours=t.hour % 6)
    out = []
    while t <= end:
        if t >= start:
            out.append(t)
        t += timedelta(hours=6)
    return out


def choose_run(now: datetime, http: Http) -> AnyRun | None:
    """Newest ECMWF run, unless an even newer cycle is overdue (>9 h) and GFS has it."""
    ec = ecmwf.latest_ready_run(now, http)
    floor = ec.base if ec else now - timedelta(days=2)
    overdue = [
        c for c in cycles_between(floor + timedelta(hours=1), now - FALLBACK_AFTER) if c > floor
    ]
    for cycle in sorted(overdue, reverse=True):
        g = gfs.Run(cycle)
        if gfs.is_ready(g, http):
            log.warning("ECMWF run %s is overdue; using GFS", ecmwf.Run(cycle).run_id)
            return g
    return ec


def wind_job(
    http: Http, now: Callable[[], datetime] = lambda: datetime.now(UTC)
) -> Callable[[JobContext], dict[str, Any] | None]:
    """The live ``wind`` job: process the newest run if it has not been done yet."""

    def job(ctx: JobContext) -> dict[str, Any] | None:
        run = choose_run(now(), http)
        if run is None:
            ctx.warn("no run available yet")
            return {"skipped": "no run available"}
        if ctx.state.ok_run_for_input("wind", run.run_id):
            return {"skipped": f"{run.run_id} already processed"}
        if ctx.dry_run:
            return {"skipped": "dry run", "wouldProcess": run.run_id}
        return process_run(ctx, run, ctx.raw_dir, http)

    return job


def backfill_job(
    http: Http, days: int, now: Callable[[], datetime] = lambda: datetime.now(UTC)
) -> Callable[[JobContext], dict[str, Any] | None]:
    """Fill the scrubber's past: steps 0 and 3 of every cycle in the last ``days`` days.

    Prefers ECMWF (consistent with the live frames) and falls back to GFS per cycle. Cycles
    already processed are skipped, so it can be re-run after an interruption.
    """

    def job(ctx: JobContext) -> dict[str, Any] | None:
        raw_dir = ctx.raw_dir
        end = now().astimezone(UTC)
        done, failed = 0, []
        all_frames: list[dict[str, Any]] = []
        for cycle in cycles_between(end - timedelta(days=days), end - ecmwf.MIN_DELAY):
            ids = (ecmwf.Run(cycle).run_id, gfs.Run(cycle).run_id)
            prior = [ctx.state.ok_run_for_input("wind", i) for i in ids]
            if any(prior):
                continue
            if ctx.dry_run:
                done += 1
                continue
            for run in (ecmwf.Run(cycle), gfs.Run(cycle)):
                try:
                    info = process_run(ctx, run, raw_dir, http, BACKFILL_STEPS)
                except Exception as e:  # noqa: BLE001 - try the other source, then report
                    log.warning("backfill %s failed: %s", run.run_id, e)
                    continue
                ctx.upload_now()  # files first, ledger row second
                _record(ctx, info)
                shutil.rmtree(raw_dir / run.run_id, ignore_errors=True)  # bound disk use
                all_frames += info["frames"]
                done += 1
                break
            else:
                failed.append(cycle.strftime("%Y%m%dT%HZ"))
        if failed:
            ctx.warn(f"{len(failed)} cycles could not be backfilled: {failed[:5]}...")
        return {"backfill": True, "cyclesDone": done, "cyclesFailed": len(failed)}

    return job


def _record(ctx: JobContext, info: dict[str, Any]) -> None:
    """Each backfilled cycle gets its own ledger row so the manifest lists its frames."""
    rid = ctx.state.start_run("wind", f"wind-backfill-{info['input']}")
    ctx.state.finish_run(rid, info)
