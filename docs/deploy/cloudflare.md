# Deploying komik to Cloudflare Free

This guide walks you through putting the frontend on Cloudflare Pages
and exposing the FastAPI backend + Suwayomi through a Cloudflare
Tunnel. Cost: **$0** (within free-tier limits).

## Architecture on the host

| Piece | Where it runs | Why |
|---|---|---|
| Frontend (Next.js) | Cloudflare Pages | Edge-rendered, free, no host CPU used. |
| FastAPI backend | Native `uvicorn` under `systemd` | Plain Python; no reason for docker. |
| Suwayomi (manga source) | Docker container | Only piece that ships as a Java jar inside a Debian image; no upstream binary. |
| `cloudflared` (tunnel) | Native binary, `systemd` | One process, no container needed. |

`docker-compose.yml` in this repo now only runs Suwayomi. The backend
is installed by `backend/deploy/install-backend.sh`.

## Prerequisites

- A Cloudflare account (free): https://dash.cloudflare.com/sign-up
- This repo's code on the target host.
- `docker` and `docker compose` (for Suwayomi only).
- `uv` (Python package manager). Install:
  `curl -LsSf https://astral.sh/uv/install.sh | sh`
- A Pages-compatible deploy path: a GitHub repo with this code, OR
  `wrangler` set up locally with your Cloudflare API token.

## Step 1 — Start Suwayomi (docker)

From the repo root:

```bash
docker compose up -d
docker compose ps   # expect: komik-suwayomi   Up
curl http://localhost:4567 -i | head   # 405 expected (it only accepts POST on /api/graphql)
```

Verify GraphQL is reachable:

```bash
curl -sS -X POST http://localhost:4567/api/graphql \
  -H 'Content-Type: application/json' \
  -d '{"query":"{ extensionStores { nodes { name } } }"}'
```

## Step 2 — Install the backend natively

```bash
cd /path/to/komik
sudo ./backend/deploy/install-backend.sh
```

What this does:
- Creates a `komik` system user (no shell, no home).
- Copies the backend to `/opt/komik/backend/`.
- Creates a venv at `/opt/komik/backend/.venv` and installs deps
  (matches `uv.lock`).
- Writes env to `/etc/komik/backend.env` (mode 0640). **Edit it now
  to set `CORS_ORIGINS`** to your future Pages origin.
- Installs `komik-backend.service` into systemd and starts it.

Verify:

```bash
systemctl status komik-backend
curl -sS http://localhost:8000/api/sources | head -c 200
```

Logs:

```bash
journalctl -u komik-backend -f
```

To update after pulling new code:

```bash
cd /path/to/komik
sudo ./backend/deploy/install-backend.sh
# (script restarts the service; re-runs uv pip install)
```

## Step 3 — Install cloudflared

```bash
curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg \
  | sudo tee /usr/share/keyrings/cloudflare-main.gpg >/dev/null
echo 'deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared noble main' \
  | sudo tee /etc/apt/sources.list.d/cloudflared.list
sudo apt-get update && sudo apt-get install -y cloudflared
```

Verify: `cloudflared --version`

## Step 4 — Create a Cloudflare Tunnel

```bash
cloudflared tunnel login
# A browser window opens. Pick your domain (or skip if you don't have one).

cloudflared tunnel create komik
# Writes /etc/cloudflared/<TUNNEL_ID>.json with the tunnel credentials.
```

Note the TUNNEL_ID.

## Step 5 — Route DNS to the tunnel

If you have a domain on Cloudflare (e.g. `example.com`):

```bash
cloudflared tunnel route dns komik backend.example.com
# Cloudflare creates a CNAME pointing at <UUID>.cfargotunnel.com.
```

If you don't have a domain, use the Cloudflare dashboard to add a
public hostname to the tunnel with a free Cloudflare-managed
subdomain.

## Step 6 — Configure the tunnel to point at the local backend

Create `/etc/cloudflared/config.yml`:

```yaml
tunnel: <TUNNEL_ID>
credentials-file: /etc/cloudflared/<TUNNEL_ID>.json

ingress:
  - hostname: backend.example.com   # or whatever you routed in step 5
    service: http://localhost:8000  # the native backend from step 2
  - service: http_status:404
```

Test:

```bash
cloudflared tunnel run komik
# In another terminal:
curl https://backend.example.com/api/sources | head -c 200
# Should return JSON.
```

Make it persistent:

```bash
sudo cloudflared service install
sudo systemctl enable --now cloudflared
```

## Step 7 — Create the Cloudflare API token

Visit https://dash.cloudflare.com/profile/api-tokens → Create Token →
Edit Cloudflare Pages template. Scope: Account → your account →
Pages → Edit. Save the token.

Put it in `frontend/.dev.vars` (gitignored) for local `pages:dev`:

```
CF_API_TOKEN=...your-token...
```

## Step 8 — Create the Cloudflare Pages project

Easiest path: GitHub.

1. Push this repo to GitHub.
2. Cloudflare dashboard → Workers & Pages → Create application → Pages
   → Connect to Git → pick the repo.
3. Build settings:
   - Framework preset: **Next.js**
   - Build command: `cd frontend && npm install && npm run pages:build`
   - Build output directory: `frontend/.vercel/output/static`
   - Environment variables:
     - `BACKEND_URL` = `https://backend.example.com` (the tunnel hostname)
     - `NODE_VERSION` = `20`
   - Compatibility flags (under "Settings → Functions → Compatibility
     flags"): `nodejs_compat`
4. Save and deploy.

Subsequent deploys happen automatically on every push.

## Step 8b — Alternative: direct deploy from this host

```bash
cd /home/swanster/projects/komik/frontend
BACKEND_URL=https://backend.example.com npm run pages:build
CLOUDFLARE_API_TOKEN=...your-token... npm run pages:deploy
```

`pages:deploy` uses `wrangler pages deploy .vercel/output/static
--project-name=komik`. It will create the project on first run.

## Step 9 — Update CORS to the deployed URL

Once Pages gives you a `https://komik.pages.dev` URL, add it to the
backend's env file on the host:

```bash
sudo nano /etc/komik/backend.env
# Change CORS_ORIGINS to include your Pages origin, e.g.:
#   CORS_ORIGINS=["https://komik.pages.dev"]
sudo systemctl restart komik-backend
```

## Step 10 — Smoke test

Open `https://komik.pages.dev` in any browser. Verify the home page
loads, Browse lists sources, Manga pages render.

## Local CF emulation (optional)

To run the Workers-runtime locally before pushing, on a host that
has both the backend running (step 2) and the frontend source:

```bash
cd /home/swanster/projects/komik/frontend
BACKEND_URL=http://localhost:8000 npm run pages:build
npm run pages:dev
# Open http://127.0.0.1:8788
```

This is the closest simulation to production short of actually
deploying.

## Costs and limits

- CF Pages free tier: 100k requests/day, 500 builds/month, 25 MB per file.
- Cloudflare Tunnel: unlimited bandwidth on Free.
- Backend host electricity: unchanged.
- **Total: $0/month.**

## Optional — custom domain

If you own a domain, add it to Cloudflare (free DNS hosting). In
Pages → Custom domains → Set up a custom domain → enter
`manga.example.com`. Cloudflare handles HTTPS automatically.

## Day-2 operations

```bash
# Tail backend logs
journalctl -u komik-backend -f

# Restart backend after config change
sudo systemctl restart komik-backend

# View Suwayomi logs
docker compose logs -f suwayomi

# Restart Suwayomi (after a new extension install fails etc.)
docker compose restart suwayomi

# Update the backend
cd /path/to/komik && git pull
sudo ./backend/deploy/install-backend.sh
```

## Troubleshooting

- **"Application Error" on first Pages visit**: open the Pages
  deployment logs in the CF dashboard; the most common cause is a
  missing `BACKEND_URL` env var or missing `nodejs_compat`
  compatibility flag.
- **Mixed-content warnings**: the backend MUST be HTTPS. That's what
  the tunnel gives you. Never point CF Pages at `http://localhost`.
- **CORS errors in the browser console**: the backend's
  `CORS_ORIGINS` must include the exact Pages origin (with protocol
  and trailing slash handling). See `/etc/komik/backend.env`.
- **Slow first navigation**: the first request after a Pages deploy
  is cold; subsequent are <100ms.
- **Backend 502 from the tunnel**: the native backend process may be
  down. `systemctl status komik-backend` and `journalctl -u
  komik-backend -n 50`.
- **`pages:dev` returns 404 for every route**: make sure you
  point at `.vercel/output/static` (not `.vercel/output`) and that
  `--compatibility-flag=nodejs_compat` is set.
- **Suwayomi is slow / OOMs**: cap is set to 768 MB via
  `JDK_JAVA_OPTIONS=-Xmx768m` in `docker-compose.yml`. Increase on
  hosts with more RAM.
