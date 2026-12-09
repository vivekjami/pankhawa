"""Retention (ARCHITECTURE §7.5, P1-PIPE-06).

| Data                        | Where | Kept for                   |
| Wind frames (+ run meta)    | R2    | 33 days                    |
| Sightings files             | R2    | 400 days                   |
| Outlook reasons tiles       | R2    | 7 days (nights + meta kept) |
| Run reports                 | R2    | 90 days                    |
| Raw GRIB2 etc.              | VM    | 3 days (``raw/``)          |
| Work dirs of failed runs    | VM    | 7 days (``work/``)         |
| Everything else             | R2    | forever (never touched)    |

Anything the rules do not recognise is KEPT. ``plan_*`` functions only decide; deleting is
done by ``delete_r2`` / ``delete_local`` so a dry run lists exactly what would go.
"""

from __future__ import annotations

import re
import shutil
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from pankhawa.state import State

WIND_DAYS = 33
SIGHTINGS_DAYS = 400
REPORT_DAYS = 90
OUTLOOK_REASONS_DAYS = 7  # the tap-for-why tiles; 98 % of an outlook run's bytes
RAW_DAYS = 3
WORK_DAYS = 7

_WIND_FRAME = re.compile(r"^v1/wind/(?P<run>[^/]+)/(?:r25|g1)/[^/]+/(?P<valid>\d{8}T\d{2}Z)\.png$")
_WIND_META = re.compile(r"^v1/wind/(?P<run>[^/]+)/meta\.json$")
_SIGHTINGS = re.compile(r"^v1/sightings/(?P<date>\d{4}-\d{2}-\d{2})\.json$")
_OUTLOOK_REASONS = re.compile(
    r"^v1/outlook/(?P<run>[a-z]+-(?P<base>\d{8}T\d{2}Z))/reasons/[^/]+\.json$"
)
_REPORT = re.compile(r"^runs/[^/]+/[a-z0-9-]+-(?P<ts>\d{8}T\d{6}Z)(?:-\d+)?\.json$")


def plan_r2(
    keys: Iterable[str], now: datetime, protected: frozenset[str] = frozenset()
) -> list[str]:
    """Keys to delete from R2, sorted."""
    keys = list(keys)
    wind_cut = now - timedelta(days=WIND_DAYS)
    sight_cut = (now - timedelta(days=SIGHTINGS_DAYS)).date()
    report_cut = now - timedelta(days=REPORT_DAYS)
    reasons_cut = now - timedelta(days=OUTLOOK_REASONS_DAYS)

    doomed: set[str] = set()
    frames_by_run: dict[str, list[str]] = {}
    metas: dict[str, str] = {}
    for key in keys:
        if m := _WIND_FRAME.match(key):
            frames_by_run.setdefault(m["run"], []).append(key)
            valid = datetime.strptime(m["valid"], "%Y%m%dT%HZ").replace(tzinfo=UTC)
            if valid < wind_cut:
                doomed.add(key)
        elif m := _WIND_META.match(key):
            metas[m["run"]] = key
        elif m := _SIGHTINGS.match(key):
            if datetime.strptime(m["date"], "%Y-%m-%d").date() < sight_cut:
                doomed.add(key)
        elif m := _OUTLOOK_REASONS.match(key):
            base = datetime.strptime(m["base"], "%Y%m%dT%HZ").replace(tzinfo=UTC)
            if base < reasons_cut:
                doomed.add(key)
        elif m := _REPORT.match(key):
            ts = datetime.strptime(m["ts"], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
            if ts < report_cut:
                doomed.add(key)

    # A run's meta.json goes only when every frame of that run is going (or already gone).
    for run, meta_key in metas.items():
        frames = frames_by_run.get(run, [])
        if all(f in doomed for f in frames):
            doomed.add(meta_key)

    return sorted(doomed - protected)


def plan_local(base_dir: Path, now: datetime) -> list[Path]:
    """Files and directories on the VM to delete, sorted."""
    out: list[Path] = []
    for sub, days in (("raw", RAW_DAYS), ("work", WORK_DAYS)):
        root = base_dir / sub
        if not root.is_dir():
            continue
        cutoff = (now - timedelta(days=days)).timestamp()
        for entry in sorted(root.iterdir()):
            if entry.name.endswith(".lock"):
                continue
            if entry.stat().st_mtime < cutoff:
                out.append(entry)
    return out


def list_r2_keys(client: Any, bucket: str, prefix: str = "") -> list[str]:
    keys: list[str] = []
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        keys += [o["Key"] for o in page.get("Contents", [])]
    return keys


def delete_r2(client: Any, bucket: str, keys: list[str], state: State | None = None) -> int:
    for i in range(0, len(keys), 1000):
        batch = keys[i : i + 1000]
        client.delete_objects(
            Bucket=bucket, Delete={"Objects": [{"Key": k} for k in batch], "Quiet": True}
        )
        if state is not None:
            for k in batch:
                state.forget_published(k)
    return len(keys)


def delete_local(paths: list[Path]) -> int:
    for p in paths:
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
        else:
            p.unlink(missing_ok=True)
    return len(paths)
