# ◉ Churn Radar — catch churn before it happens

An always-on **churn-prevention agent for indie SaaS founders**. It watches
billing, product-usage and support signals, flags the accounts about to churn
*with human-readable reasons*, drafts a personalized win-back play for each
one — and **never sends a word without your approval**.

Built for the [AI Builders Hackathon 2026](https://ai-builders-hackathon-2026.devpost.com/)
(deadline Sept 15, 2026). Fully online demo, zero dependencies, zero API keys.

## Demo

Watch the narrated explainer — how Churn Radar catches churn before it happens (~90 seconds):

[Watch the demo video](https://github.com/solanaminter/churn-radar/blob/master/assets/churn-radar-demo.mp4)

## The problem

Indie SaaS founders lose 5–10% of MRR every month to *silent* churn. The
signals are all there — failed payments, logins falling off a cliff, angry
support tickets — but they're scattered across Stripe, PostHog and Intercom,
and nobody is watching them full-time. Founders find out from the cancellation
email, when it's already too late.

## User story

> **Solana** runs a $30k MRR B2B SaaS. Every Monday she opens Churn Radar and
> sees 3 accounts flagged "at risk" with reasons like *"2 failed payments in
> 30 days"* and *"no login in 21 days"*. For each one the agent has drafted a
> win-back email — payment-recovery offer, founder check-in, support rescue —
> personalized with the customer's actual usage. She approves two, rejects one
> ("they told us they're pausing for summer — don't email them"), and gets on
> with her week. A month later the dashboard shows $1,947 in saved MRR and a
> 70% win-back rate. Nothing was ever sent without her say-so, and every step
> is in the audit log.

## How to run

```bash
python3 run.py
```

That's it. No `pip install`, no API keys, no Docker — **Python 3.10+ stdlib
only**. The command seeds the demo database, runs the agent pipeline, runs the
eval harness, prints the results, and serves the dashboard:

- Landing page (product + pricing): http://127.0.0.1:5000/
- Live dashboard: http://127.0.0.1:5000/app

Useful flags: `--no-server` (pipeline + eval only, for CI), `--reseed`
(fresh deterministic demo), `--port 8080`.

Try the core loop: **Overview → Approvals → read a drafted play → Approve &
send → check the Audit log.**

## Architecture

```mermaid
flowchart LR
    subgraph connectors["Mock connectors (labeled MOCK)"]
        S[Stripe\nbilling events]
        P[PostHog\nproduct events]
        I[Intercom\ntickets + sentiment]
    end
    subgraph agents["Agent pipeline"]
        RS[RiskScoringAgent\nweighted logistic model\n+ human-readable reasons]
        PD[PlayDraftingAgent\nplaybook selection\n+ personalized draft]
        ORCH[Orchestrator\nnightly loop]
    end
    H((👤 Founder\napproves / rejects))
    OUT[(Outcomes\nsaved / churned)]
    AUDIT[(Audit log\nhash-chained)]

    S & P & I --> RS
    RS -->|score ≥ 0.50| PD
    ORCH --> RS & PD
    PD -->|drafted play| H
    H -->|approved| OUT
    RS & PD & H & ORCH --> AUDIT
```

**Design choices worth knowing:**

- The risk model is a **transparent weighted logistic regression** over 11
  explainable features — deliberately not a black box. A founder must be able
  to read *why* an account was flagged before approving outreach, and the eval
  harness attributes every prediction to its drivers.
- The action agent selects from 4 playbooks (payment recovery, re-engagement,
  support rescue, value recap) by dominant risk driver, then personalizes the
  copy with the account's real numbers (names, failed-payment counts, days
  since login, unused features).
- **Human-in-the-loop is structural, not decorative:** plays sit in
  `pending` until a human approves; the send step is a separate audited action.

## Eval results

`python3 run.py` runs the harness on every start. Ground truth: 44 seeded
accounts, 25 labeled churners (churned within 30d), ~12% label noise so the
numbers stay honest.

| Metric | Value |
|---|---|
| Accuracy | 70.5% |
| Precision | 77.3% |
| Recall | 68.0% |
| **F1** | **0.723** |
| **AUC** | **0.842** |
| Confusion | TP 17 · TN 14 · FP 5 · FN 8 |
| Flags with human-readable reasons | 100% |

Read it straight: the agent catches about two-thirds of churners with a
false-alarm rate a founder can live with (5 false flags out of 44 — each one
cheap to dismiss, each miss expensive). The misses are mostly accounts whose
realized behavior didn't show the textbook pattern — the same irreducible
uncertainty a human analyst faces. Full per-account predictions are on the
dashboard's **Evals** page.

## Security posture

- **Scoped, read-only data access:** connectors expose narrow methods
  (`get_invoices`, `get_events`, `get_tickets`) — no broad API tokens, no
  write access to billing or product systems.
- **Human approval gate:** no outreach, discount, or account change can execute
  without an explicit human decision. Approval and send are separate audited
  actions.
- **Tamper-evident audit log:** every agent action and human decision is
  SHA-256 hash-chained; the dashboard verifies the chain on every run
  ("hash chain intact · N entries").
- **Local-first:** the demo runs entirely on localhost; no customer data
  leaves the machine. The production roadmap keeps PII minimization and
  per-customer data isolation as requirements, not afterthoughts.

## What's mocked (honest list)

- **All three connectors** (Stripe / PostHog / Intercom) are mock
  implementations over deterministic seed data, clearly labeled `MOCK` in
  code and UI. Swapping in real OAuth integrations is the top roadmap item.
- **Win-back copy** is template-based with data-driven personalization, not
  LLM-generated. The roadmap replaces this with an LLM drafting step *inside*
  the same approval gate (the gate is the safety feature, not the model).
- **Outcomes** for newly approved plays stay `pending` in the demo (there's
  no real customer on the other end); historical outcomes are seeded so the
  saved-MRR tracking is demonstrable.
- The "now" of the demo dataset is 2026-09-14; labels are churn-within-30d.

## Pricing

| Tier | Price | For |
|---|---|---|
| Starter | $49/mo | ≤100 accounts, weekly digest, 1 seat |
| Growth | $149/mo | ≤1,000 accounts, real-time scoring, playbooks, 5 seats |
| Scale | $399/mo | Unlimited, SSO/SAML, audit API, dedicated CSM |

14-day trial, no credit card. Annual billing saves 20%.

## Roadmap

1. **Real integrations** — Stripe / PostHog / Intercom OAuth (replaces mocks).
2. **LLM drafting** inside the approval gate + per-brand voice controls.
3. **Play A/B testing** — the outcome tracker already records results; next is
   automatic playbook optimization.
4. **Slack approval bot** — approve from your phone in one tap.
5. **Dunning + collections** — payment-recovery plays that retry cards via
   Stripe Smart Retries.

## Project layout

```
churn_radar/
  config.py       thresholds, paths
  db.py           SQLite schema + hash-chained audit log
  seed.py         deterministic mock data (44 accounts, 90d history)
  connectors.py   MOCK Stripe / PostHog / Intercom connectors
  features.py     11 explainable risk features
  agents.py       RiskScoringAgent, PlayDraftingAgent, Orchestrator
  eval.py         precision / recall / F1 / AUC harness
  web.py          stdlib-only dashboard + landing page
  static/         stylesheet
  templates/      (HTML generated in web.py)
run.py            one-command demo: seed → agents → eval → serve
```

## License

MIT — built for AI Builders Hackathon 2026.
