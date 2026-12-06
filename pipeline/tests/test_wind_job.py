"""End-to-end wind job tests on synthetic GRIB data served by a fake HTTP layer."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from pankhawa import wind_job
from pankhawa.config import Settings
from pankhawa.ingest import ecmwf, gfs
from pankhawa.jobs import Pinger, run_job
from pankhawa.process import wind
from pankhawa.publish.r2 import R2Publisher
from pankhawa.state import State
from tests.test_grib import message, values_for

NOW = datetime(2026, 12, 6, 9, 0, tzinfo=UTC)  # 00z is 9 h old; 06z is 3 h old


def build_blob() -> tuple[bytes, list[dict[str, Any]]]:
    """One ECMWF-style step file (15 wanted fields) plus its index rows."""
    u, v = values_for("u", 180.0), values_for("v", 180.0)
    filler = message("t", "isobaricInhPa", 500, u, 180.0)
    rows: list[tuple[str, str, str | None, bytes]] = [
        ("10u", "sfc", None, message("10u", "heightAboveGround", 10, u, 180.0)),
        ("10v", "sfc", None, message("10v", "heightAboveGround", 10, v, 180.0)),
        ("2t", "sfc", None, filler),
        ("msl", "sfc", None, filler),
        ("tcc", "sfc", None, filler),
        ("tp", "sfc", None, filler),
    ]
    for level in ("925", "850", "700"):
        rows.append(("u", "pl", level, message("u", "isobaricInhPa", int(level), u, 180.0)))
        rows.append(("v", "pl", level, message("v", "isobaricInhPa", int(level), v, 180.0)))
        rows.append(("t", "pl", level, filler))
    blob, index, off = b"", [], 0
    for param, levtype, lvl, data in rows:
        row: dict[str, Any] = {
            "type": "fc",
            "stream": "oper",
            "levtype": levtype,
            "param": param,
            "_offset": off,
            "_length": len(data),
        }
        if lvl:
            row["levelist"] = lvl
        index.append(row)
        blob += data
        off += len(data)
    return blob, index


@pytest.fixture(scope="module")
def blob() -> tuple[bytes, list[dict[str, Any]]]:
    return build_blob()


class FakeFeed:
    """Serves the same synthetic step for every ECMWF step; GFS is served from a .idx."""

    def __init__(
        self, blob: tuple[bytes, list[dict[str, Any]]], ready: set[str] | None = None
    ) -> None:
        self.blob, self.index = blob
        self.ready = ready  # run ids that exist; None = all
        self.requests: list[str] = []

    def _run_id(self, url: str) -> str:
        if "ecmwf" in url or "googleapis" in url:
            stamp = url.rsplit("/", 1)[-1].split("-")[0]  # 20261206000000
            return f"ifs-{stamp[:8]}T{stamp[8:10]}Z"
        d = url.split("gfs.")[1]  # 20261206/00/atmos/gfs.t00z...
        return f"gfs-{d[:8]}T{d[9:11]}Z"

    def exists(self, url: str) -> bool:
        return self.ready is None or self._run_id(url) in self.ready

    def get(self, url: str, byte_range: tuple[int, int | None] | None = None) -> bytes:
        self.requests.append(url)
        if url.endswith(".index"):
            return "\n".join(json.dumps(r) for r in self.index).encode()
        assert byte_range is not None
        start, end = byte_range
        return self.blob[start : (None if end is None else end + 1)]


class Client:
    def __init__(self, fail_on: str | None = None) -> None:
        self.keys: list[str] = []
        self.fail_on = fail_on

    def put_object(self, **kw: Any) -> None:
        if self.fail_on and self.fail_on in kw["Key"]:
            raise ConnectionError("R2 down")
        self.keys.append(kw["Key"])

    def head_object(self, **kw: Any) -> None:
        raise NotImplementedError


@pytest.fixture(autouse=True)
def short_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ecmwf, "DEFAULT_MIRRORS", ecmwf.Mirrors())
    monkeypatch.setattr(ecmwf, "steps_for", lambda hour: [0, 3])
    monkeypatch.setattr(gfs, "steps_for", lambda hour: [0, 3])


def env(
    tmp_path: Path, client: Client | None = None
) -> tuple[Settings, State, Client, R2Publisher]:
    settings = Settings(base_dir=str(tmp_path))
    state = State(now=lambda: NOW)
    client = client or Client()
    return settings, state, client, R2Publisher(client, "bkt", state, settings.publish_root)


class Quiet(Pinger):
    def __init__(self) -> None:
        pass

    def ping(self, job: str, suffix: str = "") -> None:
        pass


def test_live_job_processes_newest_run_then_is_a_noop(tmp_path: Path, blob: Any) -> None:
    settings, state, client, pub = env(tmp_path)
    feed = FakeFeed(blob)
    job = wind_job.wind_job(feed, lambda: NOW)
    res = run_job("wind", job, settings, state, pub, Quiet(), now=lambda: NOW)
    assert res.status == "ok"
    run = state.get_run(res.run_id or "")
    assert run is not None and run.info["input"] == "ifs-20261206T00Z"
    assert [f["step"] for f in run.info["frames"]] == [0, 3]
    keys = client.keys
    assert "v1/wind/ifs-20261206T00Z/meta.json" in keys
    assert len([k for k in keys if k.endswith(".png")]) == 12  # 2 frames x 3 levels x 2 grids
    assert "v1/manifest.json" in keys and keys.index("v1/manifest.json") > keys.index(
        "v1/wind/ifs-20261206T00Z/meta.json"
    )
    manifest = json.loads((settings.publish_root / "v1/manifest.json").read_text())
    assert manifest["wind"]["latestRun"] == "ifs-20261206T00Z"
    assert [f["valid"] for f in manifest["wind"]["frames"]] == ["20261206T00Z", "20261206T03Z"]
    # second tick: already processed, nothing new is uploaded or downloaded
    n = len(feed.requests)
    before = len(client.keys)
    res2 = run_job("wind", job, settings, state, pub, Quiet(), now=lambda: NOW)
    second = state.get_run(res2.run_id or "")
    assert second is not None and "already processed" in second.info["skipped"]
    assert not [r for r in feed.requests[n:] if r.endswith(".grib2")]
    assert not [k for k in client.keys[before:] if k.endswith(".png")]


def test_frames_decode_back_to_the_right_place(tmp_path: Path, blob: Any) -> None:
    settings, state, client, pub = env(tmp_path)
    run_job(
        "wind",
        wind_job.wind_job(FakeFeed(blob), lambda: NOW),
        settings,
        state,
        pub,
        Quiet(),
        now=lambda: NOW,
    )
    meta = json.loads((settings.publish_root / "v1/wind/ifs-20261206T00Z/meta.json").read_text())
    m = meta["frames"]["20261206T00Z"]["p850"]
    png = (
        settings.publish_root / "v1/wind/ifs-20261206T00Z/r25/p850/20261206T00Z.png"
    ).read_bytes()
    u, v = wind.decode(png, wind.Range(m["uMin"], m["uMax"], m["vMin"], m["vMax"]))
    # synthetic data: u = lon/10, v = lat/10; ECMWF origin 180E must have been normalised
    assert u[0, 0] == pytest.approx(4.0, abs=0.3) and v[0, 0] == pytest.approx(5.5, abs=0.3)
    assert np.isfinite(u).all()


def test_dry_run_downloads_nothing(tmp_path: Path, blob: Any) -> None:
    settings, state, client, pub = env(tmp_path)
    feed = FakeFeed(blob)
    run_job(
        "wind",
        wind_job.wind_job(feed, lambda: NOW),
        settings,
        state,
        None,
        Quiet(),
        dry_run=True,
        now=lambda: NOW,
    )
    assert not [r for r in feed.requests if r.endswith(".grib2")]


def test_choose_run_uses_ecmwf_when_not_overdue() -> None:
    now = datetime(2026, 12, 6, 9, 0, tzinfo=UTC)  # 00z is 9 h old: ECMWF delay (7.6 h) passed
    feed = FakeFeed(({}, []), {"ifs-20261206T00Z"})  # type: ignore[arg-type]
    run = wind_job.choose_run(now, feed)
    assert run is not None and run.run_id == "ifs-20261206T00Z"


def test_choose_run_falls_back_to_gfs_for_an_overdue_cycle() -> None:
    now = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)  # 00z is 10 h old, ECMWF still missing it
    feed = FakeFeed(({}, []), {"ifs-20261205T18Z", "gfs-20261206T00Z"})  # type: ignore[arg-type]
    run = wind_job.choose_run(now, feed)
    assert run is not None and run.run_id == "gfs-20261206T00Z"


def test_choose_run_does_not_fall_back_before_nine_hours() -> None:
    now = datetime(2026, 12, 6, 8, 0, tzinfo=UTC)  # 00z only 8 h old
    feed = FakeFeed(({}, []), {"ifs-20261205T18Z", "gfs-20261206T00Z"})  # type: ignore[arg-type]
    run = wind_job.choose_run(now, feed)
    assert run is not None and run.run_id == "ifs-20261205T18Z"


def test_choose_run_returns_none_when_nothing_is_ready() -> None:
    assert wind_job.choose_run(NOW, FakeFeed(({}, []), set())) is None  # type: ignore[arg-type]


def test_cycles_between() -> None:
    cs = wind_job.cycles_between(
        datetime(2026, 12, 5, 7, tzinfo=UTC), datetime(2026, 12, 6, 6, tzinfo=UTC)
    )
    assert [c.strftime("%d%H") for c in cs] == ["0512", "0518", "0600", "0606"]


def test_backfill_fills_past_and_resumes(tmp_path: Path, blob: Any) -> None:
    settings, state, client, pub = env(tmp_path)
    feed = FakeFeed(blob)
    now = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
    job = wind_job.backfill_job(feed, days=1, now=lambda: now)
    res = run_job("wind", job, settings, state, pub, Quiet(), now=lambda: now)
    info = state.get_run(res.run_id or "").info  # type: ignore[union-attr]
    assert info["cyclesDone"] == 4 and info["cyclesFailed"] == 0  # 06z 12:00-6h=06z: 12,18,00,06
    manifest = json.loads((settings.publish_root / "v1/manifest.json").read_text())
    valids = [f["valid"] for f in manifest["wind"]["frames"]]
    assert len(valids) == 8 and valids == sorted(valids)  # steps 0 and 3 of 4 cycles
    # every frame listed in the manifest was really uploaded
    for f in manifest["wind"]["frames"]:
        assert f"v1/wind/{f['run']}/r25/p850/{f['valid']}.png" in client.keys
    # re-run: nothing left to do
    res2 = run_job("wind", job, settings, state, pub, Quiet(), now=lambda: now)
    assert state.get_run(res2.run_id or "").info["cyclesDone"] == 0  # type: ignore[union-attr]


def test_backfill_crash_never_records_frames_that_were_not_uploaded(
    tmp_path: Path, blob: Any
) -> None:
    client = Client(fail_on="ifs-20261206T00Z")  # third cycle's upload fails
    settings, state, _, pub = env(tmp_path, client)
    now = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
    job = wind_job.backfill_job(FakeFeed(blob), days=1, now=lambda: now)
    with pytest.raises(ConnectionError):
        run_job("wind", job, settings, state, pub, Quiet(), now=lambda: now)
    recorded = {r.info["input"] for r in state.runs_ok("wind") if "input" in r.info}
    assert recorded == {"ifs-20261205T12Z", "ifs-20261205T18Z"}
    uploaded_runs = {k.split("/")[2] for k in client.keys if k.startswith("v1/wind/")}
    assert recorded <= uploaded_runs
