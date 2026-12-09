# API

Base: `/api/v1`. JSON everywhere. Errors: `{"error": {"code": N, "message": "..."}}`.

## Auth

- No API keys exist → **open-dev** (everything allowed, actor `dev`).
- Once any key exists: send `X-API-Key: sk_…` or `Authorization: Bearer sk_…`.
  - `read` scope: all GETs + SSE.
  - `admin` scope: everything (including monitor CRUD, probe-now, key admin).
- SSE cannot send headers, so with keys enabled use `?api_key=sk_…` on
  `/api/v1/stream` (read scope required).

## Endpoints

| Method | Path | Scope | Description |
|---|---|---|---|
| GET | `/api/v1/health` | public | `{status, version, monitors}` liveness |
| GET | `/api/v1/meta` | public | version + auth mode |
| GET | `/api/v1/stats` | read | counts + enriched monitors (prognosis, last check, ≤30 recent checks) |
| GET | `/api/v1/monitors` | read | enriched monitor list |
| POST | `/api/v1/monitors` | admin | create `{name, url, kind(http\|tcp), interval_sec, timeout_sec, keyword, warn_latency_ms, enabled, fail_threshold, recover_threshold}` → 201 enriched |
| GET | `/api/v1/monitors/{id}` | read | enriched monitor |
| PATCH | `/api/v1/monitors/{id}` | admin | partial update of the fields above |
| DELETE | `/api/v1/monitors/{id}` | admin | deletes monitor + its checks/incidents |
| POST | `/api/v1/monitors/{id}/check-now` | admin | run one probe now → `{check, monitor}` |
| GET | `/api/v1/monitors/{id}/checks?limit=N` | read | recent checks, oldest→newest (max 500) |
| GET | `/api/v1/monitors/{id}/prognosis` | read | `{score, verdict, forecast_hours, signals, summary}` |
| GET | `/api/v1/incidents` | read | incident list (open first by recency) |
| GET | `/api/v1/audit` | admin | audit trail |
| POST | `/api/v1/api-keys` | admin | create `{name, scopes}` → `{…, key}` (shown once) |
| GET | `/api/v1/api-keys` | admin | key list (hashes never exposed) |
| GET | `/api/v1/stream` | read | SSE: `{counts, monitors, incidents}` snapshot every 1.5s |

## Monitor object (enriched)

```json
{
  "id": "mon_…", "name": "checkout-api", "url": "https://api.example.com/health",
  "kind": "http", "interval_sec": 30, "warn_latency_ms": 1000, "enabled": 1,
  "state": "up | down | unknown",
  "last_check": {"ts": …, "ok": true, "latency_ms": 84.2, "status_code": 200, "error": "", "cert_days": 61.3},
  "uptime_24h": 0.999,
  "open_incident": null,
  "prognosis": {
    "score": 92, "verdict": "HEALTHY", "forecast_hours": null,
    "signals": {"latency_trend_ms_per_hour": 1.2, "burn_rate": 0.0, "error_ratio": 0.0,
                "cert_days": 61.3, "flaps": 0, "last_latency_ms": 84.2},
    "summary": "Vital signs nominal. No degradation trend detected."
  },
  "checks": ["… last 30 checks, for the rhythm strip / ECG …"]
}
```

## Prognosis verdicts

`HEALTHY` (≥85) · `GUARDED` (65–84) · `AT RISK` (40–64) · `CRITICAL` (<40, or
≥50% failures in-window) · `UNKNOWN` (no data). See `docs/DESIGN.md`.
