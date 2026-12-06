# ADR-011: ECMWF open-data parameters, steps and publication delay (spike S2)

- Status: accepted
- Date: 2026-12-06

## Context

P1-WIND-00 (spike S2) had to confirm that the fields in ARCHITECTURE §6.1 exist in the ECMWF
open-data feed, and how late each run is published. Checked against the public AWS bucket
`ecmwf-forecasts` (eu-central-1) on 2026-12-06, runs 2026-12-05 00z, 06z and 12z.

Findings:

- **Parameters.** Every field we need is present at steps 0, 3 and 144: single level `10u`,
  `10v`, `2t`, `msl`, `tcc`, `tp`; pressure level `u`, `v`, `t` at 925, 850 and 700 hPa.
  `tcc` and `tp` exist even at step 0. (Step 72 was not fetched because of throttling, but
  the bucket listing shows its file for every run.)
- **Steps.** `oper` fc files exist every 3 h from 0 to 144, then every 6 h to 360. All four
  daily cycles (00, 06, 12, 18) have the same set.
- **Publication delay.** A whole run appears at once: all steps land within about 10 seconds.
  Step 0 `Last-Modified` was base + **7 h 34 min** for 00z and 12z, and base + **6 h 27 min**
  for 06z and 18z. So a run is complete when its last needed step exists.
- **Layout.** `{date}/{HH}z/ifs/0p25/oper/{date}{HH}0000-{step}h-oper-fc.grib2` with a sibling
  `.index` file of JSON lines (`param`, `levtype`, `levelist`, `step`, `_offset`, `_length`)
  that allows byte-range downloads. One step file is about 100 MB in full; our fields are a
  small fraction of that.
- **Throttling.** S3 answers `503 SlowDown` when requests come in quickly. The ingest needs
  retry with exponential back-off and must not fan out many parallel requests.

## Decision

- Use the fields and steps in ARCHITECTURE §6.1 unchanged.
- Treat a run as ready when its **last needed step's `.index` exists** (step 72 for 00/12 UTC,
  step 24 for 06/18 UTC). Do not poll before base time + 6 h.
- Download with byte ranges taken from the `.index` file, serially, with retry and back-off.
- Keep the GFS fallback at 9 h after base time (normal delay is 6.5 to 7.6 h, so the margin is
  about 1.5 h).

## Consequences

- "Fresh" wind is 6.5 to 7.6 hours old when it first appears. The scrubber's "Now" marker must
  use valid time, not publication time, and the UI should say when the data was produced.
- The 30-minute timer is more than frequent enough; most runs will be a no-op.

## Alternatives considered

- Step-by-step processing as files appear: unnecessary, since runs are published atomically.
- Lowering the GFS fallback threshold to 8 h: would fall back on ordinary late runs.
