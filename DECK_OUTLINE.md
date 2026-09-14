# Churn Radar — pitch deck outline (10 slides)

Companion to the live demo (`python3 run.py`). Open with the dashboard on
screen; every claim below is clickable.

---

### 1. Title
**Churn Radar — catch churn before it happens.**
Tagline + one-liner: "An always-on agent that watches your billing, usage and
support signals, and drafts the save — you just approve." Team: Solana Minter,
Green Robin.

### 2. Problem
Indie SaaS founders lose 5–10% of MRR monthly to *silent* churn. The signals
exist — failed payments, logins falling off, angry tickets — but they live in
three different tools and nobody watches them full-time. Founders learn about
churn from the cancellation email. (Show: a red "customer cancelled" email.)

### 3. Live demo (the hook — 90 seconds)
Run the loop on screen: Overview shows 22 at-risk accounts and $12.8k MRR at
risk → drill into one account (risk 0.98, reasons listed) → Approvals queue →
read the drafted win-back email → **Approve & send** → flip to Audit log and
show the entry appear. "Nothing goes out without a human. Everything is
logged." This is the whole product in one loop.

### 4. How it works (architecture)
Mock connectors (Stripe / PostHog / Intercom) → 11 explainable features →
RiskScoringAgent (transparent weighted model, not a black box) → PlayDrafting
Agent (4 playbooks, personalized with real account data) → human approval →
outcome tracking. Emphasize: the *scaffolding* is the product — data
discipline, verification (evals), deployment (one command), governance
(approval gate + audit log). The model alone is the easy part.

### 5. Evals — honest numbers
F1 0.723 · AUC 0.842 · precision 77% · recall 68% · 100% of flags carry
human-readable reasons. "We seeded 12% label noise so the numbers stay
honest. The misses are accounts whose behavior didn't show the textbook
pattern — the same uncertainty a human analyst faces." Show the confusion
matrix and per-account table from the dashboard.

### 6. Security posture (the slide judges don't expect, but reward)
Scoped read-only connectors. Approval and send are separate audited actions.
SHA-256 hash-chained audit log, verified on every run. Local-first — no
customer data leaves the machine. "We built the governance before the growth
features."

### 7. Business model (the $4,000 Best SaaS Product slide)
Pricing: Starter $49 / Growth $149 / Scale $399. Wedge: indie SaaS teams
(Tin Computer's exact ICP — the prize sponsor sells to the same buyer).
Unit economics sketch: 200 Growth customers = $30k MRR. Land-and-expand via
the weekly digest → full platform.

### 8. Roadmap (credible, sequenced)
1. Real Stripe/PostHog/Intercom OAuth (mocks drop out). 2. LLM drafting inside
the approval gate + brand voice. 3. Play A/B testing on the outcome tracker we
already built. 4. Slack approval bot. 5. Dunning via Stripe Smart Retries.
"Each step is a two-week sprint; nothing here is research."

### 9. Ask
Design partners: 10 indie SaaS founders for a paid pilot. The ask from this
hackathon: prize capital funds the real integrations (slide 8, item 1) and a
security review. Contact: solanaminter@gmail.com.

### 10. Vision
"Every indie SaaS gets a retention team that never sleeps." Churn Radar
becomes the retention layer — the system of record for *why customers stay*.
Close on the dashboard's saved-MRR counter ticking up.
