"""Feature engineering for churn risk.

Turns raw connector data (product events, billing, support) into the numeric
feature vector the risk-scoring agent consumes. Every feature is explainable,
which is what powers the human-readable 'why' behind each risk flag.
"""
from datetime import datetime

from .connectors import (BillingConnector, ProductAnalyticsConnector,
                         SupportConnector)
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


def compute_features(account_id: str, as_of: datetime) -> dict:
    with db.connect() as conn:
        acc = conn.execute("SELECT * FROM accounts WHERE id = ?",
                           (account_id,)).fetchone()
    acc = dict(acc)

    # --- engagement ---
    dsl = analytics.days_since_last_login(account_id, as_of)
    days_since_login = 90 if dsl is None else min(dsl, 90)
    recent = analytics.login_count(account_id, 14, as_of)
    prev = analytics.login_count(account_id, 28, as_of) - recent
    login_trend = (recent - prev) / max(prev, 1)  # negative = falling off
    feats = analytics.features_adopted(account_id, 60, as_of)
    features_adopted = len(feats) / len(ProductAnalyticsConnector.KEY_FEATURES)

    # --- billing ---
    failed_invoices_30d = billing.failed_payment_count(account_id, 30, as_of)
    changes = billing.plan_changes(account_id, 30, as_of)
    downgrade_30d = 1 if any(c["kind"] == "downgrade" for c in changes) else 0

    # --- support ---
    open_t = support.open_tickets(account_id, as_of)
    open_tickets = len(open_t)
    high_priority_open = sum(1 for t in open_t
                             if t["priority"] in ("high", "urgent"))
    recent_tickets = support.get_tickets(account_id, 30, as_of)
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
