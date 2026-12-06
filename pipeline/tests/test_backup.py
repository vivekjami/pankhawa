import sqlite3
import subprocess
from pathlib import Path

import pytest

from pankhawa import backup


def make_db(p: Path) -> None:
    with sqlite3.connect(p) as c:
        c.execute("create table t (x)")
        c.execute("insert into t values (42)")


def test_snapshot_db_is_a_readable_copy(tmp_path: Path) -> None:
    src = tmp_path / "state.db"
    make_db(src)
    dst = backup.snapshot_db(src, tmp_path / "stage" / "state.db")
    assert sqlite3.connect(dst).execute("select x from t").fetchone() == (42,)


def test_commands(tmp_path: Path) -> None:
    cmds = backup.restic_cmds(["s3:r2", "s3:oci"], [tmp_path / "a"])
    assert [c[3] for c in cmds] == ["backup", "forget", "backup", "forget"]
    assert cmds[0][:3] == ["restic", "-r", "s3:r2"]


def test_one_repo_failing_is_tolerated(tmp_path: Path) -> None:
    src = tmp_path / "state.db"
    make_db(src)
    calls: list[list[str]] = []

    def runner(cmd: list[str]) -> None:
        calls.append(cmd)
        if "s3:oci" in cmd:
            raise subprocess.CalledProcessError(1, cmd)

    out = backup.run_backup(src, tmp_path / "w", ["s3:r2", "s3:oci"], [], runner)
    assert out["repos"] == 1 and len(out["failed"]) == 1  # type: ignore[arg-type]


def test_all_failing_raises(tmp_path: Path) -> None:
    src = tmp_path / "state.db"
    make_db(src)

    def runner(cmd: list[str]) -> None:
        raise subprocess.CalledProcessError(1, cmd)

    with pytest.raises(RuntimeError):
        backup.run_backup(src, tmp_path / "w", ["s3:r2"], [], runner)


def test_needs_repos(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError):
        backup.run_backup(tmp_path / "x.db", tmp_path, [], [])
