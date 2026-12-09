import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from pankhawa.publish import retention as rt
from pankhawa.state import State

NOW = datetime(2026, 12, 6, 6, 0, tzinfo=UTC)


def frame(run: str, valid: str, grid: str = "r25", level: str = "p850") -> str:
    return f"v1/wind/{run}/{grid}/{level}/{valid}.png"


def test_wind_frames_expire_after_33_days() -> None:
    old = frame("gfs-20261101T00Z", "20261101T00Z")  # 35 days
    edge = frame("gfs-20261103T12Z", "20261103T12Z")  # 32.75 days
    new = frame("gfs-20261206T00Z", "20261206T00Z")
    assert rt.plan_r2([old, edge, new], NOW) == [old]


def test_meta_goes_only_when_all_its_frames_go() -> None:
    run = "gfs-20261101T00Z"
    meta = f"v1/wind/{run}/meta.json"
    both_old = [frame(run, "20261101T00Z"), frame(run, "20261101T06Z", "g1", "sfc"), meta]
    assert rt.plan_r2(both_old, NOW) == sorted(both_old)
    mixed = [frame(run, "20261101T00Z"), frame(run, "20261201T00Z"), meta]
    plan = rt.plan_r2(mixed, NOW)
    assert meta not in plan and frame(run, "20261201T00Z") not in plan


def test_orphan_old_meta_with_no_frames_is_removed() -> None:
    assert rt.plan_r2(["v1/wind/gfs-20261001T00Z/meta.json"], NOW) == [
        "v1/wind/gfs-20261001T00Z/meta.json"
    ]


def test_sightings_400_days_and_reports_90_days() -> None:
    keys = [
        "v1/sightings/2025-10-01.json",  # 431 days
        "v1/sightings/2025-11-15.json",  # 386 days: kept
        "runs/wind/wind-20260801T000000Z.json",  # 127 days
        "runs/wind/wind-20261101T000000Z.json",  # 35 days: kept
    ]
    assert rt.plan_r2(keys, NOW) == sorted([keys[0], keys[2]])


def test_unknown_and_forever_files_are_never_deleted() -> None:
    keep = [
        "v1/manifest.json",
        "v1/outlook/gfs-20230101T00Z/night1.png",
        "v1/outlook/gfs-20230101T00Z/meta.json",
        "v1/skill/2023-autumn.json",
        "v1/ref/cities.json",
        "tiles/southasia.pmtiles",
        "something/unexpected.bin",
    ]
    assert rt.plan_r2(keep, NOW) == []


def test_protected_keys_survive() -> None:
    old = frame("gfs-20261101T00Z", "20261101T00Z")
    assert rt.plan_r2([old], NOW, protected=frozenset({old})) == []


def test_plan_local(tmp_path: Path) -> None:
    for sub in ("raw", "work"):
        (tmp_path / sub).mkdir()
    old_raw = tmp_path / "raw/old.grib2"
    new_raw = tmp_path / "raw/new.grib2"
    old_work = tmp_path / "work/wind-20261120T000000Z"
    lock = tmp_path / "work/wind.lock"
    for p in (old_raw, new_raw, lock):
        p.write_text("x")
    old_work.mkdir()

    def age(p: Path, days: float) -> None:
        t = (NOW - timedelta(days=days)).timestamp()
        os.utime(p, (t, t))

    age(old_raw, 4)
    age(new_raw, 1)
    age(old_work, 16)
    age(lock, 100)
    assert rt.plan_local(tmp_path, NOW) == [old_raw, old_work]
    assert rt.delete_local(rt.plan_local(tmp_path, NOW)) == 2
    assert not old_raw.exists() and not old_work.exists() and new_raw.exists() and lock.exists()


class FakeS3:
    def __init__(self, keys: list[str]) -> None:
        self.keys = keys
        self.deleted: list[str] = []

    def get_paginator(self, name: str) -> "FakeS3":
        return self

    def paginate(self, **kw: Any) -> list[dict[str, Any]]:
        half = len(self.keys) // 2
        return [
            {"Contents": [{"Key": k} for k in self.keys[:half]]},
            {"Contents": [{"Key": k} for k in self.keys[half:]]},
            {},
        ]

    def delete_objects(self, **kw: Any) -> None:
        self.deleted += [o["Key"] for o in kw["Delete"]["Objects"]]


def test_list_and_delete_r2_and_ledger() -> None:
    old = frame("gfs-20261101T00Z", "20261101T00Z")
    new = frame("gfs-20261206T00Z", "20261206T00Z")
    s3, state = FakeS3([old, new]), State()
    state.mark_published(old, "aa")
    keys = rt.list_r2_keys(s3, "bkt")
    assert sorted(keys) == sorted([old, new])
    assert rt.delete_r2(s3, "bkt", rt.plan_r2(keys, NOW), state) == 1
    assert s3.deleted == [old]
    assert state.published_sha(old) is None


def test_suffixed_report_ids_expire_too() -> None:
    k = "runs/wind/wind-20260801T000000Z-2.json"
    assert rt.plan_r2([k], NOW) == [k]


def test_outlook_reasons_go_after_7_days_but_nights_stay() -> None:
    now = datetime(2026, 12, 20, tzinfo=UTC)
    old, new = "ifs-20261210T00Z", "ifs-20261218T00Z"
    keys = [
        f"v1/outlook/{old}/reasons/15_70.json",
        f"v1/outlook/{old}/night1.png",
        f"v1/outlook/{old}/meta.json",
        f"v1/outlook/{new}/reasons/15_70.json",
    ]
    assert rt.plan_r2(keys, now) == [f"v1/outlook/{old}/reasons/15_70.json"]
    assert rt.plan_r2(keys, now, frozenset(keys)) == []
