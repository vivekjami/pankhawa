import json
from pathlib import Path

CITIES = json.loads((Path(__file__).parents[2] / "data" / "reference" / "cities.json").read_text())


def names() -> set[str]:
    return {c["name"] for c in CITIES}


def test_search_targets_exist() -> None:
    for n in ("Pune", "Chilika Lake", "Kutch", "Keoladeo National Park"):
        assert n in names()


def test_shape_and_bounds() -> None:
    assert len(CITIES) >= 400
    for c in CITIES:
        assert set(c) <= {"id", "name", "hi", "lat", "lon", "kind"}
        assert 0 <= c["lat"] <= 56 and 60 <= c["lon"] <= 100
        assert c["kind"] in ("city", "hotspot")


def test_big_city_hindi_names() -> None:
    hi = {c["name"]: c.get("hi") for c in CITIES}
    assert hi["Mumbai"] == "मुंबई" and hi["Kolkata"] == "कोलकाता"
