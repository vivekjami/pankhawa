#!/usr/bin/env bash
# Deploy the pipeline on the VM (P1-PIPE-05): pull, install dependencies, install systemd units.
# Run on the VM as a sudo-capable user:  bash /srv/pankhawa/app/infra/oracle/deploy.sh
# Kept manual on purpose (ARCHITECTURE §4.3).
set -euo pipefail

APP=/srv/pankhawa/app
# Timers to enable. Add `backup` and `doctor` when P1-OPS-01 / P1-OPS-02 land.
TIMERS="${TIMERS:-wind outlook sightings retention}"

sudo -u pankhawa git -C "$APP" pull --ff-only
(cd "$APP/pipeline" && sudo -u pankhawa /usr/local/bin/uv sync --frozen)

for t in $TIMERS; do
  sudo install -m 644 "$APP/infra/oracle/systemd/pankhawa-$t.service" /etc/systemd/system/
  sudo install -m 644 "$APP/infra/oracle/systemd/pankhawa-$t.timer" /etc/systemd/system/
done
sudo systemctl daemon-reload
for t in $TIMERS; do
  sudo systemctl enable --now "pankhawa-$t.timer"
done

systemctl list-timers 'pankhawa-*' --no-pager
