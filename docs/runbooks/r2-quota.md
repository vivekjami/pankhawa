# Runbook: R2 quota or cost warning

**Symptom:** Cloudflare warns about storage over 10 GB (free tier), or uploads start failing.

1. Check usage in the Cloudflare dashboard (R2 > pankhawa-data > Metrics).
2. Run `pankhawa retention --dry-run` and read what it would delete. Retention removes wind files older
   than 30 days that are not in the manifest, and day-old working files.
3. If the dry run looks right, run `pankhawa retention`. Wind PNGs are about 150 KB per frame and level.
4. If still near the limit, shorten the window in `publish/retention.py` (30 days) and the manifest builder
   together, or drop the `p700` level for old frames. Record the change in the ADR log.
5. Egress from R2 is free; storage operations are the thing to watch. Do not add a second writer.
