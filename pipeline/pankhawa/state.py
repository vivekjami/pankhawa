"""SQLite job-run ledger (ARCHITECTURE §7.4, IMPLEMENTATION_PLAN P1-PIPE-01).

Two tables:
- ``runs(job, run_id, status, started, finished, info_json)``: one row per job run.
- ``published(path, sha256, uploaded_at)``: what has been uploaded to R2, so uploads of
  unchanged files can be skipped.

Idempotency for ingest jobs: record the upstream input (for example ``ifs-20261203T00Z``)
under ``info["input"]`` when finishing a run, and ask ``ok_run_for_input`` before doing
the work again.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id    TEXT PRIMARY KEY,
    job       TEXT NOT NULL,
    status    TEXT NOT NULL CHECK (status IN ('started', 'ok', 'failed')),
    started   TEXT NOT NULL,
    finished  TEXT,
    info_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS runs_job_started ON runs (job, started);
CREATE TABLE IF NOT EXISTS published (
    path        TEXT PRIMARY KEY,
    sha256      TEXT NOT NULL,
    uploaded_at TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class Run:
    run_id: str
    job: str
    status: str
    started: str
    finished: str | None
    info: dict[str, Any]


def utc_now() -> datetime:
    return datetime.now(UTC)


def _iso(t: datetime) -> str:
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class State:
    def __init__(
        self, path: str | Path = ":memory:", now: Callable[[], datetime] = utc_now
    ) -> None:
        self._now = now
        self._db = sqlite3.connect(str(path))
        self._db.row_factory = sqlite3.Row
        self._db.executescript(SCHEMA)

    def close(self) -> None:
        self._db.close()

    # runs ---------------------------------------------------------------

    def start_run(self, job: str, run_id: str | None = None) -> str:
        """Record a started run and return its id (``{job}-{YYYYMMDDTHHMMSSZ}`` by default)."""
        t = self._now()
        if run_id is None:
            base = f"{job}-{t.astimezone(UTC):%Y%m%dT%H%M%SZ}"
            run_id, n = base, 1
            while self.get_run(run_id) is not None:  # two runs inside one second
                n += 1
                run_id = f"{base}-{n}"
        with self._db:
            self._db.execute(
                "INSERT INTO runs (run_id, job, status, started) VALUES (?, ?, 'started', ?)",
                (run_id, job, _iso(t)),
            )
        return run_id

    def finish_run(self, run_id: str, info: dict[str, Any] | None = None) -> None:
        self._end(run_id, "ok", info)

    def fail_run(self, run_id: str, error: str, info: dict[str, Any] | None = None) -> None:
        self._end(run_id, "failed", {**(info or {}), "error": error})

    def _end(self, run_id: str, status: str, info: dict[str, Any] | None) -> None:
        with self._db:
            cur = self._db.execute(
                "UPDATE runs SET status = ?, finished = ?, info_json = ? "
                "WHERE run_id = ? AND status = 'started'",
                (status, _iso(self._now()), json.dumps(info or {}, sort_keys=True), run_id),
            )
        if cur.rowcount != 1:
            raise ValueError(f"run {run_id!r} is not in the 'started' state")

    def demote_run(self, run_id: str, error: str) -> None:
        """Turn an 'ok' run into 'failed' (its output turned out unusable after the fact)."""
        with self._db:
            row = self._db.execute(
                "SELECT info_json FROM runs WHERE run_id = ?", (run_id,)
            ).fetchone()
            if row is None:
                raise ValueError(f"unknown run {run_id!r}")
            info = {**json.loads(row["info_json"]), "error": error}
            self._db.execute(
                "UPDATE runs SET status = 'failed', info_json = ? WHERE run_id = ?",
                (json.dumps(info, sort_keys=True), run_id),
            )

    def get_run(self, run_id: str) -> Run | None:
        row = self._db.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        return _run(row) if row else None

    def last_ok(self, job: str) -> Run | None:
        row = self._db.execute(
            "SELECT * FROM runs WHERE job = ? AND status = 'ok' "
            "ORDER BY finished DESC, run_id DESC",
            (job,),
        ).fetchone()
        return _run(row) if row else None

    def runs_ok(self, job: str) -> list[Run]:
        """All successful runs of ``job``, oldest first."""
        rows = self._db.execute(
            "SELECT * FROM runs WHERE job = ? AND status = 'ok' ORDER BY finished, run_id", (job,)
        ).fetchall()
        return [_run(r) for r in rows]

    def ok_run_for_input(self, job: str, input_key: str) -> Run | None:
        """The successful run of ``job`` that processed ``input_key`` (idempotency check)."""
        row = self._db.execute(
            "SELECT * FROM runs WHERE job = ? AND status = 'ok' "
            "AND json_extract(info_json, '$.input') = ? ORDER BY finished DESC LIMIT 1",
            (job, input_key),
        ).fetchone()
        return _run(row) if row else None

    def stale_started(self, older_than_s: int) -> list[Run]:
        """Runs stuck in 'started' (for example after a crash), for ``pankhawa doctor``."""
        cutoff = _iso(datetime.fromtimestamp(self._now().timestamp() - older_than_s, UTC))
        rows = self._db.execute(
            "SELECT * FROM runs WHERE status = 'started' AND started < ? ORDER BY started",
            (cutoff,),
        ).fetchall()
        return [_run(r) for r in rows]

    # published ----------------------------------------------------------

    def published_sha(self, path: str) -> str | None:
        row = self._db.execute("SELECT sha256 FROM published WHERE path = ?", (path,)).fetchone()
        return None if row is None else str(row["sha256"])

    def is_published(self, path: str, sha256: str) -> bool:
        return self.published_sha(path) == sha256

    def mark_published(self, path: str, sha256: str) -> None:
        with self._db:
            self._db.execute(
                "INSERT INTO published (path, sha256, uploaded_at) VALUES (?, ?, ?) "
                "ON CONFLICT(path) DO UPDATE SET sha256 = excluded.sha256, "
                "uploaded_at = excluded.uploaded_at",
                (path, sha256, _iso(self._now())),
            )

    def forget_published(self, path: str) -> None:
        with self._db:
            self._db.execute("DELETE FROM published WHERE path = ?", (path,))

    def published_paths(self, prefix: str = "") -> list[str]:
        rows = self._db.execute(
            "SELECT path FROM published WHERE substr(path, 1, ?) = ? ORDER BY path",
            (len(prefix), prefix),
        ).fetchall()
        return [str(r["path"]) for r in rows]


def _run(row: sqlite3.Row) -> Run:
    return Run(
        run_id=row["run_id"],
        job=row["job"],
        status=row["status"],
        started=row["started"],
        finished=row["finished"],
        info=json.loads(row["info_json"]),
    )
