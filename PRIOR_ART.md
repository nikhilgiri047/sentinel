# Prior Art and Gap Analysis: Sentinel

Sentinel sits next to established tools in this space. This page describes what common
alternatives cover and where Sentinel adds value.

## Capability comparison

| Capability | Sentinel | Typical alternative |
| --- | :---: | :---: |
| Predicts time-to-failure per monitor | Yes | Current status only |
| Documented, unit-tested signals | Yes | Not published |
| One SQLite file, no cloud | Yes | Cloud or agent |

## The gap this project closes

Uptime Kuma and Gatus answer "is it broken right now?" very well. None of them publish a per-monitor predicted time-to-failure. Sentinel computes a Prognosis Score (0-100) from four signals — latency trend, 99.9% SLO burn rate, TLS certificate runway, and flap rate — and forecasts the sooner of latency breach, budget exhaustion, or certificate expiry.

## What is intentionally out of scope

- No hosted service, user accounts, or cloud sync.
- No telemetry: all analysis runs locally on your machine.
- Input formats and languages are limited to those listed in the README.

## Status

This gap analysis is reviewed with each release. Comments and corrections are welcome in
[Discussions](https://github.com/nikhilgiri047/sentinel/discussions).
