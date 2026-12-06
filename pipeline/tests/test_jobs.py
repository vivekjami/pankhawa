import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from pankhawa.config import Settings
from pankhawa.jobs import JobContext, JobLocked, Pinger, job_lock, run_job
from pankhawa.publish.r2 import R2Publisher
from pankhawa.state import State

NOW = datetime(2026, 12, 6, 6, 0, tzinfo=UTC)


class FakeClient:
    def __init__(self) -> None:
        self.puts: list[dict[str, Any]] = []

    def put_object(self, **kw: Any) -> None:
        self.puts.append(kw)

    def head_object(self, **kw: Any) -> None:
        raise NotImplementedError


class RecordingPinger(Pinger):
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def ping(self, job: str, suffix: str = "") -> None:
        self.calls.append((job, suffix))


@pytest.fixture
def env(tmp_path: Path) -> tuple[Settings, State, FakeClient, R2Publisher, RecordingPinger]:
    settings = Settings(base_dir=str(tmp_path))
    state = State(now=lambda: NOW)
    client = FakeClient()
    pub = R2Publisher(client, "bkt", state, settings.publish_root)
    return settings, state, client, pub, RecordingPinger()


def wind_job(ctx: JobContext) -> dict[str, Any]:
    p = ctx.publish_dir / "v1/wind/gfs-20261206T00Z/meta.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("{}")
    ctx.add_output(p)
    (ctx.work_dir / "scratch.tmp").write_text("x")
    ctx.warn("late run")
    return {
        "input": "gfs-20261206T00Z",
        "frames": [{"valid": "20261206T00Z", "run": "gfs-20261206T00Z", "step": 0}],
    }


def test_success_path(env: Any) -> None:
    settings, state, client, pub, pinger = env
    res = run_job("wind", wind_job, settings, state, pub, pinger, now=lambda: NOW)
    assert res.status == "ok"
    assert res.run_id is not None
    run = state.get_run(res.run_id)
    assert run is not None and run.status == "ok"
    assert run.info["input"] == "gfs-20261206T00Z"
    keys = [p["Key"] for p in client.puts]
    assert keys[0] == "v1/wind/gfs-20261206T00Z/meta.json"
    assert "v1/manifest.json" in keys and f"runs/wind/{res.run_id}.json" in keys
    assert keys.index("v1/manifest.json") < len(keys)  # manifest present
    assert not (settings.work_root / res.run_id).exists()  # work dir cleaned
    assert pinger.calls == [("wind", "/start"), ("wind", "")]
    report = json.loads((settings.publish_root / f"runs/wind/{res.run_id}.json").read_text())
    assert report["warnings"] == ["late run"] and report["job"] == "wind"
    assert "v1/wind/gfs-20261206T00Z/meta.json" in report["outputs"]


def test_failure_marks_run_pings_fail_keeps_workdir_and_uploads_nothing(env: Any) -> None:
    settings, state, client, pub, pinger = env

    def boom(ctx: JobContext) -> None:
        (ctx.work_dir / "debug.txt").write_text("keep me")
        raise RuntimeError("ECMWF 503")

    with pytest.raises(RuntimeError):
        run_job("wind", boom, settings, state, pub, pinger, now=lambda: NOW)
    assert client.puts == []
    runs = state.stale_started(0)
    assert runs == []  # not left in 'started'
    last = state._db.execute("SELECT * FROM runs").fetchone()
    assert last["status"] == "failed" and "ECMWF 503" in last["info_json"]
    assert pinger.calls[-1] == ("wind", "/fail")
    assert next(settings.work_root.glob("wind-*/debug.txt")).read_text() == "keep me"


def test_second_copy_is_skipped_while_locked(env: Any) -> None:
    settings, state, client, pub, pinger = env
    with job_lock(settings.work_root, "wind"):
        res = run_job("wind", wind_job, settings, state, pub, pinger, now=lambda: NOW)
        with pytest.raises(JobLocked), job_lock(settings.work_root, "wind"):
            pass
    assert res.status == "skipped" and res.run_id is None
    assert client.puts == []


def test_lock_released_after_run(env: Any) -> None:
    settings, state, _, pub, pinger = env
    run_job("wind", wind_job, settings, state, pub, pinger, now=lambda: NOW)
    with job_lock(settings.work_root, "wind"):
        pass


def test_dry_run_uploads_nothing_and_skips_manifest(env: Any) -> None:
    settings, state, client, _, pinger = env
    pub = R2Publisher(client, "bkt", state, settings.publish_root, dry_run=True)
    res = run_job("wind", wind_job, settings, state, pub, pinger, dry_run=True, now=lambda: NOW)
    assert client.puts == []
    assert res.status == "ok"
    assert not (settings.publish_root / "v1/manifest.json").exists()


def test_invalid_manifest_after_ok_run_is_not_uploaded(env: Any) -> None:
    settings, state, client, pub, pinger = env

    def bad_outlook(ctx: JobContext) -> dict[str, Any]:
        return {"input": "gfs-20261206T00Z", "nights": ["not-a-date"]}

    state.finish_run(
        state.start_run("wind", "wind-seed"),
        {"input": "gfs-20261206T00Z", "frames": []},
    )
    with pytest.raises(Exception, match="nights|pattern|valid"):
        run_job("outlook", bad_outlook, settings, state, pub, pinger, now=lambda: NOW)
    assert all(p["Key"] != "v1/manifest.json" for p in client.puts)
    assert pinger.calls[-1] == ("outlook", "/fail")
    # the bad run must not poison later manifest builds
    assert state.last_ok("outlook") is None
    run_job("wind", wind_job, settings, state, pub, pinger, now=lambda: NOW)
    assert any(p["Key"] == "v1/manifest.json" for p in client.puts)


def test_pinger_never_raises(tmp_path: Path) -> None:
    s = Settings(base_dir=str(tmp_path), healthcheck_url_wind="http://127.0.0.1:1/nope")
    Pinger(s, timeout=0.2).ping("wind", "/fail")  # connection refused is swallowed
    Pinger(s).ping("unknown-job")  # no URL configured: no-op
