# Churn Radar — demo video script (~3 minutes)

Total target: **2:45–3:15**. Record at 1080p, dashboard at full width.
Do a clean `--reseed` run right before recording so numbers match this script.

**Setup:** `python3 run.py --reseed --port 5000` → leave the terminal visible
for shot 1, then switch to the browser.

---

### Shot 1 — The one command (0:00–0:20)
Terminal fullscreen. Type `python3 run.py` and hit enter. Narrate over the
scrolling output:
> "One command. It seeds 44 fictional customers, runs the risk-scoring agent,
> drafts win-back plays, runs the eval harness — F1 0.72, AUC 0.84 — verifies
> the audit chain, and serves the dashboard. No dependencies, no API keys."

### Shot 2 — Landing (0:20–0:40)
Browser at `/`. Slow scroll through hero → how-it-works → pricing.
> "Churn Radar is churn prevention for indie SaaS. It watches billing, usage
> and support, flags who's about to leave, drafts the save — and never sends
> anything without your approval."

### Shot 3 — Overview KPIs (0:40–1:05)
`/app`. Linger on the KPI row.
> "44 accounts monitored. 22 flagged at risk, representing $12,800 in MRR.
> 21 plays waiting for my approval. And $1,947 already saved at a 70%
> win-back rate."

### Shot 4 — Account drill-down (1:05–1:35)
Click the top account (Billwise, risk 0.98).
> "Here's why this isn't a black box. Billwise scores 0.98 — two failed
> payments, high-priority tickets open, logins collapsing. Every feature that
> fed the score is listed underneath."

### Shot 5 — The approval (1:35–2:15) ⭐ the money shot
`/app/approvals`. Open the top play, scroll the drafted email.
> "The agent drafted a payment-recovery email — personalized with their name,
> the failed payments, and an incentive. I read it, I like it — Approve and
> send."
Click **Approve & send**. Show the notice.
> "Sent. One click. And note what didn't happen: nothing went out before I
> said so."

### Shot 6 — Audit log (2:15–2:35)
`/app/audit`. Point at the new entries + the green badge.
> "Every step lands in a hash-chained audit log — score computed, play
> drafted, human approved, play sent. Tamper with one entry and the chain
> breaks. Your security review will love this."

### Shot 7 — Evals (2:35–2:55)
`/app/evals`.
> "And we grade ourselves. Precision 77%, recall 68%, F1 0.72, AUC 0.84 —
> against labeled data with 12% noise so the numbers stay honest. Every flag
> ships with human-readable reasons. No silent failures."

### Shot 8 — Close (2:55–3:05)
Back to `/app` overview.
> "Churn Radar: catch churn before it happens. Starter's $49 a month —
> one saved customer pays for the year."

---

**B-roll / cutaways:** the terminal eval output; the per-account prediction
table on the Evals page; the pricing section of the landing page.
**Don't show:** the seed script, database internals, or any page mid-load.
If a number differs slightly from the script after a reseed, re-record the
voiceover line — never fake it.
