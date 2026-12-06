from datetime import UTC, datetime
from pathlib import Path

import pytest

from pankhawa.ingest import gfs

RUN = gfs.Run(datetime(2026, 12, 6, 0, tzinfo=UTC))

IDX = """\
1:0:d=2026120600:PRMSL:mean sea level:anl:
2:1000:d=2026120600:CAPE:surface:anl:
3:2000:d=2026120600:UGRD:700 mb:anl:
4:3000:d=2026120600:VGRD:700 mb:anl:
5:4000:d=2026120600:TMP:700 mb:anl:
6:5000:d=2026120600:UGRD:850 mb:anl:
7:6000:d=2026120600:VGRD:850 mb:anl:
8:7000:d=2026120600:UGRD:10 m above ground:anl:
9:8000:d=2026120600:VGRD:10 m above ground:anl:
10:9000:d=2026120600:TMP:2 m above ground:anl:
11:9500:d=2026120600:SOILW:0-0.1 m below ground:anl:
"""


class FakeHttp:
    def __init__(self, idx: str = IDX, ready: bool = True) -> None:
        self.idx, self.ready = idx, ready
        self.calls: list[tuple[str, tuple[int, int | None] | None]] = []

    def exists(self, url: str) -> bool:
        return self.ready

    def get(self, url: str, byte_range: tuple[int, int | None] | None = None) -> bytes:
        self.calls.append((url, byte_range))
        if url.endswith(".idx"):
            return self.idx.encode()
        assert byte_range is not None
        start, end = byte_range
        return b"X" * ((end if end is not None else 9999) - start + 1)


def test_urls_and_ids() -> None:
    assert RUN.run_id == "gfs-20261206T00Z"
    assert RUN.url(6) == (
        "https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.20261206/00/atmos/gfs.t00z.pgrb2.0p25.f006"
    )
    assert RUN.url(6, "idx").endswith("f006.idx")
    assert gfs.Run.from_run_id("gfs-20261206T00Z") == RUN
    assert RUN.steps[-1] == 72 and gfs.Run(datetime(2026, 12, 6, 6, tzinfo=UTC)).steps[-1] == 24


def test_parse_and_select_merges_adjacent_and_uses_eof_for_last() -> None:
    ranges = gfs.select(gfs.parse_idx(IDX))
    # PRMSL | UGRD+VGRD 700 mb | UGRD+VGRD 850 mb + 10 m + TMP 2 m (all touching)
    assert ranges == [(0, 999), (2000, 3999), (5000, 9499)]


def test_missing_required_field_raises() -> None:
    bad = IDX.replace("VGRD:850 mb", "VGRD:900 mb")
    with pytest.raises(ValueError, match="850 mb"):
        gfs.select(gfs.parse_idx(bad))


def test_last_message_gets_open_ended_range() -> None:
    idx = "1:0:d=x:UGRD:10 m above ground:anl:\n" + "".join(
        f"{i}:{i * 10}:d=x:{v}:{lv}:anl:\n"
        for i, (v, lv) in enumerate(
            [
                ("VGRD", "10 m above ground"),
                ("UGRD", "850 mb"),
                ("VGRD", "850 mb"),
                ("UGRD", "700 mb"),
                ("VGRD", "700 mb"),
            ],
            start=1,
        )
    )
    assert gfs.select(gfs.parse_idx(idx)) == [(0, None)]


def test_candidates_respect_delay() -> None:
    now = datetime(2026, 12, 6, 3, 0, tzinfo=UTC)  # 00z is only 3 h old
    assert gfs.candidate_runs(now, 2)[0].run_id == "gfs-20261205T18Z"


def test_fetch_resumable_and_idempotent(tmp_path: Path) -> None:
    http = FakeHttp()
    paths = gfs.fetch(RUN, tmp_path, http)
    assert len(paths) == 25 and paths[0].name == "step000.grib2"
    assert paths[0].stat().st_size == 1000 + 2000 + 4500
    again = FakeHttp()
    gfs.fetch(RUN, tmp_path, again)
    assert again.calls == []


def test_not_ready_and_dry_run(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError):
        gfs.fetch(RUN, tmp_path, FakeHttp(ready=False))
    http = FakeHttp()
    assert gfs.fetch(RUN, tmp_path, http, dry_run=True) == []
    assert http.calls == []
