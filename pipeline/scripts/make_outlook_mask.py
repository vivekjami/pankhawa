"""Build data/reference/outlook_mask.png: where the outlook is drawn (O25, 181 x 161).

The outlook covers India and the neighbours whose eBird data the project uses (Nepal,
Bangladesh, Bhutan, Sri Lanka, Pakistan). Country shapes come from Natural Earth's 1:10m
countries in India's point of view (public domain), so boundaries follow the Government of India:

    curl -LO https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_admin_0_countries_ind.geojson
    uv run python scripts/make_outlook_mask.py ne_10m_admin_0_countries_ind.geojson

Cells are kept when their centre falls inside a country (4 x 4 supersampling, majority).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

from pankhawa.grids import O25

COUNTRIES = {"IND", "NPL", "BGD", "BTN", "LKA", "PAK"}
SUPER = 4
OUT = Path(__file__).resolve().parents[2] / "data" / "reference" / "outlook_mask.png"


def rings(geom: dict[str, Any]) -> list[list[list[float]]]:
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    return [ring for poly in polys for ring in poly[:1]]  # outer rings; lakes stay in


def main() -> None:
    doc = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    w, h = O25.n_cols * SUPER, O25.n_rows * SUPER
    img = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(img)
    # pixel (x, y) of the supersampled image covers the cell whose centre is on the O25 grid
    x0, y0 = O25.west - O25.step / 2, O25.north + O25.step / 2
    scale = SUPER / O25.step
    kept = set()
    for f in doc["features"]:
        a3 = f["properties"].get("ADM0_A3")
        if a3 not in COUNTRIES:
            continue
        kept.add(a3)
        for ring in rings(f["geometry"]):
            draw.polygon([((lon - x0) * scale, (y0 - lat) * scale) for lon, lat in ring], fill=255)
    if kept != COUNTRIES:
        raise SystemExit(f"missing countries: {COUNTRIES - kept}")
    a = np.asarray(img, dtype=np.float32).reshape(O25.n_rows, SUPER, O25.n_cols, SUPER)
    mask = a.mean(axis=(1, 3)) >= 127.5
    Image.fromarray(np.where(mask, 255, 0).astype(np.uint8), "L").save(OUT, optimize=True)
    print(f"{OUT}: {int(mask.sum())} of {mask.size} cells")


if __name__ == "__main__":
    main()
