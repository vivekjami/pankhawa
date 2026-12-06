from datetime import UTC, datetime, timedelta
from pathlib import Path

from pankhawa import doctor
from pankhawa.state import State

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)


def test_disk_warns_at_75_percent() -> None:
    assert doctor.check_disk(Path("/"), lambda _p: (100, 74)).ok
    assert not doctor.check_disk(Path("/"), lambda _p: (100, 75)).ok


def test_jobs_missing_and_stale(tmp_path: Path) -> None:
    state = State(tmp_path / "s.db")
    limits = {"wind": timedelta(hours=14), "backup": timedelta(hours=30)}
    f = {x.check: x for x in doctor.check_jobs(state, NOW, limits)}
    assert not f["job wind"].ok and "no successful run" in f["job wind"].detail

    rid = state.start_run("wind")
    state.finish_run(rid)
    # finished "now" in wall-clock terms, so check against a far-future clock
    f = {x.check: x for x in doctor.check_jobs(state, datetime.now(UTC), limits)}
    assert f["job wind"].ok
    f = {
        x.check: x
        for x in doctor.check_jobs(state, datetime.now(UTC) + timedelta(hours=20), limits)
    }
    assert not f["job wind"].ok


def test_timers() -> None:
    listing = (
        "Sun 2026-12-06 18:00:00 UTC 5h left Sun 2026-12-06 12:00:00 UTC 3min ago "
        "pankhawa-wind.timer pankhawa-wind.service\n"
        "-  -  -  - pankhawa-doctor.timer pankhawa-doctor.service\n"
    )
    f = {x.check: x for x in doctor.check_timers(lambda _c: listing, ("wind", "doctor", "backup"))}
    assert f["timer wind"].ok
    assert not f["timer doctor"].ok
    assert not f["timer backup"].ok


def test_timers_systemctl_missing() -> None:
    def boom(_c: list[str]) -> str:
        raise FileNotFoundError("systemctl")

    assert not doctor.check_timers(boom)[0].ok


def test_r2() -> None:
    assert not doctor.check_r2(None).ok
    assert doctor.check_r2(lambda: None).ok

    def fail() -> None:
        raise ConnectionError("nope")

    assert "nope" in doctor.check_r2(fail).detail


def test_stuck(tmp_path: Path) -> None:
    state = State(tmp_path / "s.db")
    assert doctor.check_stuck(state).ok
