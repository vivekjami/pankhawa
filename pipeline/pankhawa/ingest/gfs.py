"""NOAA GFS fallback ingest (ARCHITECTURE §6.2, P1-WIND-02).

Same output layout as ``ingest/ecmwf.py``: ``raw/{run_id}/stepNNN.grib2``, a valid GRIB2
stream holding only the fields we need. Uses byte ranges taken from the ``.idx`` text file.
Used only when ECMWF has not delivered a run within 9 h of base time, and by the sample-data
script. NOAA data must not be presented as original NOAA data once modified.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pankhawa.ingest import http as http_mod
from pankhawa.ingest.ecmwf import steps_for
from pankhawa.ingest.http import Http, NotFound

log = logging.getLogger("pankhawa.gfs")

BASE_URL = "https://noaa-gfs-bdp-pds.s3.amazonaws.com"
MIN_DELAY = timedelta(hours=3, minutes=30)  # GFS usually lands about 4 h after base time
CYCLE_HOURS = (0, 6, 12, 18)
WORKERS = 6

# (variable, level text in the .idx) -- required for wind; the rest feed model features later
REQUIRED = (
    ("UGRD", "10 m above ground"),
    ("VGRD", "10 m above ground"),
    ("UGRD", "850 mb"),
    ("VGRD", "850 mb"),
    ("UGRD", "700 mb"),
    ("VGRD", "700 mb"),
)
OPTIONAL = (
    ("UGRD", "925 mb"),
    ("VGRD", "925 mb"),
    ("TMP", "2 m above ground"),
    ("PRMSL", "mean sea level"),
    ("TCDC", "entire atmosphere"),
    ("APCP", "surface"),  # accumulated; absent at step 0
)


@dataclass(frozen=True)
class Run:
    base: datetime  # UTC

    @property
    def run_id(self) -> str:
        return f"gfs-{self.base:%Y%m%dT%HZ}"

    @property
    def steps(self) -> list[int]:
        return steps_for(self.base.hour)

    def url(self, step: int, ext: str = "grib2") -> str:
        b = self.base
        name = f"gfs.{b:%Y%m%d}/{b:%H}/atmos/gfs.t{b:%H}z.pgrb2.0p25.f{step:03d}"
        return f"{BASE_URL}/{name}" + (".idx" if ext == "idx" else "")

    @classmethod
    def from_run_id(cls, run_id: str) -> Run:
        return cls(datetime.strptime(run_id, "gfs-%Y%m%dT%HZ").replace(tzinfo=UTC))


@dataclass(frozen=True)
class IdxEntry:
    offset: int
    var: str
    level: str


def parse_idx(text: str) -> list[IdxEntry]:
    out = []
    for line in text.splitlines():
        parts = line.split(":")
        if len(parts) >= 5 and parts[1].isdigit():
            out.append(IdxEntry(int(parts[1]), parts[3], parts[4]))
    return out


def select(entries: list[IdxEntry]) -> list[tuple[int, int | None]]:
    """Byte ranges of the wanted messages. Raises if a required wind field is missing."""
    spans: list[tuple[int, int | None]] = []
    have: set[tuple[str, str]] = set()
    for i, e in enumerate(entries):
        key = (e.var, e.level)
        if key in REQUIRED or key in OPTIONAL:
            end = entries[i + 1].offset - 1 if i + 1 < len(entries) else None
            spans.append((e.offset, end))
            have.add(key)
    missing = [k for k in REQUIRED if k not in have]
    if missing:
        raise ValueError(f"required GFS fields missing from index: {missing}")
    return http_mod.merge_ranges(spans)


def candidate_runs(now: datetime, n: int = 6) -> list[Run]:
    now = now.astimezone(UTC)
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    runs = [
        Run(day - timedelta(days=back) + timedelta(hours=h))
        for back in range(4)
        for h in CYCLE_HOURS
    ]
    ready = [r for r in runs if now - r.base >= MIN_DELAY]
    return sorted(ready, key=lambda r: r.base, reverse=True)[:n]


def is_ready(run: Run, http: Http) -> bool:
    return http.exists(run.url(run.steps[-1], "idx"))


def latest_ready_run(now: datetime, http: Http) -> Run | None:
    for run in candidate_runs(now):
        if is_ready(run, http):
            return run
    return None


def fetch_step(run: Run, step: int, dest: Path, http: Http) -> Path:
    if dest.exists():
        return dest
    ranges = select(parse_idx(http.get(run.url(step, "idx")).decode()))
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    try:
        tmp.write_bytes(http_mod.download_ranges(http, run.url(step), ranges, WORKERS))
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    tmp.replace(dest)
    return dest


def fetch(
    run: Run, raw_dir: Path, http: Http, dry_run: bool = False, steps: list[int] | None = None
) -> list[Path]:
    """Fetch every needed step of ``run`` into ``raw_dir/{run_id}/stepNNN.grib2`` (resumable)."""
    if not is_ready(run, http):
        raise RuntimeError(f"{run.run_id} is not published yet")
    if dry_run:
        return []
    paths = []
    for step in steps if steps is not None else run.steps:
        paths.append(fetch_step(run, step, raw_dir / run.run_id / f"step{step:03d}.grib2", http))
        log.info("%s step %d done", run.run_id, step)
    return paths


__all__ = ["NotFound", "Run", "fetch", "latest_ready_run"]
