import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from pankhawa.state import State


class Clock:
    def __init__(self) -> None:
        self.t = datetime(2026, 12, 6, 4, 0, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.t

    def advance(self, **kw: float) -> None:
        self.t += timedelta(**kw)


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def state(clock: Clock) -> State:
    return State(now=clock)


def test_start_finish(state: State, clock: Clock) -> None:
    rid = state.start_run("wind")
    assert rid == "wind-20261206T040000Z"
    assert state.get_run(rid) is not None
    assert state.get_run(rid).status == "started"  # type: ignore[union-attr]
    clock.advance(minutes=3)
    state.finish_run(rid, {"input": "ifs-20261206T00Z", "files": 12})
    run = state.get_run(rid)
    assert run is not None
    assert (run.status, run.finished) == ("ok", "2026-12-06T04:03:00Z")
    assert run.info == {"input": "ifs-20261206T00Z", "files": 12}


def test_fail_records_error(state: State) -> None:
    rid = state.start_run("sightings")
    state.fail_run(rid, "HTTP 503", {"districts_done": 10})
    run = state.get_run(rid)
    assert run is not None
    assert run.status == "failed"
    assert run.info == {"districts_done": 10, "error": "HTTP 503"}


def test_cannot_end_twice_or_unknown(state: State) -> None:
    rid = state.start_run("wind")
    state.finish_run(rid)
    with pytest.raises(ValueError):
        state.finish_run(rid)
    with pytest.raises(ValueError):
        state.fail_run("nope", "x")


def test_duplicate_run_id_rejected(state: State) -> None:
    state.start_run("wind", "wind-x")
    with pytest.raises(sqlite3.IntegrityError):
        state.start_run("wind", "wind-x")


def test_last_ok_ignores_failed(state: State, clock: Clock) -> None:
    a = state.start_run("wind")
    state.finish_run(a)
    clock.advance(minutes=30)
    b = state.start_run("wind")
    state.fail_run(b, "boom")
    assert state.last_ok("wind") is not None
    assert state.last_ok("wind").run_id == a  # type: ignore[union-attr]
    assert state.last_ok("sightings") is None


def test_idempotency_by_input(state: State, clock: Clock) -> None:
    assert state.ok_run_for_input("wind", "ifs-20261206T00Z") is None
    a = state.start_run("wind")
    state.finish_run(a, {"input": "ifs-20261206T00Z"})
    assert state.ok_run_for_input("wind", "ifs-20261206T00Z") is not None
    assert state.ok_run_for_input("wind", "ifs-20261206T12Z") is None
    assert state.ok_run_for_input("sightings", "ifs-20261206T00Z") is None
    clock.advance(minutes=1)
    b = state.start_run("wind")
    state.fail_run(b, "x", {"input": "ifs-20261206T12Z"})
    assert state.ok_run_for_input("wind", "ifs-20261206T12Z") is None  # failed runs don't count


def test_stale_started(state: State, clock: Clock) -> None:
    state.start_run("wind")
    clock.advance(hours=2)
    state.start_run("sightings")
    stale = state.stale_started(older_than_s=3600)
    assert [r.job for r in stale] == ["wind"]


def test_published_ledger(state: State) -> None:
    assert not state.is_published("v1/manifest.json", "aa")
    state.mark_published("v1/manifest.json", "aa")
    assert state.is_published("v1/manifest.json", "aa")
    assert not state.is_published("v1/manifest.json", "bb")
    state.mark_published("v1/manifest.json", "bb")  # upsert
    assert state.published_sha("v1/manifest.json") == "bb"
    state.mark_published("v1/wind/x/meta.json", "cc")
    assert state.published_paths("v1/wind/") == ["v1/wind/x/meta.json"]
    state.forget_published("v1/manifest.json")
    assert state.published_sha("v1/manifest.json") is None


def test_persists_on_disk(tmp_path: Path) -> None:
    db = tmp_path / "state.db"
    s = State(db)
    rid = s.start_run("wind")
    s.finish_run(rid)
    s.mark_published("a", "x")
    s.close()
    s2 = State(db)
    assert s2.last_ok("wind") is not None
    assert s2.is_published("a", "x")


def test_auto_run_ids_are_unique_within_one_second(state: State) -> None:
    a, b = state.start_run("wind"), state.start_run("wind")
    assert a == "wind-20261206T040000Z" and b == "wind-20261206T040000Z-2"
