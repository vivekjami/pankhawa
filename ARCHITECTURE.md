# Pankhawa — Architecture

This document is the single source of truth for how Pankhawa is built. If code and this document disagree, fix one of them in the same pull request.

- Product overview: [README.md](./README.md)
- Build order and tasks: [IMPLEMENTATION_PLAN.md](./IMPLEMENTATION_PLAN.md)
- Last reviewed: 2026-12-03

---

## Contents

1. [Overview](#1-overview)
2. [Principles and constraints](#2-principles-and-constraints)
3. [System context](#3-system-context)
4. [Infrastructure](#4-infrastructure)
5. [Space and time reference](#5-space-and-time-reference)
6. [Data sources and ingestion](#6-data-sources-and-ingestion)
7. [Pipeline](#7-pipeline)
8. [Published data contract](#8-published-data-contract)
9. [Wind processing and encoding](#9-wind-processing-and-encoding)
10. [Migration outlook engine](#10-migration-outlook-engine)
11. [Front end](#11-front-end)
12. [Journeys, species lens and sightings](#12-journeys-species-lens-and-sightings)
13. [Security and privacy](#13-security-and-privacy)
14. [Operations and observability](#14-operations-and-observability)
15. [Backup and disaster recovery](#15-backup-and-disaster-recovery)
16. [Testing strategy](#16-testing-strategy)
17. [Cost model](#17-cost-model)
18. [Decision records](#18-decision-records)
19. [Open technical spikes](#19-open-technical-spikes)

---

## 1. Overview

Pankhawa has two halves:

- **The factory:** one Oracle Cloud Arm VM running a Python pipeline on systemd timers. It downloads open data, processes it, runs the migration model and uploads static files.
- **The shop window:** Cloudflare. Pages hosts the web app, R2 hosts the data files, and Cloudflare's CDN caches both. Visitors' browsers do all the drawing with MapLibre and WebGL.

No request from a visitor ever reaches the VM. If the VM is down, the site keeps working with the last published data and shows a "last updated" warning.

---

## 2. Principles and constraints

| # | Principle | What it means in practice |
| --- | --- | --- |
| P1 | Static first | Every visitor-facing byte is a file on R2 or Pages. No database or app server in the visitor's path. |
| P2 | Free forever, non-commercial | No ads or paid tiers. eBird-derived outputs carry eBird's non-commercial terms. |
| P3 | Budget ceiling $15 a month | Expected spend is about $1 a month (domain). Headroom is for optional upgrades listed in § 17. |
| P4 | Fit in 2 OCPU and 12 GB RAM | Oracle cut the Always Free Arm allowance to this in June 2026 (see § 4.1). All jobs must run within it. |
| P5 | Reproducible | Every published file can be rebuilt from the repo, the reference data and the upstream sources. |
| P6 | Protect birds | Sensitive and threatened species are aggregated before anything is published. |
| P7 | Honest uncertainty | Every outlook value ships with a confidence value. |
| P8 | Fast on budget phones | Map interactive in under 3 s on a mid-range Android over 4G. |

---

## 3. System context

```mermaid
flowchart TB
  subgraph Upstream["Open data (pulled, never pushed to us)"]
    ECMWF["ECMWF Open Data<br/>IFS + AIFS · via AWS/Azure/GCP mirrors"]
    GFS["NOAA GFS<br/>AWS bucket noaa-gfs-bdp-pds"]
    CDS["Copernicus CDS<br/>ERA5 reanalysis"]
    EB["eBird API 2.0 + monthly eBird Basic Dataset"]
    EBST["eBird Status weekly abundance"]
    MB["Movebank public studies + partner tracks"]
    PM["Protomaps basemap builds"]
  end

  subgraph Factory["Oracle Cloud · VM.Standard.A1.Flex · 2 OCPU / 12 GB · Ubuntu 24.04 arm64"]
    T["systemd timers"] --> J["pankhawa CLI jobs (Python 3.12)"]
    J --> S[("/srv/pankhawa<br/>raw · work · parquet · zarr · models · state.db")]
  end

  subgraph CF["Cloudflare (free plan)"]
    R2[("R2 bucket pankhawa-data<br/>served at data.pankhawa.org")]
    PG["Pages<br/>pankhawa.org"]
    WA["Web Analytics"]
  end

  GH["GitHub repo<br/>Actions = CI only"] -->|git push → Pages build| PG
  Upstream --> J
  J -->|S3 API, immutable files + manifest| R2
  U["Visitor's browser<br/>SvelteKit app · MapLibre GL v5 · WebGL2"] --> PG
  U --> R2
  U --> WA
  HC["healthchecks.io"] <-.ping.- J
```

---

## 4. Infrastructure

### 4.1 Oracle Cloud VM (the factory)

| Item | Value |
| --- | --- |
| Shape | `VM.Standard.A1.Flex`, **2 OCPU, 12 GB RAM** |
| Region | `ap-hyderabad-1` or `ap-mumbai-1` (whichever has A1 capacity) |
| OS | Ubuntu 24.04 LTS, aarch64 |
| Boot volume | 50 GB |
| Block volume | 150 GB, mounted at `/srv/pankhawa` (Always Free block storage is 200 GB in total, boot included) |
| Account type | Upgrade to **Pay As You Go**, with a budget alert at $1. Stay inside Always Free limits so the bill stays $0. |
| Inbound network | SSH (22) from your IP only. Nothing else. |
| Outbound | Unrestricted (downloads, R2 uploads) |

**Why 2 OCPU / 12 GB:** Oracle halved the Always Free Arm allowance on 15 June 2026, from 3,000 OCPU-hours and 18,000 GB-hours a month (4 OCPU / 24 GB) to 1,500 and 9,000 (2 OCPU / 12 GB). Some PAYG users report support saying 4/24 is still free for paid accounts, but that is not official policy. **Design for 2/12; never rely on 4/24.** Instances over the limit on a free tenancy get disabled and then deleted after 30 days.

**Why PAYG:** a paid account removes the free-trial limits and lowers the risk of the instance being reclaimed as idle. Always Free resources stay free on a PAYG account. Set a budget alert so any accidental paid resource is caught on day one.

**Directory layout on the VM**

```
/srv/pankhawa/
├── app/            # git checkout of the repo (pipeline runs from here)
├── raw/            # downloaded GRIB2, JSON, TSV (auto-purged; see § 7.5)
├── work/           # scratch for running jobs
├── parquet/        # eBird checklists and observations, partitioned
├── zarr/           # ERA5 regional cube, feature store
├── models/         # trained model files + model cards
├── publish/        # staging copy of what goes to R2
├── state.db        # SQLite: job runs, what has been published
└── logs/
/etc/pankhawa/env   # secrets, chmod 600, owned by user pankhawa
```

### 4.2 Cloudflare (the shop window)

| Product | Use | Config location |
| --- | --- | --- |
| DNS | Zone for the domain | Dashboard |
| Pages | Hosts `apps/web` build; builds on push to `main`; preview builds per PR | `infra/cloudflare/pages.md` |
| R2 | Bucket `pankhawa-data` (public via custom domain `data.pankhawa.org`); bucket `pankhawa-backup` (private) | `infra/cloudflare/r2-cors.json`, cache rules |
| Cache rules | Long cache for immutable paths, 60 s for `manifest.json` | `infra/cloudflare/cache-rules.md` |
| Web Analytics | Cookie-free page analytics | Snippet in `app.html` |
| Workers | **Not used in v1.** Reserved for Phase 4 alerts (Web Push) | `infra/cloudflare/wrangler.toml` |

### 4.3 GitHub

- Public repository (code under MIT).
- **Actions are CI only:** lint, type-check, unit tests, web build, Playwright smoke test. Standard runners are free for public repos.
- The pipeline does **not** run on Actions. It needs persistent disk for eBird and ERA5 data and more RAM for training.
- Deploying the VM: `ssh` + `git pull` + `uv sync` via `infra/oracle/deploy.sh`. Kept manual on purpose (one maintainer, rare changes).

### 4.4 Hostnames

| Hostname | Points to |
| --- | --- |
| `pankhawa.org` (or the domain you buy) | Cloudflare Pages |
| `www.` | Redirect to apex |
| `data.` | R2 bucket `pankhawa-data` custom domain |

Replace `pankhawa.org` everywhere with the actual domain once bought (task `P0-SETUP-01`). The domain lives in exactly two config values: `PUBLIC_DATA_BASE` (web) and `PUBLIC_BASE_URL` (pipeline, for links inside the manifest).

---

## 5. Space and time reference

### 5.1 Grids

All grids are regular latitude–longitude in WGS84 (EPSG:4326), with points on exact multiples of the spacing, matching ECMWF and GFS 0.25° grids so no interpolation is needed for live data.

| Name | Purpose | Lat range | Lon range | Spacing | Size (rows × cols) |
| --- | --- | --- | --- | --- | --- |
| `G1` | Global wind for the globe view | 90 S – 90 N | 180 W – 179 E | 1.0° | 181 × 360 |
| `R25` | Regional wind for South Asia and Central Asia | 0 – 55 N | 40 – 110 E | 0.25° | 221 × 281 |
| `O25` | Outlook cells (model inputs and outputs) | 5 – 45 N | 55 – 100 E | 0.25° | 161 × 181 = 29,141 cells |
| `B1` | Pooling blocks for sparse cells | Same as `O25` | Same as `O25` | 1.0° (4 × 4 cells) | 40 × 45 |
| `S05` | Sightings display (privacy) | Same as `R25` | Same as `R25` | 0.5° | 111 × 141 |

**Cell ID:** `"{lat:+06.2f}{lon:+07.2f}"`, for example `+19.50+073.75`. Row and column indices are always counted from the **north-west** corner (row 0 = northernmost), matching PNG pixel order.

### 5.2 Time

- **Storage:** UTC everywhere. ISO 8601 basic format in file names: `20261203T15Z`.
- **Display:** the visitor's local time zone (IST for most users).
- **Run ID:** `{model}-{YYYYMMDD}T{HH}Z`, for example `ifs-20261203T00Z`.
- **Night key:** a night is named after the **local calendar date of the evening it starts**. Night `2026-12-03` at Pune runs from sunset on 3 Dec to sunrise on 4 Dec.
- **Forecast nights:** for a 00 UTC run on date D, *night 1* is the evening of D, *night 2* is D+1, *night 3* is D+2.
- **Sampling time for a cell-night:** local sunset + 3 h (when take-off is near its peak, the same convention BirdCast uses), computed per cell with `astral`. Live forecasts use the nearest 3-hourly ECMWF step; ERA5 uses the nearest hour.

### 5.3 Heights

| Code | Level | Approximate height | Why |
| --- | --- | --- | --- |
| `sfc` | 10 m wind | Ground | What people feel; weather context |
| `p925` | 925 hPa | ~750 m | Model feature only (low-flying migrants) |
| `p850` | 850 hPa | ~1,500 m | Main bird-flight layer; default display |
| `p700` | 700 hPa | ~3,000 m | High-flying migrants, Himalayan crossings |

---

## 6. Data sources and ingestion

Each source has one ingest module in `pipeline/pankhawa/ingest/`. Every module exposes `fetch(run_or_date, dry_run=False) -> list[Path]` and is idempotent: it checks `state.db` and skips work already done.

### 6.1 ECMWF Open Data (primary forecast)

| Item | Value |
| --- | --- |
| Client | `ecmwf-opendata` Python package, `Client(source="aws")` (fallbacks: `azure`, `google`). Avoid `source="ecmwf"`: the ECMWF portal limits simultaneous connections. |
| Licence | CC BY 4.0 (ECMWF opened its full real-time catalogue on 1 Oct 2025) |
| Runs used | 00 and 12 UTC for outlook and long frames; 06 and 18 UTC for fresher wind frames |
| Steps | 0–144 by 3 h (for 00/12 UTC we use 0–72; for 06/18 we use 0–24) |
| Single-level params | `10u`, `10v`, `2t`, `msl`, `tcc`, `tp` |
| Pressure-level params | `u`, `v`, `t` at 925, 850 and 700 hPa |
| Detection | Timer every 30 min calls `client.latest(...)`; a run is processed once all needed steps exist |
| Raw retention | 3 days |
| Model variants | `type=fc` from `stream=oper` (IFS HRES). AIFS fetched in Phase 4 for a model-comparison view. |

**Spike S2 result** ([ADR-011](docs/adr/011-ecmwf-open-data-parameters.md), 2026-12-06): every field above exists at steps 0, 3 and 144 (including `tcc` and `tp` at step 0). Runs are published all at once, **7 h 34 min after base time for 00/12 UTC and 6 h 27 min for 06/18 UTC**. A run is ready when the `.index` of its last needed step exists. Fetch serially with retry and back-off (S3 returns `503 SlowDown` under load).

### 6.2 NOAA GFS (backup forecast)

| Item | Value |
| --- | --- |
| Client | `herbie-data` (byte-range downloads using `.idx` files) from AWS `noaa-gfs-bdp-pds` |
| Licence | NOAA open data. Don't present modified data as original NOAA data. |
| Use | Only if ECMWF has not delivered a run within 9 h of its base time, and as a forecast-disagreement input for confidence (§ 10.6) |
| Fields | `UGRD`/`VGRD` at 10 m, 850 mb, 700 mb; `TMP:2 m`; `PRMSL`; `TCDC:entire atmosphere`; `APCP` |

### 6.3 ERA5 reanalysis (training history)

| Item | Value |
| --- | --- |
| Client | `cdsapi` against the Copernicus Climate Data Store |
| Datasets | `reanalysis-era5-pressure-levels`, `reanalysis-era5-single-levels` |
| Area | `[45, 55, 5, 100]` (N, W, S, E) — the `O25` domain |
| Times | 12, 15, 18, 21 UTC, plus 00–06 UTC for next-morning rain |
| Years | 2010–2025 (extend yearly) |
| Variables | PL: `u`, `v`, `t`, `r` at 925/850/700. SL: `10u`, `10v`, `2t`, `msl`, `tcc`, `tp` |
| Request size | One request per month per dataset (≈ 192 + 192 requests). Queue them in the background. |
| Storage | Zarr at `/srv/pankhawa/zarr/era5.zarr`, chunked `(time=744, lat=161, lon=181)`, float32 with Blosc-zstd |
| Expected size | About 10–20 GB |

**Why not the Google ARCO-ERA5 Zarr:** it is excellent, but its analysis-ready store is chunked as one hour of the *whole globe* per chunk, so a small regional cut still downloads global chunks for every hour. CDS does the regional cut on the server. ARCO stays as a fallback if CDS queues are too slow (spike `S5`).

### 6.4 eBird API 2.0 (recent sightings)

| Item | Value |
| --- | --- |
| Base URL | `https://api.ebird.org/v2` with header `X-eBirdApiToken: $EBIRD_API_KEY` |
| Endpoints | `GET /ref/region/list/subnational2/IN` (districts, monthly) · `GET /ref/taxonomy/ebird?fmt=json` (monthly) · `GET /data/obs/{regionCode}/recent?back=7` (daily, per district) |
| Neighbours | `NP`, `BD`, `LK`, `BT`, `PK` at `subnational1` level |
| Volume | About 800 calls a day, throttled to 1 request per second, with retries and exponential back-off |
| Limitation | `recent` returns the **latest observation of each species** in a region, not every checklist. It is good for *presence* (sightings pulse), not for computing the arrival index. |
| Courtesy | Email eBird describing the project and call volume before launch (task `P0-DATA-02`). |

### 6.5 eBird Basic Dataset (training labels and verification)

| Item | Value |
| --- | --- |
| Access | Request at ebird.org/data/download; approval required; monthly releases |
| Download | Custom download for countries `IN`, `NP`, `BD`, `LK`, `BT`, `PK`, with the **sampling event data** file (checklist-level effort) |
| Processing | `pankhawa ebd-ingest`: stream the TSVs with DuckDB → Parquet partitioned by `year/country` at `/srv/pankhawa/parquet/ebd/` |
| Memory | DuckDB `SET memory_limit='8GB'; SET temp_directory='/srv/pankhawa/work/duckdb'` so it spills to disk |
| Refresh | Monthly, after each new release (adds the newest month for verification) |

### 6.6 eBird Status (species lens, Phase 3)

| Item | Value |
| --- | --- |
| Access | Access key requested via eBird Status data access page |
| Product | Weekly relative abundance (52 weeks), 9 km resolution, GeoTIFF |
| Processing | Clip to `R25`, reproject to EPSG:4326, normalise per species to 0–1, write 52 PNG frames per species |
| Scope | About 20 flagship species (list in `data/reference/flagships.csv`) |

### 6.7 Movebank and partner tracks (journeys, Phase 2)

| Item | Value |
| --- | --- |
| Access | Free account; per-study licence acceptance through the API's licence-acceptance step |
| Selection | Hand-picked studies in `data/reference/studies.yaml` (fields: `study_id`, `species`, `licence`, `citation`, `embargo_days`, `display: exact|coarse`) |
| Partner data | Delivered as CSV or via Movebank sharing; same YAML entry, `source: partner` |
| Processing | Resample to 1 point per hour, drop points with impossible speeds (> 120 km/h sustained), annotate each point with ERA5 or forecast wind at 850 hPa |

### 6.8 Basemap

| Item | Value |
| --- | --- |
| Source | Protomaps daily planet build (PMTiles, OpenStreetMap-derived, ODbL) |
| Extract | `pmtiles extract <build> southasia.pmtiles --bbox=40,0,110,55 --maxzoom=10` |
| Style | Custom night style in `infra/tiles/night-style.json`, built from the Protomaps "dark" flavour |
| Glyphs and sprites | Self-hosted under `/tiles/` in R2, including Noto Sans Devanagari and Bengali |
| Refresh | Quarterly, manual |

### 6.9 Reference data (versioned in the repo)

| File | Contents | Owner |
| --- | --- | --- |
| `data/reference/migrants.csv` | `ebird_code, sci_name, common_name, status (LDM/SDM/ALT/RES), sensitive, iucn, flagship` | Bird expert reviewer |
| `data/reference/seasons.json` | Mean migration heading (unit vector) per 2.5° block per month | Derived in Phase 2; defaults in Phase 1 |
| `data/reference/cities.json` | ~500 Indian and neighbouring cities: name (en/hi), lat, lon | Generated once from GeoNames (CC BY) |
| `data/reference/reason_templates.json` | SHAP feature → sentence template, with i18n keys | Engineering |
| `data/reference/flagships.csv` | Species for species lens and species models | Bird expert reviewer |
| `data/reference/studies.yaml` | Track studies (see § 6.7) | Engineering + partners |

Migratory status starts from the State of India's Birds 2023 species table and is reviewed by a bird expert before Phase 2 training.

---

## 7. Pipeline

### 7.1 Package layout

```
pipeline/
├── pyproject.toml            # managed with uv; Python 3.12
├── pankhawa/
│   ├── config.py             # pydantic-settings; reads /etc/pankhawa/env
│   ├── grids.py              # G1, R25, O25, B1, S05 definitions and cell IDs
│   ├── state.py              # SQLite job-run ledger
│   ├── ingest/{ecmwf,gfs,era5,ebird,ebd,ebirdst,movebank}.py
│   ├── process/{wind,sightings,tracks,species,astro}.py
│   ├── model/{labels,features,train,predict,explain,confidence,verify}.py
│   ├── publish/{r2,manifest,retention}.py
│   └── cli.py                # typer app: `pankhawa <job> [options]`
└── tests/
```

Key libraries: `ecmwf-opendata`, `herbie-data`, `cdsapi`, `xarray`, `cfgrib` (ecCodes), `zarr`, `numpy`, `pillow`, `duckdb`, `pyarrow`, `lightgbm`, `shap`, `astral`, `skyfield` (moon), `httpx`, `boto3` (R2 S3 API), `typer`, `pydantic-settings`, `structlog`.

### 7.2 Jobs and schedule

| Job (`pankhawa …`) | Timer (UTC) | Inputs | Outputs | Runtime target | Phase |
| --- | --- | --- | --- | --- | --- |
| `wind` | Every 30 min; acts only on a new run | ECMWF run (GFS fallback) | Wind PNG frames + meta for `R25` and `G1` | < 10 min | 1 |
| `sightings` | 06:00 and 12:00 | eBird API | `sightings/{date}.json` | < 20 min | 1 |
| `manifest` | After any publishing job | `state.db` | `manifest.json` | < 10 s | 1 |
| `retention` | 04:00 daily | R2 listing | Deletes expired files | < 2 min | 1 |
| `ebd-ingest` | Manual, monthly | eBird Basic Dataset | Parquet | < 2 h | 2 |
| `era5` | Manual (backfill), then monthly | CDS | `era5.zarr` | Days for backfill | 2 |
| `labels` | After `ebd-ingest` | Parquet | `labels.parquet` | < 1 h | 2 |
| `features` | After `era5` / per forecast run | Zarr, forecast fields | Feature tables | < 30 min / < 3 min | 2 |
| `train` | Manual | Labels + features | `models/outlook-vN.txt` + model card | < 2 h | 2 |
| `outlook` | After `wind` for 00 and 12 UTC runs | Forecast features + model | Outlook PNGs + reasons JSON | < 5 min | 2 |
| `verify` | Monthly after `ebd-ingest`; end of season | Old forecasts + new labels | `skill/{season}.json` | < 15 min | 2 |
| `tracks` | 03:00 daily | Movebank, partner files | Track FlatGeobuf + index | < 15 min | 2 |
| `species` | Manual, yearly | eBird Status | Species PNG frames | < 1 h | 3 |
| `backup` | Sunday 05:00 | Selected dirs | restic snapshot to R2 + OCI Object Storage | < 30 min | 1 |

Each job has a systemd service + timer pair in `infra/oracle/systemd/` (for example `pankhawa-wind.service`, `pankhawa-wind.timer`). Services run as user `pankhawa`, with `MemoryMax=10G` and `CPUQuota=190%` so one runaway job can't lock up the VM. A file lock (`flock /srv/pankhawa/work/<job>.lock`) prevents overlapping runs of the same job.

### 7.3 Job DAG

```mermaid
flowchart LR
  subgraph Live["Live (every forecast run)"]
    W[wind] --> M[manifest]
    W --> F[features: forecast] --> O[outlook] --> M
    S[sightings] --> M
    T[tracks] --> M
  end
  subgraph Monthly["Monthly / manual"]
    E[ebd-ingest] --> L[labels]
    R[era5] --> FH[features: history]
    L --> TR[train]
    FH --> TR
    TR -->|models/outlook-vN| O
    L --> V[verify] --> M
  end
  RT[retention] -.-> M
```

### 7.4 Job contract

Every job:

1. Gets a `run_id` (`{job}-{UTC timestamp}`) and writes a row to `state.db` (`started`).
2. Works in `/srv/pankhawa/work/{run_id}/`.
3. Writes outputs to `/srv/pankhawa/publish/` mirroring the R2 layout, then uploads with `publish.r2.sync(paths)`.
4. Uploads **immutable files first, `manifest.json` last**, so visitors never see a manifest that points to missing files.
5. Writes `runs/{job}/{run_id}.json` to R2 (inputs, outputs, durations, versions, warnings).
6. Marks the row `ok` or `failed`, pings `HEALTHCHECK_URL_<JOB>` (`/fail` on error), and deletes its work directory on success.

Failures never delete or overwrite good published data.

### 7.5 Retention

| Data | Where | Kept for |
| --- | --- | --- |
| Raw GRIB2 | VM | 3 days |
| Wind frames | R2 | 33 days (30-day scrubber + margin), then deleted |
| Outlook nights and meta | R2 | Forever (about 22 KB a run; used for the skill page) |
| Outlook reasons tiles | R2 | 7 days, except the run the site shows (about 1.3 MB a run) |
| Sightings files | R2 | 400 days |
| Run reports | R2 | 90 days |
| eBird Parquet, ERA5 Zarr | VM | Forever (rebuildable, but slow) |

---

## 8. Published data contract

All public files live in R2 bucket `pankhawa-data`, served at `https://data.pankhawa.org`. The prefix `/v1/` is the contract version; breaking changes go to `/v2/` and both live side by side until the web app has moved.

### 8.1 Layout

```
/v1/manifest.json
/v1/wind/{run}/meta.json
/v1/wind/{run}/r25/{level}/{valid}.png        # level ∈ sfc|p850|p700
/v1/wind/{run}/g1/{level}/{valid}.png
/v1/outlook/{run}/night{1|2|3}.png
/v1/outlook/{run}/reasons/{lat0}_{lon0}.json   # 5° × 5° tiles, e.g. 15_70.json
/v1/outlook/{run}/meta.json
/v1/sightings/{YYYY-MM-DD}.json
/v1/tracks/index.json
/v1/tracks/{study}/{individual}.fgb
/v1/species/index.json
/v1/species/{ebird_code}/w{01..52}.png
/v1/skill/index.json
/v1/skill/{season}.json                       # e.g. 2027-autumn
/v1/ref/{cities|migrants|seasons|reason_templates}.json
/runs/{job}/{run_id}.json
/tiles/southasia.pmtiles
/tiles/fonts/{fontstack}/{range}.pbf
/tiles/sprites/night{.json,.png,@2x.json,@2x.png}
```

### 8.2 Cache headers (set on upload)

| Pattern | `Cache-Control` |
| --- | --- |
| `/v1/manifest.json` | `public, max-age=60, stale-while-revalidate=300` |
| `/v1/skill/index.json`, `/v1/tracks/index.json`, `/v1/species/index.json` | `public, max-age=3600` |
| Everything else under `/v1/` and `/tiles/` | `public, max-age=31536000, immutable` |

Files are never edited in place. New data means a new path.

**CORS** (`infra/cloudflare/r2-cors.json`): allow `GET, HEAD` from `https://pankhawa.org`, `https://*.pankhawa.pages.dev`, `http://localhost:5173`. Expose `Content-Length`, `ETag`. The PMTiles reader uses HTTP range requests, so `Range` must be an allowed header.

### 8.3 `manifest.json`

```json
{
  "schema": 1,
  "generatedAt": "2026-12-03T08:12:44Z",
  "attribution": ["ECMWF (CC BY 4.0)", "eBird, Cornell Lab of Ornithology", "Movebank and contributing researchers", "© OpenStreetMap contributors"],
  "wind": {
    "levels": ["sfc", "p850", "p700"],
    "latestRun": "ifs-20261203T00Z",
    "frames": [
      {"valid": "20261103T00Z", "run": "ifs-20261103T00Z", "step": 0},
      {"valid": "20261206T00Z", "run": "ifs-20261203T00Z", "step": 72}
    ]
  },
  "outlook": {
    "status": "beta",
    "latestRun": "ifs-20261203T00Z",
    "modelVersion": "outlook-v1.2.0",
    "nights": ["2026-12-03", "2026-12-04", "2026-12-05"]
  },
  "sightings": {"latest": "2026-12-03", "days": ["2026-11-27", "2026-12-03"]},
  "stale": false
}
```

`wind.frames` lists every frame the scrubber can show, oldest first. Past frames come from the step-0 and step-3 fields of each past run (a "best available analysis" timeline). Future frames come from the latest run. `stale` turns `true` when `generatedAt` is more than 18 h old; the web app also checks this itself.

### 8.4 `wind/{run}/meta.json`

```json
{
  "run": "ifs-20261203T00Z",
  "model": "ECMWF IFS HRES (open data)",
  "grids": {
    "r25": {"west": 40, "south": 0, "east": 110, "north": 55, "width": 281, "height": 221},
    "g1": {"west": -180, "south": -90, "east": 179, "north": 90, "width": 360, "height": 181}
  },
  "frames": {
    "20261203T15Z": {
      "p850": {"uMin": -24.1, "uMax": 31.7, "vMin": -19.8, "vMax": 22.4},
      "p700": {"uMin": -20.3, "uMax": 42.0, "vMin": -18.0, "vMax": 19.9},
      "sfc":  {"uMin": -12.5, "uMax": 14.8, "vMin": -13.1, "vMax": 11.0}
    }
  }
}
```

### 8.5 Outlook files

**`night{N}.png`:** grid `O25` (181 × 161 px), RGBA, 8-bit.

| Channel | Meaning |
| --- | --- |
| R | Intensity score 0–250 (linear map of predicted arrival index from −2.0 to +2.0); 255 = no data / outside land domain |
| G | Confidence 0–250 (0 = none, 250 = highest) |
| B | Rating class: 0 Low, 1 Normal, 2 Good, 3 Big |
| A | 255 where a value exists, 0 elsewhere |

**`reasons/{lat0}_{lon0}.json`** (one per 5° tile, loaded on tap):

```json
{
  "run": "ifs-20261203T00Z",
  "tile": [15, 70],
  "cells": {
    "+19.50+073.75": {
      "n1": {"r": ["tail_p850_strong", "clear_sky", "after_front"], "s": [0.42, 0.18, 0.11], "c": "medium"},
      "n2": {"r": ["headwind_p850", "rain_night"], "s": [-0.36, -0.20], "c": "low"},
      "n3": {"r": ["tail_p850_moderate"], "s": [0.15], "c": "low"}
    }
  }
}
```

`r` holds reason keys from `reason_templates.json`; `s` holds SHAP contributions (sign = direction). Cells whose top contribution is below 0.05 are left out to keep files small.

### 8.6 `sightings/{date}.json`

```json
{
  "date": "2026-12-03",
  "windowDays": 7,
  "grid": "S05",
  "cells": [
    {"id": "+19.50+073.50", "species": 14, "top": ["barhea", "demcra", "rosste"]}
  ]
}
```

Only migrant species from `migrants.csv` are counted. Sensitive or EN/CR species add to `species` but never appear in `top`.

---

## 9. Wind processing and encoding

### 9.1 Steps (`process/wind.py`)

1. Open the GRIB2 with `xarray` + `cfgrib`, select `u`/`v` per level.
2. Cut `R25` directly (it lies on the native 0.25° grid). Coarsen to `G1` with a 4 × 4 block mean.
3. Flip so row 0 is north.
4. For each frame and level, compute `uMin`, `uMax`, `vMin`, `vMax` (rounded outwards to 0.1 m/s).
5. Encode: `R = round(255 × (u − uMin) / (uMax − uMin))`, the same for `G` with `v`; `B = 0`; `A = 255`.
6. Write PNG with `pillow` (`optimize=True`). Expected sizes: ~60 KB (`R25`), ~90 KB (`G1`).
7. Write `meta.json`, upload, update manifest.

**Source longitude origin:** NOAA GFS GRIB2 starts at 0°E but ECMWF open data starts at **180°E**. `process/grib.py` reads the first-point longitude of every message and rolls the array to a canonical origin (column 0 = 0°E) before step 2. Skipping this shifts ECMWF wind by 180°; a test covers both origins.

**G1 coarsening:** G1 takes every 4th native grid point (exact model values on whole degrees) instead of a 4 × 4 block mean, which would give 180 rows, not the 181 G1 defines.

**Precision:** 8-bit gives steps of about 0.2–0.3 m/s for typical ranges, which is invisible in particle motion. If spike `S1` shows banding, switch to two 8-bit channels per component (16-bit) — the meta gets `"encoding": "rg16"`.

### 9.2 Frame count and storage

Past 30 days × 8 frames a day + 24 forecast frames ≈ 264 frames per level per grid. With 3 levels and 2 grids that is about 1,600 files, roughly 120 MB in total. Trivial for R2.

### 9.3 Tailwind colouring

`seasons.json` gives a unit heading vector **ĥ** per 2.5° block per month. The browser computes `tail = u·ĥx + v·ĥy` per particle and colours by tail when the toggle is on: green above +3 m/s, red below −3 m/s, neutral between. Phase 1 ships default headings (autumn: south; spring: north; Dec–Jan and Jun–Aug: toggle disabled, with a note that migration is low). Phase 2 replaces them with headings learned from tracks.

---

## 10. Migration outlook engine

### 10.1 What we predict

India has no open weather-radar archive, so we cannot count birds in the air the way BirdCast does. Instead we predict a ground-truth proxy: **how many more migrant species than expected birders report the morning after a night**, per 0.25° cell.

### 10.2 Labels (`model/labels.py`)

**Eligible checklists** (from the eBird Basic Dataset):

- Complete checklists only (all species reported)
- Protocol stationary, or travelling ≤ 5 km
- Duration 15–240 min
- Start time 05:00–11:00 local
- Observers ≤ 10
- Not a shared duplicate (keep one checklist per `group_identifier`)

**Per checklist:** `m_c` = number of species from `migrants.csv` with status LDM or SDM detected.

**Expected value:** a Poisson LightGBM model of `m_c` from **non-weather** covariates only — cell, week of year (cyclic), year, duration, distance, observers, start hour, observer experience (log of the observer's prior checklist count). This captures "what a checklist like this, here, this week, usually finds". Call its prediction `μ_c`.

**Arrival index** for cell *i*, night *n* (checklists on the morning after night *n*):

```math
A_{i,n} = \log \frac{\sum_c m_c + k}{\sum_c \mu_c + k}, \qquad k = 2
```

- `k` shrinks noisy cells towards zero.
- Cells with fewer than 3 eligible checklists are computed at the `B1` (1°) block and assigned to every cell in the block, with a `pooled` flag.
- **Label weight** = `min(1, Σμ_c / 10)`; used as the training sample weight and as an input to confidence.
- Labels are clipped to [−2, +2].

### 10.3 Features (`model/features.py`)

All weather features are sampled at the cell's local sunset + 3 h (§ 5.2), from ERA5 for training and from the live forecast for prediction. Names are identical in both, so the same code builds both.

| Feature | Definition |
| --- | --- |
| `ws_{sfc,p925,p850,p700}` | Wind speed (m/s) |
| `tail_{sfc,p925,p850,p700}` | Wind component along the season heading **ĥ** (m/s) |
| `cross_p850` | Wind component across **ĥ** (m/s) |
| `t2m_d24`, `msl_d24` | 24 h change in 2 m temperature (K) and sea-level pressure (hPa) |
| `msl` | Sea-level pressure (hPa) |
| `tcc` | Total cloud cover (0–1) |
| `tp_night` | Precipitation from sunset to sunrise (mm) |
| `tp_morning` | Precipitation 06:00–11:00 local next morning (mm) — absorbs "rain stopped people birding" |
| `tail_p850_prev1`, `tail_p850_prev2` | Same feature, previous two nights |
| `nights_since_tail` | Nights since `tail_p850 > 3 m/s` (cap 14) — the backlog effect |
| `up_tail_p850_{300,600}` | `tail_p850` at points 300 km and 600 km upwind along −**ĥ**, previous night |
| `moon_illum`, `night_len_h` | From `skyfield` / `astral` |
| `lat`, `lon`, `doy_sin`, `doy_cos` | Place and season |
| `dist_coast_km`, `elev_m`, `water_frac` | Static, from Natural Earth, Copernicus GLO-90 DEM and JRC Global Surface Water (all open) |
| `clim_A` | Mean label for this cell and ±2 weeks in the training years (computed out-of-fold to avoid leakage) |

### 10.4 Training (`model/train.py`)

| Item | Choice |
| --- | --- |
| Algorithm | LightGBM regressor, `objective="huber"`, sample weights from § 10.2 |
| Starting params | `num_leaves=63, learning_rate=0.03, feature_fraction=0.8, bagging_fraction=0.8, min_data_in_leaf=200`, early stopping on validation |
| Tuning | 50 Optuna trials, budget 1 h on the VM |
| Validation | Spatial block cross-validation on 5° blocks (5 folds) within 2010–2023 |
| Test | Out-of-time: autumn 2024, spring 2025, autumn 2025 (never touched during tuning) |
| Baselines | (a) `clim_A` only; (b) persistence (last night's observed index) |
| Metrics | Spearman ρ per season; AUC for "big night" (top 10% of the cell-season label distribution); weighted MAE; reliability of confidence bins |
| Output | `models/outlook-v{MAJOR.MINOR.PATCH}.txt` + `docs/model-card.md` updated with data range, metrics and known weaknesses |
| Memory | Training set ≈ (cell-nights with labels) × ~35 features; fits in 8 GB as float32. Use `lgb.Dataset` with `free_raw_data=True`. |

**Gate B** (go public) passes only if the model beats **both** baselines on Spearman ρ and big-night AUC in at least 2 of the 3 test seasons.

### 10.5 Prediction (`model/predict.py`)

1. For the 00 and 12 UTC runs, build features for all 29,141 cells × 3 nights from the forecast (`features --source forecast --run …`).
2. Predict `Â`.
3. Convert to a **rating** using per-cell, per-season percentiles of the training labels: Low < p20 ≤ Normal < p70 ≤ Good < p90 ≤ Big.
4. Compute confidence (§ 10.6) and reasons (§ 10.7).
5. Write `night{1,2,3}.png`, reason tiles and `meta.json`.

### 10.6 Confidence (`model/confidence.py`)

```math
\text{conf} = \text{data}_i \times \text{agree}_{i,n} \times \text{lead}_n
```

- `data_i` (0–1): how well-sampled the cell was in training, `min(1, labelled nights / 200)`; pooled cells × 0.6.
- `agree_{i,n}` (0–1): agreement between IFS and GFS on `tail_p850`: `exp(−|Δtail| / 4 m/s)`.
- `lead_n`: 1.0, 0.85, 0.7 for nights 1, 2, 3.
- Bands: High ≥ 0.6 > Medium ≥ 0.3 > Low. Cells with Low confidence are drawn with a dotted texture in the UI.

### 10.7 Reasons (`model/explain.py`)

`shap.TreeExplainer` gives per-feature contributions for each cell-night. Contributions are grouped (for example all `tail_*` features become *wind*), the top three by absolute value are kept, and each maps to a template key, for example:

```json
{
  "tail_p850_strong": {"en": "Strong tailwind at about 1,500 m", "hi": "लगभग 1,500 मीटर पर तेज़ अनुकूल हवा"},
  "headwind_p850":    {"en": "Headwind at about 1,500 m",        "hi": "लगभग 1,500 मीटर पर विपरीत हवा"},
  "rain_night":       {"en": "Rain during the night",             "hi": "रात में बारिश"},
  "after_front":      {"en": "First good night after a weather change", "hi": "मौसम बदलने के बाद पहली अच्छी रात"},
  "backlog":          {"en": "Birds held back by several poor nights",  "hi": "कई ख़राब रातों से रुके हुए पक्षी"}
}
```

(Hindi strings must be reviewed by a native speaker before Phase 3.)

### 10.8 Verification (`model/verify.py`)

The eBird API cannot give checklist-level data in bulk, so **verification is monthly**, after each eBird Basic Dataset release adds the previous month:

1. Recompute labels for nights that now have data.
2. Join with the archived outlook for those nights (nights 1, 2 and 3 separately).
3. Compute the § 10.4 metrics and the baseline scores for the same nights.
4. Publish `skill/{season}.json`; the `/skill` page renders it, including a "biggest misses" list.

### 10.9 Version 2 (Phase 4, optional)

A small spatio-temporal network (ConvLSTM or graph network over `O25`) that lets upstream movement inform downstream cells. CPU training on 2 OCPUs is slow, so use free GPU notebooks (Kaggle or Colab) or a few hours of rented GPU within the budget. It ships only if it beats v1 on the same test seasons.

---

## 11. Front end

### 11.1 Stack

| Concern | Choice |
| --- | --- |
| Framework | SvelteKit 2 with Svelte 5, `adapter-static`, TypeScript strict |
| Map | MapLibre GL JS v5 (globe projection), `pmtiles` protocol |
| Wind | Custom WebGL2 layer (`CustomLayerInterface`) adapted from mapbox/webgl-wind |
| Outlook, species | MapLibre `image` sources fed by canvases that recolour the data PNGs |
| Sightings, tracks | MapLibre GeoJSON sources; tracks decoded from FlatGeobuf with `flatgeobuf` |
| Astronomy (client) | `suncalc` for sunset and moon phase in "My sky tonight" |
| i18n | `paraglide-js` (compile-time messages, tiny bundle) |
| PWA | `@vite-pwa/sveltekit` (Workbox) |
| Video export | WebCodecs `VideoEncoder` + `mp4-muxer` |
| Tests | Vitest (units), Playwright (smoke, screenshots) |

### 11.2 Module layout

```
apps/web/src/
├── lib/
│   ├── data/          # manifest.ts, wind.ts, outlook.ts, sightings.ts, tracks.ts (fetch + decode + cache)
│   ├── map/           # createMap.ts, nightStyle.ts, layers/{wind,outlook,sightings,tracks,species}.ts
│   ├── wind/          # gl/{particles.vert,particles.frag,update.frag,screen.frag}, WindLayer.ts, colorRamps.ts
│   ├── state/         # time.svelte.ts, layers.svelte.ts, selection.svelte.ts, location.svelte.ts
│   ├── ui/            # TopBar, LayersPanel, SkySheet, CellCard, TimeScrubber, Legend, DataCredits, StaleBanner
│   ├── tokens.css     # design tokens (§ 11.7)
│   └── i18n/          # messages/en.json, messages/hi.json
└── routes/
    ├── +page.svelte              # the map
    ├── journeys/[id]/+page.svelte
    ├── story/[slug]/+page.svelte
    ├── skill/+page.svelte
    ├── data/+page.svelte          # sources and credits
    └── about/+page.svelte
```

### 11.3 Layer order (bottom to top)

1. Base map: ocean, land, water, borders (Protomaps night style)
2. Outlook heat-map (amber, 0.75 opacity, dotted texture for low confidence)
3. Species abundance (amber ramp, replaces outlook while the species lens is on)
4. Wind particles (cyan, additive blending)
5. Tracks (amber line with fading tail, bright head)
6. Sightings pulses
7. Labels: cities, places (from the base style)
8. Selection ring

### 11.4 State and time model

- One global `time` state: the selected valid time (UTC) plus `playing`.
- The scrubber snaps to frames listed in `manifest.wind.frames` and to night boundaries for outlook.
- The wind layer holds **two textures** (the frames before and after the selected time) and blends them in the shader by `t ∈ [0, 1]`, so motion stays smooth while scrubbing and playing.
- The URL mirrors state: `/?lat=19.5&lon=73.8&z=5&t=20261203T15Z&lvl=p850&layers=wind,outlook`. Every view is shareable.

### 11.5 Wind renderer

- Particle positions live in an RGBA texture; an update pass moves them by the wind sampled from the blended textures; a draw pass renders points into a trail framebuffer that fades a little each frame (webgl-wind technique).
- Particle count by device tier: 65,536 (desktop), 16,384 (mobile), 4,096 (low-end or `saveData`). Tier is picked from a 1-second frame-time probe at start-up and can drop at runtime if fps stays below 30.
- Speed colour ramp: `#5CE1E6` (slow) to `#E8FDFF` (fast); tailwind mode uses `#4ADE80` / neutral / `#F87171`.
- `prefers-reduced-motion`: draw static streamlines instead of animated particles.
- **Globe:** MapLibre v5 exposes projection helpers to custom layers, but particle advection on the globe is the riskiest piece of the front end. Spike `S1` decides between (a) true globe particles and (b) globe shows a static, colour-coded wind texture and particles start once the view switches to Mercator (zoom ≥ 3).

### 11.6 Performance budget

| Metric | Budget |
| --- | --- |
| Initial JS (gzip) | ≤ 250 KB, MapLibre loaded in parallel |
| Data before first paint | `manifest.json` + 2 wind frames + base tiles ≤ 600 KB |
| Time to interactive | ≤ 3 s, mid-range Android (Moto G class), 4G, Lighthouse mobile profile |
| Frame rate | ≥ 50 fps desktop, ≥ 30 fps mobile, while animating wind |
| Memory | ≤ 300 MB on mobile |
| Offline (PWA) | Last manifest + latest frames + app shell ≤ 5 MB cached |

CI fails a PR if the bundle budget is exceeded (`size-limit`).

### 11.7 Design tokens

```css
:root {
  --night: #070B14;          /* ocean, background */
  --land: #0F1726;
  --terrain-line: #1E2A40;   /* coasts, borders, rivers */
  --wind-slow: #5CE1E6;
  --wind-fast: #E8FDFF;
  --bird-light: #FFB347;
  --bird-heavy: #FF6B2C;
  --tail: #4ADE80;
  --head: #F87171;
  --text: #E6ECF5;
  --text-2: #8A96AD;
  --glass: rgba(255, 255, 255, 0.08);  /* panel fill, with backdrop-filter: blur(16px) */
  --radius: 12px;
  --font-ui: "Inter", "Noto Sans", "Noto Sans Devanagari", system-ui, sans-serif;
  --font-display: "Space Grotesk", var(--font-ui);
}
```

Rules: **cyan only for air, amber only for birds**, green/red only in tailwind mode. Every rating is also written as a word. Colour-blind mode swaps the tailwind pair for blue/orange.

### 11.8 Accessibility and language

- WCAG 2.2 AA for all panels. The map has a text summary region (`aria-live="polite"`) that describes the current view: "Tonight near Pune: Good movement, medium confidence, tailwind at 1,500 m."
- Keyboard: arrow keys move the scrubber; `L` opens layers; `Esc` closes panels.
- Languages: English and Hindi at Phase 3; Bengali, Tamil, Malayalam and Marathi in Phase 4. Species names come from the eBird taxonomy's localised names where available.

---

## 12. Journeys, species lens and sightings

### 12.1 Sightings (`process/sightings.py`, Phase 1)

1. Pull `recent?back=7` for every district and neighbouring-country region.
2. Keep migrant species; drop invalid or unreviewed records.
3. Snap each observation's location to `S05`; count distinct migrant species per cell.
4. For sensitive or EN/CR species: count them, never name them in `top`.
5. Write `sightings/{date}.json`.

### 12.2 Journeys (`process/tracks.py`, Phase 2)

1. Read `studies.yaml`; download new points since the last run.
2. Apply embargo (`embargo_days`) and display mode (`coarse` rounds positions to 0.5°).
3. Resample to hourly, remove outliers, compute ground speed and heading.
4. Annotate each point with wind at 850 hPa (ERA5 for history, forecast for the last few days) and the tail component relative to the bird's own heading.
5. Write one FlatGeobuf per individual + `tracks/index.json` (species, dates, distance, credit line, thumbnail path).

### 12.3 Species lens (`process/species.py`, Phase 3)

1. For each flagship species, read the 52 weekly abundance GeoTIFFs.
2. Clip to `R25`, reproject to EPSG:4326, normalise by the species' maximum.
3. Write 52 grayscale PNGs (`w01`–`w52`); the browser recolours them with the amber ramp.
4. Compute the 10%-of-peak contour per week for "arrival front" lines (GeoJSON in `species/{code}/fronts.json`).

---

## 13. Security and privacy

| Area | Rule |
| --- | --- |
| Secrets | Only on the VM in `/etc/pankhawa/env` (chmod 600). Never in the repo, the web bundle or Actions. |
| R2 tokens | VM token: write access to `pankhawa-data` only. Backup token: `pankhawa-backup` only. |
| VM | SSH keys only, password login disabled, `ufw` default deny inbound except 22 from your IP, `fail2ban`, `unattended-upgrades`. |
| Web headers | Strict CSP via `apps/web/static/_headers`: `default-src 'self'; img-src 'self' data: blob: https://data.pankhawa.org; connect-src 'self' https://data.pankhawa.org https://cloudflareinsights.com; worker-src 'self' blob:`. Plus HSTS, `X-Content-Type-Options`, `Referrer-Policy: strict-origin-when-cross-origin`. |
| Visitor privacy | No cookies, no accounts, no tracking beyond cookie-free Cloudflare Web Analytics. "Use my location" runs only in the browser and is never sent anywhere. |
| Sensitive species | Filtered in the pipeline before publishing (§ 8.6, § 12). A unit test fails the build if any sensitive species code appears in a published `top` list or in an `exact` track. |
| Partner data | Embargo and coarsening rules in `studies.yaml`; partners review their journeys before they go public. |
| Licences | `/data` page and `manifest.attribution` list every source; share clips burn in the credit lines. |

---

## 14. Operations and observability

| What | How |
| --- | --- |
| Job success and failure | One healthchecks.io check per job (free tier). A missed or failed ping emails you. |
| Logs | `journald` (`journalctl -u pankhawa-wind`), plus `structlog` JSON lines in `/srv/pankhawa/logs/`, rotated weekly |
| Data freshness | `manifest.generatedAt`; the site shows a banner if it's more than 18 h old |
| Disk | `pankhawa doctor` (runs daily) warns at 75% usage of `/srv/pankhawa` |
| Run reports | `runs/{job}/{run_id}.json` on R2 for after-the-fact debugging |
| Web errors | Optional Sentry free tier; otherwise browser console only |
| Runbooks | `docs/runbooks/`: `ecmwf-late.md`, `vm-down.md`, `r2-quota.md`, `free-tier-change.md`, `bad-outlook.md` |

---

## 15. Backup and disaster recovery

| Item | Backed up? | Where |
| --- | --- | --- |
| Code, reference data | Yes | GitHub |
| `state.db`, `/etc/pankhawa/env` (encrypted), trained models, labels Parquet | Weekly | `restic` to R2 `pankhawa-backup` and to OCI Object Storage (Always Free 20 GB) |
| Published files | Already on R2 | — |
| ERA5 Zarr, eBird Parquet | No (rebuildable) | Re-download if lost |

**Rebuild the VM:** `infra/oracle/setup.sh` on a fresh Ubuntu 24.04 arm64 instance installs packages, creates the `pankhawa` user, mounts the volume, clones the repo, restores the latest restic snapshot and enables timers. Target: running again in under 2 hours (plus ERA5 re-download in the background if the volume was lost).

**If Oracle becomes unavailable:** the pipeline is plain Python and runs on any Linux box with 12 GB RAM. Fallback options within budget: a small Hetzner Arm VM (about €4–7/month at the time of writing; check current prices) or GitHub Actions for the live jobs only (`wind`, `outlook`, `sightings`), with training done on a laptop.

---

## 16. Testing strategy

| Layer | Tests |
| --- | --- |
| Grids and time | Unit tests for cell IDs, row/col ordering, night keys across time zones, sunset sampling |
| Ingest | Recorded fixtures (small GRIB2 and JSON samples in `pipeline/tests/fixtures/`); no network in unit tests |
| Wind encoding | Round-trip test: encode → decode stays within 0.3 m/s |
| Labels | Synthetic checklists with known answers; leakage test for `clim_A` |
| Model | Smoke train on a 1-year sample in CI; full metrics only on the VM |
| Privacy | Sensitive-species tests (§ 13) |
| Contract | JSON Schema files in `pipeline/schemas/` validate every published JSON; the web app's TypeScript types are generated from the same schemas |
| Web | Vitest for decoding and state; Playwright smoke test loads the map with sample data, scrubs time, opens a cell card; visual snapshots of key screens |
| Performance | Lighthouse CI on preview deploys with the § 11.6 budget |

---

## 17. Cost model

| Item | Monthly cost | Notes |
| --- | --- | --- |
| Domain | ~$1 | About $10–15 a year depending on TLD |
| Oracle VM (2 OCPU / 12 GB), 200 GB block, 20 GB object storage | $0 | Within Always Free on a PAYG account; budget alert at $1 |
| Cloudflare Pages, DNS, Web Analytics | $0 | Free plan |
| Cloudflare R2 | $0 | Expected ~3 GB stored, well inside the free 10 GB; overage is $0.015/GB-month |
| GitHub, healthchecks.io | $0 | Free for public repos / free tier |
| **Expected total** | **~$1** | |
| Headroom up to $15 | Optional | Workers Paid ($5) if Phase 4 alerts outgrow the free tier; extra R2 storage; a few GPU hours for the v2 model; extra Oracle capacity if ever needed |

---

## 18. Decision records

Full ADRs live in `docs/adr/`. Summary:

| ID | Decision | Main reason | Alternatives rejected |
| --- | --- | --- | --- |
| ADR-001 | Static-first delivery | Cost doesn't grow with traffic; nothing to scale or secure | App server + database |
| ADR-002 | Oracle VM runs the pipeline; Actions is CI only | Persistent disk for eBird/ERA5, RAM for training, no job time limits | All-in GitHub Actions |
| ADR-003 | ECMWF IFS primary, GFS backup, AIFS later | Best open global forecast, CC BY 4.0 | GFS-only |
| ADR-004 | ERA5 via CDS regional requests | Server-side cut; ARCO chunks are global per hour | ARCO-ERA5 Zarr (kept as fallback) |
| ADR-005 | Morning eBird checklists as labels | No open radar archive for India | Radar-based labels |
| ADR-006 | LightGBM + SHAP for v1 | Fast, small, explainable on 2 OCPUs | Deep model first |
| ADR-007 | MapLibre v5 + custom WebGL wind | Fully open source, no tokens, globe support | Mapbox GL (token, licence), Cesium (heavy) |
| ADR-008 | 8-bit PNG wind encoding | Tiny files, decoded natively by the GPU | Float32 binary, Zarr in browser |
| ADR-009 | SvelteKit static | Small bundles, simple build | Next.js, plain Vite |
| ADR-010 | Design for 2 OCPU / 12 GB | Official Always Free limit since June 2026 | Assuming 4 / 24 |

---

## 19. Open technical spikes

Each spike is time-boxed and ends with an ADR or an update to this document.

| ID | Question | Time box | Phase |
| --- | --- | --- | --- |
| S1 | Can the wind particle layer run on MapLibre v5's globe at budget fps, or do we use the Mercator fallback (§ 11.5)? Also: does 8-bit encoding band visibly? | 3 days | 1 |
| S2 | Exact ECMWF open-data parameter list (is `tcc` available at all steps?) and typical publication delay per run | 1 day | 1 |
| S3 | Is ~800 eBird API calls a day acceptable to eBird? (Ask them.) | Email | 0 |
| S4 | eBird Basic Dataset size for the six countries; DuckDB ingest time and memory on 12 GB | 2 days | 2 |
| S5 | CDS throughput for 16 years of monthly regional requests; ARCO fallback cost if CDS is too slow | 2 days | 2 |
| S6 | Do enough eligible morning checklists exist outside the top 50 hotspots for meaningful labels? Map coverage by cell before training | 2 days | 2 |