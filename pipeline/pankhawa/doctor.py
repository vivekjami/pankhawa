"""`pankhawa doctor` (P1-OPS-02): disk, timers, job freshness, R2 reachability.

Each check returns a Finding; the CLI prints them and exits 1 if any is a warning, so the
systemd unit fails and healthchecks.io notices. Pure functions with injected inputs.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pankhawa.state import State

DISK_WARN = 0.75  # ARCHITECTURE §14

# job -> longest acceptable age of its last successful run
MAX_AGE = {
    "wind": timedelta(hours=14),  # 4 runs a day, 6 h apart, plus the publication delay
    "sightings": timedelta(hours=30),
    "retention": timedelta(days=8),
    "backup": timedelta(hours=30),
}
TIMERS = ("wind", "sightings", "retention", "backup", "doctor")


@dataclass(frozen=True)
class Finding:
    check: str
    ok: bool
    detail: str

    def line(self) -> str:
        return f"{'OK  ' if self.ok else 'WARN'} {self.check}: {self.detail}"


def check_disk(path: Path, usage: Callable[[Path], tuple[int, int]] | None = None) -> Finding:
    total, used = usage(path) if usage else _usage(path)
    frac = used / total if total else 1.0
    return Finding("disk", frac < DISK_WARN, f"{frac:.0%} of {path} used")


def _usage(path: Path) -> tuple[int, int]:
    u = shutil.disk_usage(path)
    return u.total, u.used


def check_jobs(
    state: State, now: datetime, max_age: dict[str, timedelta] | None = None
) -> list[Finding]:
    out = []
    for job, limit in (max_age or MAX_AGE).items():
        run = state.last_ok(job)
        if run is None or run.finished is None:
            out.append(Finding(f"job {job}", False, "no successful run recorded"))
            continue
        finished = datetime.strptime(run.finished, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
        age = now - finished
        h = timedelta(hours=1)
        detail = f"last ok {age / h:.1f} h ago (limit {limit / h:.0f} h)"
        out.append(Finding(f"job {job}", age <= limit, detail))
    return out


def check_stuck(state: State, older_than_s: int = 3 * 3600) -> Finding:
    stuck = state.stale_started(older_than_s)
    if stuck:
        return Finding("stuck runs", False, ", ".join(r.run_id for r in stuck))
    return Finding("stuck runs", True, "none")


def check_timers(
    run: Callable[[list[str]], str] | None = None, names: tuple[str, ...] = TIMERS
) -> list[Finding]:
    run = run or _systemctl
    try:
        active = run(["systemctl", "list-timers", "--all", "--no-legend"])
    except (OSError, subprocess.SubprocessError) as e:
        return [Finding("timers", False, f"cannot list timers: {e}")]
    out = []
    for n in names:
        listed = any(
            f"pankhawa-{n}.timer" in line and line.split()[0] not in ("-", "n/a")
            for line in active.splitlines()
            if line.strip()
        )
        out.append(Finding(f"timer {n}", listed, "scheduled" if listed else "not scheduled"))
    return out


def _systemctl(cmd: list[str]) -> str:
    return subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=20).stdout  # noqa: S603


def check_r2(head_bucket: Callable[[], object] | None) -> Finding:
    if head_bucket is None:
        return Finding("r2", False, "no credentials configured")
    try:
        head_bucket()
    except Exception as e:  # noqa: BLE001
        return Finding("r2", False, f"unreachable: {e}")
    return Finding("r2", True, "reachable")
