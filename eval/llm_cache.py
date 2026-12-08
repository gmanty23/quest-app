"""Disk cache for real LLM calls made during the trials (eval/cache/llm.sqlite, gitignored), and a spend meter.

`install()` wraps `app.llm.LLMService.call` in this process only (no app change): a call with the same call type, model
and prompt variables returns the stored answer at $0, so a resumed or repeated run never pays twice. Only successful
real answers are stored; mock calls pass straight through. `repeat` (L9 stability) adds a key part so the same prompt
can be asked again on purpose.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from pathlib import Path

from eval import EVAL_DIR

CACHE_PATH = EVAL_DIR / "cache" / "llm.sqlite"
_lock = threading.Lock()  # sqlite access
_key_locks: dict[str, threading.Lock] = {}  # one in-flight call per key: parallel identical calls are paid once


class Meter:
    """Real spend of fresh (not cached) calls. `usd` / `meter()` read the CURRENT THREAD's spend (so concurrent
    episodes attribute their own cost per board); `total_usd` is the whole process. `fails` counts calls that raised
    (no key, budget) or came back not ok, for the failure gate."""

    def __init__(self) -> None:
        self._local = threading.local()
        self._lock = threading.Lock()
        self.total_usd = 0.0
        self.calls = 0
        self.hits = 0
        self.fails = 0

    @property
    def usd(self) -> float:
        return getattr(self._local, "usd", 0.0)

    def add(self, usd: float, ok: bool) -> None:
        self._local.usd = self.usd + usd
        with self._lock:
            self.total_usd += usd
            self.calls += 1
            self.fails += 0 if ok else 1

    def hit(self) -> None:
        with self._lock:
            self.hits += 1

    def __call__(self) -> float:
        return self.usd


meter = Meter()
_state = {"repeat": 0}


def set_repeat(k: int) -> None:
    _state["repeat"] = int(k)


def _db(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE IF NOT EXISTS calls (key TEXT PRIMARY KEY, call_type TEXT, model TEXT, output TEXT, meta TEXT)")
    return con


def cache_key(call_type: str, model: str, variables: dict, repeat: int = 0) -> str:
    blob = json.dumps({"t": call_type, "m": model, "v": variables, "k": repeat}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode()).hexdigest()


def install(path: Path = CACHE_PATH, cls=None) -> None:
    """Wrap `cls.call` (default app.llm.LLMService) with the disk cache, once per class."""
    from app import llm as L

    cls = cls or L.LLMService
    if getattr(cls, "_eval_cached", False):
        return
    original = cls.call

    def cached_call(self, call_type, variables, context=None):  # noqa: ANN001
        if self.s.llm_mock:
            return original(self, call_type, variables, context)
        spec = L.CALLS[call_type]
        model_id = getattr(self.s, spec.model_setting) if spec.model_setting else self.s.llm_model
        key = cache_key(call_type, str(model_id), variables, _state["repeat"])
        with _lock:
            klock = _key_locks.setdefault(key, threading.Lock())
        with klock:
            with _lock:
                con = _db(path)
                row = con.execute("SELECT output, meta FROM calls WHERE key = ?", (key,)).fetchone()
                con.close()
            if row:
                meter.hit()
                meta = json.loads(row[1])
                return L.LLMResult(output=spec.output.model_validate_json(row[0]), ok=True, call_type=call_type,
                                   model=meta.get("model", str(model_id)), prompt_version=meta.get("prompt_version", ""),
                                   cost_usd=0.0, latency_s=0.0)
            try:
                res = original(self, call_type, variables, context)
            except L.LLMConfigError:
                meter.add(0.0, ok=False)
                raise
            meter.add(float(res.cost_usd or 0.0), ok=bool(res.ok))
            if res.ok:
                with _lock:
                    con = _db(path)
                    con.execute("INSERT OR REPLACE INTO calls VALUES (?, ?, ?, ?, ?)",
                                (key, call_type, res.model, res.output.model_dump_json(),
                                 json.dumps({"model": res.model, "prompt_version": res.prompt_version,
                                             "cost_usd": res.cost_usd})))
                    con.commit()
                    con.close()
            return res

    cls.call = cached_call  # type: ignore[method-assign]
    cls._eval_cached = True
