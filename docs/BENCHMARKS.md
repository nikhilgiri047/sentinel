# Benchmarks

Measured with `python scripts/benchmark.py` (stdlib only). Never cite a
number that is not on this page.

## Machine

```text
machine: Intel64 Family 6 Model 151 Stepping 5, GenuineIntel Windows-10-10.0.26300-SP0
python: 3.11.9
```

## Verbatim run

```text
machine: Intel64 Family 6 Model 151 Stepping 5, GenuineIntel Windows-10-10.0.26300-SP0
python: 3.11.9
prognosis (100 checks): 24,277 ops/s (20000 ops in 0.82s, checksum 560000)
HTTP GET /health (sequential): 131 req/s (300/300 ok in 2.28s)
```

## Reading the numbers

- **Prognosis scoring** is a pure function over the last 100 checks of a
  monitor; ~24k scores/sec single-threaded means recomputing it on every SSE
  snapshot and every API read is noise (<0.1% of a core at ward scale).
- **HTTP health** at 131 req/s is sequential `urllib` with connection setup
  per request on localhost — a floor, not a ceiling; the ward UI needs a
  handful of requests per second.

## Tests (the other half of "prove it")

`python -m pytest tests -q` → **10 passed** (prognosis units incl. the
all-failing CRITICAL regression, API CRUD/prognosis/incident/scope tests).
`ruff check src tests scripts` → clean.
