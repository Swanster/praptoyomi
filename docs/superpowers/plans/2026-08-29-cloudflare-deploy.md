# Cloudflare Free-Tier Deployment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move the Next.js frontend from a local Docker container to Cloudflare Pages (free tier), exposed over HTTPS, with the FastAPI backend + Suwayomi reachable through a Cloudflare Tunnel that also runs free.

**Architecture:** `@cloudflare/next-on-pages` builds the existing Next.js app into a Cloudflare Pages deployment. Server components, server actions, and `next/headers` continue to work in the edge runtime. The local docker-compose keeps Suwayomi + FastAPI; a `cloudflared` tunnel exposes FastAPI at a public HTTPS URL. CORS allows the Pages origin.

**Tech Stack:** Next.js 14.2.5, `@cloudflare/next-on-pages@^1.12.1` (older 1.x line is the last to support Next 14.2), `wrangler@^3`, Cloudflare Tunnel (`cloudflared`), Python 3.12 + FastAPI (unchanged).

## Global Constraints

- The app surface (`frontend/src`) is **edge-runtime-clean** (no `fs`/`Buffer`/Node-only APIs in user code); `next-on-pages` will run it in Workers.
- `lib/api.ts` is server-only and uses `next/headers`; that is supported by `next-on-pages`.
- Do **not** deploy the FastAPI backend or Suwayomi to Cloudflare — they stay on the host.
- The Cloudflare API token is **sensitive**. It lives in `frontend/.dev.vars` (gitignored) for local `pages:dev`, and as a GitHub Actions secret / Wrangler env var for production. Never commit it.
- The CF Pages URL the user picks (e.g. `komik.pages.dev`) becomes a new entry in `CORS_ORIGINS` on the backend; configure via env var, not code change.
- `next-on-pages` emits BOTH `.vercel/output/static/` (static assets) and `.vercel/output/functions/_worker.js/` (SSR Worker bundle). `wrangler pages deploy` must point at `.vercel/output` (the parent) — pointing at the static subdir would lose SSR.
- Tunnel ID and credentials JSON file are also secrets. Store under `cloudflared/` which is gitignored.

---

## Task 1: Add `next-on-pages` and wrangler dev deps

**Files:**
- Modify: `.gitignore` (root; add Cloudflare-specific entries)
- Modify: `frontend/package.json` (add devDeps + scripts)
- Create: `frontend/wrangler.toml`

**Interfaces:**
- New npm scripts (in `frontend/package.json`):
  - `pages:build`: `next-on-pages`
  - `pages:deploy`: `wrangler pages deploy .vercel/output --project-name=komik`
  - `pages:dev`: `next-on-pages --watch`
- New devDependencies: `@cloudflare/next-on-pages@^1.12.1`, `wrangler@^3`.

- [ ] **Step 1: Append Cloudflare-specific entries to `.gitignore` (root)**

Open the root `.gitignore` and append:

```
# Cloudflare
frontend/.dev.vars
frontend/.dev.vars.*
frontend/.vercel/
frontend/node_modules/.cache/wrangler/
cloudflared/
*.tunnel.json
```

- [ ] **Step 2: Install devDeps and add scripts**

From `frontend/`:

```bash
cd /home/swanster/projects/komik/frontend
npm install --save-dev @cloudflare/next-on-pages@^1.12.1 wrangler@^3
```

Then add these scripts to `frontend/package.json` (alongside the existing `dev`, `build`, `start`, `lint`):

```json
  "pages:build": "next-on-pages",
  "pages:deploy": "wrangler pages deploy .vercel/output --project-name=komik",
  "pages:dev": "next-on-pages --watch"
```

- [ ] **Step 3: Verify install**

Run: `cd /home/swanster/projects/komik/frontend && npx wrangler --version`
Expected: prints a Wrangler version like `3.x.x`.

- [ ] **Step 4: Create `frontend/wrangler.toml`**

```toml
name = "komik"
compatibility_date = "2024-09-23"
compatibility_flags = ["nodejs_compat"]

# `next-on-pages` emits:
#   .vercel/output/static/         — static assets
#   .vercel/output/functions/_worker.js/ — SSR Worker bundle
# Pointing at `.vercel/output` (parent) keeps the SSR bundle.
pages_build_output_dir = ".vercel/output"
```

- [ ] **Step 5: Commit**

```bash
cd /home/swanster/projects/komik
git add .gitignore frontend/package.json frontend/package-lock.json frontend/wrangler.toml
git commit -m "build(frontend): add @cloudflare/next-on-pages and wrangler"
```

---

## Task 2: Make `next.config.mjs` Cloudflare-compatible

**Files:**
- Modify: `frontend/next.config.mjs`

**Interfaces:**
- `next.config.mjs` continues to export the rewrite that points at `BACKEND_URL` (or `http://backend:8000` default).
- Add `images.unoptimized: true` (Cloudflare Pages does not have a built-in image optimizer; thumbnails are already proxied through the backend, so disabling optimization is safe).

- [ ] **Step 1: Update the file**

Replace `frontend/next.config.mjs` with:

```js
/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Cloudflare Pages does not run Next.js's built-in image optimizer.
  // Our thumbnails are already proxied through the backend, so disabling
  // optimization is safe and avoids a runtime error.
  images: { unoptimized: true, remotePatterns: [{ protocol: 'https', hostname: '**' }] },
  async rewrites() {
    // Browser always uses same-origin /api/... URLs. Next.js forwards
    // them to the FastAPI backend. In Docker compose, 'backend' is the
    // service name. For non-Docker local dev, set
    // BACKEND_URL=http://localhost:8000. For Cloudflare Pages, set
    // BACKEND_URL=https://<tunnel-domain> at deploy time (the build
    // embeds it as a static rewrite destination).
    const dest = process.env.BACKEND_URL ?? 'http://backend:8000';
    return [{ source: '/api/:path*', destination: `${dest}/api/:path*` }];
  },
};
export default nextConfig;
```

- [ ] **Step 2: Verify the existing local build still works**

Run: `cd /home/swanster/projects/komik/frontend && npm run build 2>&1 | tail -20`
Expected: a successful `next build` output, no errors.

- [ ] **Step 3: Commit**

```bash
cd /home/swanster/projects/komik
git add frontend/next.config.mjs
git commit -m "build(frontend): disable next/image optimizer for CF Pages"
```

---

## Task 3: tsconfig.json — verify only (no change expected)

**Files:** none expected to change.

- [ ] **Step 1: Read `frontend/tsconfig.json`**

It should already be `"target": "ES2022"`. If so, no edit needed. If it is older than ES2022, set `"target": "ES2022"` and `"module": "ESNext"`.

- [ ] **Step 2: Typecheck**

Run: `cd /home/swanster/projects/komik/frontend && npx tsc --noEmit`
Expected: no new errors.

- [ ] **Step 3: Commit (only if changed)**

```bash
cd /home/swanster/projects/komik
git add frontend/tsconfig.json
git commit -m "build(frontend): set tsconfig target to ES2022 for CF Workers" || true
```

---

## Task 4: Build with `next-on-pages` and smoke test locally

**Files:** none modified; verification only.

- [ ] **Step 1: Build for Pages**

Run: `cd /home/swanster/projects/komik/frontend && BACKEND_URL=http://localhost:3000 npm run pages:build 2>&1 | tail -30`
Expected: build completes. Look for `.vercel/output/static/` and `.vercel/output/functions/_worker.js/` in the output.

- [ ] **Step 2: Smoke-test with `pages:dev`**

Open a second terminal. Run:

```bash
cd /home/swanster/projects/komik/frontend
BACKEND_URL=http://localhost:3000 npm run pages:dev
```

Expected: Wrangler reports a local URL like `http://localhost:8788`.

- [ ] **Step 3: Verify the home page in a browser**

Open `http://localhost:8788` in your browser. Verify:
- The "Favorites" section appears.
- The "Continue Reading" section appears.
- Clicking through to /sources and /browse does not error.

If the home shows an error, the most common cause is the backend CORS rejecting the request. Note the failing URL; we'll fix CORS in Task 5.

- [ ] **Step 4: Stop the dev server**

Press Ctrl-C in the terminal where `pages:dev` is running.

---

## Task 5: Backend CORS — accept the Pages origin; fix `.env.example` bug

**Files:**
- Modify: `docker-compose.yml` (extend `CORS_ORIGINS`)
- Modify: `.env.example` (fix the bare-string CORS bug; document the JSON-array format)

**Interfaces:**
- `CORS_ORIGINS` is a JSON array of allowed origins, parsed by pydantic-settings v2. Adding the Pages origin to the array lets the deployed frontend call the backend.

- [ ] **Step 1: Update docker-compose.yml**

In the `backend` service's `environment` block, extend `CORS_ORIGINS` to:

```yaml
      - CORS_ORIGINS=["http://localhost:3000","https://komik.pages.dev"]
```

(Replace `komik.pages.dev` with the actual Pages project name when known.)

- [ ] **Step 2: Fix `.env.example`**

`.env.example` lives at the repo root. The current line
`CORS_ORIGINS=http://localhost:3000` is a bug — pydantic-settings v2
parses `list[str]` env vars as JSON, so the bare string fails to
load. Replace with:

```
# pydantic-settings v2 parses list[str] env vars as JSON. A bare
# string like "http://localhost:3000" fails to load. Use a JSON
# array of origins.
CORS_ORIGINS=["http://localhost:3000"]
```

Multiple origins: `CORS_ORIGINS=["http://localhost:3000","https://komik.pages.dev"]`

- [ ] **Step 3: Restart the backend**

```bash
cd /home/swanster/projects/komik
docker compose up -d --build backend
```

- [ ] **Step 4: Verify CORS preflight**

```bash
curl -sS -i -X OPTIONS 'http://localhost:3000/api/library' \
  -H 'Origin: https://komik.pages.dev' \
  -H 'Access-Control-Request-Method: GET' | head -20
```

Expected: 200 OK with `Access-Control-Allow-Origin: https://komik.pages.dev` in the headers.

- [ ] **Step 5: Commit**

```bash
cd /home/swanster/projects/komik
git add docker-compose.yml .env.example
git commit -m "feat(backend): allow Pages origin in CORS; fix env example"
```

---

## Task 6: Deployment runbook for the user

**Files:**
- Create: `docs/deploy/cloudflare.md`

- [ ] **Step 1: Write the runbook**

Write the file with the structure:

```markdown
# Deploying komik to Cloudflare Free

This guide walks you through putting the frontend on Cloudflare Pages
and exposing the FastAPI backend + Suwayomi through a Cloudflare
Tunnel. Cost: $0 (within free-tier limits).

## Prerequisites

- A Cloudflare account (free). https://dash.cloudflare.com/sign-up
- The backend + Suwayomi docker-compose stack running on this host
  (already true).
- `cloudflared` installed (step 1 below).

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
Pages → Edit. Save the token. Put it in `frontend/.dev.vars` (gitignored)
locally; you'll need it again for the Wrangler deploy.

## Step 6 — Create the Cloudflare Pages project

Easiest path: GitHub.

1. Push this repo to GitHub.
2. Cloudflare dashboard → Workers & Pages → Create application → Pages
   → Connect to Git → pick the repo.
3. Build settings:
   - Framework preset: **Next.js**
   - Build command: `cd frontend && npm install && npm run pages:build`
   - Build output directory: `frontend/.vercel/output`
   - Root directory: leave blank (or set to `frontend` and adjust the
     build command).
   - Environment variables:
     - `BACKEND_URL` = `https://backend.example.com`
     - `NODE_VERSION` = `20`
4. Save and deploy.

Subsequent deploys happen automatically on every push to the
configured branch.

## Step 7 — Update CORS to the deployed URL

Once Pages gives you a `komik.pages.dev` URL, add it to the
backend's `CORS_ORIGINS` env var in `docker-compose.yml`:

```yaml
- CORS_ORIGINS=["http://localhost:3000","https://komik.pages.dev"]
```

Then `docker compose up -d --build backend`.

## Step 8 — Smoke test

Open `https://komik.pages.dev` in any browser. Verify the home page
loads, Browse lists sources, Manga pages render.

## Costs and limits

- CF Pages free tier: 100k requests/day, 500 builds/month, 25 MB
  per file.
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
  missing `BACKEND_URL` env var.
- **Mixed-content warnings**: the backend MUST be HTTPS. That's what
  the tunnel gives you. Never point CF Pages at `http://localhost`.
- **CORS errors in the browser console**: the backend's
  `CORS_ORIGINS` must include the exact Pages origin (with protocol
  and trailing slash handling).
- **Slow first navigation**: the first request after a deploy is
  cold; subsequent are <100ms.
```

- [ ] **Step 2: Commit**

```bash
cd /home/swanster/projects/komik
git add docs/deploy/cloudflare.md
git commit -m "docs(deploy): cloudflare free-tier deployment runbook"
```

---

## Task 7: Stop the local frontend container

**Files:**
- Modify: `docker-compose.yml` (remove the `frontend` service, since CF Pages replaces it)

- [ ] **Step 1: Edit docker-compose.yml**

Remove the entire `frontend:` service block. The trailing `volumes:`
section stays as-is.

- [ ] **Step 2: Verify the local backend still works**

```bash
cd /home/swanster/projects/komik
docker compose up -d
docker compose ps
```

Expected: `komik-backend` and `komik-suwayomi` running; no
`komik-frontend` listed.

- [ ] **Step 3: Confirm port 3000 is free**

```bash
ss -tlnp | grep 3000 || echo "port 3000 free"
```

Expected: `port 3000 free`.

- [ ] **Step 4: Commit**

```bash
cd /home/swanster/projects/komik
git add docker-compose.yml
git commit -m "chore: remove local frontend service (moved to CF Pages)"
```

---

## Done criteria

## Corrections (post-implementation)

While executing the plan, three implementation-time issues surfaced
that the plan didn't anticipate. They are now baked into the
implementation and into the runbook.

1. **Every non-static page needs `export const runtime = 'edge'`.**
   `@cloudflare/next-on-pages` emits a Worker for each server-rendered
   route; Pages requires every such route to be edge-compatible, and
   Next.js enforces this with the `runtime = 'edge'` segment config.
   The plan didn't call this out. Added in commit `735af96`.

2. **`pages:dev` script and `wrangler pages deploy` target are
   different from what the plan said.**
   The plan listed `pages:dev: next-on-pages --watch`. That's wrong:
   `next-on-pages` only builds, it doesn't serve. The correct local
   CF emulation is `wrangler pages dev .vercel/output/static`. The
   deploy target is also `.vercel/output/static` (NOT the parent
   `.vercel/output`); pointing at the parent breaks SSR because wrangler
   can't find the `_worker.js` in the static subdir.

3. **`--compatibility-flag=nodejs_compat` is required on the CLI.**
   The flag is in `wrangler.toml` but `pages dev` doesn't read
   `compatibility_flags` from the Pages project — it must be on the
   command line. The plan's `pages:dev` script now includes it.

Verified working: `npm run pages:dev` runs the app on `127.0.0.1:8788`
in the Workers runtime; the home page renders in ~200ms with
`/api/library` and `/api/progress/continue` returning 200.
