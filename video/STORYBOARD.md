# STORYBOARD — Churn Radar demo (~75s, 8 beats, 1920x1080, 30fps)

**Video direction:** Modern dark motion-graphics explainer. Deep navy ground
(#0a0e17) with a subtle radial glow and fine grid; cyan (#22d3ee) as the radar
accent, violet (#a78bfa) for intelligence, red (#fb7185) for risk, green
(#34d399) for saved/outcome. Inter (shipped woff2) for all type; JetBrains Mono
for data readouts. Kinetic typography, counting numbers, radar rings, a mock
connector-event ticker, cards, a four-playbook row, an approve/reject gate, a
metric dashboard, and a terminal card. Motion doctrine: reveals cascade
left→right / bottom→top with power3.out; elements settle, nothing floats;
every beat develops across its full window, paced to the voiceover.

## Beat 1 — The pain (silent churn)
- VO: "Indie SaaS founders lose five to ten percent of MRR every month to
  silent churn — and they usually learn about it from the cancellation email,
  when it's too late."
- Visual: dark ground; giant "5–10%" counting up in Inter 700; a row of MRR
  bar segments draining; a cancellation-email card slides in last, stamped
  "CANCELLED".
- Source: README "## The problem".

## Beat 2 — Scattered signals
- VO: "The signals were all there: failed payments in Stripe, logins falling
  off a cliff in PostHog, angry tickets piling up in Intercom. But nobody
  watches all three, full time."
- Visual: three connector cards labeled MOCK (Stripe billing events, PostHog
  product events, Intercom tickets + sentiment), each emitting a mock event
  ticker; a single pair of "eyes" glyph between them with a red slash — nobody
  watching.
- Source: README architecture connectors + problem.

## Beat 3 — RiskScoringAgent (transparent)
- VO: "Churn Radar is an always-on agent that watches all three. Its risk model
  is deliberately transparent — a weighted logistic regression over eleven
  explainable features. Any score at or above zero point five zero flags the
  account, with human-readable reasons."
- Visual: radar rings sweeping; score readout counting to "0.87" in mono;
  threshold marker at "≥ 0.50"; reason chips pop in: "2 failed payments in
  30 days", "no login in 21 days"; small caption: "weighted logistic
  regression · 11 explainable features · no black box".
- Source: README "Design choices" + user story.

## Beat 4 — PlayDraftingAgent (4 playbooks)
- VO: "For each flagged account, it picks one of four playbooks — payment
  recovery, re-engagement, support rescue, or value recap — matched to the
  dominant risk driver, personalized with the account's real numbers."
- Visual: four playbook cards in a row; one highlights with dominant-driver
  tag; a draft email card types in with real numbers (failed-payment count,
  days since login).
- Source: README "Design choices".

## Beat 5 — Approval gate
- VO: "Here's the structural rule: plays sit pending until the founder
  approves. Nothing is ever sent without their say-so. Approval and send are
  separate, audited actions."
- Visual: three pending play cards → stamp APPROVED / APPROVED / REJECTED
  (one marked "pausing for summer — don't email them"); a padlock glyph:
  "Nothing is ever sent without your approval".
- Source: README "Design choices" + user story.

## Beat 6 — Outcomes + hash-chained audit
- VO: "Approved plays get tracked — saved MRR, win-back rate — and every action
  is written to a tamper-evident audit log: a SHA-256 hash chain, verified
  intact on every run."
- Visual: "$1,947 saved MRR" counter; 70% win-back ring gauge; a chain of
  audit blocks with mono hashes linking left→right, badge "hash chain intact".
- Source: README "Security posture" + user story.

## Beat 7 — Proof (evals)
- VO: "On forty-four seeded accounts, the agent hit an F one of zero point
  seven two three and an AUC of zero point eight four two. In Solana's story —
  a thirty-thousand-dollar MRR SaaS — it saved one thousand nine hundred
  forty-seven dollars of MRR in a month, with a seventy percent win-back rate."
- Visual: metric dashboard — Accuracy 70.5%, Precision 77.3%, Recall 68.0%,
  F1 0.723 (hero), AUC 0.842 (hero); footer "44 seeded accounts · 100% of
  flags with human-readable reasons".
- Source: README "Eval results".

## Beat 8 — Close (one command, honest note)
- VO: "One command runs it: python three run dot py. Python stdlib only, no
  API keys. One honest note: connectors are mock over deterministic seed data —
  real OAuth is the top roadmap item. From forty-nine dollars a month. Catch
  churn before it happens."
- Visual: terminal card typing `$ python3 run.py`; checkmarks "stdlib only",
  "no API keys"; honest-note line: "mock connectors over deterministic seed
  data · real OAuth is roadmap"; pricing "from $49/mo · 14-day trial"; closing
  headline "Catch churn before it happens." + "◉ Churn Radar" logo mark.
- Source: README "How to run" + "What's mocked" + "Pricing".
