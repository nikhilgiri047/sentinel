"""SQLite persistence for Sentinel (stdlib sqlite3, WAL mode)."""

from __future__ import annotations

import hashlib
import secrets
import sqlite3
import threading
import time
import uuid


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def _now() -> float:
    return time.time()


SCHEMA = """
CREATE TABLE IF NOT EXISTS monitors (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'http',
    interval_sec INTEGER NOT NULL DEFAULT 30,
    timeout_sec REAL NOT NULL DEFAULT 10,
    keyword TEXT DEFAULT '',
    warn_latency_ms INTEGER NOT NULL DEFAULT 1000,
    enabled INTEGER NOT NULL DEFAULT 1,
    fail_threshold INTEGER NOT NULL DEFAULT 3,
    recover_threshold INTEGER NOT NULL DEFAULT 2,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS checks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    monitor_id TEXT NOT NULL,
    ts REAL NOT NULL,
    ok INTEGER NOT NULL,
    latency_ms REAL,
    status_code INTEGER,
    error TEXT DEFAULT '',
    cert_days REAL
);
CREATE INDEX IF NOT EXISTS idx_checks_monitor_ts ON checks(monitor_id, ts DESC);
CREATE TABLE IF NOT EXISTS incidents (
    id TEXT PRIMARY KEY,
    monitor_id TEXT NOT NULL,
    started_at REAL NOT NULL,
    ended_at REAL,
    reason TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_incidents_monitor ON incidents(monitor_id, started_at DESC);
CREATE TABLE IF NOT EXISTS api_keys (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    key_hash TEXT NOT NULL,
    scopes TEXT NOT NULL DEFAULT 'read',
    created_at REAL NOT NULL,
    last_used_at REAL
);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    actor TEXT DEFAULT 'dev',
    action TEXT NOT NULL,
    target TEXT DEFAULT '',
    detail TEXT DEFAULT ''
);
"""


class Store:
    def __init__(self, path: str):
        self._lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        with self._lock:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.executescript(SCHEMA)
            self.db.commit()

    # ---------- monitors ----------
    def create_monitor(self, data: dict) -> dict:
        mid = _id("mon")
        t = _now()
        with self._lock:
            self.db.execute(
                "INSERT INTO monitors (id,name,url,kind,interval_sec,timeout_sec,keyword,"
                "warn_latency_ms,enabled,fail_threshold,recover_threshold,created_at,updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    mid,
                    str(data.get("name") or "monitor")[:120],
                    str(data.get("url") or "")[:500],
                    str(data.get("kind") or "http"),
                    int(data.get("interval_sec") or 30),
                    float(data.get("timeout_sec") or 10),
                    str(data.get("keyword") or "")[:200],
                    int(data.get("warn_latency_ms") or 1000),
                    1 if data.get("enabled", True) else 0,
                    int(data.get("fail_threshold") or 3),
                    int(data.get("recover_threshold") or 2),
                    t,
                    t,
                ),
            )
            self.db.commit()
        return self.get_monitor(mid)

    def get_monitor(self, mid: str) -> dict | None:
        with self._lock:
            row = self.db.execute("SELECT * FROM monitors WHERE id=?", (mid,)).fetchone()
        return dict(row) if row else None

    def list_monitors(self) -> list[dict]:
        with self._lock:
            rows = self.db.execute("SELECT * FROM monitors ORDER BY created_at").fetchall()
        return [dict(r) for r in rows]

    def update_monitor(self, mid: str, data: dict) -> dict | None:
        allowed = {"name", "url", "kind", "interval_sec", "timeout_sec", "keyword",
                   "warn_latency_ms", "enabled", "fail_threshold", "recover_threshold"}
        fields = {k: v for k, v in data.items() if k in allowed}
        if not fields:
            return self.get_monitor(mid)
        cols = ", ".join(f"{k}=?" for k in fields)
        with self._lock:
            self.db.execute(f"UPDATE monitors SET {cols}, updated_at=? WHERE id=?",
                            (*fields.values(), _now(), mid))
            self.db.commit()
        return self.get_monitor(mid)

    def delete_monitor(self, mid: str) -> bool:
        with self._lock:
            self.db.execute("DELETE FROM checks WHERE monitor_id=?", (mid,))
            self.db.execute("DELETE FROM incidents WHERE monitor_id=?", (mid,))
            cur = self.db.execute("DELETE FROM monitors WHERE id=?", (mid,))
            self.db.commit()
        return cur.rowcount > 0

    # ---------- checks ----------
    def record_check(self, monitor_id: str, ok: bool, latency_ms, status_code, error: str, cert_days) -> dict:
        t = _now()
        with self._lock:
            cur = self.db.execute(
                "INSERT INTO checks (monitor_id,ts,ok,latency_ms,status_code,error,cert_days) VALUES (?,?,?,?,?,?,?)",
                (monitor_id, t, 1 if ok else 0, latency_ms, status_code, error or "", cert_days),
            )
            self.db.commit()
            cid = cur.lastrowid
        return {"id": cid, "monitor_id": monitor_id, "ts": t, "ok": ok,
                "latency_ms": latency_ms, "status_code": status_code, "error": error or "",
                "cert_days": cert_days}

    def recent_checks(self, monitor_id: str, limit: int = 100) -> list[dict]:
        with self._lock:
            rows = self.db.execute(
                "SELECT * FROM checks WHERE monitor_id=? ORDER BY ts DESC, id DESC LIMIT ?",
                (monitor_id, limit),
            ).fetchall()
        out = [dict(r) for r in rows]
        out.reverse()
        return out

    def last_check(self, monitor_id: str) -> dict | None:
        with self._lock:
            row = self.db.execute(
                "SELECT * FROM checks WHERE monitor_id=? ORDER BY ts DESC, id DESC LIMIT 1", (monitor_id,)
            ).fetchone()
        return dict(row) if row else None

    # ---------- incidents ----------
    def open_incident(self, monitor_id: str, reason: str) -> dict:
        iid = _id("inc")
        t = _now()
        with self._lock:
            self.db.execute("INSERT INTO incidents (id,monitor_id,started_at,ended_at,reason) VALUES (?,?,?,?,?)",
                            (iid, monitor_id, t, None, reason))
            self.db.commit()
        return {"id": iid, "monitor_id": monitor_id, "started_at": t, "ended_at": None, "reason": reason}

    def close_open_incident(self, monitor_id: str) -> bool:
        with self._lock:
            cur = self.db.execute(
                "UPDATE incidents SET ended_at=? WHERE monitor_id=? AND ended_at IS NULL", (_now(), monitor_id))
            self.db.commit()
        return cur.rowcount > 0

    def open_incident_for(self, monitor_id: str) -> dict | None:
        with self._lock:
            row = self.db.execute(
                "SELECT * FROM incidents WHERE monitor_id=? AND ended_at IS NULL ORDER BY started_at DESC LIMIT 1",
                (monitor_id,)).fetchone()
        return dict(row) if row else None

    def list_incidents(self, limit: int = 50) -> list[dict]:
        with self._lock:
            rows = self.db.execute(
                "SELECT * FROM incidents ORDER BY started_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    # ---------- stats ----------
    def uptime_ratio(self, monitor_id: str, window_sec: float = 86400) -> float | None:
        since = _now() - window_sec
        with self._lock:
            row = self.db.execute(
                "SELECT COUNT(*) n, SUM(ok) s FROM checks WHERE monitor_id=? AND ts>=?", (monitor_id, since)
            ).fetchone()
        if not row or not row["n"]:
            return None
        return float(row["s"] or 0) / float(row["n"])

    def counts(self) -> dict:
        with self._lock:
            m = self.db.execute("SELECT COUNT(*) n FROM monitors").fetchone()["n"]
            c = self.db.execute("SELECT COUNT(*) n, SUM(ok) s FROM checks").fetchone()
            inc = self.db.execute("SELECT COUNT(*) n FROM incidents WHERE ended_at IS NULL").fetchone()["n"]
        return {"monitors": m, "checks": c["n"], "ok_checks": int(c["s"] or 0), "open_incidents": inc}

    # ---------- api keys ----------
    @staticmethod
    def hash_key(key: str) -> str:
        return hashlib.sha256(key.encode()).hexdigest()

    def create_key(self, name: str, scopes: str) -> tuple[dict, str]:
        kid = _id("key")
        raw = "sk_" + secrets.token_hex(24)
        with self._lock:
            self.db.execute("INSERT INTO api_keys (id,name,key_hash,scopes,created_at) VALUES (?,?,?,?,?)",
                            (kid, name, self.hash_key(raw), scopes, _now()))
            self.db.commit()
        return {"id": kid, "name": name, "scopes": scopes, "created_at": _now()}, raw

    def find_key(self, raw: str) -> dict | None:
        with self._lock:
            row = self.db.execute("SELECT * FROM api_keys WHERE key_hash=?", (self.hash_key(raw),)).fetchone()
            if row:
                self.db.execute("UPDATE api_keys SET last_used_at=? WHERE id=?", (_now(), row["id"]))
                self.db.commit()
        return dict(row) if row else None

    def list_keys(self) -> list[dict]:
        with self._lock:
            rows = self.db.execute("SELECT id,name,scopes,created_at,last_used_at FROM api_keys ORDER BY created_at").fetchall()
        return [dict(r) for r in rows]

    def count_keys(self) -> int:
        with self._lock:
            return self.db.execute("SELECT COUNT(*) n FROM api_keys").fetchone()["n"]

    # ---------- audit ----------
    def audit(self, actor: str, action: str, target: str = "", detail: str = ""):
        with self._lock:
            self.db.execute("INSERT INTO audit (ts,actor,action,target,detail) VALUES (?,?,?,?,?)",
                            (_now(), actor, action, target, detail[:500]))
            self.db.commit()

    def list_audit(self, limit: int = 100) -> list[dict]:
        with self._lock:
            rows = self.db.execute("SELECT * FROM audit ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def close(self):
        with self._lock:
            self.db.close()
