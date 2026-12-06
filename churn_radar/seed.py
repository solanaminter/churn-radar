"""Deterministic seed data for the Churn Radar demo.

44 fictional SaaS customers across 7 archetypes, 90 days of product/billing/
support history, and labeled churn outcomes (churned within 30 days after the
seed "now") so the eval harness has ground truth.

Archetypes:
  healthy            low risk, stays            (label 0)
  disengaging        logins falling off a cliff (label 1)
  billing_trouble    failed invoices            (label 1)
  support_frustrated angry open tickets         (label 1)
  downgrader         just downgraded plan       (label 1)
  new                recent signup, thin data   (label 0)
  seasonal           quiet but annual/long-tenure, stays (label 0, hard negative)

~12% label noise keeps the eval honest (no perfect scores).
"""
import random
import sqlite3
from datetime import datetime, timedelta, timezone

from . import db
from .config import DB_PATH, DEMO_USER

NOW = datetime(2026, 9, 14, 12, 0, 0, tzinfo=timezone.utc)

COMPANIES = [
    "Vantia", "Loopforge", "Pipelane", "Draftwise", "Hexaloop", "Sprintbase",
    "Metricwise", "Cloudpilot", "Taskline", "Ferroscope", "Brightloop", "Quantia",
    "Shipwise", "Dataforge", "Teamloop", "Pixelpress", "Workstack", "Flowbase",
    "Insighthub", "Craftbase", "Devloop", "Testpilot", "Bugwatch", "Onboardly",
    "Docuflow", "Meetwise", "Schedulo", "Billwise", "Payloop", "Invoicia",
    "Timeforge", "Trackwise", "Hireloop", "Talentbase", "Leadforge", "Salesloop",
    "Marketwise", "Adpilot", "Seoforge", "Contentloop", "Supportwise", "Helpdeskly",
    "Chatforge", "Callwise",
]
FIRST = ["Ava", "Liam", "Maya", "Noah", "Zoe", "Ethan", "Isla", "Owen", "Ruby",
         "Felix", "Nora", "Hugo", "Iris", "Leo", "Cleo", "Max", "Nina", "Oscar",
         "Pia", "Quinn", "Rosa", "Sam", "Tina", "Umar", "Vera", "Wade", "Xena",
         "Yusuf", "Zara", "Milo", "June", "Kai", "Luna", "Ash", "Bea", "Cole"]
LAST = ["Chen", "Patel", "Garcia", "Kim", "Novak", "Rossi", "Haddad", "Muller",
        "Tanaka", "Okafor", "Larsen", "Silva", "Dubois", "Khan", "Moreau",
        "Ito", "Bakker", "Costa", "Weber", "Ali", "Nakamura", "Petrov"]
INDUSTRIES = ["Marketing", "DevTools", "HR", "Finance", "E-commerce",
              "Healthcare", "Education", "Legal"]
FEATURES = ["dashboard", "api", "reports", "integrations", "automations"]
TICKET_SUBJECTS = [
    "API rate limits too aggressive for our volume",
    "SSO login broken for half our team",
    "Invoice charged twice this month",
    "CSV export times out on large workspaces",
    "Need SOC 2 report for procurement review",
    "Data discrepancy between dashboard and API",
    "Slow load times for EU region this week",
    "Slack alerts stopped firing on Friday",
]

PLANS = {"starter": (49, 99), "growth": (199, 499), "scale": (799, 1999)}

# archetype -> (count, base daily login p, label)
ARCHETYPES = (
    [("healthy", 12, 0.75, 0)] +
    [("disengaging", 8, 0.70, 1)] +
    [("billing_trouble", 7, 0.65, 1)] +
    [("support_frustrated", 6, 0.60, 1)] +
    [("downgrader", 5, 0.55, 1)] +
    [("new", 4, 0.60, 0)] +
    [("seasonal", 2, 0.18, 0)]
)


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _event(event_rows, account_id, ts, kind, detail, stats):
    event_rows.append((account_id, iso(ts), kind, db.jdump(detail)))
    stats["events"] += 1


def seed() -> dict:
    rng = random.Random(20260914)
    db.init_db()
    conn = sqlite3.connect(DB_PATH)
    try:
        for t in ("outcomes", "plays", "risk_scores", "tickets", "events",
                  "accounts", "eval_runs", "audit_log"):
            conn.execute(f"DELETE FROM {t}")

        stats = {"accounts": 0, "events": 0, "tickets": 0, "plays": 0}
        account_rows = []
        event_rows = []
        ticket_rows = []
        idx = 0
        for archetype, count, base_p, label in ARCHETYPES:
            for _ in range(count):
                idx += 1
                acc_id = f"acc-{idx:03d}"
                company = COMPANIES[idx - 1]
                contact = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
                email = (contact.lower().replace(" ", ".") + "@" +
                         company.lower() + ".com")
                plan = rng.choices(["starter", "growth", "scale"],
                                   weights=[45, 40, 15])[0]
                lo, hi = PLANS[plan]
                mrr = round(rng.uniform(lo, hi), 2)
                seats = rng.choice([5, 10, 15, 25, 50])
                seats_used = max(1, int(seats * rng.uniform(0.4, 0.95)))
                industry = rng.choice(INDUSTRIES)
                if archetype == "new":
                    signup = NOW - timedelta(days=rng.randint(8, 25))
                elif archetype == "seasonal":
                    signup = NOW - timedelta(days=rng.randint(400, 700))
                else:
                    signup = NOW - timedelta(days=rng.randint(120, 600))
                tenure = (NOW - signup).days
                renewal = NOW + timedelta(
                    days=rng.randint(5, 60) if archetype != "seasonal"
                    else rng.randint(200, 330))
                final_label = 1 - label if rng.random() < 0.12 else label

                account_rows.append(
                    (acc_id, company, contact, email, plan, mrr, seats,
                     seats_used, industry, signup.date().isoformat(),
                     renewal.date().isoformat(), final_label))
                stats["accounts"] += 1

                # ---- 90 days of product events ----
                window = 90 if archetype != "new" else tenure
                for d in range(window, 0, -1):
                    day = NOW - timedelta(days=d)
                    p = base_p
                    if archetype == "disengaging":
                        p = base_p * (0.05 + 0.95 * (d / 90))
                    if rng.random() < p:
                        ts = day + timedelta(hours=rng.randint(8, 18),
                                             minutes=rng.randint(0, 59))
                        _event(event_rows, acc_id, ts, "login", {}, stats)
                        if rng.random() < 0.7:
                            feat = rng.choice(FEATURES)
                            _event(event_rows, acc_id,
                                   ts + timedelta(minutes=rng.randint(2, 40)),
                                   "feature_use", {"feature": feat}, stats)
                        if rng.random() < 0.06:
                            _event(event_rows, acc_id, ts + timedelta(minutes=5),
                                   "invite",
                                   {"invites": rng.randint(1, 3)}, stats)
                        if rng.random() < 0.25:
                            _event(event_rows, acc_id, ts + timedelta(minutes=10),
                                   "api_call",
                                   {"calls": rng.randint(50, 2000)}, stats)

                # ---- billing history ----
                for back in (75, 45, 15):
                    inv_day = NOW - timedelta(days=back + rng.randint(-2, 2))
                    failed = (archetype == "billing_trouble" and back <= 45
                              and rng.random() < 0.8)
                    kind = "invoice_failed" if failed else "invoice_paid"
                    _event(event_rows, acc_id, inv_day, kind,
                           {"amount": mrr, "attempt": 2 if failed else 1},
                           stats)
                if archetype == "downgrader":
                    _event(event_rows, acc_id,
                           NOW - timedelta(days=rng.randint(8, 20)),
                           "downgrade", {"from": "scale", "to": plan}, stats)
                if archetype == "billing_trouble":
                    # a second, recent failed retry inside the 30d window
                    _event(event_rows, acc_id,
                           NOW - timedelta(days=rng.randint(5, 10)),
                           "invoice_failed",
                           {"amount": mrr, "attempt": 3}, stats)
                if archetype == "healthy" and rng.random() < 0.25:
                    _event(event_rows, acc_id,
                           NOW - timedelta(days=rng.randint(20, 80)),
                           "upgrade", {"from": "starter", "to": plan}, stats)

                # ---- support tickets ----
                n_tickets = {"support_frustrated": rng.randint(3, 4),
                             "healthy": rng.randint(0, 2)}.get(
                                 archetype, rng.randint(0, 2))
                for _ in range(n_tickets):
                    tday = NOW - timedelta(days=rng.randint(1, 45))
                    if archetype == "support_frustrated":
                        priority = rng.choice(["high", "high", "urgent"])
                        sentiment = round(rng.uniform(-0.9, -0.4), 2)
                        status = rng.choice(["open", "open", "closed"])
                    else:
                        priority = rng.choice(["low", "normal", "normal"])
                        sentiment = round(rng.uniform(-0.1, 0.8), 2)
                        status = "closed"
                    resolved = (iso(tday + timedelta(hours=rng.randint(2, 72)))
                                if status == "closed" else None)
                    ticket_rows.append(
                        (acc_id, iso(tday), priority, sentiment,
                         rng.choice(TICKET_SUBJECTS), status, resolved))
                    stats["tickets"] += 1

        conn.executemany(
            """INSERT INTO accounts
               (id, company, contact_name, contact_email, plan, mrr,
                seats, seats_used, industry, signup_date, renewal_date,
                label_churned)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            account_rows)
        conn.executemany(
            "INSERT INTO events (account_id, ts, kind, detail) VALUES (?,?,?,?)",
            event_rows)
        conn.executemany(
            """INSERT INTO tickets
               (account_id, ts, priority, sentiment, subject,
                status, resolved_ts)
               VALUES (?,?,?,?,?,?,?)""",
            ticket_rows)

        _seed_history(conn, rng, stats)
        conn.commit()
    finally:
        conn.close()
    return stats


def _seed_history(conn, rng, stats):
    """Historical plays + outcomes from last month, so outcome tracking
    and 'saved MRR' KPIs have something real to show."""
    accounts = conn.execute(
        "SELECT id, company, mrr FROM accounts").fetchall()
    sample = rng.sample(accounts, 10)
    playbooks = ["payment_recovery", "reengagement", "support_rescue",
                 "value_recap"]
    audit_entries = []
    for i, acc in enumerate(sample):
        created = NOW - timedelta(days=rng.randint(25, 45))
        decided = created + timedelta(hours=rng.randint(2, 30))
        pb = playbooks[i % len(playbooks)]
        saved = rng.random() < 0.7
        cur = conn.execute(
            """INSERT INTO plays
               (account_id, created_at, playbook, subject, body, incentive,
                expected_save_prob, status, decided_at, decided_by,
                decision_note)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (acc[0], iso(created), pb,
             f"Historical {pb} play for {acc[1]}",
             "Seeded historical play body.", "10% loyalty discount",
             0.6, "sent", iso(decided), DEMO_USER,
             "Seeded historical decision"))
        play_id = cur.lastrowid
        conn.execute(
            """INSERT INTO outcomes (play_id, account_id, ts, result, mrr_saved)
               VALUES (?,?,?,?,?)""",
            (play_id, acc[0], iso(decided + timedelta(days=10)),
             "saved" if saved else "churned", acc[2] if saved else 0))
        stats["plays"] += 1
        pid = str(play_id)
        audit_entries.append((
            "agent:play-drafter", "play_drafted", "play",
            pid, f"Seeded historical {pb} play"))
        audit_entries.append((
            f"human:{DEMO_USER}", "play_approved", "play",
            pid, "Seeded historical approval"))
        audit_entries.append((
            "agent:orchestrator", "play_sent", "play",
            pid, "Seeded historical send (mock)"))
    db.log_actions(audit_entries, conn=conn)


if __name__ == "__main__":
    s = seed()
    print(f"Seeded {s['accounts']} accounts, {s['events']} events, "
          f"{s['tickets']} tickets, {s['plays']} historical plays.")
