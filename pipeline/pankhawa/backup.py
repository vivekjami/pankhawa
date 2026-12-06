"""Weekly backup (P1-OPS-01, ARCHITECTURE §15): restic snapshots of state and secrets.

Two repositories (R2 bucket ``pankhawa-backup`` and OCI Object Storage), so one provider
failing never leaves us without a copy. ``state.db`` is copied with SQLite's online backup
first, so the snapshot is consistent even if a job is writing.
"""

from __future__ import annotations

import sqlite3
import subprocess
from collections.abc import Callable
from pathlib import Path

Runner = Callable[[list[str]], None]


def snapshot_db(src: Path, dst: Path) -> Path:
    """Consistent copy of a live SQLite database."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.unlink(missing_ok=True)
    with sqlite3.connect(src) as a, sqlite3.connect(dst) as b:
        a.backup(b)
    return dst


def restic_cmds(repos: list[str], paths: list[Path], keep_weekly: int = 8) -> list[list[str]]:
    """One backup and one prune per repo. Retention: weekly snapshots, 8 kept."""
    cmds = []
    for r in repos:
        cmds.append(["restic", "-r", r, "backup", "--tag", "pankhawa", *map(str, paths)])
        cmds.append(
            [
                "restic",
                "-r",
                r,
                "forget",
                "--tag",
                "pankhawa",
                "--keep-weekly",
                str(keep_weekly),
                "--prune",
            ]
        )
    return cmds


def _run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, timeout=1800)  # noqa: S603


def run_backup(
    state_db: Path,
    staging: Path,
    repos: list[str],
    extra_paths: list[Path],
    runner: Runner = _run,
) -> dict[str, object]:
    if not repos:
        raise RuntimeError("no backup repositories configured (BACKUP_REPOS)")
    copy = snapshot_db(state_db, staging / "state.db")
    paths = [copy, *[p for p in extra_paths if p.exists()]]
    failed: list[str] = []
    for repo in repos:
        try:
            for cmd in restic_cmds([repo], paths):
                runner(cmd)
        except (subprocess.SubprocessError, OSError) as e:
            failed.append(f"{repo}: {e}")
    if len(failed) == len(repos):
        raise RuntimeError("every backup repository failed: " + "; ".join(failed))
    return {"repos": len(repos) - len(failed), "failed": failed, "paths": [str(p) for p in paths]}
