"""Read wind fields from GRIB2 files into a canonical global layout.

Canonical layout (what ``process.wind`` expects): 721 x 1440 float32, row 0 = 90N,
column 0 = 0 degrees east, 0.25 degree spacing.

The two feeds differ: NOAA GFS starts at 0E, but ECMWF open data starts at 180E. Reading both
the same way would shift ECMWF wind by 180 degrees, so the first-point longitude is read from
every message and the array is rolled to the canonical origin.
"""

from __future__ import annotations

from pathlib import Path

import eccodes
import numpy as np

from pankhawa.process.wind import GLOBAL_COLS, GLOBAL_ROWS, Array

LEVELS = ("sfc", "p925", "p850", "p700")
_PL = {925: "p925", 850: "p850", 700: "p700"}
STEP_DEG = 0.25

WindFields = dict[str, tuple[Array, Array]]


class GribLayoutError(ValueError):
    pass


def canonical(values: Array, lon0: float) -> Array:
    """Roll columns so that column 0 is 0 degrees east."""
    shift = round((lon0 % 360) / STEP_DEG)
    if abs((lon0 % 360) / STEP_DEG - shift) > 1e-6:
        raise GribLayoutError(f"longitude origin {lon0} is not on the 0.25 degree grid")
    return np.roll(values, shift, axis=1) if shift else values


def _canonical_field(handle: int) -> Array:
    def get(key: str) -> float:
        return float(eccodes.codes_get(handle, key))

    if (int(get("Nj")), int(get("Ni"))) != (GLOBAL_ROWS, GLOBAL_COLS):
        raise GribLayoutError(f"unexpected grid {get('Nj')} x {get('Ni')}")
    if get("latitudeOfFirstGridPointInDegrees") != 90 or int(get("jScansPositively")) != 0:
        raise GribLayoutError("expected a north-to-south scan starting at 90N")
    if int(get("iScansNegatively")) != 0:
        raise GribLayoutError("expected a west-to-east scan")
    raw = np.asarray(eccodes.codes_get_values(handle), dtype=np.float32)
    return canonical(
        raw.reshape(GLOBAL_ROWS, GLOBAL_COLS), get("longitudeOfFirstGridPointInDegrees")
    )


def read_wind(path: Path) -> WindFields:
    """{level: (u, v)} for ``sfc`` (10 m), ``p925`` (if present), ``p850`` and ``p700``."""
    parts: dict[tuple[str, str], Array] = {}
    with path.open("rb") as f:
        while (h := eccodes.codes_grib_new_from_file(f)) is not None:
            try:
                name = str(eccodes.codes_get(h, "shortName"))
                type_of_level = str(eccodes.codes_get(h, "typeOfLevel"))
                level = int(eccodes.codes_get(h, "level"))
                if name in ("10u", "10v") and type_of_level == "heightAboveGround" and level == 10:
                    parts[("sfc", name[-1])] = _canonical_field(h)
                elif name in ("u", "v") and type_of_level == "isobaricInhPa" and level in _PL:
                    parts[(_PL[level], name)] = _canonical_field(h)
            finally:
                eccodes.codes_release(h)
    fields: WindFields = {}
    for lvl in LEVELS:
        if (lvl, "u") in parts and (lvl, "v") in parts:
            fields[lvl] = (parts[(lvl, "u")], parts[(lvl, "v")])
    for required in ("sfc", "p850", "p700"):
        if required not in fields:
            raise GribLayoutError(f"{path.name}: missing u/v for {required}")
    return fields


# Surface fields the weather-rules outlook reads (``process/conditions.py``), by shortName.
SURFACE_FIELDS = ("tp", "tcc", "msl", "lsm")


def read_fields(path: Path) -> dict[str, Array]:
    """Canonical 2-D fields for the outlook: ``u850``, ``v850`` and :data:`SURFACE_FIELDS`.

    Fields missing from the file are left out; the caller decides which ones it needs.
    """
    out: dict[str, Array] = {}
    with path.open("rb") as f:
        while (h := eccodes.codes_grib_new_from_file(f)) is not None:
            try:
                name = str(eccodes.codes_get(h, "shortName"))
                type_of_level = str(eccodes.codes_get(h, "typeOfLevel"))
                level = int(eccodes.codes_get(h, "level"))
                if name in ("u", "v") and type_of_level == "isobaricInhPa" and level == 850:
                    out[f"{name}850"] = _canonical_field(h)
                elif name in SURFACE_FIELDS and type_of_level != "isobaricInhPa":
                    out[name] = _canonical_field(h)
            finally:
                eccodes.codes_release(h)
    return out
