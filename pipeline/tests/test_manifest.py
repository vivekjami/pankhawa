from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from pankhawa.publish import manifest as mf
from pankhawa.state import State

NOW = datetime(2026, 12, 6, 6, 0, tzinfo=UTC)


def add_wind(state: State, run: str, frames: list[tuple[str, int]]) -> None:
    rid = state.start_run("wind", f"wind-{run}")
    state.finish_run(
        rid,
        {"input": run, "frames": [{"valid": v, "run": run, "step": s} for v, s in frames]},
    )


def seeded() -> State:
    st = State(now=lambda: NOW)
    add_wind(
        st, "gfs-20261205T00Z", [("20261205T00Z", 0), ("20261205T06Z", 6), ("20261206T00Z", 24)]
    )
    add_wind(st, "gfs-20261206T00Z", [("20261206T00Z", 0), ("20261206T06Z", 6)])
    return st


def test_best_frame_per_valid_time() -> None:
    m = mf.build_manifest(seeded(), NOW)
    frames = {f["valid"]: f for f in m["wind"]["frames"]}
    assert frames["20261206T00Z"] == {"valid": "20261206T00Z", "run": "gfs-20261206T00Z", "step": 0}
    assert frames["20261205T06Z"]["step"] == 6
    assert [f["valid"] for f in m["wind"]["frames"]] == sorted(frames)
    assert m["wind"]["latestRun"] == "gfs-20261206T00Z"
    assert m["stale"] is False
    assert m["generatedAt"] == "2026-12-06T06:00:00Z"
    assert "NOAA GFS (open data)" in m["attribution"]


def test_tie_goes_to_newer_run() -> None:
    st = State(now=lambda: NOW)
    add_wind(st, "gfs-20261205T12Z", [("20261206T00Z", 12)])
    add_wind(st, "gfs-20261205T00Z", [("20261206T00Z", 12)])
    f = mf.build_manifest(st, NOW)["wind"]["frames"][0]
    assert f["run"] == "gfs-20261205T12Z"


def test_frames_older_than_30_days_are_dropped() -> None:
    st = seeded()
    add_wind(st, "gfs-20261001T00Z", [("20261001T00Z", 0)])
    valids = [f["valid"] for f in mf.build_manifest(st, NOW)["wind"]["frames"]]
    assert "20261001T00Z" not in valids


def test_outlook_and_sightings_sections() -> None:
    st = seeded()
    o = st.start_run("outlook")
    st.finish_run(
        o,
        {
            "input": "gfs-20261206T00Z",
            "modelVersion": "outlook-v1.2.0",
            "nights": ["2026-12-06", "2026-12-07", "2026-12-08"],
        },
    )
    for d in ("2026-12-04", "2026-12-05"):
        r = st.start_run("sightings", f"sightings-{d}")
        st.finish_run(r, {"date": d})
    m = mf.build_manifest(st, NOW)
    assert m["outlook"]["status"] == "beta"
    assert m["outlook"]["modelVersion"] == "outlook-v1.2.0"
    assert m["sightings"] == {"latest": "2026-12-05", "days": ["2026-12-04", "2026-12-05"]}
    assert "eBird, Cornell Lab of Ornithology" in m["attribution"]


def test_phase1_manifest_has_no_outlook() -> None:
    assert "outlook" not in mf.build_manifest(seeded(), NOW)


def test_invalid_manifest_is_never_written(tmp_path: Path) -> None:
    st = State(now=lambda: NOW)  # no wind runs at all: latestRun would be null
    with pytest.raises(mf.ManifestInvalid):
        mf.write_manifest(st, tmp_path, NOW)
    assert not (tmp_path / "v1" / "manifest.json").exists()


def test_bad_outlook_info_is_rejected(tmp_path: Path) -> None:
    st = seeded()
    st.finish_run(st.start_run("outlook"), {"input": "gfs-20261206T00Z", "nights": ["x"]})
    with pytest.raises(mf.ManifestInvalid):
        mf.write_manifest(st, tmp_path, NOW)
    assert not (tmp_path / "v1" / "manifest.json").exists()


def test_write_is_atomic_and_valid(tmp_path: Path) -> None:
    out = mf.write_manifest(seeded(), tmp_path, NOW)
    assert out == tmp_path / "v1" / "manifest.json"
    assert not list(tmp_path.rglob("*.tmp"))
    import json

    data: dict[str, Any] = json.loads(out.read_text())
    mf.validate(data)


def test_is_stale() -> None:
    m = mf.build_manifest(seeded(), NOW)
    assert not mf.is_stale(m, datetime(2026, 12, 7, 0, 0, tzinfo=UTC))  # 18 h exactly
    assert mf.is_stale(m, datetime(2026, 12, 7, 0, 1, tzinfo=UTC))
