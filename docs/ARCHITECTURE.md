# Architecture

```
                ┌──────────── Sentinel process (one command) ────────────┐
  browser ─────▶│  ThreadingHTTPServer  (API + static UI + SSE)          │
                │        │                        ▲ snapshot /1.5s       │
                │        ▼                        │                      │
                │  Engine (scheduler thread) ─────┘                      │
                │    tick 1/s → due monitors → ThreadPool(4)             │
                │        │  probe_http / probe_tcp (urllib/socket)        │
                │        ▼                                                │
                │  IncidentTracker (hysteresis: fail×N / recover×M)       │
                │        │                                                │
                │  Store (sqlite3, WAL): monitors · checks · incidents    │
                │                                 api_keys · audit        │
                │  compute_prognosis(checks)  (pure, per request/SSE)     │
                └─────────────────────────────────────────────────────────┘
```

## Modules (`src/sentinel/`)

- **`prober.py`** — `probe_http` (stdlib `urllib`, keyword match, TLS cert
  days via peercert), `probe_tcp` (`socket.create_connection`), and
  `IncidentTracker`, the per-monitor hysteresis state machine. Pure-ish and
  unit-testable without a network.
- **`prognosis.py`** — the Prognosis Score. Pure function over recent checks:
  latency least-squares slope, SLO burn rate, cert runway, flap count →
  weighted penalties → score/verdict/forecast. No I/O, fully tested.
- **`store.py`** — one `sqlite3` connection guarded by an `RLock`, WAL mode.
  Tables: `monitors`, `checks`, `incidents`, `api_keys` (SHA-256 hashed),
  `audit`.
- **`app.py`** — `Engine` (1s tick loop, 4-worker probe pool, per-monitor
  inflight/due tracking) + `ThreadingHTTPServer` handler: JSON API, SSE
  snapshots, static files with traversal guard and strict CSP. Auth:
  open-dev when zero keys exist; otherwise `X-API-Key`/`Bearer`, scopes
  `read`/`admin` enforced on reads and writes respectively; SSE accepts
  `?api_key=` (EventSource cannot send headers).
- **`main.py`** — CLI: `serve` (default, seeds demo monitors on a fresh DB),
  `seed`, `keys create/list`.

## Data flow of one probe

1. Tick finds enabled monitors whose `next_due` passed and not already flying.
2. Pool runs the probe (HTTP/TCP) with the monitor's timeout.
3. Result → `checks` row (latency, status, error, cert days).
4. `IncidentTracker.feed` applies hysteresis; DOWN opens an incident, UP
   closes it; both are audited.
5. Next SSE snapshot (≤1.5s) recomputes prognosis and pushes enriched state;
   the ward UI redraws ECG beats, dial, rhythm strip and code log.

## Scaling limits (honest)

Single process, single SQLite file, 4 probe workers. That comfortably covers
hundreds of monitors at 15–60s intervals on one box. Horizontal scaling
(multi-prober) would need a lease/queue table — deliberately out of scope for
a self-hosted v1, and noted here rather than silently assumed.

## Frontend

Vanilla JS (no build step, no CDN). SSE-first with polling fallback; canvas
ECG trace (one QRS complex per successful probe, flatline + × per failure);
SVG prognosis dial; rhythm strip; latency chart with warn line. Keyboard:
`/` search, `j/k` beds, `p` probe, `n` admit, `t` theme, `?` help, `Esc`
close/blur. `prefers-reduced-motion` freezes ambient animation; light/dark
themes persist in `localStorage`.
