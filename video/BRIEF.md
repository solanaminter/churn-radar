# BRIEF — Churn Radar demo video

**Topic:** Churn Radar — an always-on churn-prevention agent for indie SaaS founders.
**Format:** narrated faceless-explainer motion graphics, 1920x1080, 30fps, 60–90s (~75s).
**Audience:** indie SaaS founders; also hackathon judges watching the README.
**Voice:** TTS voice `avocado_v2:MAI_03` via `tts speak` CLI, one MP3 per beat, durations
measured with ffprobe; each beat's visual window = narration + 0.8s padding.
**Audio:** narration only (no BGM), muxed over the silent render with ffmpeg.
**Design:** modern dark aesthetic — deep navy ground, cyan/violet/success accents,
Inter type, radar/network motifs, data-viz hits. Cool and visually appealing.

**Grounded facts (from repo README.md — do not invent beyond these):**
- Always-on churn-prevention agent for indie SaaS founders; watches billing,
  product-usage, support signals; flags at-risk accounts with human-readable
  reasons; drafts a personalized win-back play per account; NEVER sends anything
  without founder approval.
- Mock connectors (labeled MOCK): Stripe billing events, PostHog product events,
  Intercom tickets + sentiment.
- RiskScoringAgent: transparent weighted logistic regression over 11 explainable
  features; score >= 0.50 flags the account; every flag carries human-readable
  reasons (e.g. "2 failed payments in 30 days", "no login in 21 days").
- PlayDraftingAgent: picks from 4 playbooks (payment recovery, re-engagement,
  support rescue, value recap) by dominant risk driver; personalizes copy with
  the account's real numbers.
- Human-in-the-loop is structural: plays sit pending until approved; approval
  and send are separate audited actions.
- Outcome tracking: saved MRR, win-back rate; audit log SHA-256 hash-chained and
  verified ("hash chain intact").
- User story: Solana runs a $30k MRR B2B SaaS; Monday sees 3 flagged accounts,
  approves 2, rejects 1 ("pausing for summer — don't email them"); a month later
  $1,947 saved MRR, 70% win-back rate.
- Evals on 44 seeded accounts: accuracy 70.5%, precision 77.3%, recall 68.0%,
  F1 0.723, AUC 0.842, 100% of flags with human-readable reasons.
- One command: `python3 run.py`; Python 3.10+ stdlib only, no API keys.
- Honest line (must appear in the video): connectors are mock over deterministic
  seed data; win-back copy is template-based with data-driven personalization
  (LLM drafting is roadmap, inside the same approval gate).
- Pricing: from $49/mo, 14-day trial.

**Deliverable:** `~/workspace/hackathons/churn-radar/assets/churn-radar-demo.mp4`
(H.264, yuv420p, crf ~23, AAC audio), embedded in the repo README `## Demo`
section, committed locally (no push).
