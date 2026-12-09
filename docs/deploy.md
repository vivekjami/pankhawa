# Deploying Pankhawa

Three stages, each one working before the next starts. Everything here is on a free plan.

| Stage | What runs where | Data | Status |
| --- | --- | --- | --- |
| 1 | Website on **Vercel** | Sample data bundled into the site (`/sample`) | Ready |
| 2 | Website on Vercel, data on **Cloudflare R2** | Real files in the `pankhawa-data` bucket | Needs a Cloudflare account |
| 3 | Pipeline on an **Oracle Cloud** Always Free VM, publishing to R2 on timers | Live, updates itself | Needs an Oracle account |

Vercel stands in for Cloudflare Pages (ARCHITECTURE §4.2). Nothing in the app depends on which one hosts it: the site is plain static files from `adapter-static`.

---

## Stage 1: the website on Vercel, with sample data

`apps/web/vercel.json` builds with `pnpm build:demo`, which runs `vite build` and then copies `data/sample` into the output at `/sample`. Output directory: `build` (inside `apps/web`).

1. Sign in at <https://vercel.com> with your GitHub account (Hobby plan, free, non-commercial).
2. **Add New → Project**, pick the `vivekjami/pankhawa` repository, **Import**.
3. Set **Root Directory** to `apps/web` and **Framework Preset** to *Other*. Keep *Include files outside the root directory in the Build Step* on (the default): the build reads `data/sample` and the workspace lockfile. If Vercel suggests a multi-service setup, decline it: the pipeline is a scheduled job, not a web service. `apps/web/vercel.json` sets the install command, build command and output directory, so leave those fields empty.
4. No environment variables are needed for this stage. **Deploy**.
5. Name the project `pankhawa` so the address is `https://pankhawa.vercel.app`. If that name is taken, note the address Vercel gives you: stage 2 needs it.

Every push to `main` now redeploys; every branch push gets a preview URL.

**Check it:** the globe opens on South Asia with moving wind, the outlook glow over India, sighting hotspots and three tagged-bird routes. The time bar says *Sample data*. Map tiles load through HTTP range requests; if the basemap is blank, open the browser console and look for a failed `southasia.pmtiles` request.

> The bundled sample is a fixed snapshot (3–7 Dec 2026). It never updates.

---

## Stage 2: real data on Cloudflare R2

The pipeline already knows how to upload (`pipeline/pankhawa/publish/r2.py`): immutable files first, `v1/manifest.json` last, with the cache headers from ARCHITECTURE §8.2.

### 2a. Bucket and public address

1. Sign up at <https://dash.cloudflare.com> (free). R2 needs a payment method on file, but the free allowance (10 GB stored, 1 M writes and 10 M reads a month, no egress fees) covers this project many times over. Set a billing alert anyway.
2. **R2 → Create bucket** `pankhawa-data` (location: Asia-Pacific). Create a second, private bucket `pankhawa-backup` for stage 3.
3. Public access for `pankhawa-data`, one of:
   - **r2.dev subdomain** (Settings → Public access → Allow). Fine to start, but rate-limited and not meant for production.
   - **Custom domain** `data.<your-domain>` (needs the domain's DNS on Cloudflare; ARCHITECTURE §4.4). Use this before telling anyone about the site.
4. **Settings → CORS policy**: paste `infra/cloudflare/r2-cors.json`. Put your real Vercel address in `AllowedOrigins` first. The map reads PMTiles with `Range` requests, so `Range` must stay in `AllowedHeaders`.
5. **R2 → Manage API tokens → Create token**: *Object Read & Write*, scoped to `pankhawa-data` only. Keep the Access Key ID, Secret and your Account ID.

### 2b. First upload (from your laptop)

```bash
cd pipeline
cat > .env <<'EOF'
R2_ACCOUNT_ID=...
R2_ACCESS_KEY_ID=...
R2_SECRET_ACCESS_KEY=...
PUBLIC_BASE_URL=https://<your data address>
BASE_DIR=/tmp/pankhawa        # local working folder for this one-off
EOF
uv run pankhawa doctor        # on a laptop it also warns about missing timers; look at the R2 line
uv run pankhawa wind-backfill --days 3 --dry-run   # see what it would do
uv run pankhawa wind-backfill --days 3
uv run pankhawa wind          # latest run + manifest
```

`.env` is git-ignored; never commit it.

Basemap: build the tiles with `infra/tiles/extract.sh` (the full extract is about 460 MB) and upload the output folder to the bucket under `tiles/` with immutable cache headers (`Cache-Control: public, max-age=31536000, immutable`), for example with `rclone` or the R2 dashboard.

### 2c. Point the site at R2

1. Vercel → Project → **Settings → Environment Variables**: `PUBLIC_DATA_BASE` = `https://<your data address>` (no trailing slash), for Production and Preview.
2. **Redeploy**. With `PUBLIC_DATA_BASE` set, the build skips the sample bundle, and the page's Content Security Policy allows that origin (`svelte.config.js` reads it at build time).

**Check it:** the time bar shows *Updated N h ago* instead of *Sample data*; the browser's Network tab shows requests going to your data address.

Sightings stay empty until `data/reference/migrants.csv` has been reviewed by a bird expert (the sightings job refuses to run without it). Tracks stay empty until a real study is connected (Phase 2).

---

## Stage 3: the pipeline on Oracle Cloud

The VM runs the jobs on systemd timers (wind every 6 h, sightings daily, retention, doctor and backup); ARCHITECTURE §4.1 and §7.

1. Sign up for Oracle Cloud (Always Free; a pay-as-you-go account avoids idle reclaiming, with a $1 budget alert). Home region: one with Arm capacity, e.g. Mumbai or Hyderabad.
2. Create **VM.Standard.A1.Flex, 2 OCPU / 12 GB**, Ubuntu 24.04 aarch64, plus a block volume. Do not go above 2 OCPU / 12 GB (Oracle cut the free allowance in June 2026).
3. SSH in and run `sudo bash setup.sh` from `infra/oracle/` (hardening, user `pankhawa`, volume, repo, `uv`).
4. Put the stage 2 secrets in `/etc/pankhawa/env` (mode 600), plus one healthchecks.io ping URL per job (free plan) so a missed run emails you.
5. `bash /srv/pankhawa/app/infra/oracle/deploy.sh` installs and enables the timers.
6. Once: `sudo -u pankhawa /srv/pankhawa/app/.venv/bin/pankhawa wind-backfill` builds the 30-day scrubber history.

**Check it:** `systemctl list-timers 'pankhawa-*'`, then `pankhawa doctor`. After 24 hours the site's time bar should never say more than about 7 hours old. Runbooks for when it does are in `docs/runbooks/`.

---

## Costs and limits to watch

| Service | Free allowance that matters | What happens if exceeded |
| --- | --- | --- |
| Vercel Hobby | 100 GB bandwidth a month; non-commercial use only | Deploys pause until the next month |
| Cloudflare R2 | 10 GB stored, 10 M reads a month, egress free | Billed at small per-GB rates (alert set in 2a) |
| Oracle Always Free | 2 OCPU / 12 GB Arm, 200 GB block | Over-limit instances are stopped, then deleted |
| healthchecks.io | 20 checks | — |
