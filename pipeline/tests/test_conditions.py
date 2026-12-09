"""Weather-rules outlook (process/conditions.py) and its job's night and step planning."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import pytest
from jsonschema import Draft202012Validator
from PIL import Image

from pankhawa import outlook_job as job
from pankhawa.grids import O25
from pankhawa.ingest import ecmwf
from pankhawa.process import conditions as c
from pankhawa.process.wind import Array

SHAPE = (O25.n_rows, O25.n_cols)
SCHEMAS = Path(__file__).resolve().parents[1] / "schemas"


def full(x: float) -> Array:
    return np.full(SHAPE, x, dtype=np.float32)


def weather(
    u: float = 0, v: float = 0, rain: float = 0, cloud: float = 0.1, rise: float | None = 0
) -> c.NightWeather:
    return c.NightWeather(
        full(u), full(v), full(rain), full(cloud), None if rise is None else full(rise)
    )


def score(w: c.NightWeather, heading: c.Heading | None) -> float:
    return float(c.score(c.terms(w, heading), heading is not None)[0, 0])


def test_cut_o25_takes_the_right_window() -> None:
    g = np.zeros((721, 1440), dtype=np.float32)
    g[180, 220] = 1  # 45N 55E: north-west corner of O25
    g[340, 400] = 2  # 5N 100E: south-east corner
    cut = c.cut_o25(g)
    assert cut.shape == SHAPE and cut[0, 0] == 1 and cut[-1, -1] == 2


def test_headings_match_the_web_app() -> None:
    assert c.heading_for(10) == c.SOUTH and c.heading_for(4) == c.NORTH
    assert c.heading_for(12) is None and c.heading_for(7) is None


def test_tailwind_helps_and_headwind_hurts_in_autumn() -> None:
    tail, head = score(weather(v=-8), c.SOUTH), score(weather(v=8), c.SOUTH)
    assert tail > 1.0 > 0 > head
    assert c.rating(np.array([tail]))[0] == 3  # Big


def test_rain_grounds_birds_even_with_a_tailwind() -> None:
    assert score(weather(v=-8, rain=6), c.SOUTH) < score(weather(v=-8), c.SOUTH) - 1


def test_off_season_scores_flying_weather_and_never_reaches_big() -> None:
    calm, gale = score(weather(u=2), None), score(weather(u=20), None)
    assert calm > 0.5 > gale
    s = c.score(c.terms(weather(u=1), None), in_season=False)
    assert s.max() <= 1.0 and (c.rating(s) < 3).all()


def test_cold_front_bonus_only_in_autumn() -> None:
    front = weather(v=-4, rise=4)
    assert "after_front" in c.terms(front, c.SOUTH)
    assert "after_front" not in c.terms(front, c.NORTH)
    assert "after_front" not in c.terms(weather(v=-4, rise=None), c.SOUTH)


def test_encode_masks_the_sea() -> None:
    s = np.zeros(SHAPE, dtype=np.float32)
    land = np.zeros(SHAPE, dtype=bool)
    land[10, 10] = True
    rgba = c.encode(s, 0.5, land)
    assert tuple(rgba[10, 10]) == (125, 125, 1, 255)
    assert tuple(rgba[0, 0]) == (255, 0, 0, 0)


def test_reasons_tiles_follow_the_schema() -> None:
    land = np.zeros(SHAPE, dtype=bool)
    row, col = O25.to_rc(19.5, 73.75) or (0, 0)
    land[row, col] = True
    t = c.terms(weather(v=-8, rain=1), c.SOUTH)
    tiles = c.reasons_tiles("ifs-20261010T00Z", [t, t, t], land)
    assert list(tiles) == ["15_70"]
    tile = tiles["15_70"]
    schema = json.loads((SCHEMAS / "reasons-tile.schema.json").read_text())
    Draft202012Validator(schema).validate(tile)
    n1 = tile["cells"]["+19.50+073.75"]["n1"]  # type: ignore[index]
    assert n1["r"][0] == "tail_p850_strong" and n1["c"] == "medium"


@pytest.mark.parametrize(
    ("base", "first", "steps"),
    [
        (datetime(2026, 12, 9, 0, tzinfo=UTC), date(2026, 12, 9), [0, 12, 15, 18, 24, 36, 39]),
        (datetime(2026, 12, 8, 12, tzinfo=UTC), date(2026, 12, 8), [0, 3, 6, 12, 24, 27, 30]),
    ],
)
def test_nights_and_steps(base: datetime, first: date, steps: list[int]) -> None:
    run = ecmwf.Run(base)
    assert job.night_dates(run)[0] == first
    needed = job.steps_needed(run)
    assert needed[: len(steps)] == steps and needed[-1] <= 72


def test_build_writes_schema_valid_meta(tmp_path: Path) -> None:
    run = ecmwf.Run(datetime(2026, 10, 9, 0, tzinfo=UTC))
    lsm = np.zeros((721, 1440), dtype=np.float32)
    lsm[200:300, 250:350] = 1
    fields = {}
    for s in job.steps_needed(run):
        f = {k: np.zeros((721, 1440), dtype=np.float32) for k in ("u850", "tp", "tcc")}
        f["v850"] = np.full((721, 1440), -6, dtype=np.float32)
        f["msl"] = np.full((721, 1440), 101000 + 10 * s, dtype=np.float32)
        f["lsm"] = lsm
        fields[s] = f
    written, nights, in_season = job.build(
        run, fields, tmp_path, datetime(2026, 10, 9, 7, tzinfo=UTC)
    )
    assert in_season and nights == ["2026-10-09", "2026-10-10", "2026-10-11"]
    meta = json.loads(written[-1].read_text())
    schema = json.loads((SCHEMAS / "outlook-meta.schema.json").read_text())
    Draft202012Validator(schema).validate(meta)
    img = np.asarray(Image.open(written[0]))
    assert img.shape == (*SHAPE, 4) and img[..., 3].max() == 255 and img[0, 0, 3] == 0


def test_reference_mask_covers_south_asia_only() -> None:
    mask = job.load_mask(Path(__file__).resolve().parents[2] / "data/reference/outlook_mask.png")

    def on(lat: float, lon: float) -> bool:
        return bool(mask[O25.to_rc(lat, lon) or (0, 0)])

    assert (
        on(28.6, 77.2) and on(19.1, 72.9) and on(27.7, 85.3) and on(24.9, 67.0)
    )  # Delhi Mumbai Kathmandu Karachi
    assert on(34.1, 74.8) and on(35.0, 79.0)  # Srinagar, Aksai Chin (India's boundaries)
    assert not on(39.9, 66.9) and not on(29.6, 91.1) and not on(15.0, 65.0)  # Samarkand Lhasa sea
