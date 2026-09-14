"""Mock data connectors for Churn Radar.

These stand in for the real integrations a production deployment would use:
  - BillingConnector    -> Stripe (invoices, failed payments, plan changes)
  - ProductAnalyticsConnector -> PostHog / Mixpanel (logins, feature usage, invites)
  - SupportConnector    -> Intercom / Zendesk (tickets, priority, sentiment)

Every connector is clearly labeled MOCK and exposes `source = "mock"` so the
demo never misrepresents live data. They read from the local seed database,
which is the honest stand-in for "your SaaS's real data" during the demo.
"""
from datetime import datetime

from . import db

MOCK_BANNER = "MOCK CONNECTOR - seed data only, no live API calls"


class BillingConnector:
    """Mock of the Stripe billing integration."""
    source = "mock"
    label = "Stripe (mock)"

    def get_invoices(self, account_id: str, days: int, as_of: datetime):
        cutoff = as_of.timestamp() - days * 86400
        with db.connect() as conn:
            rows = conn.execute(
                """SELECT ts, kind, detail FROM events
                   WHERE account_id = ? AND kind IN ('invoice_paid','invoice_failed')
                     AND CAST(strftime('%s', ts) AS INTEGER) >= ? ORDER BY ts""",
                (account_id, cutoff)).fetchall()
        return [dict(r) for r in rows]

    def failed_payment_count(self, account_id: str, days: int, as_of: datetime) -> int:
        return sum(1 for i in self.get_invoices(account_id, days, as_of)
                   if i["kind"] == "invoice_failed")

    def plan_changes(self, account_id: str, days: int, as_of: datetime):
        cutoff = as_of.timestamp() - days * 86400
        with db.connect() as conn:
            rows = conn.execute(
                """SELECT ts, kind, detail FROM events
                   WHERE account_id = ? AND kind IN ('downgrade','upgrade')
                     AND CAST(strftime('%s', ts) AS INTEGER) >= ? ORDER BY ts""",
                (account_id, cutoff)).fetchall()
        return [dict(r) for r in rows]


class ProductAnalyticsConnector:
    """Mock of the PostHog/Mixpanel product-analytics integration."""
    source = "mock"
    label = "PostHog (mock)"

    KEY_FEATURES = ["dashboard", "api", "reports", "integrations", "automations"]

    def get_events(self, account_id: str, days: int, as_of: datetime, kinds=None):
        cutoff = as_of.timestamp() - days * 86400
        q = """SELECT ts, kind, detail FROM events WHERE account_id = ?
               AND CAST(strftime('%s', ts) AS INTEGER) >= ?"""
        params = [account_id, cutoff]
        if kinds:
            q += " AND kind IN (%s)" % ",".join("?" * len(kinds))
            params += list(kinds)
        q += " ORDER BY ts"
        with db.connect() as conn:
            rows = conn.execute(q, params).fetchall()
        return [dict(r) for r in rows]

    def login_count(self, account_id: str, days: int, as_of: datetime) -> int:
        return len(self.get_events(account_id, days, as_of, kinds=["login"]))

    def days_since_last_login(self, account_id: str, as_of: datetime):
        with db.connect() as conn:
            row = conn.execute(
                """SELECT MAX(ts) AS m FROM events
                   WHERE account_id = ? AND kind = 'login'""",
                (account_id,)).fetchone()
        if not row or not row["m"]:
            return None
        last = datetime.fromisoformat(row["m"].replace("Z", "+00:00"))
        return (as_of - last).days

    def features_adopted(self, account_id: str, days: int, as_of: datetime) -> set:
        feats = set()
        for e in self.get_events(account_id, days, as_of, kinds=["feature_use"]):
            d = db.jload(e["detail"])
            if d.get("feature"):
                feats.add(d["feature"])
        return feats


class SupportConnector:
    """Mock of the Intercom/Zendesk support integration."""
    source = "mock"
    label = "Intercom (mock)"

    def get_tickets(self, account_id: str, days: int, as_of: datetime):
        cutoff = as_of.timestamp() - days * 86400
        with db.connect() as conn:
            rows = conn.execute(
                """SELECT * FROM tickets WHERE account_id = ?
                   AND CAST(strftime('%s', ts) AS INTEGER) >= ? ORDER BY ts""",
                (account_id, cutoff)).fetchall()
        return [dict(r) for r in rows]

    def open_tickets(self, account_id: str, as_of: datetime):
        with db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM tickets WHERE account_id = ? AND status = 'open'",
                (account_id,)).fetchall()
        return [dict(r) for r in rows]
