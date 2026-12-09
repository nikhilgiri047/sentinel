"""Sentinel HTTP API + static UI + SSE live feed (stdlib http.server)."""



from __future__ import annotations



import json

import mimetypes

import os

import threading

import time

import urllib.parse

from concurrent.futures import ThreadPoolExecutor

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer



from . import __version__

from .prognosis import compute_prognosis

from .prober import IncidentTracker, run_probe

from .store import Store



STATE_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "static")

STATIC_DIR = os.path.abspath(os.environ.get("SENTINEL_STATIC") or STATE_DIR)



CSP = (

    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "

    "connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"

)





class Engine:

    """Probe scheduler + incident state. One tick loop, small pool."""



    def __init__(self, store: Store, executor_workers: int = 4):

        self.store = store

        self.tracker = IncidentTracker()

        self.pool = ThreadPoolExecutor(max_workers=executor_workers, thread_name_prefix="probe")

        self._next_due: dict[str, float] = {}

        self._inflight: set[str] = set()

        self._lock = threading.Lock()

        self._stop = threading.Event()

        self._thread: threading.Thread | None = None



    def start(self):

        self._thread = threading.Thread(target=self._loop, daemon=True, name="sentinel-worker")

        self._thread.start()



    def stop(self):

        self._stop.set()

        self.pool.shutdown(wait=False)



    def _loop(self):

        while not self._stop.is_set():

            try:

                self.tick()

            except Exception:

                pass  # worker must never die silently from one bad monitor

            self._stop.wait(1.0)



    def tick(self):

        now = time.time()

        for mon in self.store.list_monitors():

            if not mon.get("enabled"):

                continue

            mid = mon["id"]

            with self._lock:

                if mid in self._inflight:

                    continue

                due = self._next_due.get(mid, 0.0)

                if now < due:

                    continue

                self._inflight.add(mid)

            self.pool.submit(self._probe_and_record, mon)



    def _probe_and_record(self, mon: dict):

        mid = mon["id"]

        try:

            result = run_probe(mon)

            self.store.record_check(

                mid, result["ok"], result["latency_ms"], result["status_code"],

                result["error"], result["cert_days"],

            )

            transition = self.tracker.feed(

                mid, bool(result["ok"]), int(mon.get("fail_threshold") or 3), int(mon.get("recover_threshold") or 2)

            )

            if transition == "down":

                inc = self.store.open_incident(mid, result["error"] or "probe failed")

                self.store.audit("sentinel", "incident.opened", mid, inc["id"])

            elif transition == "up":

                self.store.close_open_incident(mid)

                self.store.audit("sentinel", "incident.closed", mid, "")

        except Exception as e:  # never lose the worker to one probe

            try:

                self.store.record_check(mid, False, None, None, f"prober error: {e}"[:300], None)

            except Exception:

                pass

        finally:

            with self._lock:

                self._inflight.discard(mid)

                self._next_due[mid] = time.time() + max(1, int(mon.get("interval_sec") or 30))



    def probe_now(self, mon: dict) -> dict:

        result = run_probe(mon)

        check = self.store.record_check(

            mon["id"], result["ok"], result["latency_ms"], result["status_code"],

            result["error"], result["cert_days"],

        )

        transition = self.tracker.feed(

            mon["id"], bool(result["ok"]), int(mon.get("fail_threshold") or 3), int(mon.get("recover_threshold") or 2)

        )

        if transition == "down":

            self.store.open_incident(mon["id"], result["error"] or "probe failed")

            self.store.audit("sentinel", "incident.opened", mon["id"], "")

        elif transition == "up":

            self.store.close_open_incident(mon["id"])

            self.store.audit("sentinel", "incident.closed", mon["id"], "")

        return check





def enrich_monitor(store: Store, mon: dict, base_url: str) -> dict:

    mid = mon["id"]

    last = store.last_check(mid)

    checks = store.recent_checks(mid, 100)

    prog = compute_prognosis(checks, int(mon.get("warn_latency_ms") or 1000), time.time())

    open_inc = store.open_incident_for(mid)

    out = dict(mon)

    out["last_check"] = last

    out["uptime_24h"] = store.uptime_ratio(mid, 86400)

    out["prognosis"] = prog

    out["state"] = "down" if open_inc else ("up" if last else "unknown")

    out["open_incident"] = open_inc

    out["checks"] = checks[-30:]

    return out





class SentinelServer(ThreadingHTTPServer):

    daemon_threads = True



    def __init__(self, addr, store: Store, run_worker: bool = True):

        self.store = store

        self.engine = Engine(store)

        if run_worker:

            self.engine.start()

        super().__init__(addr, make_handler(self.engine))





def make_handler(engine: Engine):

    store = engine.store



    class Handler(BaseHTTPRequestHandler):

        protocol_version = "HTTP/1.1"



        # ---------- helpers ----------

        def log_message(self, fmt, *args):  # quiet

            pass



        def _send_json(self, code: int, obj):

            body = json.dumps(obj).encode()

            self.send_response(code)

            self.send_header("Content-Type", "application/json; charset=utf-8")

            self.send_header("Content-Length", str(len(body)))

            self.send_header("Cache-Control", "no-store")

            self.send_header("X-Content-Type-Options", "nosniff")

            self.end_headers()

            self.wfile.write(body)



        def _err(self, code: int, msg: str):

            self._send_json(code, {"error": {"code": code, "message": msg}})



        def _auth_mode(self) -> tuple[str, str | None]:

            """Returns (scopes, actor). Open-dev when no keys exist."""

            if store.count_keys() == 0:

                return "admin read", "dev"

            raw = self.headers.get("X-API-Key") or ""

            auth = self.headers.get("Authorization") or ""

            if auth.lower().startswith("bearer "):

                raw = auth[7:].strip()

            if not raw:

                return "", None

            key = store.find_key(raw)

            if not key:

                return "", None

            return key.get("scopes") or "", key.get("name") or "key"



        def _require(self, scope: str) -> str | None:

            scopes, actor = self._auth_mode()

            if actor is None:

                self._err(401, "authentication required")

                return None

            if store.count_keys() > 0 and scope not in scopes.split() and "admin" not in scopes.split():

                self._err(403, f"missing scope: {scope}")

                return None

            self._actor = actor

            return actor



        def _body(self) -> dict:

            try:

                n = int(self.headers.get("Content-Length") or 0)

            except ValueError:

                n = 0

            if n <= 0:

                return {}

            raw = self.rfile.read(min(n, 1_000_000))

            try:

                v = json.loads(raw.decode("utf-8"))

                return v if isinstance(v, dict) else {}

            except Exception:

                return {}



        def _base(self) -> str:

            return f"http://{self.headers.get('Host', '127.0.0.1')}"



        # ---------- routing ----------

        def do_GET(self):

            parsed = urllib.parse.urlparse(self.path)

            path = parsed.path

            qs = urllib.parse.parse_qs(parsed.query)

            if path == "/api/v1/health":

                return self._send_json(200, {"status": "ok", "version": __version__,

                                              "monitors": len(store.list_monitors())})

            if path == "/api/v1/meta":

                scopes, _ = self._auth_mode()

                return self._send_json(200, {"version": __version__,

                                              "authMode": "open-dev" if store.count_keys() == 0 else "api-key",

                                              "scopes": scopes})

            if path == "/api/v1/stats":

                if self._require("read") is None:

                    return

                return self._send_json(200, {**store.counts(),

                                              "monitors": [enrich_monitor(store, m, self._base()) for m in store.list_monitors()]})

            if path == "/api/v1/monitors":

                if self._require("read") is None:

                    return

                return self._send_json(200, {"monitors": [enrich_monitor(store, m, self._base()) for m in store.list_monitors()]})

            if path.startswith("/api/v1/monitors/"):

                if self._require("read") is None:

                    return

                rest = path[len("/api/v1/monitors/"):]

                mid, _, sub = rest.partition("/")

                mon = store.get_monitor(mid)

                if not mon:

                    return self._err(404, "monitor not found")

                if sub == "prognosis":

                    checks = store.recent_checks(mid, 100)

                    return self._send_json(200, compute_prognosis(checks, int(mon.get("warn_latency_ms") or 1000), time.time()))

                if sub == "checks":

                    try:

                        lim = min(500, int((qs.get("limit") or ["100"])[0]))

                    except ValueError:

                        lim = 100

                    return self._send_json(200, {"checks": store.recent_checks(mid, lim)})

                if sub == "":

                    return self._send_json(200, enrich_monitor(store, mon, self._base()))

                return self._err(404, "not found")

            if path == "/api/v1/incidents":

                if self._require("read") is None:

                    return

                return self._send_json(200, {"incidents": store.list_incidents(100)})

            if path == "/api/v1/audit":

                if self._require("admin") is None:

                    return

                return self._send_json(200, {"audit": store.list_audit(100)})

            if path == "/api/v1/api-keys":

                if self._require("admin") is None:

                    return

                return self._send_json(200, {"keys": store.list_keys()})

            if path == "/api/v1/stream":

                if store.count_keys() > 0:

                    raw = (qs.get("api_key") or [""])[0]

                    key = store.find_key(raw) if raw else None

                    if not key or ("read" not in (key.get("scopes") or "") and "admin" not in (key.get("scopes") or "")):

                        return self._err(401, "stream requires a read-scoped api_key (?api_key=...)")

                return self._stream()

            if path.startswith("/api/"):

                return self._err(404, "not found")

            return self._static(path)



        def do_POST(self):

            path = urllib.parse.urlparse(self.path).path

            actor = self._require("admin")

            if actor is None:

                return

            data = self._body()

            if path == "/api/v1/monitors":

                url = (data.get("url") or "").strip()

                if not url:

                    return self._err(400, "url is required")

                mon = store.create_monitor(data)

                store.audit(actor, "monitor.created", mon["id"], mon.get("url", ""))

                return self._send_json(201, enrich_monitor(store, mon, self._base()))

            if path == "/api/v1/api-keys":

                name = (data.get("name") or "key").strip()[:60] or "key"

                scopes = (data.get("scopes") or "read").strip()

                if any(s not in ("read", "admin") for s in scopes.split()):

                    return self._err(400, "scopes must be read/admin")

                key_info, raw = store.create_key(name, scopes)

                store.audit(actor, "api_key.created", key_info["id"], name)

                return self._send_json(201, {**key_info, "key": raw})

            if path.startswith("/api/v1/monitors/") and path.endswith("/check-now"):

                mid = path[len("/api/v1/monitors/"):-len("/check-now")].strip("/")

                mon = store.get_monitor(mid)

                if not mon:

                    return self._err(404, "monitor not found")

                check = engine.probe_now(mon)

                store.audit(actor, "monitor.check_now", mid, "")

                return self._send_json(200, {"check": check, "monitor": enrich_monitor(store, mon, self._base())})

            return self._err(404, "not found")



        def do_PATCH(self):

            path = urllib.parse.urlparse(self.path).path

            actor = self._require("admin")

            if actor is None:

                return

            if path.startswith("/api/v1/monitors/"):

                mid = path[len("/api/v1/monitors/"):].strip("/")

                mon = store.update_monitor(mid, self._body())

                if not mon:

                    return self._err(404, "monitor not found")

                store.audit(actor, "monitor.updated", mid, "")

                return self._send_json(200, enrich_monitor(store, mon, self._base()))

            return self._err(404, "not found")



        def do_DELETE(self):

            path = urllib.parse.urlparse(self.path).path

            actor = self._require("admin")

            if actor is None:

                return

            if path.startswith("/api/v1/monitors/"):

                mid = path[len("/api/v1/monitors/"):].strip("/")

                if not store.delete_monitor(mid):

                    return self._err(404, "monitor not found")

                store.audit(actor, "monitor.deleted", mid, "")

                return self._send_json(200, {"deleted": mid})

            return self._err(404, "not found")



        def _stream(self):

            self.send_response(200)

            self.send_header("Content-Type", "text/event-stream; charset=utf-8")

            self.send_header("Cache-Control", "no-store")

            self.send_header("X-Accel-Buffering", "no")

            self.end_headers()

            try:

                self.wfile.write(b": connected\n\n")
                self.wfile.flush()

                while True:

                    payload = {"counts": store.counts(),

                               "monitors": [enrich_monitor(store, m, self._base()) for m in store.list_monitors()],

                               "incidents": store.list_incidents(20)}

                    self.wfile.write(f"data: {json.dumps(payload)}\n\n".encode())
                    self.wfile.flush()

                    time.sleep(1.5)

            except (BrokenPipeError, ConnectionResetError, OSError):

                return



        def _static(self, path: str):

            rel = "index.html" if path in ("/", "") else path.lstrip("/")

            full = os.path.normpath(os.path.join(STATIC_DIR, rel))

            if not full.startswith(STATIC_DIR):

                return self._err(404, "not found")

            if not os.path.isfile(full):

                return self._err(404, "not found")

            ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"

            with open(full, "rb") as f:

                body = f.read()

            self.send_response(200)

            self.send_header("Content-Type", ctype)

            self.send_header("Content-Length", str(len(body)))

            self.send_header("Content-Security-Policy", CSP)

            self.send_header("X-Content-Type-Options", "nosniff")

            self.send_header("Cache-Control", "no-cache")

            self.end_headers()

            self.wfile.write(body)



    return Handler





def create_server(host: str, port: int, store: Store, run_worker: bool = True) -> SentinelServer:

    return SentinelServer((host, port), store, run_worker=run_worker)

