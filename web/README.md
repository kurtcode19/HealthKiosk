# Smart Barangay Health Monitoring Kiosk — Web Platform

Two vanilla HTML/CSS/JS interfaces over the Flask REST backend:

- **Citizen Portal** (`/citizen/…`) — dashboard, history + trend charts, consent, profile
- **BHW Dashboard** (`/bhw/…`) — community aggregates, search, records, audit trail, reports

No build step, no frontend framework. Chart.js from CDN.

## Run

### 1. With the real backend (Flask, recommended)

```bash
./venv/bin/pip install -r requirements.txt
./venv/bin/python web/app.py        # serves API + site on http://localhost:5000
```

Open http://localhost:5000/ (redirects to the Citizen Portal).

Demo accounts (seeded on first boot): `carl/citizen123`, `bhw1/bhw12345`,
`admin/admin123`.

The backend serves everything under `web/static/` and keeps all REST routes
under `/api/*`. HTTPS is a deployment concern: put nginx/caddy in front with a
certificate, or run `flask run --cert=... --key=...`.

### 2. No backend at all (demo mode)

```bash
cd web/static && python -m http.server 8080
```

Open http://localhost:8080/citizen/login.html?demo=1 or
http://localhost:8080/bhw/login.html?demo=1.
`demo=1` activates `js/demo-data.js`: 5 sample citizens (one without consent),
guest readings, 10 audit entries, aggregates. Any password works: logs as the
matching demo citizen (`maria`, `juan`, `rosa`, `pedro`, `ana`) — BHW demos log
in as `bhw1/bhw12345` or `admin/admin123`.

## Privacy & compliance essentials (RA 10173)

- Consent gate: BHW search shows everyone, but records of citizens without a
  current consent grant return **403** and are never rendered (see
  `/api/bhw/citizen/<id>/health-logs`).
- Audit trail: every view/notes/referral access writes an `access_audit_trail`
  row (BHW id, citizen id, action, IP). Append-only — no edit/delete endpoints.
- Aggregates first: the BHW community dashboard returns totals/distributions
  only; the reports API names a citizen **only** when consent is granted,
  guests are labelled `Guest (Anonymous)`.
- RBAC: JWT + `require_role(...)` server-side; the UI hides what a role
  shouldn't see but never trusts client-side checks alone.

## Endpoint map (authoritative)

Citizen:
- `POST /api/login`, `POST /api/logout`, `GET /api/me`
- `GET/POST /api/consent`, `GET /api/citizen/consent-history`
- `PUT /api/citizen/profile`, `PUT /api/citizen/password`
- `GET /api/health-data`

BHW (role bhw/admin):
- `GET /api/bhw/dashboard?days=7|30|90|all` — aggregates only
- `GET /api/bhw/citizens?search=` — all citizens + consent status
- `GET /api/bhw/citizen/<id>/health-logs` — 403 without consent, logs audit
- `GET/POST /api/bhw/citizen/<id>/notes` — private BHW notes
- `POST /api/bhw/citizen/<id>/refer` — refer-to-RHU audit action
- `GET /api/bhw/audit-trail?from=&to=&bhw=`
- `GET /api/bhw/reports?type=summary|consent|audit|alerts&from=&to=[&format=print]`

Kiosk ingest (API key header `X-API-Key`):
- `POST /api/kiosk/health-data` — individual citizen log (matched by username)
- `POST /api/kiosk/guest-data` — anonymous guest rows (`is_guest=1`)

Tests: `./venv/bin/python tests/test_api.py`.
