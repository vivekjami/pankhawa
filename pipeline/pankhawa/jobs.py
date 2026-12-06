"""Job runner implementing the job contract (ARCHITECTURE §7.4, P1-PIPE-04).

``run_job`` wraps a job function and:

1. takes a per-job file lock (a second copy exits as ``skipped``),
2. records the run in ``state.db`` and creates ``work/{run_id}/``,
3. pings healthchecks (``/start``, then success or ``/fail``),
4. uploads the job's outputs (immutable files first), marks the run ok, rebuilds and uploads
   ``manifest.json`` last, and uploads ``runs/{job}/{run_id}.json``,
5. deletes the work directory on success and keeps it on failure for debugging.

Failures never delete or overwrite already-published data. Ping failures never fail a job.
"""

from __future__ import annotations

import fcntl
import json
import logging
import platform
import shutil
import traceback
import urllib.request
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pankhawa import __version__
from pankhawa.config import Settings
from pankhawa.publish import manifest as manifest_mod
from pankhawa.publish.r2 import R2Publisher
from pankhawa.state import State

log = logging.getLogger("pankhawa.jobs")


class JobLocked(RuntimeError):
    pass


@dataclass
class JobContext:
    job: str
    run_id: str
    work_dir: Path
    publish_dir: Path
    state: State
    dry_run: bool
    info: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    outputs: list[Path] = field(default_factory=list)
    raw_dir: Path = Path("raw")
    publisher: R2Publisher | None = None

    def upload_now(self) -> list[str]:
        """Upload the outputs registered so far and forget them.

        For long jobs (backfill) that must not record progress in the ledger before the files
        it refers to are actually published.
        """
        if self.dry_run or self.publisher is None:
            return []  # nothing is uploaded; outputs stay registered for the final sync
        uploaded = self.publisher.sync(self.outputs).uploaded if self.outputs else []
        self.outputs.clear()
        return uploaded

    def add_output(self, path: Path) -> None:
        """Register a file under ``publish_dir`` to upload when the job succeeds."""
        self.outputs.append(path)

    def warn(self, message: str) -> None:
        log.warning("%s: %s", self.run_id, message)
        self.warnings.append(message)


@dataclass(frozen=True)
class JobResult:
    job: str
    run_id: str | None
    status: str  # ok | skipped
    uploaded: list[str] = field(default_factory=list)


JobFn = Callable[[JobContext], dict[str, Any] | None]


class Pinger:
    """healthchecks.io pings. Never raises."""

    def __init__(self, settings: Settings, timeout: float = 10.0) -> None:
        self.settings = settings
        self.timeout = timeout

    def ping(self, job: str, suffix: str = "") -> None:
        url = self.settings.healthcheck_url(job)
        if not url:
            return
        try:
            urllib.request.urlopen(url.rstrip("/") + suffix, timeout=self.timeout).close()  # noqa: S310
        except Exception as e:  # noqa: BLE001
            log.warning("healthcheck ping failed for %s: %s", job, e)


@contextmanager
def job_lock(work_root: Path, job: str) -> Iterator[None]:
    work_root.mkdir(parents=True, exist_ok=True)
    with (work_root / f"{job}.lock").open("w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as e:
            raise JobLocked(job) from e
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def run_job(
    job: str,
    fn: JobFn,
    settings: Settings,
    state: State,
    publisher: R2Publisher | None = None,
    pinger: Pinger | None = None,
    dry_run: bool = False,
    updates_manifest: bool = True,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> JobResult:
    pinger = pinger or Pinger(settings)
    try:
        with job_lock(settings.work_root, job):
            return _run_locked(
                job, fn, settings, state, publisher, pinger, dry_run, updates_manifest, now
            )
    except JobLocked:
        log.info("%s already running; skipping", job)
        return JobResult(job, None, "skipped")


def _run_locked(
    job: str,
    fn: JobFn,
    settings: Settings,
    state: State,
    publisher: R2Publisher | None,
    pinger: Pinger,
    dry_run: bool,
    updates_manifest: bool,
    now: Callable[[], datetime],
) -> JobResult:
    started = now()
    run_id = state.start_run(job)
    work_dir = settings.work_root / run_id
    work_dir.mkdir(parents=True, exist_ok=True)
    publish_dir = settings.publish_root
    publish_dir.mkdir(parents=True, exist_ok=True)
    ctx = JobContext(
        job,
        run_id,
        work_dir,
        publish_dir,
        state,
        dry_run,
        raw_dir=settings.base_dir_path / "raw",
        publisher=publisher,
    )
    pinger.ping(job, "/start")
    run_open = True
    try:
        returned = fn(ctx)
        info = {**ctx.info, **(returned or {})}
        sync = publisher.sync(ctx.outputs) if publisher and ctx.outputs else None
        state.finish_run(run_id, info)
        run_open = False
        uploaded = list(sync.uploaded) if sync else []
        extra: list[Path] = []
        if updates_manifest and not dry_run:
            extra.append(manifest_mod.write_manifest(state, publish_dir, now()))
        report = _write_report(ctx, info, started, now(), [p for p in ctx.outputs] + extra)
        extra.append(report)
        if publisher and not dry_run:
            uploaded += publisher.sync(extra).uploaded
        shutil.rmtree(work_dir, ignore_errors=True)
        pinger.ping(job)
        return JobResult(job, run_id, "ok", uploaded)
    except BaseException as e:
        error = f"{type(e).__name__}: {e}"
        if run_open:
            state.fail_run(run_id, error)
        else:
            state.demote_run(run_id, error)  # finished ok, but publishing the manifest failed
        log.error("%s failed:\n%s", run_id, traceback.format_exc())
        pinger.ping(job, "/fail")
        raise


def _write_report(
    ctx: JobContext,
    info: dict[str, Any],
    started: datetime,
    finished: datetime,
    outputs: list[Path],
) -> Path:
    key = f"runs/{ctx.job}/{ctx.run_id}.json"
    path = ctx.publish_dir / key
    path.parent.mkdir(parents=True, exist_ok=True)
    root = ctx.publish_dir.resolve()
    report = {
        "job": ctx.job,
        "runId": ctx.run_id,
        "started": started.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "finished": finished.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "durationS": round((finished - started).total_seconds(), 1),
        "dryRun": ctx.dry_run,
        "info": info,
        "outputs": sorted(p.resolve().relative_to(root).as_posix() for p in outputs),
        "warnings": ctx.warnings,
        "versions": {"pankhawa": __version__, "python": platform.python_version()},
    }
    path.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    return path
