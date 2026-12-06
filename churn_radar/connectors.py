"""Mock data connectors for Churn Radar.

These stand in for the real integrations a production deployment would use:
  - BillingConnector    -> Stripe (invoices, failed payments, plan changes)
  - ProductAnalyticsConnector -> PostHog / Mixpanel (logins, feature usage, invites)
  - SupportConnector    -> Intercom / Zendesk (tickets, priority, sentiment)

Every connector is clearly labeled MOCK and exposes `source = "mock"` so the
demo never misrepresents live data. They read from the local seed database,
which is the honest stand-in for "your SaaS's real data" during the demo.
"""
import math
from contextlib import nullcontext
from datetime import datetime, timezone

from . import db

MOCK_BANNER = "MOCK CONNECTOR - seed data only, no live API calls"


def cutoff_iso(as_of: datetime, days: int) -> str:
    """ISO-8601 UTC cutoff matching `CAST(strftime('%s', ts) AS INTEGER) >= cutoff`."""
    cutoff_ts = math.ceil(as_of.timestamp() - days * 86400)
    return datetime.fromtimestamp(cutoff_ts, tz=timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ")


def _conn_ctx(conn):
    return nullcontext(conn) if conn is not None else db.connect()


class BillingConnector:
    """Mock of the Stripe billing integration."""
    source = "mock"
    label = "Stripe (mock)"

    def get_invoices(self, account_id: str, days: int, as_of: datetime,
                     conn=None):
        cutoff = cutoff_iso(as_of, days)
        with _conn_ctx(conn) as c:
            rows = c.execute(
                """SELECT ts, kind, detail FROM events
                   WHERE account_id = ? AND kind IN ('invoice_paid','invoice_failed')
                     AND ts >= ? ORDER BY ts""",
                (account_id, cutoff)).fetchall()
        return [dict(r) for r in rows]

    def failed_payment_count(self, account_id: str, days: int, as_of: datetime,
                             conn=None) -> int:
        cutoff = cutoff_iso(as_of, days)
        with _conn_ctx(conn) as c:
            row = c.execute(
                """SELECT COUNT(*) FROM events
                   WHERE account_id = ? AND kind = 'invoice_failed'
                     AND ts >= ?""",
                (account_id, cutoff)).fetchone()
        return row[0]

    def plan_changes(self, account_id: str, days: int, as_of: datetime,
                     conn=None):
        cutoff = cutoff_iso(as_of, days)
        with _conn_ctx(conn) as c:
            rows = c.execute(
                """SELECT ts, kind, detail FROM events
                   WHERE account_id = ? AND kind IN ('downgrade','upgrade')
                     AND ts >= ? ORDER BY ts""",
                (account_id, cutoff)).fetchall()
        return [dict(r) for r in rows]


class ProductAnalyticsConnector:
    """Mock of the PostHog/Mixpanel product-analytics integration."""
    source = "mock"
    label = "PostHog (mock)"

    KEY_FEATURES = ["dashboard", "api", "reports", "integrations", "automations"]

    def get_events(self, account_id: str, days: int, as_of: datetime,
                   kinds=None, conn=None):
        cutoff = cutoff_iso(as_of, days)
        q = """SELECT ts, kind, detail FROM events WHERE account_id = ?
               AND ts >= ?"""
        params = [account_id, cutoff]
        if kinds:
            q += " AND kind IN (%s)" % ",".join("?" * len(kinds))
            params += list(kinds)
        q += " ORDER BY ts"
        with _conn_ctx(conn) as c:
            rows = c.execute(q, params).fetchall()
        return [dict(r) for r in rows]

    def login_count(self, account_id: str, days: int, as_of: datetime,
                    conn=None) -> int:
        cutoff = cutoff_iso(as_of, days)
        with _conn_ctx(conn) as c:
            row = c.execute(
                """SELECT COUNT(*) FROM events
                   WHERE account_id = ? AND kind = 'login' AND ts >= ?""",
                (account_id, cutoff)).fetchone()
        return row[0]

    def days_since_last_login(self, account_id: str, as_of: datetime,
                              conn=None):
        with _conn_ctx(conn) as c:
            row = c.execute(
                """SELECT MAX(ts) AS m FROM events
                   WHERE account_id = ? AND kind = 'login'""",
                (account_id,)).fetchone()
        if not row or not row["m"]:
            return None
        last = datetime.fromisoformat(row["m"].replace("Z", "+00:00"))
        return (as_of - last).days

    def features_adopted(self, account_id: str, days: int, as_of: datetime,
                         conn=None) -> set:
        cutoff = cutoff_iso(as_of, days)
        with _conn_ctx(conn) as c:
            rows = c.execute(
                """SELECT DISTINCT detail FROM events
                   WHERE account_id = ? AND kind = 'feature_use' AND ts >= ?""",
                (account_id, cutoff)).fetchall()
        feats = set()
        for r in rows:
            d = db.jload(r[0])
            if d.get("feature"):
                feats.add(d["feature"])
        return feats


class SupportConnector:
    """Mock of the Intercom/Zendesk support integration."""
    source = "mock"
    label = "Intercom (mock)"

    def get_tickets(self, account_id: str, days: int, as_of: datetime,
                    conn=None):
        cutoff = cutoff_iso(as_of, days)
        with _conn_ctx(conn) as c:
            rows = c.execute(
                """SELECT * FROM tickets WHERE account_id = ?
                   AND ts >= ? ORDER BY ts""",
                (account_id, cutoff)).fetchall()
        return [dict(r) for r in rows]

    def open_tickets(self, account_id: str, as_of: datetime, conn=None):
        with _conn_ctx(conn) as c:
            rows = c.execute(
                "SELECT * FROM tickets WHERE account_id = ? AND status = 'open'",
                (account_id,)).fetchall()
        return [dict(r) for r in rows]
