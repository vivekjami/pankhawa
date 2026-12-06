import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from pankhawa.ingest import ecmwf
from pankhawa.ingest.http import NotFound, UrllibHttp

RUN = ecmwf.Run(datetime(2026, 12, 5, 12, tzinfo=UTC))


@pytest.fixture(autouse=True)
def fresh_default_mirrors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ecmwf, "DEFAULT_MIRRORS", ecmwf.Mirrors())


def index_text(step: int, drop: str | None = None) -> str:
    rows = []
    off = 0
    entries: list[tuple[str, str, str | None]] = [
        ("sfc", p, None) for p in ("10u", "10v", "2t", "msl", "tcc", "tp", "z", "tcrw")
    ]
    entries += [("pl", p, lv) for p in ("u", "v", "t", "z") for lv in ("925", "850", "700", "500")]
    for levtype, param, lv in entries:
        if param == drop:
            continue
        row = {
            "type": "fc",
            "stream": "oper",
            "step": str(step),
            "levtype": levtype,
            "param": param,
            "_offset": off,
            "_length": 10,
        }
        if lv:
            row["levelist"] = lv
        rows.append(json.dumps(row))
        off += 10
    return "\n".join(rows) + "\n"


class FakeHttp:
    def __init__(self, ready: set[str] | None = None, drop: str | None = None) -> None:
        self.ready = ready  # None: everything exists
        self.drop = drop
        self.calls: list[tuple[str, tuple[int, int | None] | None]] = []

    def exists(self, url: str) -> bool:
        return self.ready is None or url in self.ready

    def get(self, url: str, byte_range: tuple[int, int | None] | None = None) -> bytes:
        self.calls.append((url, byte_range))
        if url.endswith(".index"):
            step = int(url.split("-")[-3].removesuffix("h"))
            return index_text(step, self.drop).encode()
        assert byte_range is not None and byte_range[1] is not None
        return b"G" * (byte_range[1] - byte_range[0] + 1)


def test_urls_and_ids() -> None:
    assert RUN.run_id == "ifs-20261205T12Z"
    assert RUN.url(72) == (
        "https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com/20261205/12z/ifs/0p25/oper/"
        "20261205120000-72h-oper-fc.grib2"
    )
    assert RUN.url(3, "index").endswith("-3h-oper-fc.index")
    assert ecmwf.Run.from_run_id("ifs-20261205T12Z") == RUN


def test_steps_by_cycle() -> None:
    assert ecmwf.steps_for(0)[-1] == 72 and ecmwf.steps_for(12)[0] == 0
    assert ecmwf.steps_for(6) == list(range(0, 25, 3)) == ecmwf.steps_for(18)


def test_candidates_respect_minimum_delay() -> None:
    now = datetime(2026, 12, 6, 6, 30, tzinfo=UTC)
    ids = [r.run_id for r in ecmwf.candidate_runs(now, 3)]
    # 06z is only 30 min old; 00z is 6.5 h old
    assert ids == ["ifs-20261206T00Z", "ifs-20261205T18Z", "ifs-20261205T12Z"]


def test_latest_ready_run_skips_runs_whose_last_step_is_missing() -> None:
    now = datetime(2026, 12, 6, 8, 0, tzinfo=UTC)
    newest = ecmwf.Run(datetime(2026, 12, 6, 0, tzinfo=UTC))
    older = ecmwf.Run(datetime(2026, 12, 5, 18, tzinfo=UTC))
    http = FakeHttp({older.url(older.steps[-1], "index")})
    assert ecmwf.latest_ready_run(now, http) == older
    http = FakeHttp({newest.url(72, "index"), older.url(24, "index")})
    assert ecmwf.latest_ready_run(now, http) == newest
    assert ecmwf.latest_ready_run(now, FakeHttp(set())) is None


def test_fetch_downloads_only_wanted_fields_by_range(tmp_path: Path) -> None:
    http = FakeHttp()
    paths = ecmwf.fetch(RUN, tmp_path, http)
    assert len(paths) == len(RUN.steps) == 25
    f = paths[0]
    assert f == tmp_path / "ifs-20261205T12Z" / "step000.grib2"
    assert f.stat().st_size == 15 * 10  # 6 sfc + 9 pl messages, 10 bytes each
    # wanted messages sit in 4 contiguous blocks (sfc, u, v, t) between unwanted z/tcrw/500 hPa
    gets = [c for c in http.calls if c[1] is not None and "-0h-" in c[0]]
    assert sorted(c[1] for c in gets if c[1]) == [(0, 59), (80, 109), (120, 149), (160, 189)]


def test_merge_ranges_joins_only_adjacent_messages() -> None:
    e = [
        {"_offset": 100, "_length": 50},
        {"_offset": 0, "_length": 100},
        {"_offset": 200, "_length": 10},
        {"_offset": 210, "_length": 10},
    ]
    assert ecmwf.merge_ranges(e) == [(0, 149), (200, 219)]


def test_parallel_download_keeps_offset_order(tmp_path: Path) -> None:
    class Tagged(FakeHttp):
        def get(self, url: str, byte_range: tuple[int, int | None] | None = None) -> bytes:
            if byte_range is None:
                return super().get(url, byte_range)
            self.calls.append((url, byte_range))
            return byte_range[0].to_bytes(8, "big") * 1  # identifies the range

    # index with gaps so ranges stay separate: offsets 0, 20, 40, ...
    class Gappy(Tagged):
        def get(self, url: str, byte_range: tuple[int, int | None] | None = None) -> bytes:
            if url.endswith(".index"):
                text = index_text(0)
                rows = [json.loads(line) for line in text.splitlines()]
                for i, r in enumerate(rows):
                    r["_offset"] = i * 20
                return "\n".join(json.dumps(r) for r in rows).encode()
            return super().get(url, byte_range)

    out = ecmwf.fetch_step(RUN, 0, tmp_path / "s.grib2", Gappy())
    data = out.read_bytes()
    offsets = [int.from_bytes(data[i : i + 8], "big") for i in range(0, len(data), 8)]
    assert offsets == sorted(offsets) and len(offsets) == 15


def test_fetch_is_idempotent(tmp_path: Path) -> None:
    ecmwf.fetch(RUN, tmp_path, FakeHttp())
    again = FakeHttp()
    ecmwf.fetch(RUN, tmp_path, again)
    assert [c for c in again.calls if not c[0].endswith(".index")] == []
    assert again.calls == []  # not even an index request


class OneMirrorDown(FakeHttp):
    """Requests to the aws mirror always fail; google works."""

    def get(self, url: str, byte_range: tuple[int, int | None] | None = None) -> bytes:
        if "amazonaws" in url:
            raise ConnectionError("503 SlowDown")
        return super().get(url, byte_range)

    def exists(self, url: str) -> bool:
        if "amazonaws" in url:
            raise ConnectionError("503 SlowDown")
        return True


def test_fails_over_to_second_mirror_and_demotes_the_bad_one(tmp_path: Path) -> None:
    mirrors = ecmwf.Mirrors()
    http = OneMirrorDown()
    paths = ecmwf.fetch(RUN, tmp_path, http, mirrors=mirrors)
    assert len(paths) == 25
    assert "googleapis" in mirrors.urls[0] and "amazonaws" in mirrors.urls[-1]
    # after demotion later steps never touch aws again
    aws_calls = [c for c in http.calls if "amazonaws" in c[0]]
    assert aws_calls == []  # get() raised before recording; exists() was used for readiness


def test_all_mirrors_down_is_an_error(tmp_path: Path) -> None:
    class AllDown(FakeHttp):
        def get(self, url: str, byte_range: tuple[int, int | None] | None = None) -> bytes:
            raise ConnectionError("down")

    with pytest.raises(ConnectionError, match="all mirrors failed"):
        ecmwf.fetch_step(RUN, 0, tmp_path / "s.grib2", AllDown())
    assert not list(tmp_path.glob("*.part"))


def test_urls_differ_per_mirror() -> None:
    g = RUN.url(3, "index", ecmwf.MIRRORS["google"])
    assert g.startswith("https://storage.googleapis.com/ecmwf-open-data/20261205/12z/ifs/")


def test_resume_after_partial_failure(tmp_path: Path) -> None:
    class Flaky(FakeHttp):
        def get(self, url: str, byte_range: tuple[int, int | None] | None = None) -> bytes:
            if "-12h-" in url:
                raise ConnectionError("boom")
            return super().get(url, byte_range)

    with pytest.raises(ConnectionError):
        ecmwf.fetch(RUN, tmp_path, Flaky())  # both mirrors fail at step 12
    done = sorted(p.name for p in (tmp_path / RUN.run_id).glob("*.grib2"))
    assert done == ["step000.grib2", "step003.grib2", "step006.grib2", "step009.grib2"]
    ecmwf.fetch(RUN, tmp_path, FakeHttp())
    assert len(list((tmp_path / RUN.run_id).glob("*.grib2"))) == 25


def test_missing_field_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="14 of 15"):
        ecmwf.fetch(RUN, tmp_path, FakeHttp(drop="tcc"))


def test_not_ready_run_raises(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError):
        ecmwf.fetch(RUN, tmp_path, FakeHttp(set()))


def test_dry_run_downloads_nothing(tmp_path: Path) -> None:
    http = FakeHttp()
    assert ecmwf.fetch(RUN, tmp_path, http, dry_run=True) == []
    assert http.calls == []


def test_urllib_http_retries_then_gives_up(monkeypatch: pytest.MonkeyPatch) -> None:
    import urllib.error

    sleeps: list[float] = []
    calls = {"n": 0}

    def fake_urlopen(*a: object, **k: object) -> None:
        calls["n"] += 1
        raise urllib.error.HTTPError("u", 503, "SlowDown", {}, None)  # type: ignore[arg-type]

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    h = UrllibHttp(retries=3, base_delay=1, max_delay=3, sleep=sleeps.append)
    with pytest.raises(ConnectionError):
        h.get("http://x/y")
    assert calls["n"] == 4 and len(sleeps) == 3
    assert all(
        c <= s <= c * 1.25 for s, c in zip(sleeps, (1, 2, 3), strict=True)
    )  # capped, jittered


def test_urllib_http_404_is_not_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    import urllib.error

    calls = {"n": 0}

    def fake_urlopen(*a: object, **k: object) -> None:
        calls["n"] += 1
        raise urllib.error.HTTPError("u", 404, "nope", {}, None)  # type: ignore[arg-type]

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    h = UrllibHttp(sleep=lambda s: None)
    assert h.exists("http://x/y") is False
    assert calls["n"] == 1
    with pytest.raises(NotFound):
        h.get("http://x/y")
