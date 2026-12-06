"""Churn Radar web UI — stdlib only (no dependencies).

Routes:
  GET  /                    landing page (SaaS marketing + pricing)
  GET  /app                 overview dashboard
  GET  /app/accounts        all accounts
  GET  /app/account?id=...  account detail
  GET  /app/approvals       human-in-the-loop approval queue
  POST /app/decision        approve / reject a drafted play
  POST /app/run-agents      re-run the agent pipeline
  GET  /app/evals           eval harness results
  GET  /app/audit           tamper-evident audit log
  GET  /static/style.css    stylesheet
"""
import html
import json
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import db
from .agents import Orchestrator
from .config import DEMO_USER, HIGH_RISK_THRESHOLD, RISK_THRESHOLD
from .eval import latest_eval
from .seed import NOW

ESC = html.escape


# ---------------------------------------------------------------------------
# Data helpers
# ---------------------------------------------------------------------------

def kpis():
    with db.connect() as conn:
        n_accounts = conn.execute("SELECT COUNT(*) c FROM accounts").fetchone()["c"]
        latest = conn.execute(
            """SELECT r.account_id, r.score, a.mrr, a.company FROM risk_scores r
               JOIN accounts a ON a.id = r.account_id
               WHERE r.id IN (SELECT MAX(id) FROM risk_scores GROUP BY account_id)"""
        ).fetchall()
        flagged = [dict(r) for r in latest if r["score"] >= RISK_THRESHOLD]
        pending = conn.execute(
            "SELECT COUNT(*) c FROM plays WHERE status='pending'").fetchone()["c"]
        saved = conn.execute(
            "SELECT COALESCE(SUM(mrr_saved),0) s FROM outcomes WHERE result='saved'"
        ).fetchone()["s"]
        decided = conn.execute(
            "SELECT result, COUNT(*) c FROM outcomes WHERE result IN ('saved','churned')"
            " GROUP BY result").fetchall()
    d = {r["result"]: r["c"] for r in decided}
    save_rate = (d.get("saved", 0) / max(d.get("saved", 0) + d.get("churned", 0), 1))
    return {
        "accounts": n_accounts,
        "at_risk": len(flagged),
        "mrr_at_risk": round(sum(r["mrr"] for r in flagged), 2),
        "pending": pending,
        "saved_mrr": round(saved, 2),
        "save_rate": round(save_rate * 100),
        "flagged": sorted(flagged, key=lambda r: -r["score"]),
    }


def account_detail(account_id):
    with db.connect() as conn:
        acc = conn.execute("SELECT * FROM accounts WHERE id = ?",
                           (account_id,)).fetchone()
        if not acc:
            return None
        acc = dict(acc)
        score = conn.execute(
            "SELECT * FROM risk_scores WHERE account_id = ? ORDER BY id DESC LIMIT 1",
            (account_id,)).fetchone()
        events = conn.execute(
            "SELECT * FROM events WHERE account_id = ? ORDER BY ts DESC LIMIT 25",
            (account_id,)).fetchall()
        tickets = conn.execute(
            "SELECT * FROM tickets WHERE account_id = ? ORDER BY ts DESC",
            (account_id,)).fetchall()
        plays = conn.execute(
            "SELECT * FROM plays WHERE account_id = ? ORDER BY id DESC",
            (account_id,)).fetchall()
    return {"account": acc,
            "score": dict(score) if score else None,
            "events": [dict(e) for e in events],
            "tickets": [dict(t) for t in tickets],
            "plays": [dict(p) for p in plays]}


def pending_plays():
    with db.connect() as conn:
        rows = conn.execute(
            """SELECT p.*, a.company, a.contact_name, a.mrr,
                      (SELECT score FROM risk_scores r WHERE r.account_id = p.account_id
                       ORDER BY r.id DESC LIMIT 1) AS score
               FROM plays p JOIN accounts a ON a.id = p.account_id
               WHERE p.status = 'pending' ORDER BY score DESC""").fetchall()
    return [dict(r) for r in rows]


def _pending_count(conn=None) -> int:
    if conn is not None:
        return conn.execute(
            "SELECT COUNT(*) FROM plays WHERE status='pending'").fetchone()[0]
    with db.connect() as c:
        return c.execute(
            "SELECT COUNT(*) FROM plays WHERE status='pending'").fetchone()[0]


def audit_entries(limit=200, conn=None):
    if conn is not None:
        rows = conn.execute(
            "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?",
            (limit,)).fetchall()
        return [dict(r) for r in rows]
    with db.connect() as c:
        rows = c.execute(
            "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?",
            (limit,)).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------

CSS_PATH = "/static/style.css"

PLAYBOOK_LABELS = {
    "payment_recovery": "Payment recovery",
    "reengagement": "Re-engagement",
    "support_rescue": "Support rescue",
    "value_recap": "Value recap",
}


def risk_badge(score):
    if score >= HIGH_RISK_THRESHOLD:
        return '<span class="badge critical">Critical</span>'
    if score >= RISK_THRESHOLD:
        return '<span class="badge warn">At risk</span>'
    return '<span class="badge ok">Healthy</span>'


def layout(title, body, active="", pending=None):
    if pending is None:
        pending = _pending_count()
    nav = "".join(
        f'<a href="{href}" class="{"on" if active == key else ""}">{label}</a>'
        + (f'<span class="navcount">{pending}</span>'
             if key == "approvals" and pending else "")
        for key, href, label in [
            ("overview", "/app", "Overview"),
            ("accounts", "/app/accounts", "Accounts"),
            ("approvals", "/app/approvals", "Approvals"),
            ("evals", "/app/evals", "Evals"),
            ("audit", "/app/audit", "Audit log"),
        ])
    return f"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{ESC(title)} · Churn Radar</title>
<link rel="stylesheet" href="{CSS_PATH}"></head>
<body><header class="topbar"><a class="brand" href="/app">◉ Churn Radar</a>
<nav>{nav}</nav><span class="env">DEMO · mock data</span></header>
<main>{body}</main>
<footer>Churn Radar demo · all data is fictional seed data · no live integrations</footer>
</body></html>"""


def landing_page():
    return f"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Churn Radar — catch churn before it happens</title>
<link rel="stylesheet" href="{CSS_PATH}"></head>
<body class="landing">
<header class="topbar"><span class="brand">◉ Churn Radar</span>
<nav><a href="/app">Live demo</a><a href="#pricing">Pricing</a></nav></header>
<section class="hero">
<h1>Your customers tell you they're leaving.<br>Churn Radar listens.</h1>
<p class="sub">An always-on agent that watches billing, product usage and support
signals across your SaaS, flags the accounts about to churn, drafts the
win-back play — and never sends a word without your approval.</p>
<p><a class="btn big" href="/app">Open the live demo →</a></p>
<p class="fine">Seeded with 44 fictional customers · mock Stripe / PostHog / Intercom data</p>
</section>
<section class="cols3">
<div class="card"><h3>🔭 Watch</h3><p>Connectors stream billing events, product
usage and support tickets into one risk model. Every flag ships with
human-readable reasons — never a black box.</p></div>
<div class="card"><h3>✉️ Draft</h3><p>The action agent writes a personalized
win-back play per account: payment recovery, re-engagement, support rescue or
value recap — with the right incentive attached.</p></div>
<div class="card"><h3>✅ Approve</h3><p>Nothing goes out without you. Approve or
reject each play in one click; every decision lands in a tamper-evident audit
log your security review will love.</p></div>
</section>
<section id="pricing" class="pricing">
<h2>Pricing</h2>
<div class="cols3">
<div class="card"><h3>Starter</h3><p class="price">$49<small>/mo</small></p>
<p>Up to 100 accounts · weekly risk digest · 1 seat</p></div>
<div class="card hot"><h3>Growth</h3><p class="price">$149<small>/mo</small></p>
<p>Up to 1,000 accounts · real-time scoring · win-back playbooks · 5 seats</p></div>
<div class="card"><h3>Scale</h3><p class="price">$399<small>/mo</small></p>
<p>Unlimited accounts · SSO/SAML · audit API · dedicated CSM</p></div>
</div></section>
<footer>Churn Radar · demo build for AI Builders Hackathon 2026</footer>
</body></html>"""


def overview_page():
    k = kpis()
    rows = "".join(
        f'<tr><td><a href="/app/account?id={r["account_id"]}">{ESC(r["company"])}</a></td>'
        f'<td class="num">{r["score"]:.2f}</td><td>{risk_badge(r["score"])}</td>'
        f'<td class="num">${r["mrr"]:,.0f}</td></tr>'
        for r in k["flagged"][:10])
    with db.connect() as conn:
        activity = conn.execute(
            "SELECT ts, actor, action, detail FROM audit_log ORDER BY id DESC LIMIT 8"
        ).fetchall()
    act = "".join(
        f'<li><code>{ESC(a["actor"])}</code> {ESC(a["action"])}'
        f'<span class="dim"> — {ESC(a["detail"][:90])}</span></li>'
        for a in activity)
    body = f"""
<h1>Overview</h1>
<div class="kpis">
<div class="kpi"><span class="n">{k["accounts"]}</span><span class="l">accounts monitored</span></div>
<div class="kpi alert"><span class="n">{k["at_risk"]}</span><span class="l">at risk now</span></div>
<div class="kpi"><span class="n">${k["mrr_at_risk"]:,.0f}</span><span class="l">MRR at risk</span></div>
<div class="kpi"><span class="n">{k["pending"]}</span><span class="l">plays awaiting approval</span></div>
<div class="kpi good"><span class="n">${k["saved_mrr"]:,.0f}</span><span class="l">MRR saved · {k["save_rate"]}% win-back rate</span></div>
</div>
<div class="grid2">
<div class="card"><h2>Top at-risk accounts</h2>
<table><tr><th>Account</th><th class="num">Risk</th><th>Status</th><th class="num">MRR</th></tr>{rows}</table>
<p><a href="/app/accounts">View all accounts →</a></p></div>
<div class="card"><h2>Agent activity</h2><ul class="activity">{act}</ul>
<form method="post" action="/app/run-agents"><button class="btn" type="submit">↻ Re-run agent pipeline</button></form>
</div></div>"""
    return layout("Overview", body, "overview", pending=k["pending"])


def accounts_page():
    with db.connect() as conn:
        rows = conn.execute(
            """SELECT a.id, a.company, a.plan, a.mrr, a.industry,
                      (SELECT score FROM risk_scores r WHERE r.account_id = a.id
                       ORDER BY r.id DESC LIMIT 1) AS score
               FROM accounts a ORDER BY score DESC""").fetchall()
    trs = "".join(
        f'<tr><td><a href="/app/account?id={r["id"]}">{ESC(r["company"])}</a></td>'
        f'<td>{ESC(r["plan"])}</td><td>{ESC(r["industry"])}</td>'
        f'<td class="num">${r["mrr"]:,.0f}</td>'
        f'<td class="num">{r["score"]:.2f}</td><td>{risk_badge(r["score"])}</td></tr>'
        for r in rows)
    body = f"""<h1>Accounts</h1><div class="card"><table>
<tr><th>Company</th><th>Plan</th><th>Industry</th><th class="num">MRR</th>
<th class="num">Risk</th><th>Status</th></tr>{trs}</table></div>"""
    return layout("Accounts", body, "accounts")


def account_page(account_id):
    d = account_detail(account_id)
    if not d:
        return layout("Not found", "<h1>Account not found</h1>")
    acc, sc = d["account"], d["score"]
    score = sc["score"] if sc else 0
    reasons = "".join(f"<li>{ESC(r)}</li>"
                      for r in json.loads(sc["reasons_json"])) if sc else ""
    feats = "".join(
        f"<tr><td>{ESC(k)}</td><td class=\"num\">{ESC(str(v))}</td></tr>"
        for k, v in json.loads(sc["features_json"]).items()) if sc else ""
    evts = "".join(
        f'<tr><td class="dim">{ESC(e["ts"][:16].replace("T"," "))}</td>'
        f'<td><code>{ESC(e["kind"])}</code></td><td class="dim">{ESC((e["detail"] or "")[:70])}</td></tr>'
        for e in d["events"])
    tkts = "".join(
        f'<tr><td class="dim">{ESC(t["ts"][:10])}</td><td>{ESC(t["subject"])}</td>'
        f'<td>{ESC(t["priority"])}</td><td>{ESC(t["status"])}</td></tr>'
        for t in d["tickets"]) or '<tr><td colspan="4" class="dim">No tickets</td></tr>'
    plays = "".join(
        f'<tr><td>{ESC(PLAYBOOK_LABELS.get(p["playbook"], p["playbook"]))}</td>'
        f'<td>{ESC(p["status"])}</td>'
        f'<td class="num">{p["expected_save_prob"]:.0%}</td></tr>'
        for p in d["plays"]) or '<tr><td colspan="3" class="dim">No plays yet</td></tr>'
    body = f"""
<h1>{ESC(acc["company"])} {risk_badge(score)}</h1>
<p class="dim">{ESC(acc["contact_name"])} · {ESC(acc["contact_email"])} · {ESC(acc["plan"])} plan ·
${acc["mrr"]:,.0f} MRR · {acc["seats_used"]}/{acc["seats"]} seats · renews {ESC(acc["renewal_date"])}</p>
<div class="grid2">
<div class="card"><h2>Risk score: {score:.2f}</h2>
<div class="meter"><div style="width:{score*100:.0f}%"></div></div>
<h3>Why flagged</h3><ul>{reasons}</ul></div>
<div class="card"><h2>Win-back plays</h2>
<table><tr><th>Playbook</th><th>Status</th><th class="num">Save odds</th></tr>{plays}</table></div>
</div>
<div class="grid2">
<div class="card"><h2>Feature inputs</h2><table>{feats}</table></div>
<div class="card"><h2>Support tickets</h2>
<table><tr><th>Date</th><th>Subject</th><th>Priority</th><th>Status</th></tr>{tkts}</table></div>
</div>
<div class="card"><h2>Recent events</h2>
<table><tr><th>Time</th><th>Event</th><th>Detail</th></tr>{evts}</table></div>"""
    return layout(acc["company"], body, "accounts")


def approvals_page(notice=""):
    plays = pending_plays()
    cards = "".join(
        f"""
<div class="card play">
<div class="playhead"><div><strong>{ESC(p["company"])}</strong>
<span class="dim">· {ESC(p["contact_name"])} · ${p["mrr"]:,.0f} MRR · risk {p["score"]:.2f}</span>
<div class="ptitle">{ESC(PLAYBOOK_LABELS.get(p["playbook"], p["playbook"]))}
 · incentive: {ESC(p["incentive"] or "—")} · model save odds {p["expected_save_prob"]:.0%}</div></div></div>
<p class="subject">Subject: {ESC(p["subject"])}</p>
<pre class="email">{ESC(p["body"])}</pre>
<form method="post" action="/app/decision" class="decision">
<input type="hidden" name="play_id" value="{p["id"]}">
<input type="text" name="note" placeholder="Decision note (optional)">
<button class="btn good" name="action" value="approve" type="submit">✓ Approve &amp; send</button>
<button class="btn danger" name="action" value="reject" type="submit">✕ Reject</button>
</form></div>"""
        for p in plays)
    if not cards:
        cards = '<div class="card"><p>🎉 Queue is clear — no plays awaiting approval.</p></div>'
    notice_html = f'<p class="notice">{ESC(notice)}</p>' if notice else ""
    body = f"<h1>Approval queue</h1><p class=\"dim\">Human-in-the-loop: nothing is sent until you approve it. Every decision is audit-logged.</p>{notice_html}{cards}"
    return layout("Approvals", body, "approvals", pending=len(plays))


def evals_page():
    m = latest_eval()
    if not m:
        return layout("Evals", "<h1>No eval run yet</h1>")
    met = json.loads(m["metrics_json"])
    c = met["confusion"]
    with db.connect() as conn:
        rows = conn.execute(
            """SELECT a.company, a.label_churned,
                      (SELECT score FROM risk_scores r WHERE r.account_id = a.id
                       ORDER BY r.id DESC LIMIT 1) AS score
               FROM accounts a ORDER BY score DESC""").fetchall()
    tr_list = []
    for r in rows:
        pred = 1 if r["score"] >= RISK_THRESHOLD else 0
        ok = "✓" if pred == r["label_churned"] else "✗"
        cls = "ok" if ok == "✓" else "bad"
        tr_list.append(
            f'<tr><td>{ESC(r["company"])}</td><td class="num">{r["score"]:.2f}</td>'
            f'<td>{"churn" if pred else "stay"}</td>'
            f'<td>{"churned" if r["label_churned"] else "stayed"}</td>'
            f'<td class="{cls}">{ok}</td></tr>')
    trs = "".join(tr_list)
    body = f"""
<h1>Eval harness</h1>
<p class="dim">Prediction quality vs. labeled ground truth (churned within 30d) ·
threshold {met["threshold"]} · model {ESC(met["model_version"])} · n={met["n"]} ({met["positives"]} churners)</p>
<div class="kpis">
<div class="kpi"><span class="n">{met["accuracy"]:.1%}</span><span class="l">accuracy</span></div>
<div class="kpi"><span class="n">{met["precision"]:.1%}</span><span class="l">precision</span></div>
<div class="kpi"><span class="n">{met["recall"]:.1%}</span><span class="l">recall</span></div>
<div class="kpi"><span class="n">{met["f1"]:.3f}</span><span class="l">F1</span></div>
<div class="kpi"><span class="n">{met["auc"]:.3f}</span><span class="l">AUC</span></div>
<div class="kpi"><span class="n">{met["driver_coverage"]:.0%}</span><span class="l">flags w/ human-readable reasons</span></div>
</div>
<div class="card"><h2>Confusion matrix</h2>
<table class="cm"><tr><th></th><th>Predicted churn</th><th>Predicted stay</th></tr>
<tr><th>Actually churned</th><td class="tp">{c["tp"]} ✓</td><td class="fn">{c["fn"]} missed</td></tr>
<tr><th>Actually stayed</th><td class="fp">{c["fp"]} false alarm</td><td class="tn">{c["tn"]} ✓</td></tr>
</table></div>
<div class="card"><h2>Per-account predictions</h2>
<table><tr><th>Company</th><th class="num">Score</th><th>Predicted</th><th>Actual</th><th></th></tr>{trs}</table></div>"""
    return layout("Evals", body, "evals")


def audit_page():
    with db.connect() as conn:
        ok, n = db.verify_chain(conn=conn)
        entries = audit_entries(conn=conn)
        pending = _pending_count(conn=conn)
    rows = "".join(
        f'<tr><td class="dim">{ESC(e["ts"][:19].replace("T"," "))}</td>'
        f'<td><code>{ESC(e["actor"])}</code></td><td>{ESC(e["action"])}</td>'
        f'<td>{ESC(e["entity"])}:{ESC(e["entity_id"])}</td>'
        f'<td class="dim">{ESC(e["detail"][:80])}</td>'
        f'<td class="dim mono">{ESC(e["hash"][:10])}…</td></tr>'
        for e in entries)
    badge = (f'<span class="badge ok">✓ hash chain intact · {n} entries</span>'
             if ok else '<span class="badge critical">✗ CHAIN BROKEN</span>')
    body = f"""<h1>Audit log</h1><p>{badge}</p>
<p class="dim">Every agent action and human decision is hash-chained — tampering with any entry breaks the chain.</p>
<div class="card"><table>
<tr><th>Time</th><th>Actor</th><th>Action</th><th>Entity</th><th>Detail</th><th>Hash</th></tr>{rows}</table></div>"""
    return layout("Audit log", body, "audit", pending=pending)


# ---------------------------------------------------------------------------
# HTTP handler
# ---------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    server_version = "ChurnRadar/1.0"

    def log_message(self, *args):
        pass  # keep demo output clean

    def _send(self, body, code=200, ctype="text/html; charset=utf-8",
              cache_control=None):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        if cache_control:
            self.send_header("Cache-Control", cache_control)
        self.end_headers()
        self.wfile.write(data)

    def _redirect(self, to: str):
        self.send_response(303)
        self.send_header("Location", to)
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path, qs = parsed.path, urllib.parse.parse_qs(parsed.query)
        try:
            if path == "/":
                self._send(landing_page())
            elif path == "/app":
                self._send(overview_page())
            elif path == "/app/accounts":
                self._send(accounts_page())
            elif path == "/app/account":
                self._send(account_page(qs.get("id", [""])[0]))
            elif path == "/app/approvals":
                self._send(approvals_page(qs.get("notice", [""])[0]))
            elif path == "/app/evals":
                self._send(evals_page())
            elif path == "/app/audit":
                self._send(audit_page())
            elif path == "/static/style.css":
                self._send(STYLE_CSS_BYTES, ctype="text/css",
                           cache_control="public, max-age=3600")
            else:
                self._send(layout("404", "<h1>Not found</h1>"), code=404)
        except BrokenPipeError:
            pass

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        length = int(self.headers.get("Content-Length", 0))
        form = urllib.parse.parse_qs(self.rfile.read(length).decode("utf-8"))
        get = lambda k, d="": form.get(k, [d])[0]
        try:
            if parsed.path == "/app/decision":
                self._decide(get("play_id"), get("action"), get("note"))
            elif parsed.path == "/app/run-agents":
                Orchestrator().run(NOW)
                self._redirect("/app")
            else:
                self._send("not found", code=404)
        except BrokenPipeError:
            pass

    def _decide(self, play_id, action, note):
        actor = f"human:{DEMO_USER}"
        with db.connect() as conn:
            play = conn.execute("SELECT * FROM plays WHERE id = ?",
                                (play_id,)).fetchone()
            if not play or play["status"] != "pending":
                self._redirect("/app/approvals?notice=" + urllib.parse.quote(
                    "Play not found or already decided."))
                return
            play = dict(play)
            now_iso = db.utcnow_iso()
            if action == "approve":
                conn.execute(
                    "UPDATE plays SET status='sent', decided_at=?, decided_by=?,"
                    " decision_note=? WHERE id = ?",
                    (now_iso, DEMO_USER, note, play_id))
                conn.execute(
                    "INSERT INTO outcomes (play_id, account_id, ts, result, mrr_saved)"
                    " VALUES (?,?,?,'pending',0)",
                    (play_id, play["account_id"], now_iso))
                db.log_actions([
                    (actor, "play_approved", "play", str(play_id),
                     note or "approved from queue"),
                    # mock send: the outreach goes out through the (mock) mail provider
                    ("agent:orchestrator", "play_sent", "play", str(play_id),
                     f"sent via mock mail provider to account "
                     f"{play['account_id']} (human-approved)"),
                ], conn=conn)
                notice = f"Approved & sent play #{play_id}."
            else:
                conn.execute(
                    "UPDATE plays SET status='rejected', decided_at=?, decided_by=?,"
                    " decision_note=? WHERE id = ?",
                    (now_iso, DEMO_USER, note, play_id))
                db.log_action(actor, "play_rejected", "play", str(play_id),
                              note or "rejected from queue", conn=conn)
                notice = f"Rejected play #{play_id} — nothing was sent."
        self._redirect("/app/approvals?notice=" + urllib.parse.quote(notice))


def serve(host="127.0.0.1", port=5000):
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Churn Radar dashboard: http://{host}:{port}/app")
    print(f"Landing page:          http://{host}:{port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


# Stylesheet is injected here to keep the demo to a single process.
from pathlib import Path as _Path
STYLE_CSS = (_Path(__file__).parent / "static" / "style.css").read_text()
STYLE_CSS_BYTES = STYLE_CSS.encode("utf-8")
