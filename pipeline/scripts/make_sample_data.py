"""Build data/sample/v1 (P1-CONTRACT-04).

Wind is REAL: NOAA GFS 0.25 degree analyses (past, "best available" timeline) plus forecast
steps from the latest cycle, fetched by byte range from the public AWS bucket.
The outlook and sightings files are SYNTHETIC and only exist to exercise the web app.

    uv run python scripts/make_sample_data.py --out ../data/sample --cache <dir>
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

import eccodes
import numpy as np
from PIL import Image

from pankhawa.grids import O25
from pankhawa.process import wind

BASE = "https://noaa-gfs-bdp-pds.s3.amazonaws.com"
LEVELS = {"sfc": "10 m above ground", "p850": "850 mb", "p700": "700 mb"}
FIRST_CYCLE = datetime(2026, 12, 3, 0, tzinfo=UTC)
LAST_CYCLE = datetime(2026, 12, 6, 0, tzinfo=UTC)
FORECAST_STEPS = (6, 12, 18, 24)
MODEL = "NOAA GFS 0.25 deg (open data)"


def stamp(t: datetime) -> str:
    return t.strftime("%Y%m%dT%HZ")


def http(url: str, rng: str | None = None) -> bytes:
    req = urllib.request.Request(url, headers={"Range": rng} if rng else {})
    with urllib.request.urlopen(req, timeout=60) as r:
        return bytes(r.read())


def fetch_fields(
    cycle: datetime, step: int, cache: Path
) -> dict[str, tuple[wind.Array, wind.Array]]:
    """{level: (u, v)} global 721 x 1440 arrays for one GFS cycle and step."""
    name = f"gfs.{cycle:%Y%m%d}/{cycle:%H}/atmos/gfs.t{cycle:%H}z.pgrb2.0p25.f{step:03d}"
    idx = http(f"{BASE}/{name}.idx").decode().splitlines()
    offsets = [int(line.split(":")[1]) for line in idx]
    out: dict[str, tuple[wind.Array, wind.Array]] = {}
    for level, label in LEVELS.items():
        comps: list[wind.Array] = []
        for var in ("UGRD", "VGRD"):
            key = f"{var}:{label}:"
            i = next(
                n
                for n, line in enumerate(idx)
                if f":{key}" in line + ":" and f":{var}:" in line and line.split(":")[4] == label
            )
            end = f"{offsets[i + 1] - 1}" if i + 1 < len(offsets) else ""
            f = cache / f"{cycle:%Y%m%d%H}_f{step:03d}_{var}_{level}.grib2"
            if not f.exists():
                f.write_bytes(http(f"{BASE}/{name}", f"bytes={offsets[i]}-{end}"))
            comps.append(read_grib(f.read_bytes()))
        out[level] = (comps[0], comps[1])
    return out


def read_grib(data: bytes) -> wind.Array:
    h = eccodes.codes_new_from_message(data)
    try:
        ni, nj = eccodes.codes_get(h, "Ni"), eccodes.codes_get(h, "Nj")
        if (nj, ni) != (wind.GLOBAL_ROWS, wind.GLOBAL_COLS):
            raise ValueError(f"unexpected grid {nj}x{ni}")
        if eccodes.codes_get(h, "latitudeOfFirstGridPointInDegrees") != 90:
            raise ValueError("expected north-first scan")
        if eccodes.codes_get(h, "longitudeOfFirstGridPointInDegrees") != 0:
            raise ValueError("expected lon 0 first")
        return np.asarray(eccodes.codes_get_values(h), dtype=np.float32).reshape(nj, ni)
    finally:
        eccodes.codes_release(h)


def write_wind(out: Path, cache: Path) -> dict[str, object]:
    # (valid time, run time, step)
    frames: list[tuple[datetime, datetime, int]] = []
    t = FIRST_CYCLE
    while t <= LAST_CYCLE:
        frames.append((t, t, 0))
        t += timedelta(hours=6)
    frames += [(LAST_CYCLE + timedelta(hours=s), LAST_CYCLE, s) for s in FORECAST_STEPS]

    metas: dict[str, dict[str, object]] = {}
    for valid, run, step in frames:
        run_id = f"gfs-{stamp(run)}"
        fields = fetch_fields(run, step, cache)
        meta = metas.setdefault(
            run_id,
            {
                "run": run_id,
                "model": MODEL,
                "grids": {
                    "r25": {
                        "west": 40,
                        "south": 0,
                        "east": 110,
                        "north": 55,
                        "width": 281,
                        "height": 221,
                    },
                    "g1": {
                        "west": -180,
                        "south": -90,
                        "east": 179,
                        "north": 90,
                        "width": 360,
                        "height": 181,
                    },
                },
                "frames": {},
            },
        )
        frame_meta: dict[str, object] = {}
        for level, (u, v) in fields.items():
            # one value range per level and frame, shared by R25 and G1 (as meta.json has one)
            u25, v25 = wind.cut_r25(u), wind.cut_r25(v)
            u1, v1 = wind.to_g1(u), wind.to_g1(v)
            rng = wind.value_range(
                np.concatenate([u25.ravel(), u1.ravel()]), np.concatenate([v25.ravel(), v1.ravel()])
            )
            for grid, (uu, vv) in {"r25": (u25, v25), "g1": (u1, v1)}.items():
                png, _ = wind.encode(uu, vv, rng)
                p = out / "wind" / run_id / grid / level / f"{stamp(valid)}.png"
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(png)
            frame_meta[level] = rng.as_meta()
        frames_meta = meta["frames"]
        assert isinstance(frames_meta, dict)
        frames_meta[stamp(valid)] = frame_meta
        print("wind", run_id, stamp(valid), file=sys.stderr)
    for run_id, meta in metas.items():
        (out / "wind" / run_id / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    return {
        "levels": list(LEVELS),
        "latestRun": f"gfs-{stamp(LAST_CYCLE)}",
        "frames": [{"valid": stamp(v), "run": f"gfs-{stamp(r)}", "step": s} for v, r, s in frames],
    }


def write_outlook(out: Path, run_id: str) -> None:
    """SYNTHETIC outlook for the O25 grid: smooth fields plus an ocean mask."""
    h, w = O25.n_rows, O25.n_cols
    lat = O25.north - np.arange(h)[:, None] * O25.step
    lon = O25.west + np.arange(w)[None, :] * O25.step
    ocean = ((lat < 23.5) & (lon < 68)) | (
        (lat < 20) & (lon > 80) & (lon < 86) & (lat < 8 + (lon - 80) * 3)
    )
    ocean |= (lat < 9) & (lon > 76) & (lon < 80)
    ocean |= lat < 8
    out_dir = out / "outlook" / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    nights = []
    for n in (1, 2, 3):
        blob = np.exp(-(((lat - 21 + 1.5 * n) / 6) ** 2 + ((lon - 76 - 2 * n) / 9) ** 2))
        index = 1.6 * blob + 0.5 * np.sin(lat / 3 + n) * np.cos(lon / 4) - 0.6
        index = np.clip(index, -2, 2)
        land = ~ocean
        p20, p70, p90 = np.percentile(index[land], [20, 70, 90])
        klass = np.digitize(index, [p20, p70, p90]).astype(np.uint8)
        conf = np.clip(
            (0.85 - 0.15 * (n - 1)) * (0.5 + 0.5 * np.cos(lon / 9) * np.cos(lat / 7)), 0, 1
        )
        rgba = np.zeros((h, w, 4), dtype=np.uint8)
        rgba[..., 0] = np.where(land, np.rint((index + 2) / 4 * 250), 255)
        rgba[..., 1] = np.where(land, np.rint(conf * 250), 0)
        rgba[..., 2] = np.where(land, klass, 0)
        rgba[..., 3] = np.where(land, 255, 0)
        Image.fromarray(rgba, "RGBA").save(out_dir / f"night{n}.png", optimize=True)
        nights.append({"n": n, "night": f"2026-12-{5 + n:02d}", "file": f"night{n}.png"})
    meta = {
        "run": run_id,
        "modelVersion": "outlook-v0.0.0",
        "generatedAt": "2026-12-06T04:40:00Z",
        "grid": {
            "name": "O25",
            "west": 55,
            "south": 5,
            "east": 100,
            "north": 45,
            "width": w,
            "height": h,
        },
        "nights": nights,
        "encoding": {
            "intensityRange": [-2, 2],
            "noData": 255,
            "ratings": ["Low", "Normal", "Good", "Big"],
        },
    }
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    tile = {
        "run": run_id,
        "tile": [15, 70],
        "cells": {
            "+19.50+073.75": {
                "n1": {
                    "r": ["tail_p850_strong", "clear_sky", "after_front"],
                    "s": [0.42, 0.18, 0.11],
                    "c": "medium",
                },
                "n2": {"r": ["headwind_p850", "rain_night"], "s": [-0.36, -0.2], "c": "low"},
                "n3": {"r": ["tail_p850_moderate"], "s": [0.15], "c": "low"},
            },
            "+17.00+073.00": {
                "n1": {"r": ["backlog", "tail_p850_moderate"], "s": [0.3, 0.12], "c": "high"},
            },
        },
    }
    (out_dir / "reasons").mkdir(exist_ok=True)
    (out_dir / "reasons" / "15_70.json").write_text(json.dumps(tile, indent=1) + "\n")


def write_misc(out: Path) -> None:
    """SYNTHETIC sightings (0.5 degree cells, no sensitive species) and empty indexes."""
    cells = [
        ("+27.00+077.50", 31, ["bahgoo", "demcra1", "rossta2"]),
        ("+19.50+085.50", 44, ["ruff", "comsan", "gargan"]),
        ("+23.50+069.50", 52, ["demcra1", "grefla3", "norpin"]),
        ("+22.50+072.00", 38, ["gargan", "norpin", "ruff"]),
        ("+19.50+073.50", 14, ["bahgoo", "demcra1", "rossta2"]),
        ("+26.00+093.50", 9, ["amufal1"]),
        ("+13.00+080.00", 17, ["comsan", "ruff"]),
        ("+11.00+079.50", 22, ["grefla3", "comsan", "ruff"]),
    ]
    s = {
        "date": "2026-12-05",
        "windowDays": 7,
        "grid": "S05",
        "cells": [{"id": i, "species": n, "top": t} for i, n, t in cells],
    }
    (out / "sightings").mkdir(parents=True, exist_ok=True)
    (out / "sightings" / "2026-12-05.json").write_text(json.dumps(s, indent=1) + "\n")
    (out / "tracks").mkdir(exist_ok=True)
    (out / "tracks" / "index.json").write_text('{"tracks": []}\n')
    (out / "skill").mkdir(exist_ok=True)
    (out / "skill" / "index.json").write_text('{"seasons": []}\n')


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True, help="data/sample")
    ap.add_argument("--cache", type=Path, required=True)
    a = ap.parse_args()
    a.cache.mkdir(parents=True, exist_ok=True)
    v1 = a.out / "v1"
    if v1.exists():
        shutil.rmtree(v1)
    wind_manifest = write_wind(v1, a.cache)
    run_id = f"gfs-{stamp(LAST_CYCLE)}"
    write_outlook(v1, run_id)
    write_misc(v1)
    manifest = {
        "schema": 1,
        "generatedAt": "2026-12-06T04:45:00Z",
        "attribution": [
            "NOAA GFS (open data)",
            "eBird, Cornell Lab of Ornithology (sample sightings are synthetic)",
            "© OpenStreetMap contributors",
        ],
        "wind": wind_manifest,
        "outlook": {
            "status": "beta",
            "latestRun": run_id,
            "modelVersion": "outlook-v0.0.0",
            "nights": ["2026-12-06", "2026-12-07", "2026-12-08"],
        },
        "sightings": {"latest": "2026-12-05", "days": ["2026-12-05"]},
        "stale": False,
    }
    (v1 / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")


if __name__ == "__main__":
    main()
