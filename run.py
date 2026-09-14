#!/usr/bin/env python3
"""Churn Radar — one-command demo.

    python3 run.py              seed -> agents -> eval -> serve dashboard
    python3 run.py --no-server  seed -> agents -> eval, then exit (CI/headless)
    python3 run.py --reseed     force a fresh re-seed before running

No dependencies beyond the Python 3 standard library.
No API keys. All data is fictional seed data, clearly labeled MOCK.
"""
import argparse
import sys

from churn_radar import db
from churn_radar.agents import Orchestrator
from churn_radar.config import DB_PATH, HOST, PORT
from churn_radar.eval import run_eval
from churn_radar.seed import NOW, seed
from churn_radar.web import serve


def main() -> int:
    ap = argparse.ArgumentParser(description="Churn Radar one-command demo")
    ap.add_argument("--no-server", action="store_true")
    ap.add_argument("--reseed", action="store_true")
    ap.add_argument("--port", type=int, default=PORT)
    args = ap.parse_args()

    print("◉ Churn Radar — churn-prevention agent for indie SaaS\n")

    if args.reseed or not DB_PATH.exists():
        print("→ Seeding mock data (Stripe / PostHog / Intercom stand-ins)…")
        stats = seed()
        print(f"  {stats['accounts']} accounts, {stats['events']} events, "
              f"{stats['tickets']} tickets, {stats['plays']} historical plays")
    else:
        db.init_db()
        print("→ Using existing database (pass --reseed for a fresh demo)")

    print("→ Running agent pipeline (risk-scorer → play-drafter)…")
    res = Orchestrator().run(NOW)
    print(f"  scored {res['scored']} accounts · "
          f"{len(res['flagged'])} flagged · {len(res['drafted'])} plays drafted")

    print("→ Running eval harness…")
    m = run_eval(NOW)
    c = m["confusion"]
    print(f"  accuracy {m['accuracy']:.1%} · precision {m['precision']:.1%} · "
          f"recall {m['recall']:.1%} · F1 {m['f1']:.3f} · AUC {m['auc']:.3f}")
    print(f"  confusion: TP={c['tp']} TN={c['tn']} FP={c['fp']} FN={c['fn']} · "
          f"driver coverage {m['driver_coverage']:.0%}")

    ok, n = db.verify_chain()
    print(f"→ Audit log: {'hash chain intact' if ok else 'CHAIN BROKEN'} "
          f"({n} entries)")

    if args.no_server:
        return 0

    print("\n—— Demo in your browser ——")
    print(f"  Landing page:  http://{HOST}:{args.port}/")
    print(f"  Dashboard:     http://{HOST}:{args.port}/app")
    print("  Try it: Overview → Approvals → approve a play → watch the audit log.")
    print("  Ctrl+C to stop.\n")
    serve(HOST, args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
