# Pankhawa — Work Breakdown and Phase-by-Phase Implementation Plan

This is the build order. Every task has an ID, a clear output and a test for "done". Work top to bottom inside a phase; don't start a phase until the previous gate has passed.

- What we're building: [README.md](./README.md)
- How it works: [ARCHITECTURE.md](./ARCHITECTURE.md) (referenced below as **A§n**)
- Plan written: 2026-12-03 · Owner: @vivek

---

## Contents

1. [How to use this plan](#1-how-to-use-this-plan)
2. [Rules that prevent rework](#2-rules-that-prevent-rework)
3. [Timeline at a glance](#3-timeline-at-a-glance)
4. [Work breakdown (epics)](#4-work-breakdown-epics)
5. [Phase 0 — Setup and access](#5-phase-0--setup-and-access-3-dec--20-dec-2026)
6. [Phase 1 — Wind MVP](#6-phase-1--wind-mvp-21-dec-2026--14-feb-2027)
7. [Phase 2 — Outlook beta and Journeys](#7-phase-2--outlook-beta-and-journeys-15-feb--31-aug-2027)
8. [Phase 3 — Autumn public launch](#8-phase-3--autumn-public-launch-1-sep--30-nov-2027)
9. [Phase 4 — Grow](#9-phase-4--grow-from-dec-2027)
10. [Definition of done](#10-definition-of-done)
11. [Release checklist](#11-release-checklist)
12. [Risk register](#12-risk-register)
13. [Templates](#13-templates)
14. [Decision log](#14-decision-log)

---

## 1. How to use this plan

- **Task IDs** look like `P1-WIND-03`: phase, epic, number. Use the ID in branch names (`p1-wind-03-png-encoder`) and PR titles.
- **Estimates** are in *focus days* (about 6 hours of real work). The timeline assumes one developer at about 20 hours a week. With more people, phases shrink but the order stays the same.
- **Depends on** lists tasks that must be merged first.
- **Done when** is the acceptance test. If it isn't met, the task isn't done, even if code exists.
- Tick the box in this file in the same PR that finishes the task, so the plan stays the source of truth.

---

## 2. Rules that prevent rework

These rules exist because each one prevents a specific, expensive redo.

1. **Contracts before code.** The published file formats (A§8) are frozen as JSON Schemas in `pipeline/schemas/` before any producer or consumer is written. TypeScript types are generated from them. Changing a contract means a new `/v2/` path, never an in-place edit.
2. **Sample data first.** `data/sample/` holds a complete, small copy of the `/v1/` tree (3 days of wind, 1 outlook run, 1 sightings file, 1 journey). The web app is built against it, so front-end and pipeline work can proceed in parallel and CI never needs the network.
3. **One grid module.** All lat/lon ↔ row/col ↔ cell-ID logic lives in `pipeline/pankhawa/grids.py` and its twin `apps/web/src/lib/data/grids.ts`, both tested against the same fixture file `data/reference/grid_fixtures.json`. Off-by-one and north/south flips are the most common bug in this kind of project.
4. **Same feature code for training and live.** `model/features.py` takes a weather source (ERA5 or forecast) and returns identical columns. Never write a second feature builder for live prediction.
5. **Design for 2 OCPU / 12 GB.** Every job must pass on a 12 GB machine with `MemoryMax=10G`. Test big jobs (eBird ingest, training) with that limit from day one.
6. **Request data access in week one.** eBird Basic Dataset and partner approvals take weeks. Nothing in Phase 2 can start without them.
7. **Privacy checks are tests, not reviews.** The sensitive-species test (A§13) runs in CI on sample data and on the VM before every upload.
8. **Spikes end in decisions.** Every spike (A§19) ends with an ADR in `docs/adr/` and an update to ARCHITECTURE.md, so nobody re-investigates the same question.
9. **No silent scope creep.** Ideas that aren't in the current phase go to `docs/ideas.md`, not into the code.

---

## 3. Timeline at a glance

| Phase | Dates | Ships | Exit gate |
| --- | --- | --- | --- |
| **0 · Setup and access** | 3 Dec – 20 Dec 2026 | Domain, VM, Cloudflare, repo, CI, data requests sent | Gate 0: VM reachable, empty site live at the domain, all data requests submitted |
| **1 · Wind MVP** | 21 Dec 2026 – 14 Feb 2027 | Night map, wind at 3 heights, time scrubber, sightings pulse, My sky tonight | **Gate A:** map interactive in under 3 s on a mid-range Android; pipeline ran 14 days unattended |
| **2 · Outlook beta and Journeys** | 15 Feb – 31 Aug 2027 | eBird + ERA5 data foundation, trained model, beta outlook, skill page, Journeys | **Gate B:** model beats both baselines in 2 of 3 test seasons |
| **3 · Autumn public launch** | 1 Sep – 30 Nov 2027 (launch 15 Sep) | Public outlook, Species lens, Story mode, share clips, Hindi | **Gate C:** season review published by 15 Dec 2027 |
| **4 · Grow** | From Dec 2027 | Alerts, embeds, more languages, v2 model, night-sound network | Reviewed each season |

```mermaid
gantt
  dateFormat YYYY-MM-DD
  title Pankhawa roadmap
  section Phase 0
  Setup and access           :p0, 2026-12-03, 2026-12-20
  section Phase 1
  Wind MVP                   :p1, 2026-12-21, 2027-02-14
  Spring launch (wind)       :milestone, 2027-02-15, 0d
  section Phase 2
  Data foundation            :p2a, 2027-02-15, 2027-05-15
  Model + backtest           :p2b, 2027-05-01, 2027-07-31
  Live beta + Journeys       :p2c, 2027-06-15, 2027-08-31
  Gate B                     :milestone, 2027-08-31, 0d
  section Phase 3
  Public autumn launch       :milestone, 2027-09-15, 0d
  Launch features            :p3, 2027-09-01, 2027-11-30
  Season review (Gate C)     :milestone, 2027-12-15, 0d
```

---

## 4. Work breakdown (epics)

| Epic code | Epic | Phases | A§ |
| --- | --- | --- | --- |
| `SETUP` | Accounts, domain, VM, Cloudflare, repo, CI | 0 | 4 |
| `DATA` | Data access requests and partnerships | 0, 2 | 6 |
| `CONTRACT` | Schemas, sample data, grid module | 1 | 5, 8 |
| `PIPE` | Pipeline framework: config, state, publish, timers, manifest | 1 | 7 |
| `WIND` | Wind ingest, processing, encoding | 1 | 6.1, 6.2, 9 |
| `MAP` | Base map, night style, app shell | 1 | 6.8, 11 |
| `WLAYER` | WebGL wind layer and time scrubber | 1 | 11.4, 11.5 |
| `SIGHT` | Sightings ingest and layer | 1 | 6.4, 12.1 |
| `SKY` | My sky tonight panel | 1, 2 | 11 |
| `OPS` | Monitoring, backup, runbooks | 1 | 14, 15 |
| `EBD` | eBird Basic Dataset ingest, migrant list | 2 | 6.5, 6.9 |
| `ERA5` | Historical weather store | 2 | 6.3 |
| `MODEL` | Labels, features, training, prediction, confidence, reasons | 2 | 10 |
| `OUTUI` | Outlook layer, cell card, skill page | 2 | 8.5, 10.8 |
| `JOURNEY` | Tracks ingest and journey player | 2 | 6.7, 12.2 |
| `SPECIES` | Species lens | 3 | 6.6, 12.3 |
| `STORY` | Story mode | 3 | 11 |
| `CLIP` | Share clips | 3 | 11.1 |
| `I18N` | Hindi and later languages | 3, 4 | 11.8 |
| `LAUNCH` | Comms, partners, press kit | 3 | — |
| `GROW` | Phase 4 items | 4 | 10.9 |

---

## 5. Phase 0 — Setup and access (3 Dec – 20 Dec 2026)

**Goal:** every account, server and permission exists, so Phase 1 is pure building.

| ID | Task | Details | Depends on | Est. | Done when |
| --- | --- | --- | --- | --- | --- |
| [ ] P0-SETUP-01 | Buy the domain | Check `pankhawa.org`, `pankhawa.in`, `pankhawa.app` in that order; buy one through Cloudflare Registrar if the TLD is supported (at-cost pricing), otherwise any registrar. Replace `pankhawa.org` in all docs if different. | — | 0.5 | Domain owned; nameservers on Cloudflare |
| [ ] P0-SETUP-02 | Cloudflare account and zone | Add the zone; enable "Always use HTTPS" and HSTS; create R2 buckets `pankhawa-data` and `pankhawa-backup`; attach `data.<domain>` to `pankhawa-data`; apply CORS from A§8.2 | 01 | 0.5 | `https://data.<domain>/hello.txt` returns a test file with the right CORS headers |
| [ ] P0-SETUP-03 | Oracle Cloud account | Sign up; home region Hyderabad or Mumbai; upgrade to **Pay As You Go**; create a budget with an alert at $1 | — | 0.5 | Account upgraded; budget alert email received in test |
| [ ] P0-SETUP-04 | Create the VM | `VM.Standard.A1.Flex`, **2 OCPU / 12 GB**, Ubuntu 24.04 aarch64, 50 GB boot; add a 150 GB block volume. If "out of capacity", retry another availability domain or retry hourly with the OCI CLI. Security list: inbound 22 from your IP only. | 03 | 1 | SSH works with your key; `lscpu` shows 2 CPUs; `free -g` shows ~12 GB |
| [ ] P0-SETUP-05 | Harden and provision the VM | Write `infra/oracle/setup.sh`: create user `pankhawa`; disable password SSH; `ufw` deny inbound except 22; `fail2ban`; `unattended-upgrades`; mount volume at `/srv/pankhawa` via `/etc/fstab` (UUID); install `git`, `build-essential`, `libeccodes-dev`, `python3.12`, `uv`, `restic`, `sqlite3`; create the directories in A§4.1 | 04 | 1 | Script runs twice with no errors (idempotent); `df -h` shows the volume |
| [ ] P0-SETUP-06 | Repository scaffold | Public GitHub repo `pankhawa`; layout from README; MIT licence; `.editorconfig`; pre-commit (ruff, prettier, eslint); issue and PR templates; `CODEOWNERS`; copy README, ARCHITECTURE and this plan in | — | 1 | Repo public; pre-commit passes on a clean clone |
| [x] P0-SETUP-07 | Web app skeleton | `pnpm create svelte` (SvelteKit 2, Svelte 5, TypeScript) in `apps/web`; `adapter-static`; one page saying "Pankhawa — coming for spring migration 2027" in the night palette | 06 | 0.5 | `pnpm build` produces a static site |
| [ ] P0-SETUP-08 | Pages deployment | Connect the repo to Cloudflare Pages (root `apps/web`, build `pnpm build`, output `build`); custom domain apex + `www` redirect; preview builds on PRs | 01, 07 | 0.5 | `https://<domain>` shows the placeholder page; a PR gets a preview URL |
| [ ] P0-SETUP-09 | Pipeline skeleton | `pipeline/` with `uv init`; `pankhawa` package; `typer` CLI with a `hello` command; `config.py` reading `/etc/pankhawa/env`; `pytest` with one test | 06 | 0.5 | `uv run pankhawa hello` works locally and on the VM |
| [ ] P0-SETUP-10 | CI | GitHub Actions: web (install, lint, `svelte-check`, Vitest, build) and pipeline (`uv sync`, ruff, mypy, pytest). Run on PRs and `main` | 07, 09 | 0.5 | Both workflows green on `main` |
| [ ] P0-SETUP-11 | Monitoring account | healthchecks.io account; create checks `wind`, `sightings`, `retention`, `backup` (more later); store ping URLs in `/etc/pankhawa/env` | 05 | 0.25 | A test ping shows up |
| [ ] P0-DATA-01 | eBird API key | Generate at ebird.org/api/keygen; store as `EBIRD_API_KEY` on the VM only | — | 0.1 | `curl -H "X-eBirdApiToken: …" https://api.ebird.org/v2/ref/region/list/subnational1/IN` returns JSON |
| [ ] P0-DATA-02 | eBird permissions email | Email eBird (template § 13.1) describing the project, the non-commercial status and ~800 API calls a day (spike S3) | 01 | 0.25 | Email sent; reply logged in § 14 |
| [ ] P0-DATA-03 | eBird Basic Dataset request | Request the dataset for `IN`, `NP`, `BD`, `LK`, `BT`, `PK` with sampling-event data; describe the research use | — | 0.25 | Request submitted (approval may take weeks) |
| [ ] P0-DATA-04 | eBird Status access key | Request via the eBird Status data access page | — | 0.1 | Request submitted |
| [ ] P0-DATA-05 | Copernicus CDS account | Register; accept the ERA5 licences; put `~/.cdsapirc` on the VM | 05 | 0.25 | A one-day ERA5 test request downloads |
| [ ] P0-DATA-06 | Movebank account | Register; list candidate public studies (Amur Falcon, Bar-headed Goose, Demoiselle Crane, storks, harriers) in `data/reference/studies.yaml` with licence and citation | — | 1 | YAML has at least 3 public studies with licences recorded |
| [ ] P0-DATA-07 | Partner outreach | Send emails (template § 13.2) to Bird Count India and the WII Amur Falcon tracking team; offer co-ownership of the model's validation and credit everywhere | — | 0.5 | Emails sent; replies logged in § 14 |

**Gate 0 (by 20 Dec 2026):** placeholder site live at the domain; VM provisioned by script; CI green; P0-DATA-02/03/04/05/07 submitted.

---

## 6. Phase 1 — Wind MVP (21 Dec 2026 – 14 Feb 2027)

**Goal:** a beautiful, fast night map with live wind at three heights, a 30-day-to-3-day scrubber, a sightings pulse and "My sky tonight" — public on 15 Feb 2027 for spring migration.

### 6.1 Contracts and sample data (do first)

| ID | Task | Details | Depends on | Est. | Done when |
| --- | --- | --- | --- | --- | --- |
| [x] P1-CONTRACT-01 | Grid module + fixtures | `grids.py` and `grids.ts` implementing A§5.1 (`G1`, `R25`, `O25`, `B1`, `S05`), cell IDs, north-west row order; shared fixtures file | P0-SETUP-10 | 1 | Both test suites pass on the same 50 fixture points |
| [x] P1-CONTRACT-02 | JSON Schemas | `pipeline/schemas/`: `manifest`, `wind-meta`, `outlook-meta`, `reasons-tile`, `sightings`, `tracks-index`, `species-index`, `skill` exactly as A§8 | 01 | 1 | Schemas validate the A§8 examples |
| [x] P1-CONTRACT-03 | Generated TS types | `pnpm gen:types` builds `apps/web/src/lib/data/types.ts` from the schemas (`json-schema-to-typescript`) | 02 | 0.25 | Types compile; CI fails if they're stale |
| [ ] P1-CONTRACT-04 | Sample data tree | `data/sample/v1/…` with 3 days of real wind frames (produced by hand with a notebook for now), a fake outlook run, a sightings file; `data/sample/tiles/` with a tiny PMTiles extract | 02 | 1.5 | Schemas validate every sample JSON; web dev server reads it via `PUBLIC_DATA_BASE=/sample` |

### 6.2 Pipeline framework

| ID | Task | Details | Depends on | Est. | Done when |
| --- | --- | --- | --- | --- | --- |
| [x] P1-PIPE-01 | State ledger | `state.py`: SQLite tables `runs(job, run_id, status, started, finished, info_json)` and `published(path, sha256, uploaded_at)` | P0-SETUP-09 | 0.5 | Unit tests cover start/finish/fail and idempotency checks |
| [ ] P1-PIPE-02 | R2 publisher | `publish/r2.py`: boto3 S3 client to R2; upload with the cache headers from A§8.2; immutable-first, manifest-last ordering; `--dry-run` writes only to `publish/` | 01 | 1 | Integration test uploads to a `test/` prefix and reads back headers |
| [x] P1-PIPE-03 | Manifest builder | `publish/manifest.py` builds `manifest.json` from `state.db` and validates it against the schema before upload | 02, P1-CONTRACT-02 | 1 | Invalid manifest is never uploaded (test) |
| [ ] P1-PIPE-04 | Job runner | Decorator that applies the A§7.4 contract: run ID, work dir, lock file, healthcheck ping, run report, clean-up | 01, 02 | 1 | A dummy job shows up in `state.db`, R2 `runs/` and healthchecks |
| [ ] P1-PIPE-05 | systemd units | `infra/oracle/systemd/` service + timer per job with `MemoryMax=10G`, `CPUQuota=190%`; `deploy.sh` installs them | 04 | 0.5 | `systemctl list-timers` shows the jobs on the VM |
| [x] P1-PIPE-06 | Retention job | `publish/retention.py` implementing A§7.5 for R2 and the VM | 02 | 0.5 | Dry run lists exactly the files older than the rules |

### 6.3 Wind

| ID | Task | Details | Depends on | Est. | Done when |
| --- | --- | --- | --- | --- | --- |
| [x] P1-WIND-00 | Spike S2 | Confirm open-data parameters and per-run publication delay; record in A§6.1 and an ADR | P0-SETUP-05 | 1 | ADR merged |
| [x] P1-WIND-01 | ECMWF ingest | `ingest/ecmwf.py`: `Client(source="aws")` with fallbacks; fields from A§6.1; steps per run type; detects new runs | 00, P1-PIPE-04 | 1.5 | Fetches a full 00 UTC run into `raw/` in < 5 min; second call is a no-op |
| [x] P1-WIND-02 | GFS fallback | `ingest/gfs.py` with Herbie byte-range downloads for the same fields | P1-PIPE-04 | 1 | Same output structure as ECMWF for one run |
| [x] P1-WIND-03 | Process and encode | `process/wind.py` per A§9.1: cut `R25`, coarsen `G1`, encode PNG, write `meta.json` | 01, P1-CONTRACT-01 | 1.5 | Round-trip test within 0.3 m/s; file sizes within A§9.1 |
| [ ] P1-WIND-04 | Past timeline | Build the "best available" past frames from step 0/3 of each run; backfill 30 days on first deploy (ECMWF open data keeps a short rolling archive, so backfill from GFS on AWS if needed) | 03, 02 | 1 | Manifest lists 240 past frames per level |
| [ ] P1-WIND-05 | `wind` job end-to-end | Wire ingest → process → publish → manifest; timer every 30 min; fallback to GFS after 9 h | 01–04, P1-PIPE-05 | 1 | Runs unattended for 72 h with no missed runs |

### 6.4 Map and app shell

| ID | Task | Details | Depends on | Est. | Done when |
| --- | --- | --- | --- | --- | --- |
| [ ] P1-MAP-01 | Basemap extract | `infra/tiles/extract.sh` per A§6.8; upload `southasia.pmtiles`, glyphs (incl. Noto Sans Devanagari, Bengali) and sprites to R2 `/tiles/` | P0-SETUP-02 | 1 | Tiles load from `data.<domain>` with range requests |
| [ ] P1-MAP-02 | Night style | `infra/tiles/night-style.json` from the Protomaps dark flavour, recoloured to A§11.7 tokens; rivers and wetlands faintly lit; city labels in the user's language | 01 | 1.5 | Visual review on desktop and phone; looks calm with no layers on |
| [ ] P1-MAP-03 | App shell | Routes from A§11.2; `TopBar`, `Legend`, `DataCredits`, `StaleBanner`; tokens.css; fonts (Inter, Space Grotesk, Noto) self-hosted | P0-SETUP-07 | 1.5 | Lighthouse accessibility ≥ 95 on the shell |
| [ ] P1-MAP-04 | Map bootstrap | `createMap.ts`: MapLibre v5, globe projection, PMTiles protocol, opening animation (fade in from black) | 01–03 | 1 | Globe loads and zooms to South Asia in under 3 s on the test phone |
| [x] P1-MAP-05 | URL state | Sync `lat, lon, z, t, lvl, layers` with the URL (A§11.4) | 04 | 0.5 | Reloading a copied URL restores the exact view |
| [ ] P1-MAP-06 | PWA | `@vite-pwa/sveltekit`; cache app shell, latest manifest and frames (≤ 5 MB) | 04 | 0.5 | Installs on Android; opens offline with the last data |

### 6.5 Wind layer and scrubber

| ID | Task | Details | Depends on | Est. | Done when |
| --- | --- | --- | --- | --- | --- |
| [x] P1-WLAYER-00 | Spike S1 | Particles on the MapLibre v5 globe vs Mercator fallback; 8-bit banding check; decide and record ADR | P1-MAP-04 | 3 | ADR merged; A§11.5 updated |
| [ ] P1-WLAYER-01 | Particle engine | WebGL2 ping-pong particle textures, trail framebuffer with fade, additive blending (A§11.5) | 00 | 3 | 65k particles at ≥ 50 fps on a laptop |
| [ ] P1-WLAYER-02 | Frame blending | Two wind textures + blend factor from the time state | 01, P1-CONTRACT-04 | 1 | Scrubbing shows no jumps between frames |
| [ ] P1-WLAYER-03 | Levels and colour | Height switch (ground / 1,500 m / 3,000 m); speed ramp; tailwind mode using default `seasons.json` (A§9.3) | 02 | 1 | All three levels and both colour modes work; legend updates |
| [ ] P1-WLAYER-04 | Device tiers | Frame-time probe, particle count tiers, runtime downgrade; `prefers-reduced-motion` streamlines | 01 | 1 | ≥ 30 fps on the test phone; reduced-motion shows static lines |
| [ ] P1-WLAYER-05 | Time scrubber | `TimeScrubber`: frames from the manifest, play/pause, keyboard arrows, "Now" marker, dashed forecast section | 02, P1-PIPE-03 | 1.5 | Matches the mock-up in the PRD; usable with keyboard only |

### 6.6 Sightings and My sky tonight

| ID | Task | Details | Depends on | Est. | Done when |
| --- | --- | --- | --- | --- | --- |
| [ ] P1-SIGHT-01 | Starter migrant list | `data/reference/migrants.csv` from the SoIB 2023 species table; flags for sensitive (eBird list) and IUCN EN/CR | — | 1 | ≥ 300 species with status; reviewed by one bird expert |
| [ ] P1-SIGHT-02 | Sightings job | `ingest/ebird.py` + `process/sightings.py` per A§12.1; throttled to 1 request per second; retries | 01, P1-PIPE-04, P0-DATA-01 | 1.5 | Daily file published; privacy test passes |
| [ ] P1-SIGHT-03 | Sightings layer | GeoJSON circles on `S05`, soft pulse animation, size by species count; tap shows top species | 02, P1-MAP-04 | 1 | Layer toggles; no exact locations anywhere in the payload |
| [ ] P1-SKY-01 | Cities list | `data/reference/cities.json` (~500 places, English + Hindi names) | — | 0.5 | Search finds Pune, Bharatpur, Chilika, Kutch |
| [ ] P1-SKY-02 | My sky tonight (v1) | Bottom sheet (mobile) / side panel (desktop): wind speed and direction at 850 hPa for tonight, sunset, moon phase (`suncalc`), recent migrants from the nearest sightings cell, "use my location" (browser only) | 01, P1-WLAYER-02, P1-SIGHT-03 | 1.5 | Works for a searched city and for geolocation; nothing sent to any server |

### 6.7 Operations

| ID | Task | Details | Depends on | Est. | Done when |
| --- | --- | --- | --- | --- | --- |
| [ ] P1-OPS-01 | Backup job | `restic` to R2 `pankhawa-backup` and OCI Object Storage (A§15) | P1-PIPE-05 | 0.5 | Restore of `state.db` tested on a laptop |
| [ ] P1-OPS-02 | `pankhawa doctor` | Disk, timers, last successful run per job, R2 reachability | P1-PIPE-04 | 0.5 | Runs daily; warns correctly when a job is stale |
| [ ] P1-OPS-03 | Runbooks | `docs/runbooks/`: `ecmwf-late.md`, `vm-down.md`, `r2-quota.md`, `free-tier-change.md` | — | 0.5 | Each runbook tested once by following it |
| [ ] P1-OPS-04 | Analytics and credits | Cloudflare Web Analytics; `/data` page listing every source with its credit line | P1-MAP-03 | 0.5 | Page lists all Phase 1 sources |

### 6.8 Phase 1 finish

| ID | Task | Details | Depends on | Est. | Done when |
| --- | --- | --- | --- | --- | --- |
| [ ] P1-QA-01 | Performance pass | Lighthouse CI budget (A§11.6); bundle size limit in CI | all P1-MAP, P1-WLAYER | 1.5 | Budgets met on the test phone and in CI |
| [ ] P1-QA-02 | Playwright smoke tests | Load map, change level, scrub, open My sky tonight, toggle sightings | all | 1 | Green in CI on sample data |
| [ ] P1-QA-03 | 14-day soak | Pipeline runs unattended 1–14 Feb | P1-WIND-05, P1-SIGHT-02 | — | No missed wind runs; all healthchecks green |
| [ ] P1-LAUNCH-01 | Soft launch | Share with 20 birders (Bird Count India network if they agree); collect feedback in a form | QA-01..03 | 0.5 | ≥ 10 responses logged in `docs/feedback/2027-spring.md` |

**Gate A (14 Feb 2027):** map interactive in under 3 s on a mid-range Android over 4G; 14-day soak passed; privacy tests green; ADRs for S1 and S2 merged.

**Phase 1 total:** about 43 focus days. That is ~13 weeks at 20 h/week, but the window is ~8 weeks. Choose one on 21 Dec:

- **Work about 33 h/week** through the holidays and January, or
- **Ship a smaller spring release** by moving these to Phase 2 (saves about 12 focus days): `P1-MAP-06` PWA, `P1-WIND-02` GFS fallback, `G1` globe wind (show the globe without particles), `P1-WLAYER-04` device tiers (use one fixed low particle count on phones), `P1-SKY-02` My sky tonight.

Either way, the contracts, wind pipeline, map, wind layer, scrubber and sightings must ship on 15 Feb. Record the choice in § 14.

---

## 7. Phase 2 — Outlook beta and Journeys (15 Feb – 31 Aug 2027)

**Goal:** a trained, tested migration outlook running live in beta, a public skill page and the first Journeys.

**Blocked until:** P0-DATA-03 (eBird Basic Dataset) is approved. If it isn't approved by 1 March, run `P2-EBD-*` tasks on the public eBird sample data and escalate through Bird Count India.

### 7.1 Data foundation (15 Feb – 15 May)

| ID | Task | Details | Depends on | Est. | Done when |
| --- | --- | --- | --- | --- | --- |
| [ ] P2-EBD-00 | Spike S4 | Download size, DuckDB ingest time and peak memory with `MemoryMax=10G` | P0-DATA-03 | 2 | ADR + numbers in A§6.5 |
| [ ] P2-EBD-01 | EBD ingest | `ingest/ebd.py`: stream TSVs into Parquet (`year/country`), normalise columns, keep sampling-event fields | 00 | 2 | Re-running adds only the newest month |
| [ ] P2-EBD-02 | Final migrant list | Expert review of `migrants.csv` (LDM/SDM/ALT/RES; sensitive; flagship) | P1-SIGHT-01 | 1 + expert time | Signed off by the reviewer, recorded in § 14 |
| [ ] P2-EBD-03 | Coverage map (Spike S6) | Eligible morning checklists per `O25` cell per season, 2010–2025; publish a private map | 01 | 1.5 | Decide the outlook's display mask (cells with too little data are greyed) — ADR |
| [ ] P2-ERA5-00 | Spike S5 | CDS throughput test (3 months of requests); compare with ARCO | P0-DATA-05 | 1 | ADR |
| [ ] P2-ERA5-01 | ERA5 backfill | `ingest/era5.py` per A§6.3, queued monthly requests 2010–2025 in the background; write `era5.zarr` | 00 | 2 (+ days of waiting) | Zarr complete; spot checks match CDS values |
| [ ] P2-ERA5-02 | Static layers | `dist_coast_km`, `elev_m`, `water_frac` on `O25` (Natural Earth, Copernicus GLO-90 DEM, JRC Global Surface Water) | P1-CONTRACT-01 | 1.5 | `static.zarr` with 3 layers, values checked at 5 known sites |
| [ ] P2-ERA5-03 | Season headings | Derive `seasons.json` from Movebank tracks (P2-JOURNEY-01) plus expert defaults; replaces the Phase 1 defaults | P2-JOURNEY-01 | 1.5 | Reviewed by an expert; tailwind toggle uses it |

### 7.2 Model (1 May – 31 Jul)

| ID | Task | Details | Depends on | Est. | Done when |
| --- | --- | --- | --- | --- | --- |
| [ ] P2-MODEL-01 | Effort baseline (μ) | Poisson LightGBM on non-weather covariates (A§10.2) | P2-EBD-01, 02 | 2 | Calibration plot of μ vs observed per decile is within ±10% |
| [ ] P2-MODEL-02 | Labels | `model/labels.py`: eligible checklists, arrival index with shrinkage, pooling, weights | 01 | 2 | Synthetic tests pass; `labels.parquet` written |
| [ ] P2-MODEL-03 | Feature builder | `model/features.py` for ERA5 **and** forecast sources (rule 4); sunset+3 h sampling; upstream features | P2-ERA5-01, 02, 03 | 3 | Same columns and dtypes from both sources (test) |
| [ ] P2-MODEL-04 | Baselines | `clim_A` (out-of-fold) and persistence | 02 | 1 | Scores computed for test seasons |
| [ ] P2-MODEL-05 | Training + CV | LightGBM per A§10.4, spatial block CV, 50 Optuna trials | 02, 03 | 3 | Fits under `MemoryMax=10G`; model file + metrics saved |
| [ ] P2-MODEL-06 | Out-of-time test | Score autumn 2024, spring 2025, autumn 2025 vs both baselines | 04, 05 | 1 | Results in `docs/model-card.md` |
| [ ] P2-MODEL-07 | Confidence | `model/confidence.py` per A§10.6 | 05, P1-WIND-02 | 1 | Reliability: higher bands have lower error on the test seasons |
| [ ] P2-MODEL-08 | Reasons | `model/explain.py` + `reason_templates.json` (en) per A§10.7 | 05 | 1.5 | Reasons read sensibly for 30 hand-checked cell-nights |
| [ ] P2-MODEL-09 | Live outlook job | `pankhawa outlook` after 00/12 UTC wind runs; writes A§8.5 files | 03, 05, 07, 08 | 1.5 | Runs unattended 14 days; < 5 min per run |

### 7.3 Outlook UI and skill page (15 Jun – 31 Aug)

| ID | Task | Details | Depends on | Est. | Done when |
| --- | --- | --- | --- | --- | --- |
| [ ] P2-OUTUI-01 | Outlook layer | Decode `night{N}.png`, recolour with the amber ramp, dotted texture for low confidence, behind a "Beta" switch | P2-MODEL-09 | 2 | Matches the design; toggles off cleanly |
| [ ] P2-OUTUI-02 | Cell card | Tap → rating, confidence, top reasons (lazy-loads the reasons tile) | 01 | 1.5 | Card opens in < 300 ms after first tile load |
| [ ] P2-OUTUI-03 | My sky tonight v2 | Adds the 3-night rating strip and "Why?" | 02, P1-SKY-02 | 1 | Journey 1 in the PRD works end to end |
| [ ] P2-OUTUI-04 | Verification job | `model/verify.py` monthly after each eBird release (A§10.8) | P2-MODEL-06 | 1.5 | `skill/2027-spring.json` published |
| [ ] P2-OUTUI-05 | Skill page | `/skill`: scores vs baselines per season and per night, a "biggest misses" list, plain-language explanation | 04 | 1.5 | Readable by a non-scientist (tested with 3 birders) |

### 7.4 Journeys (Mar – Aug, in parallel)

| ID | Task | Details | Depends on | Est. | Done when |
| --- | --- | --- | --- | --- | --- |
| [ ] P2-JOURNEY-01 | Tracks job | `ingest/movebank.py` + `process/tracks.py` per A§12.2, with embargo and coarse mode | P0-DATA-06 | 2.5 | At least 3 studies published; privacy test passes |
| [ ] P2-JOURNEY-02 | Journey player | `/journeys/[id]`: track draws over time with a fading tail; wind at 850 hPa around the bird; side panel with speed and tailwind | 01, P1-WLAYER-02 | 3 | Plays one Amur Falcon (or public alternative) track smoothly on a phone |
| [ ] P2-JOURNEY-03 | Journeys index | List of journeys with species, dates, distance, credit | 01 | 1 | Every journey shows its citation |

**Gate B (31 Aug 2027):** model beats **both** baselines on Spearman ρ and big-night AUC in at least 2 of 3 test seasons; live outlook ran 14 days unattended; skill page published; partner review of journeys done.
**If Gate B fails:** autumn launch ships wind, sightings and Journeys; the outlook stays behind the Beta switch; Phase 3 adds `P3-MODEL-FIX` to work on the weakest feature group and data coverage.

**Phase 2 total:** about 45 focus days over ~28 weeks, leaving slack for data-access delays.

---

## 8. Phase 3 — Autumn public launch (1 Sep – 30 Nov 2027)

**Goal:** public launch on 15 Sep 2027 for autumn migration, with the features that make people share it.

| ID | Task | Details | Depends on | Est. | Done when |
| --- | --- | --- | --- | --- | --- |
| [ ] P3-OUTLOOK-01 | Outlook goes public | Remove the Beta switch (keep an "Experimental" label); add an explainer panel | Gate B | 0.5 | Visible by default; explainer reviewed |
| [ ] P3-SPECIES-01 | Species job | `ingest/ebirdst.py` + `process/species.py` per A§12.3 for ~20 flagships | P0-DATA-04 | 2.5 | 52 frames + fronts per species published |
| [ ] P3-SPECIES-02 | Species lens UI | Species picker; weekly animation synced to the scrubber's week; arrival-front lines; draw-an-area chart of weekly abundance | 01 | 3 | Journey 4 in the PRD works end to end |
| [ ] P3-STORY-01 | Story mode engine | Scroll-driven steps (camera, time, layers, caption) defined in Markdown front-matter in `apps/web/src/stories/` | P2-JOURNEY-02 | 2.5 | A test story plays on phone and desktop |
| [ ] P3-STORY-02 | First story | The Amur Falcon crossing (if the WII partnership agrees) or a public-track alternative, with expert-checked captions in English and Hindi | 01 | 2 + expert time | Approved by the partner or reviewer |
| [ ] P3-CLIP-01 | Share clips | WebCodecs + `mp4-muxer`; 10 s at 720p; credits burned in; GIF fallback where WebCodecs is missing | P1-WLAYER-01 | 2.5 | Clip exports in < 20 s on a laptop; credits visible |
| [ ] P3-I18N-01 | Hindi | `paraglide-js`; all UI strings; reason templates; species names from eBird taxonomy where available; native-speaker review | — | 3 | 100% of strings translated; reviewer sign-off |
| [ ] P3-LAUNCH-01 | Launch kit | Press kit (screenshots, 30 s clip, one-page explainer), social posts, posts to birding groups, Bird Count India announcement if agreed | all above | 2 | Published 15 Sep |
| [ ] P3-LAUNCH-02 | Season monitoring | Weekly check of the outlook against the eBird API presence proxy and feedback; log notable hits and misses | P3-OUTLOOK-01 | 0.5 per week | Log in `docs/season/2027-autumn.md` |
| [ ] P3-REVIEW-01 | Season review | After the December eBird release: full skill scores for autumn 2027, what worked, what didn't, plan for Phase 4 | P2-OUTUI-04 | 2 | Published on `/skill` and the blog by 15 Dec 2027 (**Gate C**) |

**Phase 3 total:** about 20 focus days plus weekly monitoring.

---

## 9. Phase 4 — Grow (from Dec 2027)

Pick items each season based on feedback and skill scores. Each gets full task rows here when scheduled.

| ID | Item | Notes |
| --- | --- | --- |
| P4-ALERTS | Site alerts | Web Push via a Cloudflare Worker + D1 for subscriptions; alerts when a followed place has a Big night forecast. May need Workers Paid ($5/month). |
| P4-EMBED | Embeds and export | `/embed` route with a minimal UI; CSV/GeoJSON download of outlook grids (eBird terms included in every download) |
| P4-I18N | More languages | Bengali, Tamil, Malayalam, Marathi |
| P4-AIFS | Model comparison | ECMWF AIFS as a second forecast; show where IFS and AIFS disagree |
| P4-MODEL-V2 | Spatio-temporal model | A§10.9; train on free GPU notebooks; ships only if it beats v1 |
| P4-SPECIES-MODELS | Species outlooks | Light models for flagships with enough data |
| P4-NOCMIG | Night-sound network | Volunteers record night flight calls; BirdNET detections become a second, radar-like signal for verification |
| P4-FLYWAYS | More flyways | Extend `R25`/`O25` west (Middle East) and east (South-East Asia) where data allows |

---

## 10. Definition of done

A task is done when **all** of these are true:

- [ ] Code merged to `main` with tests; CI green.
- [ ] Any change to a published file format went through a schema change (rule 1).
- [ ] Runs within `MemoryMax=10G` on the VM (pipeline tasks).
- [ ] Meets the performance budget (web tasks).
- [ ] Privacy tests pass.
- [ ] ARCHITECTURE.md updated if behaviour or design changed.
- [ ] The task's box is ticked in this file.

---

## 11. Release checklist

Use for every public release (15 Feb 2027, 15 Sep 2027 and later).

- [ ] All gate criteria met and recorded in § 14.
- [ ] Pipeline healthchecks all green for the last 7 days.
- [ ] `manifest.json` fresh; stale banner tested by pausing the pipeline on a preview.
- [ ] Lighthouse mobile: performance ≥ 80, accessibility ≥ 95.
- [ ] `/data` credits complete; share clips show credits.
- [ ] Sensitive-species test run on production data.
- [ ] Backups restored successfully in the last 30 days.
- [ ] Partners have seen and approved anything that uses their data.
- [ ] Tag the release `vYYYY.MM` and write release notes.

---

## 12. Risk register

| Risk | Likelihood | Impact | Mitigation | Owner |
| --- | --- | --- | --- | --- |
| eBird Basic Dataset approval slow or refused | Medium | High | Request in week 1; go through Bird Count India; Phase 1 needs only the API | @vivek |
| Outlook not better than baselines | Medium | High | Gate B fallback (A§10.4); publish skill honestly; improve coverage mask | @vivek |
| Oracle changes Always Free again or reclaims the VM | Medium | Medium | PAYG account; rebuild script; backups; fallback hosts in A§15 | @vivek |
| No A1 capacity in Indian regions | Medium | Low | Retry script; any region works since nothing is user-facing | @vivek |
| Wind layer on the globe too slow | Medium | Medium | Spike S1 early; Mercator fallback | @vivek |
| Exposing sensitive species or tagged birds | Low | Very high | Pipeline filters + CI tests + partner review | @vivek |
| Phase 1 runs late for spring | Medium | Medium | Cut list in § 6.8 | @vivek |
| Single maintainer burnout | Medium | High | Automate everything; recruit 2 co-maintainers after Gate A; keep scope to this plan | @vivek |

---

## 13. Templates

### 13.1 Email to eBird (P0-DATA-02)

> **Subject:** Non-commercial migration visualisation for South Asia using the eBird API
>
> Hello eBird team,
>
> I'm building Pankhawa, a free, open-source and ad-free web map that shows how wind affects bird migration across India and the Central Asian Flyway. It will never be commercial.
>
> I'd like to use the eBird API to show recent sightings of migrant species, aggregated to 0.5° grid cells so no exact locations or sensitive species are exposed. This means about 800 requests a day (one `data/obs/{region}/recent` call per Indian district and neighbouring-country region, throttled to one request per second, once daily).
>
> I've also requested the eBird Basic Dataset for India and neighbouring countries to train a migration outlook, which would credit eBird and the Cornell Lab everywhere.
>
> Is this level of API use acceptable? I'm happy to adjust the design to whatever you prefer.
>
> Thank you,
> Vivek

### 13.2 Email to partners (P0-DATA-07)

> **Subject:** A free migration-and-wind map for India — would you like to be involved?
>
> Hello [name],
>
> I'm building Pankhawa, a free, open-source web map that shows live winds at bird-flight heights together with migration across India. It will include a three-night "migration outlook" trained on eBird data, with a public page showing how accurate it is.
>
> I'd value [Bird Count India's / the Amur Falcon tracking team's] involvement in one of these ways:
>
> - reviewing the migrant species list and the outlook's validation, with co-credit;
> - sharing [tracks / guidance], with any embargo or coarsening you need. Nothing would be published without your approval.
>
> The first version (wind and recent sightings) launches for spring migration in February 2027. A short plan is at [link to the repo].
>
> Best wishes,
> Vivek

### 13.3 ADR template (`docs/adr/NNN-title.md`)

```markdown
# ADR-NNN: <decision>

- Status: proposed | accepted | superseded by ADR-MMM
- Date: YYYY-MM-DD

## Context
What problem, what constraints, what the spike found (numbers).

## Decision
What we do.

## Consequences
What gets easier, what gets harder, what we must watch.

## Alternatives considered
Each with the reason it lost.
```

---

## 14. Decision log

Record every gate result, external reply and significant decision here (newest first).

| Date | Decision or event | Link |
| --- | --- | --- |
| 2026-12-03 | Name chosen: **Pankhawa** (pankh + hawa, "wings on the wind"). Domain to be bought in P0-SETUP-01. | — |
| 2026-12-03 | Budget ceiling set at $15/month; expected ~$1/month. | ARCHITECTURE § 17 |
| 2026-12-03 | Infrastructure: Oracle A1 VM designed for 2 OCPU / 12 GB + Cloudflare Pages and R2. | ADR-002, ADR-010 |