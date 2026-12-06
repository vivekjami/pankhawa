"""Build ``v1/manifest.json`` from the state ledger (ARCHITECTURE §8.3, P1-PIPE-03).

Jobs describe what they produced in ``info`` when they finish a run:

- ``wind``:      ``{"input": "<run id>", "frames": [{"valid", "run", "step"}, ...]}``
- ``outlook``:   ``{"input": "<run id>", "modelVersion": "outlook-v1.2.0", "nights": [3 dates]}``
- ``sightings``: ``{"date": "YYYY-MM-DD"}``

The manifest is validated against its JSON Schema before it is returned or written, so an
invalid manifest can never reach the upload step.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

from pankhawa.state import State

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schemas" / "manifest.schema.json"
WIND_LEVELS = ["sfc", "p850", "p700"]
PAST_WINDOW_DAYS = 30
STALE_AFTER = timedelta(hours=18)
SIGHTINGS_DAYS = 30

ATTRIBUTION_BASE = ["© OpenStreetMap contributors"]
ATTRIBUTION_WIND = {"ifs": "ECMWF (CC BY 4.0)", "gfs": "NOAA GFS (open data)"}
ATTRIBUTION_EBIRD = "eBird, Cornell Lab of Ornithology"


class ManifestInvalid(ValueError):
    pass


def _parse_valid(valid: str) -> datetime:
    return datetime.strptime(valid, "%Y%m%dT%HZ").replace(tzinfo=UTC)


def _iso(t: datetime) -> str:
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _stamp(run_id: str) -> str:
    return str(run_id).split("-", 1)[-1]


def _better(new: dict[str, Any], cur: dict[str, Any]) -> bool:
    """Smaller step (closer to an analysis) wins; on a tie the newer run wins."""
    if new["step"] != cur["step"]:
        return bool(new["step"] < cur["step"])
    return _stamp(new["run"]) > _stamp(cur["run"])


def _select_frames(
    state: State, now: datetime
) -> tuple[list[dict[str, Any]], str | None, set[str]]:
    """Best frame per valid time: smallest step wins, then the newest run."""
    best: dict[str, dict[str, Any]] = {}
    latest_run: str | None = None
    latest_run_time = ""
    models: set[str] = set()
    for run in state.runs_ok("wind"):
        for f in run.info.get("frames", []):
            models.add(str(f["run"]).split("-")[0])
            cur = best.get(f["valid"])
            if cur is None or _better(f, cur):
                best[f["valid"]] = {"valid": f["valid"], "run": f["run"], "step": f["step"]}
        r = run.info.get("input")
        if r and _stamp(r) > latest_run_time:
            latest_run, latest_run_time = str(r), _stamp(r)
    cutoff = now - timedelta(days=PAST_WINDOW_DAYS)
    frames = [f for f in best.values() if _parse_valid(f["valid"]) >= cutoff]
    frames.sort(key=lambda f: f["valid"])
    return frames, latest_run, models


def build_manifest(state: State, now: datetime) -> dict[str, Any]:
    frames, latest_run, models = _select_frames(state, now)
    manifest: dict[str, Any] = {
        "schema": 1,
        "generatedAt": _iso(now),
        "attribution": [],
        "wind": {"levels": WIND_LEVELS, "latestRun": latest_run, "frames": frames},
        "stale": False,
    }
    attribution = [ATTRIBUTION_WIND[m] for m in sorted(models) if m in ATTRIBUTION_WIND]

    outlook = state.last_ok("outlook")
    if outlook is not None:
        i = outlook.info
        manifest["outlook"] = {
            "status": i.get("status", "beta"),
            "latestRun": i.get("input"),
            "modelVersion": i.get("modelVersion"),
            "nights": i.get("nights"),
        }

    days = sorted({str(r.info["date"]) for r in state.runs_ok("sightings") if "date" in r.info})
    if days:
        manifest["sightings"] = {"latest": days[-1], "days": days[-SIGHTINGS_DAYS:]}
        attribution.append(ATTRIBUTION_EBIRD)

    manifest["attribution"] = attribution + ATTRIBUTION_BASE
    validate(manifest)
    return manifest


def validate(manifest: dict[str, Any]) -> None:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    errors = sorted(validator.iter_errors(manifest), key=lambda e: list(e.path))
    if errors:
        msg = "; ".join(
            f"{'/'.join(map(str, e.path)) or '<root>'}: {e.message}" for e in errors[:5]
        )
        raise ManifestInvalid(msg)


def write_manifest(state: State, publish_dir: Path, now: datetime | None = None) -> Path:
    """Build, validate and write ``publish_dir/v1/manifest.json``. Nothing is written if invalid."""
    manifest = build_manifest(state, now or datetime.now(UTC))
    out = publish_dir / "v1" / "manifest.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    tmp.replace(out)
    return out


def is_stale(manifest: dict[str, Any], now: datetime) -> bool:
    generated = datetime.strptime(manifest["generatedAt"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    return now - generated > STALE_AFTER
