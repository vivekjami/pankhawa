"""Build data/reference/cities.json from the GeoNames IN.txt dump (P1-SKY-01).

    uv run python scripts/make_cities.py /path/to/IN.txt ../data/reference/cities.json

Source: GeoNames (CC BY 4.0), https://download.geonames.org/export/dump/IN.zip
Keeps the most populous places plus a short list of well-known birding sites, with a Hindi name
when GeoNames has a Devanagari alternate name.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

N_CITIES = 450
# (search name, feature codes accepted). Looked up by exact GeoNames name or alternate name.
HOTSPOTS = [
    "Chilika Lake",
    "Kutch",
    "Pulicat Lake",
    "Point Calimere",
    "Kaziranga",
    "Thattekad",
    "Ranthambhore",
    "Kolleru Lake",
    "Ladakh",
    "Spiti",
    "Pangong Tso",
    "Wular Lake",
]
# GeoNames' Hindi alternates are sometimes old names (Bombay, Calcutta); fix the big ones.
HINDI_OVERRIDE = {
    "Mumbai": "मुंबई",
    "Delhi": "दिल्ली",
    "Kolkata": "कोलकाता",
    "Bengaluru": "बेंगलुरु",
    "Ahmedabad": "अहमदाबाद",
    "Thiruvananthapuram": "तिरुवनंतपुरम",
}
# Well-known sites GeoNames lacks or names ambiguously: (name, lat, lon). Approximate centres.
MANUAL_HOTSPOTS = [
    ("Keoladeo National Park", 27.16, 77.52),
    ("Sultanpur National Park", 28.46, 76.89),
    ("Bhitarkanika", 20.72, 86.87),
    ("Harike Wetland", 31.17, 74.97),
    ("Nal Sarovar", 22.79, 72.04),
    ("Vedanthangal", 12.54, 79.85),
    ("Mangalajodi", 19.77, 85.28),
    ("Loktak Lake", 24.52, 93.80),
    ("Jim Corbett National Park", 29.53, 78.77),
    ("Sundarbans", 21.95, 89.18),
    ("Little Rann of Kutch", 23.35, 71.30),
]
DEVANAGARI = re.compile(r"[ऀ-ॿ]")


def hindi(alternates: str) -> str | None:
    names = [a for a in alternates.split(",") if DEVANAGARI.search(a) and " " not in a.strip()]
    return min(names, key=len) if names else None


def entry(r: list[str], kind: str) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": int(r[0]),
        "name": r[1],
        "lat": round(float(r[4]), 3),
        "lon": round(float(r[5]), 3),
        "kind": kind,
    }
    hi = hindi(r[3])
    if hi:
        out["hi"] = hi
    return out


def build(rows: list[list[str]]) -> list[dict[str, Any]]:
    cities = sorted(
        (r for r in rows if r[6] == "P" and int(r[14] or 0) > 0), key=lambda r: -int(r[14])
    )
    chosen: dict[str, dict[str, Any]] = {}
    seen_names: set[str] = set()
    for r in cities:
        if r[1] in seen_names:
            continue
        seen_names.add(r[1])
        chosen[r[0]] = entry(r, "city")
        if len(chosen) >= N_CITIES:
            break
    for q in HOTSPOTS:
        ql = q.lower()
        hits = [
            r
            for r in rows
            if r[1].lower() == ql or ql in (a.strip().lower() for a in r[3].split(","))
        ]
        # prefer a natural feature or protected area, then the most populous match
        hits.sort(key=lambda r: (r[6] not in "HLTV", -int(r[14] or 0)))
        if hits:
            e = entry(hits[0], "hotspot")
            if hits[0][0] in chosen:
                chosen[hits[0][0]]["kind"] = "hotspot"
            else:
                chosen[hits[0][0]] = e
        else:
            print(f"not found: {q}", file=sys.stderr)
    for e in chosen.values():
        if e["name"] in HINDI_OVERRIDE:
            e["hi"] = HINDI_OVERRIDE[e["name"]]
    for i, (name, lat, lon) in enumerate(MANUAL_HOTSPOTS):
        chosen[f"manual{i}"] = {
            "id": -(i + 1),
            "name": name,
            "lat": lat,
            "lon": lon,
            "kind": "hotspot",
        }
    return sorted(chosen.values(), key=lambda e: e["name"])


def main() -> None:
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    rows = [ln.rstrip("\n").split("\t") for ln in src.open(encoding="utf-8")]
    out = build(rows)
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(f"{len(out)} places, {sum('hi' in e for e in out)} with Hindi names -> {dst}")


if __name__ == "__main__":
    main()
