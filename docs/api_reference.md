# API Reference

Base URL: `http://<server>:5000` (web backend in `web/`)

## Authentication

All `/api/me`, `/api/consent`, `/api/health-data`, and `/api/admin/*` calls
require header `Authorization: Bearer <token>`.

| Endpoint | Method | Body | Notes |
|----------|--------|------|-------|
| `/api/register` | POST | `{full_name, username, password, birthdate, gender}` | creates a `citizen` |
| `/api/login` | POST | `{username, password}` | returns `{token, role, full_name}` |
| `/api/me` | GET | - | current user profile |

## Citizen

| Endpoint | Method | Body | Notes |
|----------|--------|------|-------|
| `/api/consent` | GET | - | current consent status `{consent_granted}` |
| `/api/consent` | POST | `{consent_granted: bool}` | audit-logged |
| `/api/health-data` | GET | - | own last 100 logs |

## Kiosk (device upload)

| Endpoint | Method | Body | Auth |
|----------|--------|------|------|
| `/api/kiosk/health-data` | POST | health log + `username` | `X-API-Key` header |

## BHW / Admin

| Endpoint | Method | Role | Notes |
|----------|--------|------|-------|
| `/api/admin/citizens` | GET | bhw, admin | only consented citizens |
| `/api/admin/citizens/<id>/health` | GET | bhw, admin | 403 without consent; access is audit-logged |
| `/api/admin/audit` | GET | admin | last 200 access-audit records |

## Health log fields

`weight`, `height`, `bmi`, `temperature`, `pulse_rate`, `spo2`,
`systolic_bp`, `diastolic_bp` - all optional except `username` on kiosk upload.

## Error format

Errors return JSON `{"error": "message"}` with status 400/401/403/404/409.