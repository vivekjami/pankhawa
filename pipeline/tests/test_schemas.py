import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator, FormatChecker

SCHEMAS = Path(__file__).resolve().parents[1] / "schemas"

# example file -> schema file
PAIRS = {
    "manifest": "manifest",
    "wind-meta": "wind-meta",
    "outlook-meta": "outlook-meta",
    "reasons-tile": "reasons-tile",
    "sightings": "sightings",
    "tracks-index": "tracks-index",
    "species-index": "species-index",
    "skill": "skill",
    "skill-index": "skill",
}


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def validator(schema_name: str) -> Draft202012Validator:
    schema = load(SCHEMAS / f"{schema_name}.schema.json")
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


@pytest.mark.parametrize("example,schema", PAIRS.items())
def test_examples_validate(example: str, schema: str) -> None:
    validator(schema).validate(load(SCHEMAS / "examples" / f"{example}.json"))


def test_every_schema_has_an_example() -> None:
    schemas = {p.name.removesuffix(".schema.json") for p in SCHEMAS.glob("*.schema.json")}
    assert schemas == set(PAIRS.values())


def test_manifest_rejects_bad_data() -> None:
    v = validator("manifest")
    good = load(SCHEMAS / "examples" / "manifest.json")
    mutations: list[Callable[[dict[str, Any]], object]] = [
        lambda m: m.update(schema=2),
        lambda m: m.pop("stale"),
        lambda m: m["wind"]["frames"][0].update(valid="2026-11-03"),
        lambda m: m["wind"]["levels"].append("p500"),
        lambda m: m.update(extra=1),
    ]
    for mutate in mutations:
        bad = json.loads(json.dumps(good))
        mutate(bad)
        assert not v.is_valid(bad)


def test_manifest_without_outlook_is_valid() -> None:
    m = load(SCHEMAS / "examples" / "manifest.json")
    del m["outlook"]
    assert validator("manifest").is_valid(m)


def test_sightings_rejects_exact_style_ids_and_accepts_long_top() -> None:
    v = validator("sightings")
    s = load(SCHEMAS / "examples" / "sightings.json")
    s["cells"][0]["id"] = "19.5,73.5"
    assert not v.is_valid(s)
    s = load(SCHEMAS / "examples" / "sightings.json")
    s["cells"][0]["top"] = ["a", "b", "c", "d"]  # every named species, not just three
    assert v.is_valid(s)
