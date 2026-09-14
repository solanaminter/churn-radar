"""Churn Radar configuration."""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "churn_radar.db"

# Risk model
RISK_THRESHOLD = 0.50      # score >= this -> account is flagged at-risk
HIGH_RISK_THRESHOLD = 0.75 # score >= this -> "critical" badge
MODEL_VERSION = "v1.2-weighted-logistic"

# Demo identity (human-in-the-loop actor)
DEMO_USER = "founder@demo"

# App
HOST = "127.0.0.1"
PORT = 5000
