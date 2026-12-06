"""The Churn Radar agent pipeline.

Three agents, one orchestrator, every action audit-logged:

  RiskScoringAgent  perceive (connectors) -> reason (weighted model) -> flag
  PlayDraftingAgent  perceive (risk profile) -> draft a personalized win-back play
  Orchestrator       runs the loop over all accounts

The model is a transparent weighted logistic regression over explainable
features — no black box. That is deliberate: a founder must be able to read
*why* an account was flagged before approving outreach, and the eval harness
can attribute every prediction to its drivers.
"""
import math
from datetime import datetime

from . import db
from .config import MODEL_VERSION, RISK_THRESHOLD
from .features import compute_features, compute_features_batch

# ---------------------------------------------------------------------------
# Risk scoring
# ---------------------------------------------------------------------------

REASON_TEMPLATES = {
    "days_since_login": lambda f: (
        f"No login in {f['days_since_login']} days"
        if f["days_since_login"] >= 7
        else f"Last login {f['days_since_login']} days ago"),
    "login_trend": lambda f: (
        f"Logins down {int(-f['login_trend'] * 100)}% vs prior 2 weeks"),
    "features_adopted": lambda f: (
        f"Using only {int(f['features_adopted'] * 5)} of 5 key features"),
    "failed_invoices_30d": lambda f: (
        f"{f['failed_invoices_30d']} failed payment"
        f"{'s' if f['failed_invoices_30d'] != 1 else ''} in last 30 days"),
    "downgrade_30d": lambda f: "Downgraded plan in last 30 days",
    "high_priority_open": lambda f: (
        f"{f['high_priority_open']} high-priority ticket"
        f"{'s' if f['high_priority_open'] != 1 else ''} open"),
    "open_tickets": lambda f: (
        f"{f['open_tickets']} open support ticket"
        f"{'s' if f['open_tickets'] != 1 else ''}"),
    "neg_sentiment_30d": lambda f: "Negative support sentiment in last 30 days",
    "seat_utilization": lambda f: (
        f"Only {int(f['seat_utilization'] * 100)}% of seats in use"),
    "tenure_days": lambda f: "Account is brand new (< 30 days old)",
    "days_to_renewal": lambda f: f"Renewal in {f['days_to_renewal']} days",
}


def _contributions(f: dict) -> dict:
    """Log-odds contribution of each feature. Positive = pushes toward churn."""
    c = {}
    c["days_since_login"] = 3.0 * min(f["days_since_login"], 60) / 60
    c["login_trend"] = 2.0 * max(0.0, min(-f["login_trend"], 1.0))
    c["features_adopted"] = 1.5 * (1 - f["features_adopted"])
    c["failed_invoices_30d"] = 3.5 * min(f["failed_invoices_30d"], 3) / 3
    c["downgrade_30d"] = 2.5 * f["downgrade_30d"]
    c["high_priority_open"] = 2.5 * min(f["high_priority_open"], 3) / 3
    c["open_tickets"] = 1.0 * min(f["open_tickets"], 4) / 4
    c["neg_sentiment_30d"] = 1.5 * f["neg_sentiment_30d"]
    c["seat_utilization"] = 1.0 * (1 - f["seat_utilization"])
    c["tenure_days"] = (1.0 * max(0, (30 - f["tenure_days"]) / 30)
                        - 0.8 * min(max(f["tenure_days"], 0), 365) / 365)
    dtr = f["days_to_renewal"]
    c["days_to_renewal"] = (1.2 * max(0, (14 - dtr) / 14)
                            - (0.3 if dtr > 180 else 0.0))
    return c


BIAS = -1.4


def sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


class RiskScoringAgent:
    name = "agent:risk-scorer"

    def score_account(self, account_id: str, as_of: datetime,
                      persist: bool = True, conn=None, features=None):
        if features is None:
            features = compute_features(account_id, as_of, conn=conn)
        contribs = _contributions(features)
        logit = BIAS + sum(contribs.values())
        score = round(sigmoid(logit), 4)
        drivers = sorted(((k, v) for k, v in contribs.items() if v > 0.25),
                         key=lambda kv: kv[1], reverse=True)
        reasons = [REASON_TEMPLATES[k](features) for k, _ in drivers[:4]]
        if persist:
            scored_at = db.utcnow_iso()
            row = (account_id, scored_at, score,
                   db.jdump(reasons), db.jdump(features), MODEL_VERSION)
            detail = f"score={score} drivers={[k for k, _ in drivers[:3]]}"
            if conn is not None:
                conn.execute(
                    """INSERT INTO risk_scores
                       (account_id, scored_at, score, reasons_json,
                        features_json, model_version)
                       VALUES (?,?,?,?,?,?)""",
                    row)
                db.log_action(self.name, "score_computed", "account",
                              account_id, detail, conn=conn)
            else:
                with db.connect() as c:
                    c.execute(
                        """INSERT INTO risk_scores
                           (account_id, scored_at, score, reasons_json,
                            features_json, model_version)
                           VALUES (?,?,?,?,?,?)""",
                        row)
                    db.log_action(self.name, "score_computed", "account",
                                  account_id, detail, conn=c)
        return score, reasons, features, contribs


# ---------------------------------------------------------------------------
# Win-back play drafting
# ---------------------------------------------------------------------------

PLAYBOOKS = {
    "payment_recovery": {
        "title": "Payment recovery",
        "incentive": "15% off for 3 months + 2 weeks free while billing is sorted",
        "subject": "Quick check-in about your {company} subscription",
        "body": (
            "Hi {first_name},\n\n"
            "I noticed your last {failed} payment{plural} didn't go through, "
            "and I wanted to reach out personally before anything interrupts "
            "your team's work in {company}.\n\n"
            "This is usually just an expired card — you can update it in 30 "
            "seconds from Settings > Billing. To make up for the hassle, I'll "
            "add 2 weeks free and take 15% off your next 3 months, no action "
            "needed on your end.\n\n"
            "If there's anything else behind this, just reply — I read every "
            "message.\n\n"
            "— Solana, founder"),
    },
    "reengagement": {
        "title": "Re-engagement",
        "incentive": "Free 20-min workflow review with the founder",
        "subject": "{first_name}, is {company} still getting value from us?",
        "body": (
            "Hi {first_name},\n\n"
            "I was looking at {company}'s workspace and noticed usage has "
            "quieted down — {login_line} and your team is using "
            "{n_features} of our 5 core features.\n\n"
            "Teams like yours usually get the most from {nudge_feature}, "
            "which {nudge_detail} Happy to set it up with you on a 20-minute "
            "call this week — I'll personally walk you through it.\n\n"
            "If we're not the right fit anymore, I'd rather hear it straight "
            "than watch you fade out. What's the one thing we could fix?\n\n"
            "— Solana, founder"),
    },
    "support_rescue": {
        "title": "Support rescue",
        "incentive": "1 month free + direct founder Slack channel",
        "subject": "About your open tickets — I'm stepping in personally",
        "body": (
            "Hi {first_name},\n\n"
            "You have {n_tickets} open ticket{s} with us right now, and "
            "frankly that's on me. I pulled each one up this morning and I'm "
            "personally driving them to resolution this week.\n\n"
            "I'm also opening a direct Slack channel between you and me so "
            "nothing like this sits in a queue again, and adding a free month "
            "to {company}'s account for the trouble.\n\n"
            "You'll hear from me by {eta} with an update on every ticket.\n\n"
            "— Solana, founder"),
    },
    "value_recap": {
        "title": "Value recap",
        "incentive": "20% off an annual plan (locks current pricing)",
        "subject": "What {company} got from us this quarter",
        "body": (
            "Hi {first_name},\n\n"
            "I saw the recent plan change and wanted to share what {company} "
            "actually got from us: {usage_line}\n\n"
            "If budget timing is the issue, I can move you to annual billing "
            "at 20% off — it locks your current pricing and usually pays for "
            "itself by month 9. If we're missing something you need, tell me "
            "what it is and I'll put it on the roadmap this quarter.\n\n"
            "— Solana, founder"),
    },
}

FEATURE_NUDGES = {
    "automations": ("automations", "they eliminate the manual work your team "
                    "is still doing by hand"),
    "reports": ("scheduled reports", "they put your KPIs in your inbox every "
                "Monday without anyone lifting a finger"),
    "integrations": ("integrations", "they connect the tools your team "
                     "already lives in"),
    "api": ("the API", "it lets your engineers pipe everything into your "
            "own stack"),
    "dashboard": ("shared dashboards", "they keep the whole team looking at "
                  "the same numbers"),
}


class PlayDraftingAgent:
    name = "agent:play-drafter"

    def draft(self, account_id: str, score: float, reasons: list,
              features: dict, contribs: dict, persist: bool = True,
              conn=None, account=None):
        if account is not None:
            acc = account
        elif conn is not None:
            acc = dict(conn.execute("SELECT * FROM accounts WHERE id = ?",
                                    (account_id,)).fetchone())
        else:
            with db.connect() as c:
                acc = dict(c.execute("SELECT * FROM accounts WHERE id = ?",
                                     (account_id,)).fetchone())
        first = acc["contact_name"].split()[0]

        billing_c = contribs.get("failed_invoices_30d", 0) + \
            contribs.get("downgrade_30d", 0)
        engage_c = (contribs.get("days_since_login", 0) +
                    contribs.get("login_trend", 0) +
                    contribs.get("features_adopted", 0))
        support_c = (contribs.get("high_priority_open", 0) +
                     contribs.get("open_tickets", 0) +
                     contribs.get("neg_sentiment_30d", 0))
        cat = max(("billing", billing_c), ("engagement", engage_c),
                  ("support", support_c), key=lambda kv: kv[1])[0]
        playbook = {"billing": "payment_recovery",
                    "engagement": "reengagement",
                    "support": "support_rescue"}[cat]
        if contribs.get("downgrade_30d", 0) > 1.5 and billing_c >= engage_c \
                and billing_c >= support_c:
            playbook = "value_recap"

        tpl = PLAYBOOKS[playbook]
        failed = features["failed_invoices_30d"]
        dsl = features["days_since_login"]
        login_line = (f"no one has logged in for {dsl} days"
                      if dsl >= 7 else f"last login was {dsl} days ago")
        n_features = int(features["features_adopted"] * 5)
        nudge_key = "automations"  # most common unused high-value feature
        nudge_feature, nudge_detail = FEATURE_NUDGES[nudge_key]
        n_open = features["open_tickets"]
        usage_line = (f"{features['tenure_days']} days with us, "
                      f"{n_features}/5 core features adopted")
        body = tpl["body"].format(
            first_name=first, company=acc["company"], failed=failed,
            plural="s" if failed != 1 else "", login_line=login_line,
            n_features=n_features, nudge_feature=nudge_feature,
            nudge_detail=nudge_detail, n_tickets=n_open,
            s="s" if n_open != 1 else "", eta="Thursday",
            usage_line=usage_line)
        subject = tpl["subject"].format(first_name=first,
                                       company=acc["company"])
        expected_save = round(max(0.20, 0.80 - 0.50 * score), 2)

        play_id = None
        if persist:
            row = (account_id, db.utcnow_iso(), playbook, subject, body,
                   tpl["incentive"], expected_save)
            if conn is not None:
                cur = conn.execute(
                    """INSERT INTO plays
                       (account_id, created_at, playbook, subject, body,
                        incentive, expected_save_prob, status)
                       VALUES (?,?,?,?,?,?,?, 'pending')""",
                    row)
                play_id = cur.lastrowid
                db.log_action(self.name, "play_drafted", "play", str(play_id),
                              f"playbook={playbook} account={account_id} "
                              f"score={score} awaiting human approval",
                              conn=conn)
            else:
                with db.connect() as c:
                    cur = c.execute(
                        """INSERT INTO plays
                           (account_id, created_at, playbook, subject, body,
                            incentive, expected_save_prob, status)
                           VALUES (?,?,?,?,?,?,?, 'pending')""",
                        row)
                    play_id = cur.lastrowid
                    db.log_action(self.name, "play_drafted", "play",
                                  str(play_id),
                                  f"playbook={playbook} account={account_id} "
                                  f"score={score} awaiting human approval",
                                  conn=c)
        return {"id": play_id, "playbook": playbook,
                "title": tpl["title"], "subject": subject, "body": body,
                "incentive": tpl["incentive"],
                "expected_save_prob": expected_save}


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

class Orchestrator:
    name = "agent:orchestrator"

    def __init__(self):
        self.scorer = RiskScoringAgent()
        self.drafter = PlayDraftingAgent()

    def run(self, as_of: datetime):
        flagged, drafted = [], []
        score_rows = []
        audit_entries = []
        scored_at = db.utcnow_iso()

        with db.connect() as conn:
            accounts = [dict(r) for r in
                        conn.execute("SELECT * FROM accounts").fetchall()]
            pending_accts = {
                r[0] for r in conn.execute(
                    "SELECT DISTINCT account_id FROM plays WHERE status = 'pending'"
                ).fetchall()
            }
            all_features = compute_features_batch(as_of, conn=conn)

            for acc in accounts:
                acc_id = acc["id"]
                score, reasons, features, contribs = self.scorer.score_account(
                    acc_id, as_of, persist=False,
                    features=all_features[acc_id])
                drivers = sorted(
                    ((k, v) for k, v in contribs.items() if v > 0.25),
                    key=lambda kv: kv[1], reverse=True)
                score_rows.append((
                    acc_id, scored_at, score,
                    db.jdump(reasons), db.jdump(features), MODEL_VERSION))
                audit_entries.append((
                    self.scorer.name, "score_computed", "account", acc_id,
                    f"score={score} drivers={[k for k, _ in drivers[:3]]}"))

                if score >= RISK_THRESHOLD:
                    flagged.append((acc_id, score))
                    if acc_id not in pending_accts:
                        play = self.drafter.draft(
                            acc_id, score, reasons, features, contribs,
                            persist=False, account=acc)
                        cur = conn.execute(
                            """INSERT INTO plays
                               (account_id, created_at, playbook, subject, body,
                                incentive, expected_save_prob, status)
                               VALUES (?,?,?,?,?,?,?, 'pending')""",
                            (acc_id, scored_at, play["playbook"],
                             play["subject"], play["body"], play["incentive"],
                             play["expected_save_prob"]))
                        play["id"] = cur.lastrowid
                        pending_accts.add(acc_id)
                        drafted.append(play)
                        audit_entries.append((
                            self.drafter.name, "play_drafted", "play",
                            str(play["id"]),
                            f"playbook={play['playbook']} account={acc_id} "
                            f"score={score} awaiting human approval"))

            conn.executemany(
                """INSERT INTO risk_scores
                   (account_id, scored_at, score, reasons_json,
                    features_json, model_version)
                   VALUES (?,?,?,?,?,?)""",
                score_rows)
            audit_entries.append((
                self.name, "pipeline_run", "system", "all",
                f"scored={len(accounts)} flagged={len(flagged)} "
                f"drafted={len(drafted)} threshold={RISK_THRESHOLD}"))
            db.log_actions(audit_entries, conn=conn)

        return {"scored": len(accounts), "flagged": flagged,
                "drafted": drafted}
