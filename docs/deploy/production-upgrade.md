# Production Upgrade & Hardening Runbook (Agent-Executable)

This runbook updates an existing production deployment of **Komik** (native FastAPI under `systemd` + Suwayomi in Docker + Cloudflare Tunnel + Cloudflare Pages) with the security fixes, `is_admin` role separation, and admin invite-code generator.

> **Do not run `backend/deploy/install-backend.sh` blindly on an existing production host** — that script overwrites `/etc/komik/backend.env` with template defaults. Follow the non-destructive steps below instead.

---

## Target Paths (Verify Before Running)

- Repo checkout: `REPO_DIR` (e.g. `/home/swanster/projects/komik`)
- Installed backend: `/opt/komik/backend` (owned by `komik:komik`)
- Backend env file: `/etc/komik/backend.env`
- SQLite database: `/var/lib/komik/komik.db`
- Systemd unit: `komik-backend.service`
- Suwayomi container: `komik-suwayomi` via `docker-compose.yml`

---

## Step 0 — Pre-flight & Backups

```bash
set -euo pipefail

REPO_DIR="${REPO_DIR:-/home/swanster/projects/komik}"
BACKUP_TAG="$(date +%F-%H%M%S)"

cd "$REPO_DIR"
git status -sb

# 1. Back up the SQLite database (include WAL/SHM if present) and env file.
sudo cp -a /var/lib/komik/komik.db "/var/lib/komik/komik.db.bak-${BACKUP_TAG}"
if [ -f /etc/komik/backend.env ]; then
  sudo cp -a /etc/komik/backend.env "/etc/komik/backend.env.bak-${BACKUP_TAG}"
fi
```

---

## Step 1 — Pull Latest Code & Rebind Suwayomi Port to Loopback

Ensure `docker-compose.yml` binds Suwayomi to `127.0.0.1:4567:4567` (not `0.0.0.0:4567`).

```bash
cd "$REPO_DIR"
git pull --ff-only

docker compose up -d
docker compose ps
```

Verify port `4567` is only bound to `127.0.0.1`:

```bash
ss -tulnp | grep ':4567'
# Expected local address: 127.0.0.1:4567
```

---

## Step 2 — Update `/opt/komik/backend` (Preserve `/var/lib/komik` and `/etc/komik/backend.env`)

```bash
cd "$REPO_DIR"

sudo cp -a backend/app /opt/komik/backend/
sudo cp backend/pyproject.toml backend/uv.lock backend/run.sh /opt/komik/backend/
sudo chown -R komik:komik /opt/komik/backend

# Sync Python dependencies in case lockfile changed (safe/idempotent).
cd /opt/komik/backend
sudo -u komik bash -c 'PATH="/opt/komik/backend/.venv/bin:/usr/local/bin:/usr/bin:$PATH" uv pip install --python .venv/bin/python -r <(uv export --no-hashes)'
```

---

## Step 3 — Ensure Security Env Vars in `/etc/komik/backend.env`

Check `/etc/komik/backend.env` and ensure these keys are set (keep your existing `CORS_ORIGINS`, `SUWAYOMI_*`, `PROXY_ALLOWED_HOSTS`, and `KOMIK_DB_PATH=/var/lib/komik/komik.db`):

```bash
sudo grep -E '^(KOMIK_DB_PATH|CORS_ORIGINS|KOMIK_ALLOW_REGISTRATION|KOMIK_REQUIRE_INVITE|KOMIK_COOKIE_SECURE)=' /etc/komik/backend.env || true
```

Append any missing hardening variables (adjust if already present):

```bash
sudo python3 - <<'PY'
from pathlib import Path

env_path = Path("/etc/komik/backend.env")
lines = env_path.read_text().splitlines() if env_path.exists() else []
existing_keys = {
    line.split("=", 1)[0].strip()
    for line in lines
    if line.strip() and not line.strip().startswith("#") and "=" in line
}

desired = {
    "KOMIK_ALLOW_REGISTRATION": "true",
    "KOMIK_REQUIRE_INVITE": "true",
    "KOMIK_COOKIE_SECURE": "true",
}

added = [f"{k}={v}" for k, v in desired.items() if k not in existing_keys]
if added:
    lines.extend(["", "# Security & invite-only registration"] + added)
    env_path.write_text("\n".join(lines) + "\n")
    print("Added:", added)
else:
    print("All required keys already present.")
PY

sudo chmod 0640 /etc/komik/backend.env
sudo chown root:komik /etc/komik/backend.env
```

> **Note**: Keep `KOMIK_INVITE_CODE` unset/empty if you want to manage invite links dynamically in the Settings UI.

---

## Step 4 — Restart Backend & Verify DB Migration

```bash
sudo systemctl restart komik-backend
sudo systemctl is-active komik-backend
sudo journalctl -u komik-backend -n 30 --no-pager
```

Verify health and automatic schema migration (`is_admin` column + `invite_codes` table):

```bash
curl -fsS http://127.0.0.1:8000/api/health
echo

sudo sqlite3 /var/lib/komik/komik.db ".tables"
sudo sqlite3 /var/lib/komik/komik.db "SELECT id, username, is_admin, created_at FROM users ORDER BY id;"
```

- If multiple users already existed before this upgrade, confirm **only your owner account** has `is_admin = 1`. To adjust if needed:
  ```bash
  # Example: ensure only user id=1 is admin
  sudo sqlite3 /var/lib/komik/komik.db "UPDATE users SET is_admin = CASE WHEN id = 1 THEN 1 ELSE 0 END;"
  ```

---

## Step 5 — Backend Security Smoke Tests

Run these checks on the host against `http://127.0.0.1:8000`:

```bash
# 1. Previously unauthenticated routes MUST return 401
for path in \
  "/api/sources" \
  "/api/sources/s1" \
  "/api/catalog/browse" \
  "/api/manga/1" \
  "/api/chapter/1/pages" \
  "/api/proxy/image?url=https://cdn.mangadex.org/a.jpg"; do
  code=$(curl -s -o /dev/null -w "%{http_code}" "http://127.0.0.1:8000${path}")
  echo "GET ${path} -> ${code}"
  test "$code" = "401"
done

# 2. Unauthenticated extension install MUST return 401
code=$(curl -s -o /dev/null -w "%{http_code}" -X POST "http://127.0.0.1:8000/api/extensions/x.y/install")
echo "POST /api/extensions/x.y/install -> ${code}"
test "$code" = "401"

# 3. Registration info MUST require an invite once >= 1 user exists
curl -fsS http://127.0.0.1:8000/api/auth/registration-info
echo

# 4. Registration without an invite code MUST return 403
code=$(curl -s -o /dev/null -w "%{http_code}" -X POST "http://127.0.0.1:8000/api/auth/register" \
  -H "Content-Type: application/json" \
  -d '{"username":"smoke_blocked","password":"Password123!"}')
echo "POST /api/auth/register (no invite) -> ${code}"
test "$code" = "403"
```

---

## Step 6 — Rebuild & Redeploy Frontend (Cloudflare Pages)

- **If Cloudflare Pages is connected to GitHub**: pushing this commit triggers a new build automatically. Verify `BACKEND_URL` is configured in Pages → Settings → Environment variables.
- **If deploying directly from the host**:

```bash
cd "$REPO_DIR/frontend"
npm ci
BACKEND_URL="https://<your-tunnel-hostname>" npm run pages:build
CLOUDFLARE_API_TOKEN="<your-cloudflare-pages-token>" npm run pages:deploy
```

---

## Step 7 — Post-Deploy Verification

1. Verify Cloudflare Tunnel (`/etc/cloudflared/config.yml`) only exposes `http://localhost:8000` (never port `4567`).
2. *(Recommended)* In Cloudflare Dashboard → Security → WAF → Rate limiting rules, add rate limiting for `/api/auth/login` and `/api/auth/register`.
3. Open your live site in a browser:
   - Log in with your admin account.
   - Open **Settings** → verify **Friend Invite Codes** is visible → generate a `1 use` invite link.
   - Open `/register` in an incognito window **without** an invite code → confirm registration fails.
   - Open the generated `/register?invite=...` link in an incognito window → confirm invite code auto-fills, friend account registers cleanly, and **Browse** is hidden for that friend account.

---

## Rollback (If Needed)

```bash
# Replace <TAG> with BACKUP_TAG from Step 0 and <PREV_COMMIT> with the prior git SHA
cd "$REPO_DIR"
git checkout <PREV_COMMIT>
sudo cp -a backend/app /opt/komik/backend/
sudo chown -R komik:komik /opt/komik/backend
sudo cp -a "/var/lib/komik/komik.db.bak-<TAG>" /var/lib/komik/komik.db
sudo chown komik:komik /var/lib/komik/komik.db
sudo cp -a "/etc/komik/backend.env.bak-<TAG>" /etc/komik/backend.env
sudo systemctl restart komik-backend
```
