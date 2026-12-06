"""Sightings job (P1-SIGHT-02): eBird recent observations -> v1/sightings/{date}.json."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pankhawa.ingest.ebird import EBird
from pankhawa.jobs import JobContext
from pankhawa.process.sightings import build_sightings, load_migrants


def load_regions(path: Path) -> list[str]:
    """One eBird region code per line (``IN-MH``, ``NP``); ``#`` starts a comment."""
    lines = (ln.split("#", 1)[0].strip() for ln in path.read_text(encoding="utf-8").splitlines())
    return [ln for ln in lines if ln]


def sightings_job(
    client: EBird,
    migrants_csv: Path,
    regions_file: Path,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    back: int = 7,
) -> Callable[[JobContext], dict[str, Any]]:
    def job(ctx: JobContext) -> dict[str, Any]:
        migrants = load_migrants(migrants_csv)
        if not migrants:
            raise RuntimeError(
                f"{migrants_csv} lists no species; the expert-reviewed list is missing"
            )
        regions = load_regions(regions_file)
        if not regions:
            raise RuntimeError(f"{regions_file} lists no regions")

        date = f"{now():%Y-%m-%d}"
        observations: list[dict[str, Any]] = []
        ok = 0
        for _region, obs in client.recent_many(regions, back):
            observations += obs
            ok += 1
        if ok == 0:
            raise ConnectionError("eBird returned nothing for any region")
        if ok < len(regions):
            ctx.warn(f"{len(regions) - ok} of {len(regions)} regions failed")
        doc = build_sightings(observations, migrants, date, back)
        path = ctx.publish_dir / "v1" / "sightings" / f"{date}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(doc, separators=(",", ":"), sort_keys=True), encoding="utf-8")
        ctx.add_output(path)
        return {"date": date, "cells": len(doc["cells"]), "regions": ok}

    return job
