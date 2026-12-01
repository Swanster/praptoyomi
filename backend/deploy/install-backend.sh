#!/usr/bin/env bash
# Install the Komik FastAPI backend as a native (non-docker) process
# supervised by systemd. Run on the target host (e.g. the NUC) as
# the user that will own /opt/komik (typically root, or any user with
# sudo for the systemd step).
#
# Usage:  sudo ./install-backend.sh
#
# Idempotent: re-running stops, reconfigures, and starts the service.

set -euo pipefail

REPO="${REPO:-/home/swanster/projects/komik}"
INSTALL_DIR="/opt/komik/backend"
SERVICE_USER="komik"
ENV_FILE="/etc/komik/backend.env"
DB_DIR="/var/lib/komik"

# 1. Create the service user (no shell, no home directory) the first
#    time; subsequent runs leave it alone.
if ! id -u "$SERVICE_USER" >/dev/null 2>&1; then
  useradd --system --shell /usr/sbin/nologin --home-dir "$INSTALL_DIR" "$SERVICE_USER"
fi

# 2. Lay out the install dir. We copy rather than symlink so the
#    service does not break if the working tree moves.
mkdir -p "$INSTALL_DIR"
cp -a "$REPO/backend/app"      "$INSTALL_DIR/"
cp    "$REPO/backend/pyproject.toml" "$INSTALL_DIR/"
cp    "$REPO/backend/uv.lock"   "$INSTALL_DIR/"
cp    "$REPO/backend/run.sh"    "$INSTALL_DIR/"

# 3. Persist the database file outside the install dir so a
#    re-install doesn't wipe the user's library / progress.
mkdir -p "$DB_DIR"
chown -R "$SERVICE_USER":"$SERVICE_USER" "$DB_DIR" "$INSTALL_DIR"

# 4. Seed the env file. KOMIK_DB_PATH points at the persistent dir.
install -d -m 0755 /etc/komik
cat > "$ENV_FILE" <<'EOF'
# Komik FastAPI backend env. Edit and restart: sudo systemctl restart komik-backend
KOMIK_DB_PATH=/var/lib/komik/komik.db
SUWAYOMI_API_URL=http://127.0.0.1:4567/api/graphql
SUWAYOMI_PAGE_BASE_URL=http://127.0.0.1:4567
# Add the Cloudflare Pages origin(s) you deploy to, comma-separated in
# JSON form. pydantic-settings v2 parses list[str] as JSON.
CORS_ORIGINS=["https://komik.pages.dev"]
PROXY_ALLOWED_HOSTS=["cdn.mangadex.org","uploads.mangadex.org","komiku.id","komikcast.id","komikstation.com"]
KOMIK_COOKIE_SECURE=true
KOMIK_ALLOW_REGISTRATION=true
KOMIK_REQUIRE_INVITE=true
KOMIK_TRUST_PROXY_HEADERS=true
LOG_LEVEL=INFO
EOF
chmod 0640 "$ENV_FILE"

# 5. Create a venv and install dependencies. Requires `uv` on PATH.
if ! command -v uv >/dev/null; then
  echo "uv not found. Install it: https://docs.astral.sh/uv/getting-started/installation/" >&2
  exit 1
fi
cd "$INSTALL_DIR"
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r <(uv export --no-hashes)

# 6. Install the systemd unit.
install -m 0644 "$REPO/backend/deploy/komik-backend.service" \
  /etc/systemd/system/komik-backend.service

systemctl daemon-reload
systemctl enable komik-backend.service
systemctl restart komik-backend.service

echo
echo "Backend service installed and started."
echo "  Status :  systemctl status komik-backend"
echo "  Logs   :  journalctl -u komik-backend -f"
echo "  Env    :  $ENV_FILE  (edit + sudo systemctl restart komik-backend)"
