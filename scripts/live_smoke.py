"""Forwarder: `python scripts/live_smoke.py` from the repo root runs backend/scripts/live_smoke.py (same arguments)."""
import runpy
import sys
from pathlib import Path

target = Path(__file__).resolve().parents[1] / "backend" / "scripts" / "live_smoke.py"
sys.argv[0] = str(target)
runpy.run_path(str(target), run_name="__main__")
