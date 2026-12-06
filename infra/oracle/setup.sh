#!/usr/bin/env bash
# Provision and harden the Pankhawa VM (P0-SETUP-05, ARCHITECTURE §4.1, §13, §15).
# Target: Ubuntu 24.04 aarch64 on Oracle Cloud (VM.Standard.A1.Flex, 2 OCPU / 12 GB).
# Run as a sudo-capable user:  sudo bash setup.sh
# Idempotent: safe to run again. Reads optional env vars:
#   VOLUME_DEV  block volume device   (default /dev/oracleoci/oraclevdb)
#   REPO_URL    git remote            (default https://github.com/vivekjami/pankhawa.git)
#   UV_VERSION  pinned uv release     (default 0.13.9)
set -euo pipefail

VOLUME_DEV="${VOLUME_DEV:-/dev/oracleoci/oraclevdb}"
REPO_URL="${REPO_URL:-https://github.com/vivekjami/pankhawa.git}"
UV_VERSION="${UV_VERSION:-0.13.9}"
BASE=/srv/pankhawa

if [[ $EUID -ne 0 ]]; then
  echo "Run with sudo." >&2
  exit 1
fi

log() { printf '\n==> %s\n' "$*"; }

log "Packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y \
  git build-essential libeccodes-dev python3.12 python3.12-venv sqlite3 restic \
  ufw fail2ban unattended-upgrades curl ca-certificates

log "Service user"
if ! id pankhawa >/dev/null 2>&1; then
  useradd --create-home --shell /bin/bash pankhawa
fi

log "Block volume at $BASE"
mkdir -p "$BASE"
if ! mountpoint -q "$BASE"; then
  if [[ ! -b "$VOLUME_DEV" ]]; then
    echo "Block device $VOLUME_DEV not found. Attach the 150 GB volume, or set VOLUME_DEV." >&2
    exit 1
  fi
  if ! blkid "$VOLUME_DEV" >/dev/null 2>&1; then
    mkfs.ext4 -L pankhawa "$VOLUME_DEV"   # only a brand-new, empty volume reaches this line
  fi
  UUID_="$(blkid -s UUID -o value "$VOLUME_DEV")"
  if ! grep -q "$UUID_" /etc/fstab; then
    echo "UUID=$UUID_ $BASE ext4 defaults,nofail,discard 0 2" >> /etc/fstab
  fi
  mount "$BASE"
fi

log "Directories (ARCHITECTURE §4.1)"
for d in app raw work parquet zarr models publish logs; do
  mkdir -p "$BASE/$d"
done
chown -R pankhawa:pankhawa "$BASE"

log "Secrets file"
mkdir -p /etc/pankhawa
if [[ ! -f /etc/pankhawa/env ]]; then
  install -m 600 -o pankhawa -g pankhawa /dev/null /etc/pankhawa/env
fi
chown pankhawa:pankhawa /etc/pankhawa/env
chmod 600 /etc/pankhawa/env

log "uv $UV_VERSION"
if ! command -v uv >/dev/null 2>&1 || ! uv --version | grep -q "$UV_VERSION"; then
  curl -LsSf "https://astral.sh/uv/${UV_VERSION}/install.sh" | env UV_INSTALL_DIR=/usr/local/bin UV_NO_MODIFY_PATH=1 sh
fi

log "Repository"
if [[ ! -d "$BASE/app/.git" ]]; then
  sudo -u pankhawa git clone "$REPO_URL" "$BASE/app"
fi

log "SSH: keys only"
cat > /etc/ssh/sshd_config.d/99-pankhawa.conf <<'CONF'
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
CONF
sshd -t
systemctl reload ssh

log "Firewall: deny inbound except SSH (also restrict 22 to your IP in the OCI security list)"
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp
ufw --force enable

log "fail2ban and unattended upgrades"
systemctl enable --now fail2ban
cat > /etc/apt/apt.conf.d/20auto-upgrades <<'CONF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
CONF
systemctl enable --now unattended-upgrades

log "Done"
df -h "$BASE"
echo "Next: put secrets in /etc/pankhawa/env, then run $BASE/app/infra/oracle/deploy.sh"
