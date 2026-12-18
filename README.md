# Sentinel

Uptime monitoring with a predictive Prognosis Score. Built for DevOps teams who need to see failures coming before they happen — with per-monitor scores and four documented signals.

![tests](https://img.shields.io/badge/tests-10%20passing-brightgreen)
![runtime deps](https://img.shields.io/badge/runtime%20deps-0-blue)
![network](https://img.shields.io/badge/network-offline-lightgrey)
![license](https://img.shields.io/badge/license-MIT-green)

**Uptime monitoring with a predictive Prognosis Score** — an ICU patient monitor for your services. Each dependency gets a bed, a live ECG rhythm trace (one beat per probe), and a 0–100 early-warning score that degrades *before* a flatline, with a forecast time-to-failure.

No AI/LLM APIs, no cloud credentials, no external database. Python 3.11 stdlib + one SQLite file. One command to run, offline.

> A stranger can run it, read the code, and see *why* a monitor is drifting toward failure — not just that it already failed.

## Quickstart

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\\Scripts\\activate
pip install -e ". [dev]"
python -m sentinel.main serve --port 8010
# open http://127.0.0.1:8010
```

Expected: a local dashboard opens with four demo monitors (self, Relay on :8000 if present, a TCP check, and a dead port) showing healthy, reachable, and failing states — including an open "CODE" incident.

## Why it exists

Uptime Kuma and Gatus answer "is it broken right now?" very well. None of them publish a per-monitor predicted time-to-failure. Sentinel computes a Prognosis Score (0–100) from four signals — latency trend, 99.9% SLO burn rate, TLS certificate runway, and flap rate — and forecasts the sooner of latency-breach, budget exhaustion, or cert expiry. The weights are documented and every signal is unit-tested. Incidents open/close via a hysteresis state machine (fail ×N / recover ×M) to damp flaps (SRE Book).

Citations and the gap analysis: `docs/DESIGN.md`.

## Who it's for

- DevOps teams monitoring production services
- SREs who need early-warning scores before flatline
- Teams who want per-monitor prognosis with documented signals
- Anyone who needs offline monitoring without cloud credentials

## Key features

- Prognosis Score (0–100) forecasted from four signals
- Latency trend (ms/hour slope)
- 99.9% SLO burn rate
- TLS certificate runway
- Flap rate with hysteresis state machine
- ICU ward UI with ECG rhythm trace
- Open-dev mode for frictionless local use
- Key-required mode after first key is created
- Scopes: `read` (reads) and `admin` (endpoint/key management, replay, delete)
- Keys SHA-256 hashed at rest; every mutation audited
- Four demo monitors seeded on fresh DB
- Dashboard with ECG rhythm strip & latency chart
- Keyboard-first: `/` search, `j/k` beds, `p` defib-probe, `n` admit, `t` theme, `?` help, `Esc` close/blur
- Light + dark themes (persisted), respects `prefers-reduced-motion`, works at 360px, no CDNs, strict CSP

## CLI

```bash
python -m sentinel.main keys create --name ops --scopes admin
python -m sentinel.main keys list
```

## Security

Open-dev (no keys) for frictionless local use. Once a key exists, reads need `read` scope and writes/CRUD need `admin` (Bearer or `X-API-Key`; SSE uses `?api_key=`). Keys are SHA-256 hashed at rest; every mutation is audited.

## Documentation

- `docs/DESIGN.md` — problem, research, state of the art, and trade-offs
- `docs/ARCHITECTURE.md` — modules and data flow
- `docs/API.md` — HTTP API
- `docs/BENCHMARKS.md` — machine spec and verbatim numbers

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).


## Star History

[![Star History Chart](https://api.star-history.com/svg?repos=nikhilgiri047/sentinel&type=Date)](https://star-history.com/#nikhilgiri047/sentinel&Date)


## Badges

![stars](https://img.shields.io/github/stars/nikhilgiri047/sentinel?style=social)
![forks](https://img.shields.io/github/forks/nikhilgiri047/sentinel?style=social)
![license](https://img.shields.io/github/license/nikhilgiri047/sentinel)
## License

MIT (add a LICENSE file for your distribution as needed)