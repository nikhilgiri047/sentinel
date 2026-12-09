# Design

## Problem

Every team depends on services they do not run: payment gateways, identity
providers, webhooks receivers, upstream APIs. Dashboards in the machine room
tell you those dependencies failed *after* users notice. Sentinel watches each
dependency the way an ICU watches a patient — continuous vital signs, a clear
"coding now" state when it flatlines, and an early-warning Prognosis Score
that deteriorates *before* the flatline, while there is still time to act.

## Research and prior art (GitHub/web first, per AGENTS.md §7)

### 1) Uptime Kuma — the self-hosted favourite

Uptime Kuma (Node.js + Vue, SQLite) ships 30+ monitor types (HTTP, keyword,
JSON query, TCP, ping, DNS, push, databases, games…), 90+ notification
channels, and branded status pages. Its management "API" is an internal
Socket.IO channel (effectively undocumented for automation), and its mental
model is binary: up or down, with a retry count.

- https://github.com/louislam/uptime-kuma
- Comparison (2026): https://revisit.tech/blog/uptime-monitoring-in-2026-revisit-uptime-kuma-gatus-and-the-blackbox-exporter-before-a-customer-tells-you-the-site-is-down

### 2) Gatus — monitoring as code

Gatus (Go binary) defines endpoints in YAML with expressive conditions
(`[STATUS] == 200`, `[RESPONSE_TIME] < 500`, `[CERTIFICATE_EXPIRATION] > 72h`),
stores in memory/SQLite/Postgres, and exposes a read-only REST API. It answers
"is it broken right now?" very well; it does not forecast *when* a degrading
endpoint will break.

- https://github.com/TwiN/gatus
- https://techloghub.com/compare/uptime-kuma-vs-gatus

### 3) Prometheus blackbox_exporter + hosted monitors (UptimeRobot, Better Stack)

blackbox_exporter probes HTTP/HTTPS/DNS/TCP/ICMP/gRPC and exports metrics for
Prometheus to alert on. Hosted tools (UptimeRobot — SSL/domain expiry alerts
30/14/7 days out; Better Stack — 30-second checks, screenshots, Playwright
transactions) add global probe networks and transaction checks. All of them
share the same epistemology: **detect the failure that already happened**,
then notify. None publishes a per-monitor predicted time-to-failure.

- https://github.com/prometheus/blackbox_exporter
- https://uptimerobot.com/advanced-features/
- https://betterstack.com/uptime

### 4) Google SRE Workbook — symptoms, burn rates, flap damping

The SRE Workbook ("Alerting on SLOs") recommends alerting on *symptoms* users
feel, using multiwindow burn-rate alerts (fast-burn and slow-burn) against an
SLO error budget, and the SRE Book notes alerts flap unless held true for
more than one evaluation cycle. Sentinel applies these ideas per monitor:
a 99.9% SLO burn signal, and hysteresis (fail/recover thresholds) before an
incident opens or closes.

- https://sre.google/workbook/alerting-on-slos
- https://sre.google/sre-book/monitoring-distributed-systems
- https://prometheus.io/docs/practices/alerting/

## The world-first: Prognosis Score

As of this research, no mainstream open-source or hosted uptime monitor
(Kuma, Gatus, blackbox_exporter, UptimeRobot, Better Stack) offers Sentinel's
**Prognosis Score**: a single 0–100 early-warning number per monitor with a
forecast time-to-failure, computed from four independent signals —

1. **Latency trend** — least-squares slope of recent successful latencies
   (ms/hour), penalising a service that is still "up" but slowing down.
2. **Error-budget burn** — failed/total ratio normalised by a 99.9% SLO
   (Workbook burn-rate idea, per monitor).
3. **Cert runway** — days to TLS expiry, penalised inside 30 days.
4. **Flap rate** — up/down transitions, penalising unstable services even
   when they eventually recover.

The forecast takes the sooner of: latency slope reaching the monitor's warn
latency, error-budget exhaustion at the current burn rate (30-day budget
divided by burn), and certificate expiry. It is descriptive, not magic: the
weights and caps are documented in `src/sentinel/prognosis.py` and every
signal is individually testable (`tests/test_prognosis.py`).

## State of the art vs how Sentinel differs

| Concern | Common state of the art | Sentinel's choice | Why |
|---|---|---|---|
| Failure view | Binary up/down + uptime % | Prognosis Score + verdict + forecast hours, shown before failure | Operators need lead time, not just post-mortem |
| Incident detection | Alert on first failure (noisy) or fixed retries | Hysteresis state machine (fail ×N to code, recover ×M to clear) | SRE anti-flap guidance, per monitor and tunable |
| Config/API | UI-only (Kuma) or YAML-only (Gatus) | Full REST API (CRUD, prognosis, incidents, keys) + UI | Scriptable and browsable; keys/scopes/audit built in |
| Stack | Node/Vue or Go, external DB options | Python 3.11 stdlib only, one SQLite file | Zero install deps; `pip install -e .` and run offline |

## Distinctness (per-project, AGENTS.md §7)

Sentinel is deliberately unlike its siblings: not Quarry's search specimen
sheet, not Tollgate's flag panel, not Relay's radar scope-deck, not the
IaC auditor's report. Its UI is an **ICU patient monitor**: an ECG rhythm
trace (one beat per probe), bed cards with prognosis dials, a rhythm strip
per patient, and a code log. Domain (synthetic uptime + forecasting),
transport (scheduled probes + SSE), and metaphor are all chosen for this
problem.

### Frontend motion (rebuilt 2026-12-09)

The rhythm trace is now a live oscilloscope: a continuously scrolling
phosphor sweep with a leading dot, where each passing probe draws a green
P-QRS-T beat, a failure draws a flatline with a red ×, and the whole
trace turns red while the bed is down. Beds are triaged worst-prognosis-first
in a chip lane above the list, and an alarm banner (pulsing diagonal red
stripes, blinking icon) surfaces the worst open code and jumps to that bed
on click/Enter. The selected bed's panel flashes green on each successful
probe and red-borders while alarming. `prefers-reduced-motion` falls back to
a static per-check render; 390px layout has no horizontal overflow.

## Threat model / limits (honest)

- The prober fetches user-configured URLs — that is the product. In a shared
  deployment, restrict who can create monitors (admin-scoped API keys).
- Single-node scheduler + SQLite, by design. Horizontal scaling would need
  probe leases; documented in ARCHITECTURE.md.
- `resp.fp.raw._sock.getpeercert()` TLS introspection is a CPython
  implementation detail, guarded by try/except — worst case, cert runway
  shows "n/a" rather than crashing a probe.
- Demo monitors point at localhost (this server on :8010, Relay on :8000 if
  present, and a deliberately dead port 9) so every state is observable
  offline.
