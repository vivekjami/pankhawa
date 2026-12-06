# Runbook: the Oracle VM is down

**Symptom:** no pings from any job; `ssh` fails. The site and data keep working (static files on R2).

1. Look at the instance in the OCI console. If it is stopped, start it. If it is "terminated",
   go to step 4.
2. After boot, systemd timers resume by themselves. Run `pankhawa doctor` and then
   `pankhawa wind-backfill --days 2` to fill any gap (it is resumable).
3. Idle reclaim: OCI can reclaim Always Free instances that stay idle. The wind timers keep CPU use up;
   if reclaim keeps happening, see `free-tier-change.md`.
4. Rebuild: create a new Ampere/AMD Always Free VM, run `infra/oracle/setup.sh`, restore `state.db`
   from restic (`restic -r <repo> restore latest --target /srv/pankhawa --include state.db`), then
   `infra/oracle/deploy.sh`. The R2 contents are untouched, so no data is lost.
