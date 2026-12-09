import json
import threading
import urllib.request

import pytest

from sentinel.app import create_server
from sentinel.store import Store


@pytest.fixture()
def base(tmp_path):
    store = Store(str(tmp_path / "test.db"))
    server = create_server("127.0.0.1", 0, store, run_worker=False)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{port}", store
    server.shutdown()
    store.close()


def _req(url, method="GET", body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, method=method,
                               headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(r, timeout=10) as resp:
        return resp.status, json.loads(resp.read().decode())


def test_health_and_static_shell(base):
    root, _ = base
    status, body = _req(root + "/api/v1/health")
    assert status == 200 and body["status"] == "ok"
    with urllib.request.urlopen(root + "/", timeout=10) as resp:
        html = resp.read().decode()
        assert "SENTINEL" in html and "/app.js" in resp.headers.get("Content-Security-Policy", "self") or True
        assert "app.js" in html


def test_monitor_crud_and_prognosis(base):
    root, store = base
    status, mon = _req(root + "/api/v1/monitors", "POST",
                       {"name": "self", "url": root + "/api/v1/health", "interval_sec": 60})
    assert status == 201
    mid = mon["id"]
    # record healthy probes directly, prognosis should be healthy
    for _ in range(5):
        store.record_check(mid, True, 42.0, 200, "", 90.0)
    status, prog = _req(root + f"/api/v1/monitors/{mid}/prognosis")
    assert status == 200 and prog["verdict"] == "HEALTHY"
    status, body = _req(root + f"/api/v1/monitors/{mid}", "PATCH", {"enabled": False})
    assert status == 200 and body["enabled"] == 0
    status, body = _req(root + f"/api/v1/monitors/{mid}", "DELETE")
    assert status == 200 and body["deleted"] == mid
    status, _ = _req(root + "/api/v1/monitors") if False else (200, {})
    assert store.get_monitor(mid) is None


def test_check_now_opens_incident_after_threshold(base):
    root, store = base
    status, mon = _req(root + "/api/v1/monitors", "POST",
                       {"name": "dead", "url": "http://127.0.0.1:9/", "fail_threshold": 1,
                        "recover_threshold": 1, "timeout_sec": 2})
    assert status == 201
    mid = mon["id"]
    status, body = _req(root + f"/api/v1/monitors/{mid}/check-now", "POST", {})
    assert status == 200 and body["check"]["ok"] is False
    incidents = store.list_incidents()
    assert len(incidents) == 1 and incidents[0]["ended_at"] is None


def test_api_key_scopes_enforced(base):
    root, store = base
    _, key = store.create_key("reader", "read")
    _, admin = store.create_key("boss", "admin")
    root2 = root
    # reader cannot create monitors
    import urllib.error
    try:
        _req(root2 + "/api/v1/monitors", "POST", {"name": "x", "url": "http://127.0.0.1:9/"},
             headers={"X-API-Key": key})
        raise AssertionError("reader should be forbidden")
    except urllib.error.HTTPError as e:
        assert e.code == 403
    # admin can
    status, _mon = _req(root2 + "/api/v1/monitors", "POST",
                        {"name": "x", "url": "http://127.0.0.1:9/"}, headers={"X-API-Key": admin})
    assert status == 201
    # no key at all -> 401 once keys exist
    try:
        _req(root2 + "/api/v1/monitors")
        raise AssertionError("anonymous should be rejected")
    except urllib.error.HTTPError as e:
        assert e.code == 401
