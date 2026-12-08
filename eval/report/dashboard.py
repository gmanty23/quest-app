"""summary.json → one self-contained dashboard.html (LEARNER_TRIALS §6): a scoreboard with weight sliders (totals and the
winner update live), the learning curves, and one table per trial. No library: inline SVG + plain JS, so it works as a
private Artifact and offline. All numbers come from summary.json, embedded as JSON."""
from __future__ import annotations

import json
from pathlib import Path

TEMPLATE = Path(__file__).with_name("dashboard_template.html")


def write(summary: dict, out: Path) -> Path:
    html = TEMPLATE.read_text(encoding="utf-8")
    data = json.dumps(summary, ensure_ascii=False).replace("<", "\\u003c")
    out.write_text(html.replace("/*__DATA__*/null", data), encoding="utf-8")
    return out
