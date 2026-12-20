# sentinel

> **Most monitors answer "is it broken right now?" Sentinel answers "when will it break."**

Self-hosted uptime monitoring with a predictive Prognosis Score: synthetic probes, incident state machine, and early-warning forecasts. Zero dependencies. Runs entirely offline.

**Who it's for:** DevOps teams monitoring production services, SREs who need early warning before flatline, and teams that want offline monitoring without cloud credentials.

<p align="center">
  <a href="https://github.com/nikhilgiri047/sentinel/actions/workflows/ci.yml"><img src="https://github.com/nikhilgiri047/sentinel/actions/workflows/ci.yml/badge.svg" alt="CI status" /></a>
  <a href="https://github.com/nikhilgiri047/sentinel/releases"><img src="https://img.shields.io/github/v/release/nikhilgiri047/sentinel?color=7c3aed&label=release" alt="Latest release" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-22c55e.svg" alt="MIT license" /></a>
  <img src="https://img.shields.io/badge/runtime-Python%203.11%2B-3776AB?logo=python&logoColor=white" alt="Python 3.11+" />
  <img src="https://img.shields.io/badge/dependencies-zero-0ea5e9" alt="Zero dependencies" />
</p>

<p align="center">
  <img src="docs/screenshots/overview.png" alt="Sentinel dashboard: Prognosis Score, latency charts, and incident state machine" width="100%" />
</p>

### The 4 prognosis signals

Add a monitor and receive:

- **Latency trend** — ms/hour slope
- **SLO burn rate** — 99.9% burn from current pace
- **TLS certificate runway** — days until expiry
- **Flap rate** — instability from state changes

### What you'll get

Monitor your services and receive:

- **Prognosis Score (0-100)** — forecast from four documented signals
- **Early-warning forecasts** — predicted time-to-failure before flatline
- **Latency trend** — hourly slope and direction
- **SLO burn rate** — percentage of budget consumed
- **TLS runway** — days until certificate expiry
- **Flap rate** — instability from repeated state changes
- **Hysteresis incident state machine** — fail xN / recover xM per SRE Book
- **ICU ward UI** — ECG rhythm trace and latency chart
- **Keys hashed with SHA-256** at rest; every mutation audited
- **Scopes** — read and admin; open dev mode for local use
- **Four demo monitors** seeded on fresh database; Python stdlib only
- **One SQLite file** — stores monitors, events, and incidents

## Contents

- [Why sentinel?](#why-sentinel)
- [Key features](#key-features)
- [Quick start](#quick-start)
- [Example output](#example-output)
- [The 4 prognosis signals](#the-4-prognosis-signals)
- [How it works](#how-it-works)
- [API](#api)
- [Dashboard](#dashboard)
- [Limitations](#limitations)
- [Documentation](#documentation)
- [FAQ](#faq)
- [Getting help](#getting-help)
- [Contributing](#contributing)
- [License](#license)
- [Roadmap](#roadmap)

## Why sentinel?

Uptime Kuma and Gatus answer "is it broken right now?" very well. None of them publish a per-monitor predicted time-to-failure. Sentinel computes a Prognosis Score (0-100) from four signals — latency trend, 99.9% SLO burn rate, TLS certificate runway, and flap rate — and forecasts the sooner of latency breach, budget exhaustion, or certificate expiry.

| | Sentinel | Typical alternative |
| --- | :---: | :---: |
| Predicts time-to-failure per monitor | Yes | Current status only |
| Documented, unit-tested signals | Yes | Not published |
| One SQLite file, no cloud | Yes | Cloud or agent |
| ICU ward UI with ECG trace | Yes | Plain status page |

## Key features

- Prognosis Score (0-100) forecast from four documented signals
- Latency trend (ms/hour slope) and 99.9% SLO burn rate
- TLS certificate runway and flap rate
- Hysteresis incident state machine (fail xN / recover xM per SRE Book)
- ICU ward UI with ECG rhythm trace and latency chart
- Keys hashed with SHA-256 at rest; every mutation audited
- Scopes read and admin; open dev mode for local use
- Four demo monitors seeded on a fresh database; Python stdlib only

## Quick start

**Requirements:** Python 3.11+. Python standard library only.

1. Install:

   ```bash
   python -m pip install -e .[dev]
   ```

2. Serve the dashboard:

   ```bash
   python -m sentinel.main serve --port 8010
   ```

   Open http://127.0.0.1:8010 for a dashboard with four demo monitors in healthy, reachable, and failing states plus a live incident.

3. Create a key:

   ```bash
   python -m sentinel.main keys create --name ops --scopes admin
   ```

4. List keys:

   ```bash
   python -m sentinel.main keys list
   ```

## Example output

```
Sentinel v1.0.0
Dashboard: http://127.0.0.1:8010
Monitors: 4 active

Prognosis Scores:
  monitor-1 (web):     82 — critical (certificate expires in 14 days)
  monitor-2 (api):     67 — warning (latency trend: +4ms/hour)
  monitor-3 (db):      45 — stable
  monitor-4 (cache):   21 — healthy

Incidents:
  monitor-2: flap detected (3 state changes in 10 min)
  Forecast: latency breach in 3 days (current pace)

Key management:
  ops — SHA-256 hashed, admin scope
```

## The 4 prognosis signals

**Latency trend** — ms/hour slope. Tracks latency direction and speed; upward slope predicts breach.

**SLO burn rate** — 99.9% burn from current pace. Shows percentage of error budget consumed per hour/day.

**TLS certificate runway** — days until expiry. Monitors approaching expiry get higher Prognosis Scores.

**Flap rate** — instability from state changes. Repeated health-state changes increase Prognosis Score.

## How it works

The analysis is deterministic and explainable. Core building blocks:

- Prognosis Score from latency, burn rate, certificate, and flap signals
- Hysteresis state machine for incidents (per SRE Book)
- SLO burn-rate forecasting
- ICA ward UI ECG rhythm generation

Every result is computed locally. No cloud calls, no telemetry, no hidden heuristics.

## API

```python
from sentinel import Monitor, Prognosis

# Create a monitor
m = Monitor(name="web", url="https://example.com", interval=300)
m.check()

# Get prognosis
p = Prognosis(m)
print(p.score, p.forecast, p.signals)

# Create a key
from sentinel.keys import create_key
key = create_key(name="ops", scopes=["admin"])

# List keys
keys = list_keys()
print(keys)
```

Advanced helpers are available on the same instance: `getMonitors, getSignals, getIncidents, getKeyHistory`.

## Dashboard

The local dashboard (`ui/dashboard.html`) shows Prognosis Scores, latency charts, and incident state machine. It supports light and dark themes and severity filters. It runs fully offline: no CDNs, no network calls.

## Limitations

- Input is a URL to monitor; other endpoint types are not supported.
- Prognosis Score uses four documented signals; additional signals are not supported.
- The dashboard shows sample data; add your own monitors to see real Prognosis Scores.
- Certificate runway assumes daily renewal cadence; non-standard renewal cycles are not modeled.

## Documentation

- [`docs/`](docs/) — architecture, API, and benchmarks (API.md, ARCHITECTURE.md, BENCHMARKS.md, DESIGN.md)
- [PRIOR_ART.md](PRIOR_ART.md) — prior art and where this project adds value
- [SECURITY.md](SECURITY.md) — how to report a vulnerability
- [CONTRIBUTING.md](CONTRIBUTING.md) — development setup and pull request rules
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) — community standards

## FAQ

**Does it run in a browser?** The dashboard is plain HTML/CSS/JS and works offline. The sentinel engine runs on Python.

**Can I use it in CI?** Yes. Call the API functions in a Python script and fail the build on a Prognosis Score above 70.

**Does it send data anywhere?** No. All computation runs on your machine.

**Why a Prognosis Score?** Uptime tools show "up/down". Prognosis Score predicts "when" so you can act before failure.

## Getting help

- Open an [issue](https://github.com/nikhilgiri047/sentinel/issues) for bugs or feature requests.
- Start a [discussion](https://github.com/nikhilgiri047/sentinel/discussions) for questions.
- See [SECURITY.md](SECURITY.md) to report a vulnerability privately.

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) first, run the test suite, and keep changes focused.

```bash
python -m pip install -e .[dev]
python -m pytest
```

## License

MIT &copy; [nikhilgiri047](https://github.com/nikhilgiri047/sentinel). See [LICENSE](LICENSE). This project is free to use, modify, and distribute.

## Roadmap

- [ ] GitHub Action for CI prognosis checking
- [ ] More signal types (disk I/O, memory pressure)
- [ ] VS Code extension with inline prognosis
- [ ] Alert integration (Slack, PagerDuty)

## Star this repo

If sentinel helps you predict service failures, please star the repo. It helps others discover the project.

## Star history

<p align="center">
  <a href="https://star-history.com/#nikhilgiri047/sentinel&Date"><img src="https://api.star-history.com/svg?repos=nikhilgiri047/sentinel&type=Date" alt="Star history chart" width="600" /></a>
</p>
