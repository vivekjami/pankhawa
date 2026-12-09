"""ECMWF open-data ingest (ARCHITECTURE §6.1, ADR-011, P1-WIND-01).

Downloads the fields we need for one IFS run, by byte range, using the JSON ``.index`` file
that sits next to every GRIB2 file in the public AWS bucket. Serial, with retry and back-off.

Deviation from the plan: this does not use the ``ecmwf-opendata`` client. The feed is a plain
bucket; direct byte ranges give us exact control over retries (S3 ``SlowDown``) and make the
module testable offline. The GFS fallback (``ingest/gfs.py``) covers outages.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from pankhawa.ingest import http as http_mod
from pankhawa.ingest.http import Http, NotFound

log = logging.getLogger("pankhawa.ecmwf")

# Public mirrors with identical paths. Azure needs a SAS token, so it is not used.
MIRRORS = {
    "aws": "https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com",
    "google": "https://storage.googleapis.com/ecmwf-open-data",
}
BASE_URL = MIRRORS["aws"]
SFC_PARAMS = ("10u", "10v", "2t", "msl", "tcc", "tp")
PL_PARAMS = ("u", "v", "t")
PL_LEVELS = ("925", "850", "700")
# Earliest a run can be there: 6.5 to 7.6 h after base time (ADR-011).
MIN_DELAY = timedelta(hours=6)
WORKERS = 6  # parallel byte-range requests per step
CYCLE_HOURS = (0, 6, 12, 18)


def steps_for(hour: int) -> list[int]:
    """00/12 UTC runs feed the outlook and long frames (0-72); 06/18 only fresh wind (0-24)."""
    return list(range(0, 73, 3)) if hour in (0, 12) else list(range(0, 25, 3))


@dataclass(frozen=True)
class Run:
    base: datetime  # UTC

    @property
    def run_id(self) -> str:
        return f"ifs-{self.base:%Y%m%dT%HZ}"

    @property
    def steps(self) -> list[int]:
        return steps_for(self.base.hour)

    def url(self, step: int, ext: str = "grib2", base_url: str = BASE_URL) -> str:
        b = self.base
        return f"{base_url}/{b:%Y%m%d}/{b:%H}z/ifs/0p25/oper/{b:%Y%m%d%H}0000-{step}h-oper-fc.{ext}"

    @classmethod
    def from_run_id(cls, run_id: str) -> Run:
        return cls(datetime.strptime(run_id, "ifs-%Y%m%dT%HZ").replace(tzinfo=UTC))


def candidate_runs(now: datetime, n: int = 6) -> Iterator[Run]:
    """Newest-first cycles whose minimum publication delay has passed."""
    now = now.astimezone(UTC)
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    out: list[Run] = []
    for back in range(0, 4):
        for h in sorted(CYCLE_HOURS, reverse=True):
            base = day - timedelta(days=back) + timedelta(hours=h)
            if now - base >= MIN_DELAY:
                out.append(Run(base))
    out.sort(key=lambda r: r.base, reverse=True)
    yield from out[:n]


class Mirrors:
    """Ordered mirror base URLs; a mirror that fails is demoted for the rest of the run."""

    def __init__(self, urls: list[str] | None = None) -> None:
        self.urls = list(urls or MIRRORS.values())

    def demote(self, url: str) -> None:
        if url in self.urls:
            self.urls.remove(url)
            self.urls.append(url)


# Shared by default, so a mirror that failed stays demoted for the rest of the process
# (a backfill touches 120 runs; retrying a throttled mirror each time would cost minutes).
DEFAULT_MIRRORS = Mirrors()


def is_ready(run: Run, http: Http, mirrors: Mirrors | None = None) -> bool:
    """A run is complete once the index of its LAST needed step exists (runs appear at once).

    Any mirror that has it counts: the mirrors are fed from the same source.
    """
    mirrors = mirrors or DEFAULT_MIRRORS
    for base in list(mirrors.urls):
        try:
            if http.exists(run.url(run.steps[-1], "index", base)):
                return True
        except ConnectionError:
            mirrors.demote(base)
    return False


def latest_ready_run(now: datetime, http: Http, mirrors: Mirrors | None = None) -> Run | None:
    mirrors = mirrors or DEFAULT_MIRRORS
    for run in candidate_runs(now):
        if is_ready(run, http, mirrors):
            return run
    return None


def parse_index(text: str) -> list[dict[str, Any]]:
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def wanted(entry: dict[str, Any]) -> bool:
    if entry.get("type") != "fc" or entry.get("stream") != "oper":
        return False
    if entry["levtype"] == "sfc":
        return entry["param"] in SFC_PARAMS
    if entry["levtype"] == "pl":
        return entry["param"] in PL_PARAMS and str(entry.get("levelist")) in PL_LEVELS
    return False


def expected_count() -> int:
    return len(SFC_PARAMS) + len(PL_PARAMS) * len(PL_LEVELS)


def fetch_step(run: Run, step: int, dest: Path, http: Http, mirrors: Mirrors | None = None) -> Path:
    """Download one step's wanted messages into ``dest`` (a valid concatenated GRIB2 stream).

    The whole step comes from ONE mirror (index and byte ranges together, so offsets always
    match). If a mirror keeps failing, the next one is tried and the failed one is demoted.
    """
    if dest.exists():
        return dest  # idempotent: finished earlier
    mirrors = mirrors or DEFAULT_MIRRORS
    last: Exception | None = None
    for base in list(mirrors.urls):
        try:
            return _fetch_step_from(run, step, dest, http, base)
        except (ConnectionError, NotFound) as e:
            log.warning("%s step %d failed on %s: %s", run.run_id, step, base, e)
            last = e
            mirrors.demote(base)
    raise ConnectionError(f"{run.run_id} step {step}: all mirrors failed ({last})")


def merge_ranges(entries: list[dict[str, Any]]) -> list[tuple[int, int | None]]:
    """Inclusive byte ranges for the index entries, adjacent messages joined."""
    return http_mod.merge_ranges(
        [(int(e["_offset"]), int(e["_offset"]) + int(e["_length"]) - 1) for e in entries]
    )


def _fetch_step_from(
    run: Run, step: int, dest: Path, http: Http, base: str, workers: int = WORKERS
) -> Path:
    entries = [e for e in parse_index(http.get(run.url(step, "index", base)).decode()) if wanted(e)]
    if len(entries) != expected_count():
        raise ValueError(
            f"{run.run_id} step {step}: found {len(entries)} of {expected_count()} wanted fields"
        )
    ranges = merge_ranges(entries)
    url = run.url(step, "grib2", base)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    try:
        # Each request costs ~1.4 s of latency regardless of size, so run a few at once.
        tmp.write_bytes(http_mod.download_ranges(http, url, ranges, workers))
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    tmp.replace(dest)
    return dest


def fetch(
    run: Run,
    raw_dir: Path,
    http: Http,
    dry_run: bool = False,
    mirrors: Mirrors | None = None,
    steps: list[int] | None = None,
) -> list[Path]:
    """Fetch every needed step of ``run`` into ``raw_dir/{run_id}/stepNNN.grib2``.

    Safe to call again: finished step files are kept. ``dry_run`` only checks the run is ready.
    """
    mirrors = mirrors or DEFAULT_MIRRORS
    if not is_ready(run, http, mirrors):
        raise RuntimeError(f"{run.run_id} is not published yet")
    if dry_run:
        return []
    paths = []
    for step in steps if steps is not None else run.steps:
        paths.append(
            fetch_step(run, step, raw_dir / run.run_id / f"step{step:03d}.grib2", http, mirrors)
        )
        log.info("%s step %d done", run.run_id, step)
    return paths


def fetch_land_sea_mask(run: Run, dest: Path, http: Http, mirrors: Mirrors | None = None) -> Path:
    """Download the land-sea mask (``lsm``, step 0) of ``run`` once into ``dest``.

    The mask does not change between runs, so the outlook job keeps one copy.
    """
    if dest.exists():
        return dest
    mirrors = mirrors or DEFAULT_MIRRORS
    last: Exception | None = None
    for base in list(mirrors.urls):
        try:
            entries = [
                e
                for e in parse_index(http.get(run.url(0, "index", base)).decode())
                if e.get("param") == "lsm" and e.get("levtype") == "sfc"
            ]
            if not entries:
                raise NotFound(f"{run.run_id}: no lsm in the step 0 index")
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_suffix(".part")
            tmp.write_bytes(
                http_mod.download_ranges(
                    http, run.url(0, "grib2", base), merge_ranges(entries[:1]), 1
                )
            )
            tmp.replace(dest)
            return dest
        except (ConnectionError, NotFound) as e:
            last = e
            mirrors.demote(base)
    raise ConnectionError(f"{run.run_id}: land-sea mask unavailable ({last})")
