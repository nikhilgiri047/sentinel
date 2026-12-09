import time

from sentinel.prognosis import compute_prognosis


def _series(n=40, ok=True, lat=100.0, slope_ms_h=0.0, cert_days=None, step_s=60):
    t0 = 1_700_000_000.0
    out = []
    for i in range(n):
        out.append({
            "ts": t0 + i * step_s,
            "ok": ok,
            "latency_ms": None if lat is None else lat + slope_ms_h * (i * step_s / 3600.0),
            "cert_days": cert_days,
        })
    return out


def test_healthy_baseline():
    p = compute_prognosis(_series(), 1000, time.time())
    assert p["verdict"] == "HEALTHY"
    assert p["score"] >= 85


def test_all_failing_is_critical():
    rows = _series(ok=False, lat=None)
    for r in rows:
        r["latency_ms"] = None
    p = compute_prognosis(rows, 1000, time.time())
    assert p["verdict"] == "CRITICAL"
    assert p["signals"]["burn_rate"] > 100


def test_rising_latency_warns_before_failure():
    # Still succeeding, but latency climbing steeply toward the warn line.
    p = compute_prognosis(_series(lat=200.0, slope_ms_h=900.0), 1000, time.time())
    assert p["forecast_hours"] is not None
    assert "\u2192" not in p["summary"]  # no stray glyphs
    assert p["score"] < 100


def test_cert_expiry_penalised_and_forecast():
    p = compute_prognosis(_series(cert_days=3.0), 1000, time.time())
    assert p["signals"]["cert_days"] == 3.0
    assert p["forecast_hours"] is not None and p["forecast_hours"] <= 72
    assert p["score"] < 90


def test_flapping_penalised():
    rows = _series()
    for i, r in enumerate(rows):
        r["ok"] = (i % 2 == 0)
    p = compute_prognosis(rows, 1000, time.time())
    assert p["signals"]["flaps"] >= 10
    assert p["score"] < 100


def test_empty_is_unknown():
    p = compute_prognosis([], 1000, time.time())
    assert p["verdict"] == "UNKNOWN"
    assert p["forecast_hours"] is None
