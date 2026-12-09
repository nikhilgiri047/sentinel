"""Synthetic prober: HTTP(S)/TCP checks with TLS expiry capture.

Implements the probe *and* the incident state machine with hysteresis
(flap damping): a monitor is declared DOWN only after `fail_threshold`
consecutive failures and UP again only after `recover_threshold`
consecutive successes — the same anti-flap idea the SRE Book recommends
(alerts must hold for more than one evaluation cycle), applied per monitor.
"""

from __future__ import annotations

import socket
import time
import urllib.error
import urllib.request


def probe_http(url: str, timeout: float, keyword: str = "") -> dict:
    """Probe an http(s) URL. Returns {ok, latency_ms, status_code, error, cert_days}."""
    start = time.time()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Sentinel/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - user-configured monitor URL
            body = resp.read(65536)
            status = resp.status
            cert_days = None
            try:
                peercert = resp.fp.raw._sock.getpeercert()  # type: ignore[attr-defined]
                not_after = peercert.get("notAfter") if peercert else None
                if not_after:
                    import email.utils
                    import datetime

                    exp = email.utils.parsedate_to_datetime(not_after)
                    cert_days = (exp - datetime.datetime.now(datetime.timezone.utc)).total_seconds() / 86400.0
            except Exception:
                cert_days = None
        lat = (time.time() - start) * 1000.0
        ok = 200 <= status < 400
        error = ""
        if ok and keyword:
            text = body.decode("utf-8", "replace")
            if keyword not in text:
                ok = False
                error = f"keyword not found: {keyword[:60]}"
        return {"ok": ok, "latency_ms": lat, "status_code": status, "error": error, "cert_days": cert_days}
    except urllib.error.HTTPError as e:
        return {"ok": False, "latency_ms": (time.time() - start) * 1000.0,
                "status_code": e.code, "error": f"HTTP {e.code}", "cert_days": None}
    except Exception as e:  # URLError, timeout, SSL, DNS...
        return {"ok": False, "latency_ms": (time.time() - start) * 1000.0,
                "status_code": None, "error": f"{type(e).__name__}: {e}"[:300], "cert_days": None}


def probe_tcp(url: str, timeout: float) -> dict:
    """Probe host:port extracted from `tcp://host:port` or host:port."""
    start = time.time()
    target = url.split("://", 1)[-1].strip("/").split("/")[0]
    host, _, port = target.rpartition(":")
    if not host or not port.isdigit():
        return {"ok": False, "latency_ms": (time.time() - start) * 1000.0,
                "status_code": None, "error": "bad tcp target (want host:port)", "cert_days": None}
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            pass
        return {"ok": True, "latency_ms": (time.time() - start) * 1000.0,
                "status_code": None, "error": "", "cert_days": None}
    except Exception as e:
        return {"ok": False, "latency_ms": (time.time() - start) * 1000.0,
                "status_code": None, "error": f"{type(e).__name__}: {e}"[:300], "cert_days": None}


def run_probe(monitor: dict) -> dict:
    kind = (monitor.get("kind") or "http").lower()
    url = monitor.get("url") or ""
    timeout = float(monitor.get("timeout_sec") or 10)
    if kind == "tcp":
        return probe_tcp(url, timeout)
    return probe_http(url, timeout, monitor.get("keyword") or "")


class IncidentTracker:
    """Per-monitor hysteresis state machine. Pure-ish: feed results, get transitions."""

    def __init__(self):
        self._state: dict[str, dict] = {}

    def feed(self, monitor_id: str, ok: bool, fail_threshold: int, recover_threshold: int) -> str | None:
        """Returns 'down' | 'up' on transition, else None."""
        st = self._state.setdefault(monitor_id, {"state": "up", "streak": 0})
        if ok:
            if st["state"] == "down":
                st["streak"] += 1
                if st["streak"] >= max(1, recover_threshold):
                    st["state"], st["streak"] = "up", 0
                    return "up"
            else:
                st["streak"] = 0
        else:
            if st["state"] == "up":
                st["streak"] += 1
                if st["streak"] >= max(1, fail_threshold):
                    st["state"], st["streak"] = "down", 0
                    return "down"
            else:
                st["streak"] = 0
        return None

    def state(self, monitor_id: str) -> str:
        return self._state.get(monitor_id, {}).get("state", "up")
