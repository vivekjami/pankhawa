"""Sightings (ARCHITECTURE §12.1, P1-SIGHT-02): observations -> counts per 0.5 degree cell.

Privacy rules, enforced here and tested:
- locations are snapped to S05 and exact coordinates are never written;
- every migrant species counts toward ``species``, but sensitive or EN/CR species are never
  named in ``top``.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pankhawa.grids import S05


@dataclass(frozen=True)
class Migrant:
    code: str
    name: str
    hidden: bool  # sensitive, or IUCN EN/CR: counted, never named


def load_migrants(path: Path) -> dict[str, Migrant]:
    """CSV columns: species_code, common_name, sensitive (0/1), threatened (0/1)."""
    out: dict[str, Migrant] = {}
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            code = row["species_code"].strip()
            if not code or code.startswith("#"):
                continue
            hidden = (
                row.get("sensitive", "0").strip() == "1"
                or row.get("threatened", "0").strip() == "1"
            )
            out[code] = Migrant(code, row["common_name"].strip(), hidden)
    return out


def usable(obs: dict[str, Any]) -> bool:
    """Drop records that are invalid, rejected by a reviewer, or missing a location."""
    if obs.get("obsValid") is False:
        return False
    if obs.get("obsReviewed") is True and obs.get("obsValid") is not True:
        return False
    return isinstance(obs.get("lat"), int | float) and isinstance(obs.get("lng"), int | float)


def build_sightings(
    observations: Iterable[dict[str, Any]],
    migrants: dict[str, Migrant],
    date: str,
    window_days: int = 7,
) -> dict[str, Any]:
    seen: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    birds: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    ebird_names: dict[str, str] = {}
    for o in observations:
        code = o.get("speciesCode")
        if code not in migrants or not usable(o):
            continue
        cell = S05.cell_id(float(o["lat"]), float(o["lng"]))
        if cell is None:
            continue
        seen[cell][str(code)] += 1
        if isinstance(o.get("comName"), str) and o["comName"].strip():
            ebird_names[str(code)] = o["comName"].strip()
        n = o.get("howMany")
        birds[cell][str(code)] += n if isinstance(n, int) and n > 0 else 1

    cells: list[dict[str, Any]] = []
    shown: set[str] = set()
    for cell in sorted(seen):
        species = seen[cell]
        # most reports first, then the bigger flock, then the code (stable output)
        named = sorted(
            (c for c in species if not migrants[c].hidden),
            key=lambda c: (-species[c], -birds[cell][c], c),
        )
        top = named  # every species that may be named, best-reported first
        shown.update(top)
        cells.append({"id": cell, "species": len(species), "top": top})
    # the eBird taxonomy's own common name for each named species (the list's name as fallback)
    names = {c: ebird_names.get(c) or migrants[c].name for c in sorted(shown)}
    return {
        "date": date,
        "windowDays": window_days,
        "grid": "S05",
        "cells": cells,
        "names": names,
    }
