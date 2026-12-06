# Sample data

A small, complete copy of the `/v1/` tree (ARCHITECTURE §8) so the web app and CI never need the network. Point the web app at it with `PUBLIC_DATA_BASE=/sample`.

| Part | Source |
| --- | --- |
| `v1/wind/**` | **Real.** NOAA GFS 0.25° analyses every 6 h, 3 Dec 00Z to 6 Dec 00Z 2026, plus forecast steps +6 h to +24 h from the 6 Dec 00Z cycle. Levels `sfc`, `p850`, `p700`; grids `r25` and `g1`. |
| `v1/outlook/**` | **Synthetic.** Smooth made-up fields, model version `outlook-v0.0.0`. Not a forecast. |
| `v1/sightings/**` | **Synthetic.** Plausible cells and species codes, not eBird data. |
| `v1/tracks/**` | **Synthetic.** Three made-up journeys (Amur Falcon, Bar-headed Goose, Demoiselle Crane) along each species' broad flyway, one FlatGeobuf of time-stamped points per bird. Not tracking data. Regenerate with `pnpm tsx scripts/make-sample-tracks.ts` in `apps/web`. |
| `v1/skill/index.json` | Empty index (no skill yet). |
| `tiles/**` | **Real.** Protomaps basemap (OpenStreetMap, ODbL) for 40E-110E, 0-55N at zoom 0-5, only the glyph ranges the sample needs (Noto Sans, OFL), and the Protomaps dark sprites renamed `night`. Rebuild with `infra/tiles/extract.sh data/sample/tiles <build> --sample`. |

Regenerate everything with `pipeline/scripts/make_sample_data.py` (needs network).
