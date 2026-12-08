"""Money safety for the real trial runs (DECISIONS #138: $20 for ALL learner trials together).

- Every real trial process logs its LLM usage to ONE file, `eval/results/llm_usage_trials.jsonl` (set by
  `run.setup_env`), and runs with `LLM_BUDGET_USD` = the cap. So the app's own budget guard stops calls at the cap
  as a last line, and the app's all-time budget for `data/llm_usage.jsonl` (default $5) is not consumed by the trials.
- `spent()` = everything the trials have spent so far (measure + main run + stability + actor), read from that file.
- `Gate` reserves an episode's estimated cost before it starts, so parallel episodes cannot overshoot the cap together.
- `failing(meter)`: more than 10 % of the first fresh calls failed → stop, so a broken key or model cannot burn money.
"""
from __future__ import annotations

import threading
from pathlib import Path

from eval import RESULTS

TRIALS_USAGE: Path = RESULTS / "llm_usage_trials.jsonl"
FAIL_MIN_CALLS = 30
FAIL_MAX_SHARE = 0.10


def spent(path: Path | None = None) -> float:
    p = Path(path or TRIALS_USAGE)
    if not p.exists():
        return 0.0
    from app.llm import spent_usd

    return float(spent_usd(p))


class Gate:
    def __init__(self, cap: float, path: Path | None = None) -> None:
        self.cap = float(cap)
        self.path = path
        self.reserved = 0.0
        self._lock = threading.Lock()

    def reserve(self, est: float) -> bool:
        with self._lock:
            if spent(self.path) + self.reserved + est > self.cap:
                return False
            self.reserved += est
            return True

    def release(self, est: float) -> None:
        with self._lock:
            self.reserved = max(0.0, self.reserved - est)

    def status(self) -> str:
        return f"${spent(self.path):.2f} spent + ${self.reserved:.2f} in flight of the ${self.cap:.2f} trials cap"


def failing(meter) -> str | None:
    """A reason to stop when the fresh-call failure share is too high, else None."""
    n = meter.calls
    if n >= FAIL_MIN_CALLS and meter.fails / n > FAIL_MAX_SHARE:
        return f"{meter.fails} of {n} real calls failed (> {FAIL_MAX_SHARE:.0%}): stopping before more money is spent"
    return None
