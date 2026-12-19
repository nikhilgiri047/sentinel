<div align="center">
  <img src="docs/banner.svg" alt="Sentinel banner" width="100%" />
</div>

<p align="center">
  <a href="https://github.com/nikhilgiri047/sentinel/actions/workflows/ci.yml"><img src="https://github.com/nikhilgiri047/sentinel/actions/workflows/ci.yml/badge.svg" alt="CI status" /></a>
  <a href="https://github.com/nikhilgiri047/sentinel/releases"><img src="https://img.shields.io/github/v/release/nikhilgiri047/sentinel?color=7c3aed&label=release" alt="Latest release" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-22c55e.svg" alt="MIT license" /></a>
  <img src="https://img.shields.io/badge/runtime-Python%203.11%2B-3776AB?logo=python&logoColor=white" alt="Python 3.11+" />
  <a href="https://github.com/nikhilgiri047/sentinel/stargazers"><img src="https://img.shields.io/github/stars/nikhilgiri047/sentinel?style=social" alt="GitHub stars" /></a>
</p>

<h3 align="center">Uptime monitoring with a Prognosis Score that warns you before services fail.</h3>

<p align="center">Self-hosted uptime monitoring with a predictive Prognosis Score: synthetic probes, incident state machine, and early-warning forecasts.</p>

<p align="center">
  <a href="#quick-start"><strong>Quick start</strong></a> &middot;
  <a href="#key-features"><strong>Features</strong></a> &middot;
  <a href="#how-it-works"><strong>How it works</strong></a> &middot;
  <a href="https://github.com/nikhilgiri047/sentinel/discussions"><strong>Discussions</strong></a>
</p>

<p align="center">
  <img src="docs/screenshots/overview.png" alt="Sentinel dashboard" width="100%" />
</p>

## Why Sentinel?

Uptime Kuma and Gatus answer "is it broken right now?" very well. None of them publish a per-monitor predicted time-to-failure. Sentinel computes a Prognosis Score (0-100) from four signals — latency trend, 99.9% SLO burn rate, TLS certificate runway, and flap rate — and forecasts the sooner of latency breach, budget exhaustion, or certificate expiry.

| | Sentinel | Typical alternative |
| --- | :---: | :---: |
| Predicts time-to-failure per monitor | Yes | Current status only |
| Documented, unit-tested signals | Yes | Not published |
| One SQLite file, no cloud | Yes | Cloud or agent |

## Who it's for

- DevOps teams monitoring production services
- SREs who need early warning before flatline
- Teams that want offline monitoring without cloud credentials

## Key features

- Prognosis Score (0-100) forecast from four documented signals
- Latency trend (ms/hour slope) and 99.9% SLO burn rate
- TLS certificate runway and flap rate
- Hysteresis incident state machine (fail xN / recover xM)
- ICU ward UI with ECG rhythm trace and latency chart
- Keys hashed with SHA-256 at rest; every mutation audited
- Scopes read and admin; open dev mode for local use
- Four demo monitors seeded on a fresh database; Python stdlib only

## Quick start

**Requirements:** Python 3.11+. Python standard library only.

```bash
python -m pip install -e ".[dev]"
python -m sentinel.main serve --port 8010
# open http://127.0.0.1:8010
```

A dashboard with four demo monitors in healthy, reachable, and failing states plus a live incident.

## Usage

```bash
python -m sentinel.main keys create --name ops --scopes admin
python -m sentinel.main keys list
```

## How it works

The analysis is deterministic and explainable. Core building blocks:

- Prognosis Score from latency, burn rate, certificate, and flap signals
- Hysteresis state machine for incidents (SRE Book)
- SLO burn-rate forecasting

Every result is computed locally. No cloud calls, no telemetry, no hidden heuristics.

## Documentation

- [`docs/`](docs/) — architecture, API, and benchmarks (API.md, ARCHITECTURE.md, BENCHMARKS.md, DESIGN.md)
- [PRIOR_ART.md](PRIOR_ART.md) — prior art and where this project adds value
- [SECURITY.md](SECURITY.md) — how to report a vulnerability
- [CONTRIBUTING.md](CONTRIBUTING.md) — development setup and pull request rules
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) — community standards

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) first, run the test suite, and keep changes focused.

## License

MIT &copy; [nikhilgiri047](https://github.com/nikhilgiri047/sentinel). See [LICENSE](LICENSE).
