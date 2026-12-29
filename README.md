# JAGAVE — Pre-Launch Site & Waitlist API

> **Intended audience:** Internal team documentation.
> Covers the codebase architecture, recent security/reliability/accessibility remediation, local setup, and manual & automated testing procedures.

## Table of Contents

- [Stack](#stack)
- [Project Structure](#project-structure)
- [Summary of Changes](#summary-of-changes)
- [Quick Start](#quick-start)
- [Backend: `server.py`](#backend-serverpy)
- [Frontend: `static/`](#frontend-static)
- [Environment Variables](#environment-variables)
- [Manual Testing Guide](#manual-testing-guide)
- [Automated Tests & Linting](#automated-tests--linting)
- [Deployment Notes](#deployment-notes)
- [Workflow & Conventions](#workflow--conventions)

## Stack

| Layer | Choice | Why |
|---|---|---|
| **Backend framework** | FastAPI | Async-ready API, OpenAPI docs at `/docs`, `BackgroundTasks` for non-blocking email. |
| **ASGI server** | Uvicorn | Standard ASGI server for FastAPI. |
| **Database** | Turso (libSQL/SQLite via SQLAlchemy 2.0 ORM) | Hosted SQLite in production; local SQLite (`sqlite:///./waitlist_local.db`) for zero-setup dev/testing. |
| **Email** | Resend | Transactional welcome email with signed RFC 8058 one-click `List-Unsubscribe`. |
| **Image Optimization** | Pillow | On-demand allowlisted WebP conversion + 1200×630 Open Graph card + icon generation with in-memory caching. |
| **Frontend** | Vanilla HTML / CSS / JS (`static/`) | Data-driven via `static/data.json`; GSAP 3.12.5 + ScrollTrigger + Lenis 1.3.13 loaded with SRI hashes. |

## Project Structure

```
.
├── server.py               # FastAPI app: API routes, /unsubscribe, /healthz, /images/*, isolated static mount
├── requirements.txt        # Python dependencies
├── pyproject.toml          # Ruff linter and pytest configuration
├── Dockerfile              # Non-root production container image with /healthz check
├── .github/workflows/ci.yml# GitHub Actions CI (ruff + pytest + pip-audit)
├── .env.example            # Safe placeholder environment template (copy to .env)
├── .gitignore              # Deduplicated ignore rules (.env, *.db, venv, caches)
├── README.md               # This file
├── image-prompts.md        # Semantic image location map (images/*.webp -> jagave_images/*)
├── tests/
│   └── test_server.py      # 31 integration tests covering security, API, assets, and unsubscribe
├── jagave_images/          # High-resolution source PNG photography (optimized on-demand to WebP)
└── static/                 # ONLY directory exposed via FastAPI StaticFiles("/")
    ├── index.html          # Single-page home skeleton (JSON-LD, SRI, skip link, aria-live, honeypot)
    ├── privacy.html        # Privacy Policy (linked from consent checkbox & footer)
    ├── terms.html          # Terms of Service
    ├── 404.html            # Branded 404 page
    ├── style.css           # Consolidated styles (home + legal + 404 + WCAG AA tokens + marquee fix)
    ├── script.js           # Resilient client logic (independent of GSAP/CDN)
    ├── data.json           # All home page copy, image paths, and navigation links
    ├── favicon.svg         # Brand SVG monogram icon
    ├── robots.txt          # Crawl rules + sitemap reference
    └── sitemap.xml         # XML sitemap
```

## Summary of Changes

This branch resolves the findings from the **JAGAVE Codebase & Health Review**:

- **Security & Secrets (A1–A9):**
  - Isolated static file serving to `static/` and added explicit middleware blocking dotfiles (`.env`, `.git`), `*.py`, and other repository files from being served.
  - Replaced the committed Turso JWT in `.env.example` with a safe placeholder and cleaned/deduplicated `.gitignore`.
  - Added per-IP sliding-window rate limiting (`429 Too Many Requests` + `Retry-After`) and a silent `website` honeypot field on `POST /api/waitlist`.
  - Validated `source` against `^[A-Za-z0-9._-]{1,64}$`.
  - Replaced raw email logging with non-reversible SHA-256 prefixes (`hash=...`).
  - Added SHA-384 Subresource Integrity (`integrity` + `crossorigin="anonymous"`) to all CDN scripts.
  - Upgraded `resend` (`>=2.0.0`) to eliminate the vulnerable `requests==2.31.0` pin and declared `libsql-experimental` explicitly.
  - Added security response headers (`Content-Security-Policy`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`).
- **Assets, Legal Pages & Links (B1–B10):**
  - Mapped all 11 hero/ingredient/preview image slots in `static/data.json` to semantic `images/*.webp` URLs served via an allowlisted Pillow WebP optimizer (~48.8 MB PNGs → ~0.63 MB optimized WebP/JPEG payload).
  - Created `static/privacy.html`, `static/sitemap.xml`, `static/favicon.svg`, and generated `/favicon.ico`, `/apple-touch-icon.png`, and `/images/og.jpg` (1200×630).
  - Implemented signed `GET /unsubscribe` (confirmation page) and `POST /unsubscribe` (RFC 8058 One-Click + browser form).
  - Added `GET /healthz` readiness endpoint, pruned unused CSS classes, and consolidated legal/404 styles into `static/style.css`.
  - Replaced placeholder `#waitlist` footer links with real destinations (`#features`, `#formula`, `#ritual`, `#about`, `#preview`, `mailto:hello@jagave.com`, `privacy.html`, `terms.html`).
- **Backend Correctness (C1–C11):**
  - Normalized emails to lowercase before insert/lookup so case variants return `409 Conflict` instead of duplicate rows.
  - Dispatched Resend welcome emails via FastAPI `BackgroundTasks` so HTTP responses are non-blocking.
  - Added a `RequestValidationError` handler returning a plain-string `detail` (preventing `[object Object]` in the UI).
  - Migrated `@app.on_event("startup")` to FastAPI `lifespan`, narrowed duplicate exception handling, moved CLI port parsing into `parse_port()` inside `main()`, tightened CORS, and aligned `POST /api/waitlist` to return `201 Created`.
- **Frontend & Accessibility (D1–D13, E1–E12, F1–F10, G1–G2):**
  - Ported PR #4's `.marquee-group` + `translate3d(calc(-50% - (var(--marquee-gap) / 2)), 0, 0)` marquee loop fix while preserving `master`'s Turso `creator` fix.
  - Decoupled form submission, navigation, and mobile menu from GSAP/Lenis so a CDN failure never breaks interactivity.
  - Added inline email validation errors, cached/restored default form helper note, timer cleanup, `ctaHref` per preview card, safe `renderFormattedText()` escaping, `<noscript>` fallback, visible `data.json` retry banner, and lazy/preload image hints.
  - Fixed WCAG 2.1 AA issues: darkened light-background gold accent to `--gold-text: #7D5E24` (5.81:1 on ivory, 5.28:1 on cream), added `:focus-visible` outlines, added `.sr-only` email label, `role="status" aria-live="polite"`, skip link + `<main>` landmark, accessible mobile menu (`inert`, `visibility: hidden`, `aria-expanded`, Escape-to-close, focus trap), and reduced-motion/idle-pausing cursor.
  - Unified page/OG/Twitter titles, standardized `JAGAVE` brand casing, normalized peptide dosage to `2,800 mg`, updated legal dates to December 2026, and added JSON-LD structured data.
- **Tooling & CI (G5):**
  - Added `tests/test_server.py`, `pyproject.toml`, `Dockerfile`, and `.github/workflows/ci.yml`.

## Quick Start

```bash
# 1. Create and activate a virtual environment
python3 -m venv venv
source venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Create your local .env from the template (defaults to local SQLite)
cp .env.example .env

# 4. Start the server
python server.py        # defaults to port 8000
python server.py 8080   # or pass a custom port

# 5. Open in your browser
#    http://localhost:8000       → Frontend
#    http://localhost:8000/docs  → OpenAPI / Swagger UI
#    http://localhost:8000/healthz → Readiness check
```

## Backend: `server.py`

### Endpoints

| Method & Path | Status Codes | Description |
|---|---|---|
| `POST /api/waitlist` | `201`, `409`, `422`, `429`, `503` | Validates & normalizes email + optional `source`, checks rate limit & honeypot, inserts into `waitlist`, queues welcome email via `BackgroundTasks`. |
| `GET /unsubscribe` | `200`, `400` | Verifies HMAC-SHA256 `token` for `email` and renders a confirmation page (protects against email link scanners). |
| `POST /unsubscribe` | `200`, `400`, `503` | Verifies `token` and removes `email` from `waitlist`. Supports RFC 8058 `List-Unsubscribe=One-Click` and browser form submits. |
| `GET /healthz` | `200`, `503` | Executes `SELECT 1` to report database connectivity (`{"status": "ok", "database": "connected"}`). |
| `GET /images/{filename}` | `200`, `404` | Serves pre-built files in `static/images/` or optimized WebP/JPEG variants from the explicit `IMAGE_MANIFEST` allowlist. |
| `GET /favicon.ico`, `/apple-touch-icon.png` | `200` | Serves generated brand icons (or overrides in `static/`). |
| `GET /*` | `200`, `404` | Serves public assets strictly from `static/`; missing paths render `static/404.html`. |

### Waitlist Table Schema

```sql
CREATE TABLE IF NOT EXISTS waitlist (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    email      VARCHAR(320) UNIQUE NOT NULL,
    source     VARCHAR(64),
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

## Frontend: `static/`

All home-page copy lives in `static/data.json`. `static/index.html` provides the semantic landmarks, SEO metadata, JSON-LD, and SRI-protected CDN scripts. `static/script.js` fetches `data.json`, injects content safely, registers core interactivity first (waitlist form, navigation, mobile menu), and layers GSAP/Lenis scroll animations only when available and permitted by `prefers-reduced-motion`.

## Environment Variables

| Variable | Default | Required | Description |
|---|---|---|---|
| `TURSO_DATABASE_URL` | `libsql://globrewwaitlist-pulkit3010.aws-ap-northeast-1.turso.io` | — | Turso libSQL URL in prod, or `sqlite:///./waitlist_local.db` locally. |
| `TURSO_AUTH_TOKEN` | (empty) | ✅ in prod | Turso database auth token. Never commit real tokens. |
| `RESEND_API_KEY` | (empty) | — | Resend API key (`re_...`). If empty, emails are skipped gracefully. |
| `RESEND_FROM_EMAIL` | `onboarding@resend.dev` | — | Verified sender email address. |
| `RESEND_FROM_NAME` | `JAGAVE` | — | Sender display name. |
| `PUBLIC_ORIGIN` | `http://localhost:8000` | ✅ in prod | Public site origin (no trailing slash) for CORS and unsubscribe links. |
| `UNSUBSCRIBE_SECRET` | ephemeral random hex | ✅ in prod | HMAC-SHA256 secret signing unsubscribe tokens so links survive restarts. |
| `RATE_LIMIT_MAX_REQUESTS` | `5` | — | Max `POST /api/waitlist` requests per IP per window. |
| `RATE_LIMIT_WINDOW_SECONDS` | `60` | — | Rate-limit sliding window duration in seconds. |
| `PORT` | `8000` | — | HTTP listen port (overridable via `python server.py <port>`). |

## Manual Testing Guide

Start the server locally with SQLite:

```bash
cp .env.example .env
python server.py 8000
```

### 1. Security Isolation & Headers
Confirm that sensitive files return `404` and security headers are present:
```bash
curl -i http://localhost:8000/.env              # Expect 404 (branded 404 page)
curl -i http://localhost:8000/server.py         # Expect 404
curl -i http://localhost:8000/.git/config       # Expect 404
curl -I http://localhost:8000/                  # Expect X-Frame-Options: DENY, CSP, X-Content-Type-Options: nosniff
```

### 2. Health Check & Public Assets
```bash
curl -s http://localhost:8000/healthz           # Expect {"status":"ok","database":"connected"}
curl -I http://localhost:8000/privacy.html      # Expect 200 text/html
curl -I http://localhost:8000/sitemap.xml       # Expect 200 application/xml
curl -I http://localhost:8000/favicon.svg       # Expect 200 image/svg+xml
curl -I http://localhost:8000/favicon.ico       # Expect 200 image/x-icon
curl -I http://localhost:8000/apple-touch-icon.png  # Expect 200 image/png
curl -I http://localhost:8000/images/og.jpg     # Expect 200 image/jpeg
curl -I http://localhost:8000/images/hero-coffee-morning.webp  # Expect 200 image/webp (~35 KB)
```

### 3. Waitlist API (201, Case Normalization, Validation, Honeypot, Rate Limit)
```bash
# 1) New signup -> Expect 201 Created
curl -i -X POST http://localhost:8000/api/waitlist \
  -H "Content-Type: application/json" \
  -d '{"email":"Alice@Example.COM","source":"instagram"}'

# 2) Case-variant duplicate -> Expect 409 Conflict
curl -i -X POST http://localhost:8000/api/waitlist \
  -H "Content-Type: application/json" \
  -d '{"email":"alice@example.com"}'

# 3) Malformed email -> Expect 422 with plain-string "detail"
curl -i -X POST http://localhost:8000/api/waitlist \
  -H "Content-Type: application/json" \
  -d '{"email":"not-an-email"}'

# 4) Invalid source injection -> Expect 422
curl -i -X POST http://localhost:8000/api/waitlist \
  -H "Content-Type: application/json" \
  -d '{"email":"bob@example.com","source":"<img src=x onerror=alert(1)>"}'

# 5) Rate limit -> Repeat 6 times within 60s -> 6th returns 429 Too Many Requests + Retry-After
```

### 4. Unsubscribe Flow
Generate a valid token for `alice@example.com` and test both the browser confirmation page and one-click POST:
```bash
TOKEN=$(python -c "import server; print(server.generate_unsubscribe_token('alice@example.com'))")

# Open confirmation page in browser or inspect via curl (Expect 200)
curl -i "http://localhost:8000/unsubscribe?email=alice@example.com&token=${TOKEN}"

# Trigger RFC 8058 One-Click unsubscribe (Expect 200)
curl -i -X POST "http://localhost:8000/unsubscribe?email=alice@example.com&token=${TOKEN}" \
  -d "List-Unsubscribe=One-Click" -H "Accept: application/json"
```

### 5. UI, Visual & Accessibility Walkthrough in Browser
Open `http://localhost:8000/` in Chrome/Firefox/Safari:
1. **Images:** Scroll through Hero, `03 / Formula` (7 ingredient cards), and `05 / Preview` (3 cards) — confirm every image renders crisply with zero `"Image arriving with the first pour"` placeholders.
2. **Marquee:** Check the ingredient banner on both desktop and mobile DevTools (`390×844`) — confirm it loops smoothly with no seam jump.
3. **Preview CTAs:** Click *"Explore the Coffee"* (`#features`), *"Discover the Formula"* (`#formula`), and *"Explore the Ritual"* (`#ritual`) — confirm each scrolls to its matching section.
4. **Waitlist Form UX:**
   - Submit an invalid email (e.g. `abc`) → inline error appears in the note area, then automatically restores `↗ Pre-launch updates · No purchase required`.
   - Submit a valid email without checking consent → inline consent error appears and restores.
   - Click **Privacy Policy** → opens `privacy.html` (no 404).
   - Check consent and submit → success message appears.
5. **Keyboard & Accessibility:**
   - Press `Tab` from the top of the page → **"Skip to content"** appears; every link, button, and input shows a clear focus outline.
   - Resize to mobile (`< 900px`): tabbing does **not** enter the closed mobile menu; open the burger menu → focus moves inside, `Escape` closes it and returns focus to the burger button.
6. **CDN Resilience:** In DevTools Network tab, block `cdn.jsdelivr.net` and reload → the page remains fully readable and the waitlist form still submits cleanly.

## Automated Tests & Linting

```bash
pip install pytest httpx ruff
ruff check server.py tests/
pytest
```

## Deployment Notes

- **Secrets:** Set `TURSO_AUTH_TOKEN`, `UNSUBSCRIBE_SECRET`, `PUBLIC_ORIGIN`, and `RESEND_API_KEY` in your hosting environment.
- **Git history note:** If an older Turso token was previously committed to git history, ensure that token is revoked/rotated in Turso and optionally scrub git history with `git filter-repo`.
- **Container:** Build and run via Docker:
  ```bash
  docker build -t jagave-waitlist .
  docker run --rm -p 8000:8000 --env-file .env jagave-waitlist
  ```

## Workflow & Conventions

- **Default branch:** `master` (feature branches prefixed with `add/` or `fix/`).
- **Content edits:** Update `static/data.json` for home-page copy; `static/privacy.html` and `static/terms.html` are hand-edited legal pages (review with counsel before launch).
- **CI:** Every push/PR runs `ruff check`, `pytest`, and `pip-audit` via `.github/workflows/ci.yml`.
