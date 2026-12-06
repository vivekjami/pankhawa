"""data/sample/v1 must satisfy the contract (IMPLEMENTATION_PLAN P1-CONTRACT-04)."""

import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator, FormatChecker
from PIL import Image

from pankhawa.grids import S05

ROOT = Path(__file__).resolve().parents[2]
V1 = ROOT / "data/sample/v1"
SCHEMAS = ROOT / "pipeline/schemas"

# glob (relative to v1) -> schema name
RULES = {
    "manifest.json": "manifest",
    "wind/*/meta.json": "wind-meta",
    "outlook/*/meta.json": "outlook-meta",
    "outlook/*/reasons/*.json": "reasons-tile",
    "sightings/*.json": "sightings",
    "tracks/index.json": "tracks-index",
    "skill/index.json": "skill",
}


def load(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))


def cases() -> list[tuple[Path, str]]:
    return [(p, s) for g, s in RULES.items() for p in sorted(V1.glob(g))]


@pytest.mark.parametrize("path,schema", cases(), ids=lambda x: x.name if isinstance(x, Path) else x)
def test_json_validates(path: Path, schema: str) -> None:
    validator = Draft202012Validator(
        load(SCHEMAS / f"{schema}.schema.json"), format_checker=FormatChecker()
    )
    validator.validate(load(path))


def test_every_json_is_covered() -> None:
    assert set(V1.rglob("*.json")) == {p for p, _ in cases()}


def test_manifest_frames_have_files_and_matching_sizes() -> None:
    m = load(V1 / "manifest.json")
    sizes = {"r25": (281, 221), "g1": (360, 181)}
    assert len(m["wind"]["frames"]) >= 12
    for f in m["wind"]["frames"]:
        meta = load(V1 / "wind" / f["run"] / "meta.json")
        assert f["valid"] in meta["frames"]
        for level in m["wind"]["levels"]:
            assert level in meta["frames"][f["valid"]]
            for grid, size in sizes.items():
                png = V1 / "wind" / f["run"] / grid / level / f"{f['valid']}.png"
                with Image.open(png) as img:
                    assert img.size == size
                    assert img.mode == "RGBA"


def test_outlook_files_exist_with_o25_size() -> None:
    m = load(V1 / "manifest.json")["outlook"]
    meta = load(V1 / "outlook" / m["latestRun"] / "meta.json")
    for n in meta["nights"]:
        with Image.open(V1 / "outlook" / m["latestRun"] / n["file"]) as img:
            assert img.size == (181, 161)


def test_sightings_cells_are_s05_points_and_privacy_safe() -> None:
    s = load(next((V1 / "sightings").glob("*.json")))
    for c in s["cells"]:
        assert S05.rc_of_cell_id(c["id"])
        assert len(c["top"]) <= c["species"]
