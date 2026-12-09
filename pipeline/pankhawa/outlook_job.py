"""The ``outlook`` job: score the next three nights from the newest 00/12 UTC ECMWF run.

Writes ARCHITECTURE §8.5 files (``night{1,2,3}.png``, ``meta.json``, ``reasons/*.json``) under
``v1/outlook/{run}/``. The scores come from ``process/conditions.py`` (weather rules,
``outlook-v0.x``) until the trained model replaces them. Runs after the wind job; GRIB steps
the wind job already downloaded are reused.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
from PIL import Image

from pankhawa.grids import O25
from pankhawa.ingest import ecmwf
from pankhawa.ingest.http import Http
from pankhawa.jobs import JobContext
from pankhawa.process import conditions, grib
from pankhawa.process.wind import Array

log = logging.getLogger("pankhawa.outlook")

NIGHTS = 3
# Evening hours (UTC) for India: sunset + 3 h is about 15 UTC (20:30 IST) across the country.
EVENING, LATE_EVENING = 15, 18
# Rain is summed over the night: 12 UTC (17:30 IST) to 00 UTC (05:30 IST) the next morning.
NIGHT_START, NIGHT_END = 12, 24


def latest_long_run(now: datetime, http: Http) -> ecmwf.Run | None:
    """Newest ready 00/12 UTC run (the ones that reach 72 h)."""
    for run in ecmwf.candidate_runs(now, n=8):
        if run.base.hour in (0, 12) and ecmwf.is_ready(run, http):
            return run
    return None


def night_dates(run: ecmwf.Run) -> list[date]:
    """The first night whose evening (15 UTC) is at or after the run's base time, and the next."""
    first = run.base.date() if run.base.hour <= EVENING else run.base.date() + timedelta(days=1)
    return [first + timedelta(days=i) for i in range(NIGHTS)]


def step_at(run: ecmwf.Run, day: date, hour: int) -> int:
    t = datetime(day.year, day.month, day.day, tzinfo=UTC) + timedelta(hours=hour)
    return int((t - run.base).total_seconds() // 3600)


def steps_needed(run: ecmwf.Run) -> list[int]:
    steps = {0}
    for d in night_dates(run):
        for h in (NIGHT_START, EVENING, LATE_EVENING, NIGHT_END, EVENING - 24):
            s = step_at(run, d, h)
            if 0 <= s <= run.steps[-1]:
                steps.add(s)
    return sorted(steps)


def load_steps(
    run: ecmwf.Run, raw_dir: Path, http: Http, steps: list[int]
) -> dict[int, dict[str, Array]]:
    """Fields per step; the land-sea mask is added to step 0 as ``lsm``."""
    paths = ecmwf.fetch(run, raw_dir, http, steps=steps)
    fields = {s: grib.read_fields(p) for s, p in zip(steps, paths, strict=True)}
    mask = ecmwf.fetch_land_sea_mask(run, raw_dir / "static" / "lsm.grib2", http)
    fields[0]["lsm"] = grib.read_fields(mask)["lsm"]
    return fields


def night_weather(
    run: ecmwf.Run, d: date, f: dict[int, dict[str, Array]]
) -> conditions.NightWeather:
    cut = conditions.cut_o25

    def at(hour: int) -> dict[str, Array]:
        return f[step_at(run, d, hour)]

    eve, late = at(EVENING), at(LATE_EVENING)
    start = step_at(run, d, NIGHT_START)
    tp_start = cut(f[start]["tp"]) if start > 0 else np.zeros_like(cut(eve["tp"]))
    rain = np.maximum(cut(at(NIGHT_END)["tp"]) - tp_start, 0) * 1000.0  # m -> mm
    prev = step_at(run, d, EVENING - 24)
    rise = cut(eve["msl"] - f[prev]["msl"]) / 100.0 if prev >= 0 else None  # Pa -> hPa
    return conditions.NightWeather(
        u850=cut(eve["u850"]),
        v850=cut(eve["v850"]),
        rain_mm=rain,
        cloud=((cut(eve["tcc"]) + cut(late["tcc"])) / 2).astype(np.float32),
        msl_rise_hpa=rise,
    )


def load_mask(path: Path) -> npt.NDArray[np.bool_]:
    """Where the outlook is drawn (``data/reference/outlook_mask.png``, O25 shaped)."""
    mask = np.asarray(Image.open(path).convert("L")) > 127
    if mask.shape != (O25.n_rows, O25.n_cols):
        raise ValueError(f"{path}: expected {O25.n_rows} x {O25.n_cols}, got {mask.shape}")
    return mask


def build(
    run: ecmwf.Run,
    fields: dict[int, dict[str, Array]],
    publish_dir: Path,
    now: datetime,
    region: npt.NDArray[np.bool_] | None = None,
) -> tuple[list[Path], list[str], bool]:
    """Write the run's outlook files; return (paths, night dates, in season).

    Cells are drawn where the land-sea mask says land and, if given, inside ``region``.
    """
    land = conditions.cut_o25(fields[0]["lsm"]) > 0.5
    if region is not None:
        land &= region
    out_dir = publish_dir / "v1" / "outlook" / run.run_id
    (out_dir / "reasons").mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    nights_meta: list[dict[str, Any]] = []
    night_terms: list[dict[str, Array]] = []
    dates = night_dates(run)
    heading = conditions.heading_for(dates[0].month)
    for n, d in enumerate(dates, start=1):
        t = conditions.terms(night_weather(run, d, fields), heading)
        s = conditions.score(t, heading is not None)
        rgba = conditions.encode(s, conditions.confidence(n), land)
        path = out_dir / f"night{n}.png"
        Image.fromarray(rgba, "RGBA").save(path, optimize=True)
        written.append(path)
        nights_meta.append({"n": n, "night": d.isoformat(), "file": path.name})
        night_terms.append(t)
    for key, tile in conditions.reasons_tiles(run.run_id, night_terms, land).items():
        path = out_dir / "reasons" / f"{key}.json"
        path.write_text(json.dumps(tile, separators=(",", ":")) + "\n")
        written.append(path)
    meta = {
        "run": run.run_id,
        "modelVersion": conditions.MODEL_VERSION,
        "generatedAt": now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "grid": {
            "name": "O25",
            "west": O25.west,
            "south": O25.south,
            "east": O25.east,
            "north": O25.north,
            "width": O25.n_cols,
            "height": O25.n_rows,
        },
        "nights": nights_meta,
        "encoding": {
            "intensityRange": [-2, 2],
            "noData": 255,
            "ratings": ["Low", "Normal", "Good", "Big"],
        },
    }
    meta_path = out_dir / "meta.json"
    meta_path.write_text(json.dumps(meta, indent=1) + "\n")
    written.append(meta_path)  # last, so a reader never finds meta before its nights
    return written, [d.isoformat() for d in dates], heading is not None


def outlook_job(
    http: Http,
    mask_path: Path | None = None,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> Callable[[JobContext], dict[str, Any] | None]:
    def job(ctx: JobContext) -> dict[str, Any] | None:
        run = latest_long_run(now(), http)
        if run is None:
            ctx.warn("no 00/12 UTC run available")
            return {"skipped": "no run available"}
        if ctx.state.ok_run_for_input("outlook", run.run_id):
            return {"skipped": f"{run.run_id} already processed"}
        if ctx.dry_run:
            return {"skipped": "dry run", "wouldProcess": run.run_id}
        fields = load_steps(run, ctx.raw_dir, http, steps_needed(run))
        region = load_mask(mask_path) if mask_path else None
        written, nights, in_season = build(run, fields, ctx.publish_dir, now(), region)
        for p in written:
            ctx.add_output(p)
        log.info("%s: outlook for %s (%d files)", run.run_id, nights, len(written))
        return {
            "input": run.run_id,
            "status": "beta",
            "modelVersion": conditions.MODEL_VERSION,
            "nights": nights,
            "inSeason": in_season,
        }

    return job
