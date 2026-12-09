"""The Prognosis Score — Sentinel's world-first capability.

Open-source monitors (Uptime Kuma, Gatus, blackbox_exporter) and hosted ones
(UptimeRobot, Better Stack) detect *current* failure well, but none publish a
single predictive early-warning number per monitor: "how likely is this
service to fail, and how soon?"  Sentinel computes a composite Prognosis
Score (0-100, 100 = healthy) from four independent signals and forecasts a
time-to-failure when a degrading trend is measurable:

1. Latency trend  — least-squares slope of recent successful latencies.
2. Error-budget burn — failed/total ratio vs. a 99.9% SLO window (multiwindow
   burn-rate idea from the Google SRE Workbook, applied per monitor).
3. Cert/day runway — days until TLS certificate (or domain) expiry.
4. Flap rate — up/down transitions in the recent window (hysteresis quality).

Each signal contributes a penalty; the score is 100 minus weighted penalties.
The forecast extrapolates the latency slope to the monitor's warning latency
and the burn rate to SLO exhaustion (capped), returning the sooner estimate.
"""

from __future__ import annotations

SLO = 0.999  # 99.9% availability objective over the look-back window


def _linreg_slope_per_hour(points: list[tuple[float, float]]) -> float:
    """Least-squares slope in units/hour. points = [(ts_seconds, value)]."""
    n = len(points)
    if n < 3:
        return 0.0
    xs = [(t - points[0][0]) / 3600.0 for t, _ in points]
    ys = [v for _, v in points]
    mx = sum(xs) / n
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return 0.0
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True))
    return num / den


def _clamp(x: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, x))


def compute_prognosis(checks: list[dict], warn_latency_ms: int, now: float) -> dict:
    """Compute score/verdict/forecast from recent check dicts (oldest first).

    Each check: {ts, ok, latency_ms, cert_days}. Pure function — easy to test.
    """
    if not checks:
        return {
            "score": 50, "verdict": "UNKNOWN", "forecast_hours": None,
            "signals": {"latency_trend": None, "burn_rate": None, "cert_days": None, "flaps": 0},
            "summary": "No data yet — first probe will establish a baseline.",
        }

    total = len(checks)
    failed = sum(1 for c in checks if not c.get("ok"))
    error_ratio = failed / total if total else 0.0
    burn = error_ratio / (1.0 - SLO) if SLO < 1 else 0.0  # >1 exhausts budget in-window

    ok_lat = [(c["ts"], float(c["latency_ms"])) for c in checks if c.get("ok") and c.get("latency_ms") is not None]
    slope_h = _linreg_slope_per_hour(ok_lat[-30:])
    _win = ok_lat[-30:]
    if len(_win) < 3 or (_win[-1][0] - _win[0][0]) < 300:
        # <5 min of samples: per-hour extrapolation of a seconds-scale window
        # is noise, not signal. Report no trend until the window earns one.
        slope_h = 0.0
    last_lat = ok_lat[-1][1] if ok_lat else None

    cert = None
    for c in reversed(checks):
        if c.get("cert_days") is not None:
            cert = float(c["cert_days"])
            break

    flaps = 0
    prev = None
    for c in checks:
        cur = bool(c.get("ok"))
        if prev is not None and cur != prev:
            flaps += 1
        prev = cur

    # ---- penalties (each capped, weights sum to 100) ----
    p_burn = _clamp(burn * 18.0, 0, 45)                       # burn 2.5 -> full 45
    if cert is None:
        p_cert = 0.0
    elif cert <= 0:
        p_cert = 35.0
    elif cert < 7:
        p_cert = 35.0 * (1.0 - cert / 7.0) + 10.0
    elif cert < 30:
        p_cert = 12.0 * (1.0 - (cert - 7) / 23.0)
    else:
        p_cert = 0.0
    p_lat = 0.0
    if last_lat is not None and warn_latency_ms > 0:
        ratio = last_lat / warn_latency_ms
        if ratio > 1:
            p_lat = _clamp(25.0 * (ratio - 1.0), 0, 25)
        elif slope_h > 0:
            p_lat = _clamp(slope_h * 0.4, 0, 15)              # rising trend hurts even if still fast
    p_flap = _clamp(flaps * 4.0, 0, 20)

    score = int(round(_clamp(100.0 - p_burn - p_cert - p_lat - p_flap)))
    if error_ratio >= 0.5:
        # Majority failures in-window: already failed, not a forecast case.
        score = min(score, 20)
    if score >= 85:
        verdict = "HEALTHY"
    elif score >= 65:
        verdict = "GUARDED"
    elif score >= 40:
        verdict = "AT RISK"
    else:
        verdict = "CRITICAL"

    # ---- forecast: sooner of (latency hits warn level) / (budget exhausts) ----
    forecast = None
    parts: list[str] = []
    if slope_h > 0 and last_lat is not None and warn_latency_ms > last_lat:
        h = (warn_latency_ms - last_lat) / slope_h
        if h <= 24 * 30:
            forecast = h
            parts.append(f"latency trending to {warn_latency_ms}ms in ~{h:.1f}h")
    if burn > 1 and error_ratio > 0:
        # hours until cumulative window error ratio reaches 0.1% SLO breach is 1; use burn to exhaustion of 30d budget proxy
        h = (0.001 * 24 * 30) / max(burn * 0.001, 1e-9) / 24.0 * 24.0  # 30d budget / burn-rate per day, hours
        h = 720.0 / burn
        if forecast is None or h < forecast:
            forecast = h
        parts.append(f"error budget burning at {burn:.1f}x")
    if cert is not None and cert < 30:
        h = cert * 24.0
        if forecast is None or h < forecast:
            forecast = h
        parts.append(f"certificate expires in {cert:.0f}d")

    if verdict == "HEALTHY":
        summary = "Vital signs nominal. No degradation trend detected."
    elif verdict == "GUARDED":
        summary = "Minor drift detected — watch the trend, no action needed yet."
    elif verdict == "AT RISK":
        summary = "Degradation in progress" + ("; " + "; ".join(parts) if parts else "") + "."
    else:
        summary = "Failure likely soon" + ("; " + "; ".join(parts) if parts else "") + ". Act now."

    return {
        "score": score,
        "verdict": verdict,
        "forecast_hours": round(forecast, 2) if forecast is not None else None,
        "signals": {
            "latency_trend_ms_per_hour": round(slope_h, 3),
            "burn_rate": round(burn, 3),
            "error_ratio": round(error_ratio, 5),
            "cert_days": round(cert, 2) if cert is not None else None,
            "flaps": flaps,
            "last_latency_ms": round(last_lat, 1) if last_lat is not None else None,
        },
        "summary": summary,
    }
