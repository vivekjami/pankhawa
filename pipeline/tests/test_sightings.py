import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from pankhawa.ingest.ebird import EBird
from pankhawa.process.sightings import Migrant, build_sightings, load_migrants, usable
from pankhawa.sightings_job import load_regions

SCHEMA = json.loads((Path(__file__).parents[1] / "schemas" / "sightings.schema.json").read_text())

MIGRANTS = {
    "aaa": Migrant("aaa", "A", False),
    "bbb": Migrant("bbb", "B", False),
    "ccc": Migrant("ccc", "C", False),
    "ddd": Migrant("ddd", "D", False),
    "sec": Migrant("sec", "Secret", True),
}


def ob(code: str, lat: float, lng: float, **kw: Any) -> dict[str, Any]:
    return {
        "speciesCode": code,
        "lat": lat,
        "lng": lng,
        "obsValid": True,
        "obsReviewed": False,
        **kw,
    }


def test_counts_per_cell_and_snaps() -> None:
    doc = build_sightings(
        [
            ob("aaa", 19.51, 73.49),
            ob("bbb", 19.6, 73.6),
            ob("aaa", 19.55, 73.4),
            ob("zzz", 19.5, 73.5),
        ],
        MIGRANTS,
        "2026-12-05",
    )
    Draft202012Validator(SCHEMA).validate(doc)
    assert doc["cells"] == [{"id": "+19.50+073.50", "species": 2, "top": ["aaa", "bbb"]}]


def test_sensitive_counted_never_named() -> None:
    doc = build_sightings([ob("sec", 10, 77), ob("aaa", 10, 77)], MIGRANTS, "2026-12-05")
    cell = doc["cells"][0]
    assert cell["species"] == 2
    assert cell["top"] == ["aaa"]
    assert "sec" not in json.dumps(doc)


def test_top_lists_every_named_species_most_reported_first() -> None:
    obs = (
        [ob("aaa", 10, 77)] * 1
        + [ob("bbb", 10, 77)] * 3
        + [ob("ccc", 10, 77)] * 2
        + [ob("ddd", 10, 77)]
    )
    cell = build_sightings(obs, MIGRANTS, "2026-12-05")["cells"][0]
    assert cell["species"] == 4
    assert cell["top"][:3] == ["bbb", "ccc", "aaa"]
    assert len(cell["top"]) == 4 - sum(MIGRANTS[c].hidden for c in ("aaa", "bbb", "ccc", "ddd"))


def test_no_exact_coordinates_in_output() -> None:
    doc = build_sightings([ob("aaa", 19.123456, 73.654321)], MIGRANTS, "2026-12-05")
    text = json.dumps(doc)
    assert "19.1234" not in text and "73.6543" not in text


def test_drops_bad_records_and_outside_grid() -> None:
    bad = [
        ob("aaa", 10, 77, obsValid=False),
        ob("aaa", 10, 77, obsReviewed=True, obsValid=False),
        {"speciesCode": "aaa", "obsValid": True},
        ob("aaa", 60, 77),  # north of the grid
    ]
    assert build_sightings(bad, MIGRANTS, "2026-12-05")["cells"] == []
    assert usable(ob("aaa", 10, 77, obsReviewed=True, obsValid=True))


def test_load_migrants(tmp_path: Path) -> None:
    f = tmp_path / "m.csv"
    f.write_text("species_code,common_name,sensitive,threatened\nx1,X,0,0\ny1,Y,1,0\nz1,Z,0,1\n")
    m = load_migrants(f)
    assert [m[k].hidden for k in ("x1", "y1", "z1")] == [False, True, True]


def test_shipped_regions_parse() -> None:
    regions = load_regions(Path(__file__).parents[2] / "data" / "reference" / "ebird_regions.txt")
    # India by district, neighbours by province (the API keeps one sighting per species per region)
    assert "IN-MH-AH" in regions and "NP-3" in regions and "BT" in regions
    assert len(regions) == len(set(regions)) > 700 and all(" " not in r for r in regions)


class FakeHttp:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def get_with_headers(self, url: str, headers: dict[str, str]) -> bytes:
        self.calls.append(url)
        assert headers["X-eBirdApiToken"] == "key"
        if "BAD" in url:
            raise ConnectionError("down")
        return b"[]"


def test_ebird_throttles_and_skips_failures() -> None:
    t = [0.0]
    sleeps: list[float] = []

    def sleep(s: float) -> None:
        sleeps.append(s)
        t[0] += s

    client = EBird(FakeHttp(), "key", interval=1.0, sleep=sleep, clock=lambda: t[0])
    got = [r for r, _ in client.recent_many(["IN-MH", "BAD", "NP"])]
    assert got == ["IN-MH", "NP"]
    assert len(sleeps) == 2 and all(abs(s - 1.0) < 1e-9 for s in sleeps)


def test_ebird_needs_key() -> None:
    with pytest.raises(ValueError):
        EBird(FakeHttp(), "")


def test_flock_size_breaks_ties_between_equally_reported_species() -> None:
    migrants = {c: Migrant(c, c.upper(), False) for c in ("aaa", "bbb")}
    obs = [
        {"speciesCode": "aaa", "lat": 19.5, "lng": 73.5, "howMany": 2},
        {"speciesCode": "bbb", "lat": 19.5, "lng": 73.5, "howMany": 40},
    ]
    doc = build_sightings(obs, migrants, "2026-12-09", 7)
    assert doc["cells"][0]["top"] == ["bbb", "aaa"]


def test_names_come_from_ebird_and_cover_only_named_species() -> None:
    migrants = {
        "aaa": Migrant("aaa", "List name A", False),
        "bbb": Migrant("bbb", "List name B", False),
        "hid": Migrant("hid", "Hidden", True),
    }
    obs = [
        {"speciesCode": "aaa", "comName": "eBird Name A", "lat": 19.5, "lng": 73.5},
        {"speciesCode": "bbb", "lat": 19.5, "lng": 73.5},
        {"speciesCode": "hid", "comName": "Secret Bird", "lat": 19.5, "lng": 73.5},
    ]
    doc = build_sightings(obs, migrants, "2026-12-09", 7)
    assert doc["names"] == {"aaa": "eBird Name A", "bbb": "List name B"}
