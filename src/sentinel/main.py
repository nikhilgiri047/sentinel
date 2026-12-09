"""Sentinel CLI: serve (default), seed, keys, check-now."""

from __future__ import annotations

import argparse
import json
import os
import sys

from . import __version__
from .app import create_server
from .store import Store


def data_path() -> str:
    d = os.environ.get("SENTINEL_DATA") or "data"
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "sentinel.db")


DEMO_MONITORS = [
    {"name": "sentinel-self", "url": "http://127.0.0.1:8010/api/v1/health", "kind": "http",
     "interval_sec": 15, "warn_latency_ms": 1000, "fail_threshold": 2, "recover_threshold": 1},
    {"name": "relay-tower", "url": "http://127.0.0.1:8000/api/v1/health", "kind": "http",
     "interval_sec": 15, "warn_latency_ms": 1000, "fail_threshold": 2, "recover_threshold": 1},
    {"name": "tcp-8010", "url": "tcp://127.0.0.1:8010", "kind": "tcp",
     "interval_sec": 30, "warn_latency_ms": 500, "fail_threshold": 2, "recover_threshold": 1},
    {"name": "gone-service", "url": "http://127.0.0.1:9/", "kind": "http",
     "interval_sec": 15, "warn_latency_ms": 1000, "fail_threshold": 2, "recover_threshold": 1},
]


def seed(store: Store) -> int:
    existing = {m["url"] for m in store.list_monitors()}
    n = 0
    for m in DEMO_MONITORS:
        if m["url"] not in existing:
            store.create_monitor(m)
            n += 1
    store.audit("seed", "demo.seeded", "", f"{n} monitors")
    return n


def cmd_serve(args) -> int:
    store = Store(data_path())
    if store.count_keys() == 0 and not store.list_monitors():
        n = seed(store)
        print(f"seeded {n} demo monitors")
    server = create_server("127.0.0.1", args.port, store, run_worker=True)
    print(f"Sentinel {__version__} listening on http://127.0.0.1:{args.port}/  db: {data_path()}  "
          f"auth: {'open-dev' if store.count_keys() == 0 else 'api-key'}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.engine.stop()
        store.close()
    return 0


def cmd_seed(args) -> int:
    store = Store(data_path())
    n = seed(store)
    print(json.dumps({"seeded": n, "monitors": len(store.list_monitors())}))
    store.close()
    return 0


def cmd_keys(args) -> int:
    store = Store(data_path())
    if args.keys_cmd == "create":
        info, raw = store.create_key(args.name, args.scopes)
        print(json.dumps({**info, "key": raw}))
    else:
        print(json.dumps({"keys": store.list_keys()}))
    store.close()
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="sentinel", description="Sentinel uptime monitor with predictive prognosis")
    sub = p.add_subparsers(dest="cmd")
    ps = sub.add_parser("serve")
    ps.set_defaults(fn=cmd_serve)
    ps.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8010")))
    pd = sub.add_parser("seed")
    pd.set_defaults(fn=cmd_seed)
    pk = sub.add_parser("keys")
    pk.add_argument("keys_cmd", choices=["create", "list"])
    pk.add_argument("--name", default="default")
    pk.add_argument("--scopes", default="read")
    pk.set_defaults(fn=cmd_keys)
    args = p.parse_args(argv)
    if not hasattr(args, "fn"):
        args = p.parse_args(["serve"])
        args.port = int(os.environ.get("PORT", "8010"))
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
