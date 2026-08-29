# Deploying komik to Cloudflare Free

This guide walks you through putting the frontend on Cloudflare Pages
and exposing the FastAPI backend + Suwayomi through a Cloudflare
Tunnel. Cost: **$0** (within free-tier limits).

## Prerequisites

- A Cloudflare account (free): https://dash.cloudflare.com/sign-up
- The backend + Suwayomi docker-compose stack running on this host
  (already true).
- `cloudflared` installed (step 1 below).
- A Pages-compatible deploy path: either a GitHub repo with this
  code, OR `wrangler` set up locally with your Cloudflare API token.

## Step 1 — Install cloudflared

```bash
# Debian/Ubuntu
curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg \
  | sudo tee /usr/share/keyrings/cloudflare-main.gpg >/dev/null
echo 'deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared noble main' \
  | sudo tee /etc/apt/sources.list.d/cloudflared.list
sudo apt-get update && sudo apt-get install -y cloudflared

# Or: download a binary from
# https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/
```

Verify: `cloudflared --version`

## Step 2 — Create a Cloudflare Tunnel

```bash
cloudflared tunnel login
# A browser window opens. Pick your domain (or skip if you don't have one).

cloudflared tunnel create komik
# Writes /etc/cloudflared/<TUNNEL_ID>.json with the tunnel credentials.
```

Note the TUNNEL_ID.

## Step 3 — Route DNS to the tunnel

If you have a domain on Cloudflare (e.g. `example.com`):

```bash
cloudflared tunnel route dns komik backend.example.com
# Cloudflare creates a CNAME pointing at <UUID>.cfargotunnel.com.
```

If you don't have a domain, use the Cloudflare dashboard to add a
public hostname to the tunnel with a free Cloudflare-managed
subdomain.

## Step 4 — Configure the tunnel to point at the local backend

Create `/etc/cloudflared/config.yml`:

```yaml
tunnel: <TUNNEL_ID>
credentials-file: /etc/cloudflared/<TUNNEL_ID>.json

ingress:
  - hostname: backend.example.com   # or whatever you routed in step 3
    service: http://localhost:8000
  - service: http_status:404
```

Test:

```bash
cloudflared tunnel run komik
# In another terminal:
curl https://backend.example.com/api/health
# Should return 200.
```

Make it persistent (systemd):

```bash
sudo cloudflared service install
sudo systemctl enable --now cloudflared
```

## Step 5 — Create the Cloudflare API token

Visit https://dash.cloudflare.com/profile/api-tokens → Create Token →
Edit Cloudflare Pages template. Scope: Account → your account →
Pages → Edit. Save the token.

Put it in `frontend/.dev.vars` (gitignored) for local `pages:dev`:

```
CF_API_TOKEN=...your-token...
```

## Step 6 — Create the Cloudflare Pages project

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

## Step 6b — Alternative: direct deploy from this host

```bash
cd /home/swanster/projects/komik/frontend
BACKEND_URL=https://backend.example.com npm run pages:build
CLOUDFLARE_API_TOKEN=...your-token... npm run pages:deploy
```

`pages:deploy` uses `wrangler pages deploy .vercel/output/static
--project-name=komik`. It will create the project on first run.

## Step 7 — Update CORS to the deployed URL

Once Pages gives you a `https://komik.pages.dev` URL, add it to the
backend's `CORS_ORIGINS` env var in `docker-compose.yml`:

```yaml
- CORS_ORIGINS=["http://localhost:3000","https://komik.pages.dev"]
```

Then `docker compose up -d --build backend`.

## Step 8 — Smoke test

Open `https://komik.pages.dev` in any browser. Verify the home page
loads, Browse lists sources, Manga pages render.

## Local CF emulation (optional)

To run the Workers-runtime locally before pushing:

```bash
cd /home/swanster/projects/komik/frontend
BACKEND_URL=http://localhost:3000 npm run pages:build
npm run pages:dev
# Open http://127.0.0.1:8788
```

This is the closest simulation to production, short of actually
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

## Troubleshooting

- **"Application Error" on first visit**: open the Pages
  deployment logs in the CF dashboard; the most common cause is a
  missing `BACKEND_URL` env var or missing `nodejs_compat`
  compatibility flag.
- **Mixed-content warnings**: the backend MUST be HTTPS. That's what
  the tunnel gives you. Never point CF Pages at `http://localhost`.
- **CORS errors in the browser console**: the backend's
  `CORS_ORIGINS` must include the exact Pages origin (with protocol
  and trailing slash handling).
- **Slow first navigation**: the first request after a deploy is
  cold; subsequent are <100ms.
- **`pages:dev` returns 404 for every route**: make sure you
  point at `.vercel/output/static` (not `.vercel/output`) and that
  `--compatibility-flag=nodejs_compat` is set.
