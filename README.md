# Pankhawa (पंखहवा)

**Wings on the wind.** A free, open-source, ad-free web app that shows how wind drives bird migration across India and the Central Asian Flyway. It shows tonight's conditions, the past 30 days replayed, and a three-night migration outlook on one animated night-sky map.

> Status: **pre-alpha** (planning complete, build starting December 2026).
> Docs: [Architecture](./ARCHITECTURE.md) · [Implementation plan](./IMPLEMENTATION_PLAN.md) · [Deploying](./docs/deploy.md)

---

## Why "Pankhawa"

*Pankh* (पंख) means **wing** and *hawa* (हवा) means **wind or air** in Hindi and Urdu. Put together, *pankh + hawa* is the whole product in one word: wings riding the wind.

The Hindi word *pankha* (fan) comes from *pankh*, because a bird's wing beating makes moving air. The name is short, easy to say in most Indian languages, and nobody else is using it.

---

## What it does

| Feature | What you see | Version |
| --- | --- | --- |
| **Night map** | A dark globe that zooms down to South Asia. Coastlines, rivers and wetlands are faintly lit. | v1 (Phase 1) |
| **Wind layer** | Animated particles show wind near the ground, at about 1,500 m (850 hPa) and at about 3,000 m (700 hPa), the heights where most night migration happens. A toggle colours tailwinds green and headwinds red. | v1 (Phase 1) |
| **Sightings pulse** | Recent eBird sightings of migrant species, grouped into grid cells so no exact location is exposed. | v1 (Phase 1) |
| **Time scrubber** | One slider from 30 days ago to 3 nights ahead. Wind and sightings move together. | v1 (Phase 1) |
| **My sky tonight** | Pick a city to see wind at bird height, sunset, moon, and which migrants were reported nearby. | v1 (Phase 1) |
| **Migration outlook** | An amber heat-map of expected migration for tonight and the next two nights, with reasons and a confidence level for every cell. | Beta (Phase 2), public (Phase 3) |
| **Journeys** | Replay a tagged bird's flight with the real wind it flew through. | Phase 2 |
| **Species lens** | Watch a species' weekly abundance move across the year. | Phase 3 |
| **Story mode** | A guided, scroll-driven tour of one famous migration, for classrooms. | Phase 3 |
| **Share a clip** | Export a short video of the current view, with credits burned in. | Phase 3 |
| **Alerts, embeds, more languages** | Notifications for your wetland, embeddable maps, Indic languages. | Phase 4 |

**Visual identity:** a deep blue-black night map where **cyan always means air** and **amber always means birds**. Details are in [Architecture § 11](./ARCHITECTURE.md#11-front-end).

---

## How it works (one paragraph)

A small Oracle Cloud server (the "factory") downloads open weather forecasts (ECMWF, NOAA GFS), eBird sightings and public animal tracks on a schedule. It turns them into small static files: wind images, outlook grids and track files. These are uploaded to Cloudflare R2. The website, hosted on Vercel or Cloudflare Pages (the "shop window"), downloads those files and draws everything in your browser with WebGL. No server does any work per visitor, so the site costs the same whether 10 or 100,000 people use it. Full design: [ARCHITECTURE.md](./ARCHITECTURE.md).

```mermaid
flowchart LR
  A[Open data<br/>ECMWF · GFS · ERA5<br/>eBird · Movebank] --> B[Oracle VM<br/>Python pipeline<br/>+ outlook model]
  B -->|static files| C[Cloudflare R2<br/>data.pankhawa.org]
  D[Cloudflare Pages<br/>pankhawa.org] --> E[Your browser<br/>MapLibre + WebGL]
  C --> E
```

---

## Principles

1. **Free forever.** No ads, no paid tier, no data selling, no account needed. Staying non-commercial is also what lets us use eBird and other data that is free only for non-commercial projects.
2. **Static first.** Heavy work runs on a schedule; visitors only download files.
3. **Honest science.** The outlook is labelled experimental, every cell shows its confidence, and a public skill page shows how well past forecasts did, including misses.
4. **Protect the birds.** Sensitive and threatened species are shown only as grid-level intensity, never as points or exact tracks. Partner tracks can be delayed.
5. **Open by default.** Code under MIT. Anyone can fork and run their own copy.

---

## Repository layout

```
pankhawa/
├── apps/
│   └── web/                 # SvelteKit static site (the map)
├── pipeline/                # Python package: ingest, process, model, publish
│   ├── pankhawa/
│   │   ├── ingest/          # ecmwf.py, gfs.py, era5.py, ebird.py, movebank.py, ebirdst.py
│   │   ├── process/         # wind.py, sightings.py, tracks.py, grids.py, astro.py
│   │   ├── model/           # labels.py, features.py, train.py, predict.py, explain.py, verify.py
│   │   ├── publish/         # r2.py, manifest.py, retention.py
│   │   └── cli.py           # `pankhawa <job>` entry point
│   └── tests/
├── infra/
│   ├── oracle/              # cloud-init, setup.sh, systemd units and timers
│   ├── cloudflare/          # wrangler.toml, R2 CORS and cache rules, Pages config
│   └── tiles/               # basemap extract script and night style
├── data/
│   └── reference/           # migrant species list, city list, season vectors (small, versioned)
├── docs/
│   ├── adr/                 # architecture decision records
│   ├── runbooks/            # what to do when things break
│   └── model-card.md
├── README.md
├── ARCHITECTURE.md
└── IMPLEMENTATION_PLAN.md
```

---

## Quick start (local development)

### Prerequisites

- Node.js 22 LTS and pnpm 9 or newer
- Python 3.12 and [uv](https://docs.astral.sh/uv/)
- ecCodes (`sudo apt install libeccodes-dev` or `brew install eccodes`)
- A free [eBird API key](https://ebird.org/api/keygen) (only needed for sightings jobs)

### Run the web app against sample data

```bash
git clone https://github.com/<you>/pankhawa.git
cd pankhawa
pnpm install
pnpm --filter web dev          # opens http://localhost:5173 using data/sample/
```

### Run the pipeline locally

```bash
cd pipeline
uv sync
cp .env.example .env           # fill in keys; see the table below
uv run pankhawa wind --run latest --dry-run   # downloads and processes, skips upload
uv run pankhawa sightings --days 7 --dry-run
uv run pytest
```

### Environment variables

| Variable | Used by | Notes |
| --- | --- | --- |
| `EBIRD_API_KEY` | `sightings` job | Free key from eBird. Never ship it to the browser. |
| `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` | `publish` | R2 API token scoped to the `pankhawa-data` bucket only |
| `R2_BUCKET` | `publish` | `pankhawa-data` |
| `CDSAPI_URL`, `CDSAPI_KEY` | `era5` job | Copernicus Climate Data Store account (Phase 2) |
| `MOVEBANK_USER`, `MOVEBANK_PASSWORD` | `tracks` job | Phase 2 |
| `EBIRDST_KEY` | `species` job | eBird Status access key (Phase 3) |
| `HEALTHCHECK_URL_<JOB>` | all jobs | Ping URL per job for failure alerts |
| `PUBLIC_DATA_BASE` | web app | `https://data.pankhawa.org` in production, `/sample` locally |

---

## Data sources and credits

Pankhawa only exists because these organisations share their data openly. Each credit line below is shown in the app's **Data** panel and burned into shared clips.

| Source | Used for | Licence or terms |
| --- | --- | --- |
| ECMWF Open Data (IFS, AIFS) | Wind and weather forecasts | CC BY 4.0 |
| ERA5 reanalysis (Copernicus Climate Change Service) | Historical weather for training | CC BY 4.0 / Copernicus licence |
| NOAA GFS | Backup forecast | NOAA open data |
| eBird (Cornell Lab of Ornithology) | Sightings, training labels, weekly abundance | eBird API Terms, eBird Data Access Terms, Status and Trends Terms; non-commercial |
| Movebank and contributing researchers | Animal tracks | Per-study licence; cited per study |
| Protomaps basemap (from OpenStreetMap) | Base map | ODbL |
| Natural Earth | Coastlines, rivers | Public domain |

**Important:** outlook grids are *derived from eBird data*, so they carry eBird's non-commercial terms. Anyone forking this project must keep it non-commercial or get their own permissions.

---

## Contributing

- Read [ARCHITECTURE.md](./ARCHITECTURE.md) first, then pick an open task from [IMPLEMENTATION_PLAN.md](./IMPLEMENTATION_PLAN.md) (task IDs like `P1-WIND-03`).
- Branch naming: `<task-id>-short-description`. One task per pull request.
- Every PR runs lint, unit tests and a build. The web app must stay under the performance budget in [Architecture § 11.6](./ARCHITECTURE.md#116-performance-budget).
- Bird experts are as welcome as coders: species lists, season directions and checking the outlook all need people who know birds.

## Licence

- **Code:** MIT.
- **Data and model outputs:** licensed by their sources (see the table above). Outlook outputs are non-commercial because they derive from eBird.

## Acknowledgements

Inspired by [BirdCast](https://birdcast.info/) (Cornell Lab of Ornithology, Colorado State University) and by Cameron Beccario's [earth.nullschool.net](https://earth.nullschool.net/). Wind rendering builds on [mapbox/webgl-wind](https://github.com/mapbox/webgl-wind) (ISC).