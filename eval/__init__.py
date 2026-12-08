"""Learner trials harness (task T8, docs/LEARNER_TRIALS.md, DECISIONS #135-#137). Puts backend/ on sys.path so the
harness calls the learners exactly as the app does (learners.make_learner, app.selection)."""
from __future__ import annotations

import sys
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
REPO = EVAL_DIR.parent
BACKEND = REPO / "backend"
ASSETS = EVAL_DIR / "assets"
RESULTS = EVAL_DIR / "results"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
