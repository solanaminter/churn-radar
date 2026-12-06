"""Eval harness for Churn Radar.

Measures prediction quality of the risk-scoring agent against the seeded
labeled ground truth (label_churned = churned within 30d after seed "now").

Metrics: accuracy, precision, recall, F1, AUC (Mann-Whitney U), confusion
matrix, plus a driver-coverage check (share of true positives that carry at
least one concrete, human-readable reason — the "no silent black box" bar).
"""
from datetime import datetime

from . import db
from .agents import RiskScoringAgent
from .config import MODEL_VERSION, RISK_THRESHOLD
from .features import compute_features_batch


def _auc(labels, scores) -> float:
    n_pos = sum(1 for l in labels if l == 1)
    n_neg = len(labels) - n_pos
    if not n_pos or not n_neg:
        return 0.0
    paired = sorted(zip(scores, labels), key=lambda x: x[0])
    rank_sum = 0.0
    i = 0
    n = len(paired)
    while i < n:
        j = i + 1
        s = paired[i][0]
        while j < n and paired[j][0] == s:
            j += 1
        avg_rank = 0.5 * (i + 1 + j)
        pos_in_tie = sum(1 for k in range(i, j) if paired[k][1] == 1)
        rank_sum += pos_in_tie * avg_rank
        i = j
    u = rank_sum - n_pos * (n_pos + 1) / 2.0
    return u / (n_pos * n_neg)


def run_eval(as_of: datetime, persist: bool = True) -> dict:
    scorer = RiskScoringAgent()
    with db.connect() as conn:
        accounts = conn.execute(
            "SELECT id, label_churned FROM accounts").fetchall()
        all_features = compute_features_batch(as_of, conn=conn)

        labels, scores, reasons_hit = [], [], 0
        for acc in accounts:
            # persist=False: pure measurement, no side effects on the demo DB
            score, reasons, _, _ = scorer.score_account(
                acc["id"], as_of, persist=False,
                features=all_features[acc["id"]])
            labels.append(acc["label_churned"])
            scores.append(score)
            if acc["label_churned"] == 1 and score >= RISK_THRESHOLD and reasons:
                reasons_hit += 1

        preds = [1 if s >= RISK_THRESHOLD else 0 for s in scores]
        tp = sum(1 for l, p in zip(labels, preds) if l == 1 and p == 1)
        tn = sum(1 for l, p in zip(labels, preds) if l == 0 and p == 0)
        fp = sum(1 for l, p in zip(labels, preds) if l == 0 and p == 1)
        fn = sum(1 for l, p in zip(labels, preds) if l == 1 and p == 0)
        precision = tp / max(tp + fp, 1)
        recall = tp / max(tp + fn, 1)

        metrics = {
            "n": len(accounts),
            "positives": sum(labels),
            "threshold": RISK_THRESHOLD,
            "model_version": MODEL_VERSION,
            "accuracy": round((tp + tn) / max(len(accounts), 1), 3),
            "precision": round(precision, 3),
            "recall": round(recall, 3),
            "f1": round(2 * precision * recall / max(precision + recall, 1e-9), 3),
            "auc": round(_auc(labels, scores), 3),
            "confusion": {"tp": tp, "tn": tn, "fp": fp, "fn": fn},
            "driver_coverage": round(reasons_hit / max(tp, 1), 3),
            "flagged_now": sum(preds),
        }
        if persist:
            conn.execute(
                "INSERT INTO eval_runs (ts, metrics_json, model_version)"
                " VALUES (?,?,?)",
                (db.utcnow_iso(), db.jdump(metrics), MODEL_VERSION))
            db.log_action("agent:eval-harness", "eval_run", "system", "all",
                          f"n={metrics['n']} f1={metrics['f1']} "
                          f"auc={metrics['auc']} precision={metrics['precision']} "
                          f"recall={metrics['recall']}", conn=conn)
    return metrics


def latest_eval():
    with db.connect() as conn:
        row = conn.execute(
            "SELECT * FROM eval_runs ORDER BY id DESC LIMIT 1").fetchone()
    return dict(row) if row else None


if __name__ == "__main__":
    from .seed import NOW
    m = run_eval(NOW)
    print(f"n={m['n']} positives={m['positives']} threshold={m['threshold']}")
    print(f"accuracy={m['accuracy']} precision={m['precision']} "
          f"recall={m['recall']} f1={m['f1']} auc={m['auc']}")
    print(f"confusion={m['confusion']} driver_coverage={m['driver_coverage']}")
