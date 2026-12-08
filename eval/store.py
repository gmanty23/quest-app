"""Run directory + resume ledger. A run is eval/results/<name>/:
    config.json        frozen at the first start (git commit, profile, seeds, asset hashes, models); a resume must match
    units/<cond>.jsonl one line per FINISHED episode (append + flush; fsync every few seconds and at exit)
    spend.json         real LLM spend of this run
    events.log         start / stop / resume lines
An interrupted run loses only the episodes in flight: the same command skips every key already in units/.
A torn last line (killed mid-write) is ignored on read.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

from eval import ASSETS, REPO, RESULTS

FSYNC_EVERY_S = 3.0


def file_hash(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16]


def git_commit() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True, timeout=5)
        dirty = subprocess.run(["git", "status", "--porcelain"], cwd=REPO, capture_output=True, text=True, timeout=5).stdout.strip()
        return out.stdout.strip() + ("-dirty" if dirty else "")
    except Exception:  # noqa: BLE001
        return "unknown"


def unit_key(cond: str, learner: str, traveller: str, seed: int) -> str:
    return f"{cond}|{learner}|{traveller}|{seed}"


def read_jsonl(p: Path) -> list[dict]:
    out = []
    if not p.exists():
        return out
    with p.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:  # torn last line after a hard kill
                continue
    return out


class Run:
    def __init__(self, name: str, root: Path = RESULTS):
        self.name = name
        self.dir = root / name
        self.units_dir = self.dir / "units"
        self._files: dict[str, object] = {}
        self._last_sync = time.monotonic()

    # ---- config
    @property
    def config_path(self) -> Path:
        return self.dir / "config.json"

    def exists(self) -> bool:
        return self.config_path.exists()

    def load_config(self) -> dict:
        return json.loads(self.config_path.read_text(encoding="utf-8"))

    def init(self, config: dict, force: bool = False) -> str:
        """Create the run, or check that a resume uses the same config. Returns 'new' or 'resume'."""
        self.units_dir.mkdir(parents=True, exist_ok=True)
        if self.exists():
            old = self.load_config()
            keys = ("profile", "conditions", "seeds", "population_hash", "catalogue_hash", "real")
            diff = [k for k in keys if old.get(k) != config.get(k)]
            if diff and not force:
                raise SystemExit(f"run '{self.name}' was started with a different config ({', '.join(diff)}); "
                                 "use another --name, or --force to continue anyway")
            if diff:
                self.log(f"FORCED resume despite config change in {diff}")
            self.log(f"resume (commit {config.get('commit')})")
            return "resume"
        self.config_path.write_text(json.dumps(config, indent=1), encoding="utf-8")
        self.log(f"start (commit {config.get('commit')})")
        return "new"

    def log(self, msg: str) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        with (self.dir / "events.log").open("a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")

    # ---- units
    def done_keys(self) -> set[str]:
        keys: set[str] = set()
        if self.units_dir.exists():
            for p in self.units_dir.glob("*.jsonl"):
                keys |= {unit_key(r["condition"], r["learner"], r["traveller"], r["seed"]) for r in read_jsonl(p)}
        return keys

    def records(self, cond: str | None = None) -> list[dict]:
        if not self.units_dir.exists():
            return []
        files = [self.units_dir / f"{cond}.jsonl"] if cond else sorted(self.units_dir.glob("*.jsonl"))
        out: list[dict] = []
        for p in files:
            out += read_jsonl(p)
        return out

    def append(self, rec: dict) -> None:
        cond = rec["condition"]
        f = self._files.get(cond)
        if f is None:
            p = self.units_dir / f"{cond}.jsonl"
            torn = False
            if p.exists() and p.stat().st_size > 0:
                with p.open("rb") as fb:
                    fb.seek(-1, os.SEEK_END)
                    torn = fb.read(1) != b"\n"
            f = p.open("a", encoding="utf-8")
            if torn:  # a hard kill left half a line: start the next record on a line of its own
                f.write("\n")
            self._files[cond] = f
        f.write(json.dumps(rec, separators=(",", ":")) + "\n")  # type: ignore[attr-defined]
        f.flush()  # type: ignore[attr-defined]
        if time.monotonic() - self._last_sync > FSYNC_EVERY_S:
            self.sync()

    def sync(self) -> None:
        for f in self._files.values():
            f.flush()  # type: ignore[attr-defined]
            os.fsync(f.fileno())  # type: ignore[attr-defined]
        self._last_sync = time.monotonic()

    def close(self) -> None:
        self.sync()
        for f in self._files.values():
            f.close()  # type: ignore[attr-defined]
        self._files = {}

    # ---- spend
    def spend(self) -> float:
        p = self.dir / "spend.json"
        return float(json.loads(p.read_text())["usd"]) if p.exists() else 0.0

    def add_spend(self, usd: float) -> None:
        if usd <= 0:
            return
        p = self.dir / "spend.json"
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps({"usd": round(self.spend() + usd, 6)}))
        os.replace(tmp, p)


def asset_hash(name: str) -> str:
    p = ASSETS / name
    return file_hash(p) if p.exists() else "missing"
