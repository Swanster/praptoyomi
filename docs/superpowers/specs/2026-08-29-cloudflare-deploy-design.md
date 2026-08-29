# Cloudflare Free Tier Deployment — Design

## Goal

Deploy the existing `komik` app such that the Next.js frontend runs on
**Cloudflare Pages** (free tier) and the FastAPI backend + Suwayomi run
on the user's existing home machine, exposed to Cloudflare over HTTPS
via a **Cloudflare Tunnel** (also free). The user can then access the
app from anywhere with a public HTTPS URL like
`https://komik.pages.dev` (or a custom domain).

## Constraints and decisions

- **Cloudflare Free tier limits**: 100k requests/day, 500 builds/month
  on Pages, unlimited Cloudflare Tunnel bandwidth on Free. Plenty for
  a personal manga reader.
- **Suwayomi must stay on the user's machine.** Workers cannot run a
  long-lived Java GraphQL server with a persistent APK mirror and image
  cache. Cloudflare Tunnel exposes it over HTTPS without port forwarding.
- **Frontend SSR via `@cloudflare/next-on-pages`.** Keeps existing
  server components and server actions. Edge runtime constraints apply
  (no Node-only APIs), but the project surface is clean — no
  `fs`/`Buffer`/etc. in `frontend/src`.
- **Backend stays FastAPI on the same docker-compose stack.** Only the
  frontend container is replaced by a Cloudflare Pages project.
- **CORS update** to allow the Pages origin.

## User-provided prerequisites (out of band, before the plan can run)

1. A Cloudflare account (free).
2. A Cloudflare API token with `Pages:Edit` and `Account:Cloudflare
   Tunnel:Edit` scopes. Will be pasted into `.env.cloudflare` (gitignored).
3. A custom domain managed by Cloudflare (optional — Pages gives
   `*.pages.dev` for free; custom domain is a nice-to-have).
4. `cloudflared` CLI installed on the host machine (one command).

## Architecture

```
Browser
  │
  ▼ (https)
Cloudflare Pages — komik-frontend (Next.js, Workers edge runtime)
  │  next-on-pages adapts every server component / server action /
  │  API route to a Cloudflare Worker; static chunks served from CDN.
  │  All SSR data fetches go to BACKEND_URL.
  ▼ (https, via Cloudflare Tunnel)
Cloudflare Tunnel — komik-backend.example.com → http://localhost:8000
  │  cloudflared on the host routes public HTTPS to the local backend.
  ▼
FastAPI (komik-backend container) on the host
  │  Same as today: cache, library, progress, extensions, etc.
  ▼ (http, internal compose network)
Suwayomi (komik-suwayomi container) on the host
```

The local `docker-compose.yml` keeps the suwayomi + backend + db stack
untouched. Only the frontend container is removed; CF Pages replaces it.

## Files and changes

### New

- `frontend/wrangler.toml` — Cloudflare Workers config (name, compat date,
  pages_build_output_dir). Required by `next-on-pages`.
- `frontend/functions/_middleware.ts` — optional; not needed for this app
  since all auth/state lives on the backend.
- `frontend/.dev.vars.example` — example env file for `BACKEND_URL`
  during local dev. Real secrets in `.dev.vars` (gitignored).
- `cloudflared/config.yml` — Cloudflare Tunnel config (created when
  user runs `cloudflared tunnel login` + `create`; not in git).
- `docs/deploy/cloudflare.md` — step-by-step deployment runbook for the
  user (account, tunnel, token, first deploy, custom domain).

### Modified

- `frontend/next.config.mjs` — add the `unstable_runtime` and
  `images.unoptimized` (CF Pages doesn't have an image optimizer; we
  already proxy thumbnails through the backend, so the few unoptimized
  ones are fine).
- `frontend/package.json` — add scripts:
  - `pages:build`: `next-on-pages`
  - `pages:dev`: `next-on-pages --watch`
  - `pages:deploy`: `wrangler pages deploy .vercel/output/static`
- `frontend/tsconfig.json` — ensure `target` is ES2022 (Workers
  requirement).
- `backend/app/main.py` — add the Cloudflare Pages origin to
  `CORS_ORIGINS` (e.g. `https://komik.pages.dev`). Since the origin
  is a config value, expose it via `CORS_ORIGINS` env (already
  supports JSON arrays).
- `docker-compose.yml` — remove the `frontend` service. Add
  `cloudflared` (optional, can run on the host instead).
- `README.md` — add a "Deploy to Cloudflare" section pointing at the
  runbook.

### Untouched

- Backend, Suwayomi, all backend services, all tests.
- Database schema, all API contracts.
- Frontend app router pages, components, types.
- `library_manga` enrichment (Tasks 1-2 of the favorites plan).

## Data flow (unchanged from local)

Same as today: browser → CF Pages → Cloudflare Tunnel → FastAPI → Suwayomi.
The only thing different is the public ingress goes through Cloudflare.

## Error handling

- **Cloudflare Tunnel down**: backend becomes unreachable from CF
  Pages. Pages renders whatever cached SSR it has; client-side
  navigation shows the backend's own error JSON. cloudflared auto-reconnects.
- **Backend down**: same as today (5xx/502 from CF Pages).
- **Pages build fails**: GitHub Actions / wrangler surfaces the error;
  the previous successful deploy keeps serving.

## Testing

- `next-on-pages` has a local `pages:dev` script that emulates the
  Cloudflare runtime on the user's machine. Smoke test: run
  `npm run pages:dev`, open `http://localhost:8788`, confirm the
  home page renders, Browse lists sources, Manga page loads.
- After deploy, open the Pages URL in a browser, click through:
  Sources, Browse, Manga, Read, Library toggle, progress save. Same
  flow as the local smoke test.
- Tunnel health: `cloudflared tunnel info <name>`.

## Cost

- CF Pages: free (within limits).
- Cloudflare Tunnel: free.
- Cloudflare DNS: free if domain is on Cloudflare.
- User's electricity: unchanged.
- Total: **$0/month** assuming the host is already running and a
  Cloudflare-managed domain is available. If the user wants a
  custom domain and doesn't have one, a `.dev` is ~$12/yr.

## Non-goals

- No Workers AI / R2 / D1. We don't need them — the FastAPI backend
  and Suwayomi stay where they are.
- No custom auth. The app is single-user. CF Access for the Pages URL
  is optional and out of scope.
- No custom domain purchase. Use `*.pages.dev` first; add a custom
  domain only if the user wants one.

## Migration

- Existing `data/komik.db` and `suwayomi_data` volumes stay on the host.
  No data migration.
- The local `docker compose up` continues to work for fully-offline
  development (use `BACKEND_URL=http://backend:8000` to talk to the
  local backend).
- First deploy is the same code that runs locally today; no breaking
  changes to the API.

## Open question for the user

> Do you already have a domain on Cloudflare, or are we using
> `*.pages.dev` for now?

Answering this determines whether step 3 of the implementation plan
(custom domain setup) is in scope. The plan can proceed either way;
the difference is one extra task at the end.
