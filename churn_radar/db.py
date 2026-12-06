"""SQLite persistence layer for Churn Radar.

All tables, helpers, and a tamper-evident audit log (hash-chained).
"""
import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id TEXT PRIMARY KEY,
    company TEXT NOT NULL,
    contact_name TEXT NOT NULL,
    contact_email TEXT NOT NULL,
    plan TEXT NOT NULL,               -- starter | growth | scale
    mrr REAL NOT NULL,
    seats INTEGER NOT NULL,
    seats_used INTEGER NOT NULL,
    industry TEXT NOT NULL,
    signup_date TEXT NOT NULL,        -- ISO date
    renewal_date TEXT NOT NULL,       -- ISO date
    label_churned INTEGER NOT NULL    -- 1 = churned within 30d after seed "now" (eval ground truth)
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    ts TEXT NOT NULL,                 -- ISO datetime
    kind TEXT NOT NULL,               -- login | feature_use | invite | api_call |
                                      -- invoice_paid | invoice_failed | downgrade | upgrade
    detail TEXT
);

CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    ts TEXT NOT NULL,
    priority TEXT NOT NULL,           -- low | normal | high | urgent
    sentiment REAL NOT NULL,          -- -1 (furious) .. +1 (delighted), from support tone
    subject TEXT NOT NULL,
    status TEXT NOT NULL,             -- open | closed
    resolved_ts TEXT
);

CREATE TABLE IF NOT EXISTS risk_scores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    scored_at TEXT NOT NULL,
    score REAL NOT NULL,
    reasons_json TEXT NOT NULL,
    features_json TEXT NOT NULL,
    model_version TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS plays (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    playbook TEXT NOT NULL,           -- payment_recovery | reengagement | support_rescue | value_recap
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    incentive TEXT,
    expected_save_prob REAL NOT NULL,
    status TEXT NOT NULL,             -- pending | approved | sent | rejected
    decided_at TEXT,
    decided_by TEXT,
    decision_note TEXT
);

CREATE TABLE IF NOT EXISTS outcomes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    play_id INTEGER,
    account_id TEXT NOT NULL,
    ts TEXT NOT NULL,
    result TEXT NOT NULL,             -- saved | churned | pending
    mrr_saved REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS eval_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    metrics_json TEXT NOT NULL,
    model_version TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    actor TEXT NOT NULL,              -- e.g. "agent:risk-scorer", "agent:play-drafter", "human:founder@demo"
    action TEXT NOT NULL,             -- e.g. "score_computed", "play_drafted", "play_approved", "play_sent"
    entity TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    detail TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    hash TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_acct ON events(account_id, ts);
CREATE INDEX IF NOT EXISTS idx_events_acct_kind_ts ON events(account_id, kind, ts);
CREATE INDEX IF NOT EXISTS idx_tickets_acct ON tickets(account_id, ts);
CREATE INDEX IF NOT EXISTS idx_tickets_acct_status ON tickets(account_id, status);
CREATE INDEX IF NOT EXISTS idx_scores_acct ON risk_scores(account_id, scored_at);
CREATE INDEX IF NOT EXISTS idx_scores_acct_id ON risk_scores(account_id, id DESC);
CREATE INDEX IF NOT EXISTS idx_plays_status_acct ON plays(status, account_id);
CREATE INDEX IF NOT EXISTS idx_plays_acct_id ON plays(account_id, id DESC);
CREATE INDEX IF NOT EXISTS idx_outcomes_result ON outcomes(result);
"""


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        if conn.in_transaction:
            conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.executescript(SCHEMA)


def _hash_entry(prev_hash: str, ts: str, actor: str, action: str,
                entity: str, entity_id: str, detail: str) -> str:
    payload = "|".join([prev_hash, ts, actor, action, entity, entity_id, detail])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _log_action_on(conn, actor: str, action: str, entity: str, entity_id: str,
                   detail: str = "") -> int:
    ts = utcnow_iso()
    row = conn.execute(
        "SELECT hash FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
    prev_hash = row[0] if row else "GENESIS"
    h = _hash_entry(prev_hash, ts, actor, action, entity, entity_id, detail)
    cur = conn.execute(
        """INSERT INTO audit_log (ts, actor, action, entity, entity_id,
                                  detail, prev_hash, hash)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (ts, actor, action, entity, entity_id, detail, prev_hash, h))
    return cur.lastrowid


def log_action(actor: str, action: str, entity: str, entity_id: str,
               detail: str = "", conn=None) -> int:
    """Append a tamper-evident audit entry. Returns the entry id."""
    if conn is not None:
        return _log_action_on(conn, actor, action, entity, entity_id, detail)
    with connect() as c:
        return _log_action_on(c, actor, action, entity, entity_id, detail)


def log_actions(entries: list[tuple[str, str, str, str, str]], conn=None) -> None:
    """Append multiple tamper-evident audit entries in a single transaction."""
    if not entries:
        return

    def _run(c):
        row = c.execute(
            "SELECT hash FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
        prev_hash = row[0] if row else "GENESIS"
        ts = utcnow_iso()
        rows = []
        for actor, action, entity, entity_id, detail in entries:
            h = _hash_entry(prev_hash, ts, actor, action, entity, entity_id,
                            detail)
            rows.append((ts, actor, action, entity, entity_id, detail,
                         prev_hash, h))
            prev_hash = h
        c.executemany(
            """INSERT INTO audit_log (ts, actor, action, entity, entity_id,
                                      detail, prev_hash, hash)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            rows)

    if conn is not None:
        _run(conn)
    else:
        with connect() as c:
            _run(c)


def verify_chain(conn=None) -> tuple[bool, int]:
    """Verify the audit hash chain. Returns (ok, entries_checked)."""
    def _verify(c):
        prev = "GENESIS"
        checked = 0
        cur = c.cursor()
        cur.row_factory = None
        for ts, actor, action, entity, entity_id, detail, prev_hash, h in cur.execute(
            "SELECT ts, actor, action, entity, entity_id, detail, prev_hash, hash "
            "FROM audit_log ORDER BY id"
        ):
            expect = _hash_entry(prev, ts, actor, action, entity, entity_id,
                                 detail)
            if expect != h or prev_hash != prev:
                return False, checked
            prev = h
            checked += 1
        return True, checked

    if conn is not None:
        return _verify(conn)
    with connect() as c:
        return _verify(c)


def jload(s: str):
    return json.loads(s) if s else {}


def jdump(o) -> str:
    return json.dumps(o)
