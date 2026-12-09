"""Honest local benchmark: prognosis scoring + in-process HTTP throughput.

Stdlib only. Prints machine spec + numbers; the verbatim output is checked
into docs/BENCHMARKS.md.
"""

import json
import platform
import sys
import threading
import time
import urllib.request

sys.path.insert(0, "src")

from sentinel.app import create_server  # noqa: E402
from sentinel.prognosis import compute_prognosis  # noqa: E402
from sentinel.store import Store  # noqa: E402


def main():
    print(f"machine: {platform.processor() or platform.machine()} {platform.platform()}")
    print(f"python: {sys.version.split()[0]}")

    # 1) prognosis scoring throughput (pure function over 100-check windows)
    t0 = 1_700_000_000.0
    checks = [{"ts": t0 + i * 60, "ok": i % 97 != 0, "latency_ms": 120.0 + i, "cert_days": 80.0}
              for i in range(100)]
    n = 20_000
    start = time.time()
    total_score = 0
    for _ in range(n):
        total_score += compute_prognosis(checks, 1000, t0)["score"]
    dt = time.time() - start
    print(f"prognosis (100 checks): {n / dt:,.0f} ops/s ({n} ops in {dt:.2f}s, checksum {total_score})")

    # 2) HTTP health throughput, keep-alive off, sequential fetch
    store = Store(":memory:")
    server = create_server("127.0.0.1", 0, store, run_worker=False)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{port}/api/v1/health"
    n2 = 300
    start = time.time()
    ok = 0
    for _ in range(n2):
        with urllib.request.urlopen(url, timeout=10) as r:
            body = json.loads(r.read().decode())
            ok += 1 if body.get("status") == "ok" else 0
    dt = time.time() - start
    print(f"HTTP GET /health (sequential): {n2 / dt:,.0f} req/s ({ok}/{n2} ok in {dt:.2f}s)")
    server.shutdown()
    store.close()


if __name__ == "__main__":
    main()
