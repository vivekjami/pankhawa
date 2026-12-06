# Runbook: a free tier changes (Oracle, Cloudflare, healthchecks.io)

1. Read the announcement for the exact change and its date.
2. Work out which part is affected: compute (Oracle VM), storage and requests (R2), hosting (Pages), pings.
3. Cheapest fallbacks, in order:
   - Oracle VM gone: any small VPS (2 vCPU / 4 GB is enough for the 25 km product; the 12 GB VM was for headroom).
     Follow step 4 of `vm-down.md`.
   - R2 not free: the bucket is plain S3, so point `R2_*` variables at Backblaze B2 or similar and set
     `PUBLIC_DATA_BASE` for the web build. Paths do not change.
   - Pages not free: the site is a static folder; Netlify and GitHub Pages both serve it.
4. Update `ARCHITECTURE.md` §7 and the cost table, and note it in the ADR log.
