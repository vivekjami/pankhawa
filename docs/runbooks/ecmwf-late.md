# Runbook: ECMWF run is late or missing

**Symptom:** healthchecks.io alert for `wind`, or the site shows the "data is N hours old" banner.

1. Check the run is really missing: open
   `https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com/<YYYYMMDD>/<HH>z/ifs/0p25/oper/`
   (or the Google mirror `https://storage.googleapis.com/ecmwf-open-data/...`). Runs appear all at once,
   00/12 UTC about 7 h 34 min after base time and 06/18 UTC about 6 h 27 min after (ADR-011).
2. If it is under 9 h late, do nothing: the timer retries every cycle.
3. After 9 h the job falls back to GFS by itself (see `choose_run` in `wind_job.py`). Check with
   `journalctl -u pankhawa-wind -n 100` that it logged the fallback.
4. To force a run: `sudo -u pankhawa uv run pankhawa wind` in `/srv/pankhawa/app/pipeline`.
5. If both sources are down, leave it. The site keeps serving the last manifest and shows the banner
   once it is over 18 h old. Post a note on the status line in `/about` if it lasts a day.
