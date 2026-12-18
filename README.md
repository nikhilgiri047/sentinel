# Sentinel

![tests](https://img.shields.io/badge/tests-?%20passing-brightgreen)
![runtime deps](https://img.shields.io/badge/runtime%20deps-0-blue)
![network](https://img.shields.io/badge/network-offline-lightgrey)
![license](https://img.shields.io/badge/license-MIT-green)

**Uptime monitoring with a predictive Prognosis Score** — an ICU patient monitor
for your services. Each dependency gets a bed, a live ECG rhythm trace (one
beat per probe), and a 0–100 early-warning score that degrades *before* a
flatline, with a forecast time-to-failure.

No AI/LLM APIs, no cloud credentials, no external database. Python 3.11 stdlib
+ one SQLite file. One command to run, offline.

> A stranger can run it, read the code, and see *why* a monitor is drifting
> toward failure — not just that it already failed.

## What the state of the art does and why we differ

Uptime Kuma (Node/Vue, 30+ monitor types, 90+ notification channels, Socket.IO
management) and Gatus (Go, YAML-as-code endpoints, SQL-backed) both answer
"is it broken right now?" very well; blackbox_exporter exports probe metrics
for Prometheus to alert on; hosted tools (UptimeRobot, Better Stack) add global
networks and SSL/expiry notices. **None of them publish a per-monitor predicted
time-to-failure.** Sentinel computes a **Prognosis Score** (0–100) from four
signals — latency trend (ms/hour slope), 99.9% SLO burn rate (Google SRE
Workbook idea), TLS certificate runway, and flap rate — and forecasts the
sooner of latency-breach, budget exhaustion, or cert expiry. The weights are
documented and every signal is unit-tested. Incidents open/close via a
hysteresis state machine (fail ×N / recover ×M) to damp flaps (SRE Book).

Citations and the gap analysis: `docs/DESIGN.md`.

## Quickstart

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

python -m sentinel.main serve --port 8010
# open http://127.0.0.1:8010
```

A fresh DB seeds four demo monitors (self, Relay on :8000 if present, a TCP
check, and a deliberately dead port 9) so you can see healthy, reachable, and
failing states immediately — including an open "CODE" incident.

## The ICU ward UI

- **ECG rhythm trace** (canvas) — one QRS complex per successful probe; a
  flatline + × for a failure. Drawn live as checks arrive over SSE.
- **Prognosis dial** per bed — score, verdict (HEALTHY/GUARDED/AT RISK/CRITICAL),
  and the four underlying signals (burn, latency Δ/h, cert runway, flaps) plus
  the forecast.
- **Rhythm strip & latency chart** with the warn-latency line.
- **Keyboard-first:** `/` search, `j/k` beds, `p` defib-probe, `n` admit, `t`
  theme, `?` help, `Esc` close/blur.
- Light + dark themes (persisted), staggered reveals, 180–320ms easing,
  `prefers-reduced-motion` respected, works at 360px, no CDNs, strict CSP.

## Security

Open-dev (no keys) for frictionless local use. Once a key exists, reads need
`read` scope and writes/CRUD need `admin` (Bearer or `X-API-Key`; SSE uses
`?api_key=`). Keys are SHA-256 hashed at rest; every mutation is audited.

```bash
python -m sentinel.main keys create --name ops --scopes admin
python -m sentinel.main keys list
```

## Prove it

```bash
python -m pytest tests -q          # 10 passed
python -m ruff check src tests scripts
python scripts/benchmark.py        # numbers recorded in docs/BENCHMARKS.md
```

See `docs/BENCHMARKS.md` for the machine spec and verbatim numbers.

## Docker

```bash
docker compose up --build
# http://127.0.0.1:8010
```

The image is single-stage Python, no extra packages. (Build not verified in
this environment — Docker is not installed on this machine; the Dockerfile is
delivered.)

## Layout

```
src/sentinel/  store.py (SQLite/WAL) · prober.py (HTTP/TCP + hysteresis)
               prognosis.py (world-first score) · app.py (API/SSE/static) · main.py (CLI)
static/        index.html · styles.css · app.js  (no CDN, strict CSP)
tests/         test_prognosis.py · test_api.py
scripts/       benchmark.py
docs/          DESIGN.md · ARCHITECTURE.md · API.md · BENCHMARKS.md
```

## Licence

MIT (add a LICENSE file for your distribution as needed).


## Contributing
See [CONTRIBUTING.md](CONTRIBUTING.md).

## Security
See [SECURITY.md](SECURITY.md).