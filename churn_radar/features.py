"""Feature engineering for churn risk.

Turns raw connector data (product events, billing, support) into the numeric
feature vector the risk-scoring agent consumes. Every feature is explainable,
which is what powers the human-readable 'why' behind each risk flag.
"""
from contextlib import nullcontext
from datetime import datetime

from .connectors import (BillingConnector, ProductAnalyticsConnector,
                         SupportConnector, cutoff_iso)
from . import db

billing = BillingConnector()
analytics = ProductAnalyticsConnector()
support = SupportConnector()

FEATURE_NAMES = [
    "days_since_login", "login_trend", "features_adopted",
    "failed_invoices_30d", "downgrade_30d",
    "open_tickets", "high_priority_open", "neg_sentiment_30d",
    "seat_utilization", "tenure_days", "days_to_renewal",
]


def compute_features(account_id: str, as_of: datetime, conn=None) -> dict:
    ctx = nullcontext(conn) if conn is not None else db.connect()
    with ctx as c:
        acc = dict(c.execute("SELECT * FROM accounts WHERE id = ?",
                             (account_id,)).fetchone())

        # --- engagement ---
        dsl = analytics.days_since_last_login(account_id, as_of, conn=c)
        days_since_login = 90 if dsl is None else min(dsl, 90)
        recent = analytics.login_count(account_id, 14, as_of, conn=c)
        prev = analytics.login_count(account_id, 28, as_of, conn=c) - recent
        login_trend = (recent - prev) / max(prev, 1)  # negative = falling off
        feats = analytics.features_adopted(account_id, 60, as_of, conn=c)
        features_adopted = len(feats) / len(ProductAnalyticsConnector.KEY_FEATURES)

        # --- billing ---
        failed_invoices_30d = billing.failed_payment_count(
            account_id, 30, as_of, conn=c)
        changes = billing.plan_changes(account_id, 30, as_of, conn=c)
        downgrade_30d = 1 if any(ch["kind"] == "downgrade" for ch in changes) else 0

        # --- support ---
        open_t = support.open_tickets(account_id, as_of, conn=c)
        open_tickets = len(open_t)
        high_priority_open = sum(1 for t in open_t
                                 if t["priority"] in ("high", "urgent"))
        recent_tickets = support.get_tickets(account_id, 30, as_of, conn=c)
        neg = [t for t in recent_tickets if t["sentiment"] < -0.2]
        neg_sentiment_30d = len(neg) / max(len(recent_tickets), 1)

    # --- account shape ---
    seat_utilization = acc["seats_used"] / max(acc["seats"], 1)
    signup = datetime.fromisoformat(acc["signup_date"])
    tenure_days = (as_of.date() - signup.date()).days
    renewal = datetime.fromisoformat(acc["renewal_date"])
    days_to_renewal = (renewal.date() - as_of.date()).days

    return {
        "days_since_login": days_since_login,
        "login_trend": round(login_trend, 3),
        "features_adopted": round(features_adopted, 3),
        "failed_invoices_30d": failed_invoices_30d,
        "downgrade_30d": downgrade_30d,
        "open_tickets": open_tickets,
        "high_priority_open": high_priority_open,
        "neg_sentiment_30d": round(neg_sentiment_30d, 3),
        "seat_utilization": round(seat_utilization, 3),
        "tenure_days": tenure_days,
        "days_to_renewal": days_to_renewal,
    }


def compute_features_batch(as_of: datetime, conn=None) -> dict[str, dict]:
    """Compute feature vectors for all accounts in 4 bulk SQL queries."""
    c14 = cutoff_iso(as_of, 14)
    c28 = cutoff_iso(as_of, 28)
    c30 = cutoff_iso(as_of, 30)
    c60 = cutoff_iso(as_of, 60)
    n_key_features = len(ProductAnalyticsConnector.KEY_FEATURES)
    as_of_date = as_of.date()

    ctx = nullcontext(conn) if conn is not None else db.connect()
    with ctx as c:
        cur = c.cursor()
        cur.row_factory = None

        accounts = cur.execute(
            "SELECT id, seats, seats_used, signup_date, renewal_date FROM accounts"
        ).fetchall()

        evt_stats = {}
        for row in cur.execute(
            """SELECT account_id,
                      MAX(CASE WHEN kind = 'login' THEN ts END),
                      SUM(CASE WHEN kind = 'login' AND ts >= ? THEN 1 ELSE 0 END),
                      SUM(CASE WHEN kind = 'login' AND ts >= ? THEN 1 ELSE 0 END),
                      SUM(CASE WHEN kind = 'invoice_failed' AND ts >= ? THEN 1 ELSE 0 END),
                      MAX(CASE WHEN kind = 'downgrade' AND ts >= ? THEN 1 ELSE 0 END)
               FROM events
               WHERE kind IN ('login', 'invoice_failed', 'downgrade')
               GROUP BY account_id""",
            (c14, c28, c30, c30),
        ):
            evt_stats[row[0]] = row[1:]

        feat_sets: dict[str, set] = {}
        for acc_id, detail in cur.execute(
            """SELECT DISTINCT account_id, detail FROM events
               WHERE kind = 'feature_use' AND ts >= ?""",
            (c60,),
        ):
            d = db.jload(detail)
            feat = d.get("feature")
            if feat:
                feat_sets.setdefault(acc_id, set()).add(feat)

        tkt_stats = {}
        for row in cur.execute(
            """SELECT account_id,
                      SUM(CASE WHEN status = 'open' THEN 1 ELSE 0 END),
                      SUM(CASE WHEN status = 'open' AND priority IN ('high', 'urgent') THEN 1 ELSE 0 END),
                      SUM(CASE WHEN ts >= ? THEN 1 ELSE 0 END),
                      SUM(CASE WHEN ts >= ? AND sentiment < -0.2 THEN 1 ELSE 0 END)
               FROM tickets
               GROUP BY account_id""",
            (c30, c30),
        ):
            tkt_stats[row[0]] = row[1:]

    out: dict[str, dict] = {}
    for acc_id, seats, seats_used, signup_date, renewal_date in accounts:
        last_login, recent, logins_28, failed_30d, downgrade_30d = evt_stats.get(
            acc_id, (None, 0, 0, 0, 0))
        if last_login:
            dsl = (as_of - datetime.fromisoformat(
                last_login.replace("Z", "+00:00"))).days
            days_since_login = min(dsl, 90)
        else:
            days_since_login = 90
        prev = logins_28 - recent
        login_trend = (recent - prev) / max(prev, 1)
        features_adopted = len(feat_sets.get(acc_id, ())) / n_key_features

        open_tickets, high_priority_open, recent_t, neg_t = tkt_stats.get(
            acc_id, (0, 0, 0, 0))
        neg_sentiment_30d = neg_t / max(recent_t, 1)

        seat_utilization = seats_used / max(seats, 1)
        tenure_days = (as_of_date - datetime.fromisoformat(signup_date).date()).days
        days_to_renewal = (datetime.fromisoformat(renewal_date).date() - as_of_date).days

        out[acc_id] = {
            "days_since_login": days_since_login,
            "login_trend": round(login_trend, 3),
            "features_adopted": round(features_adopted, 3),
            "failed_invoices_30d": failed_30d,
            "downgrade_30d": downgrade_30d,
            "open_tickets": open_tickets,
            "high_priority_open": high_priority_open,
            "neg_sentiment_30d": round(neg_sentiment_30d, 3),
            "seat_utilization": round(seat_utilization, 3),
            "tenure_days": tenure_days,
            "days_to_renewal": days_to_renewal,
        }
    return out
