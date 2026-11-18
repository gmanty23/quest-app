"""Live research for grounded missions (Phase 2, DECISIONS #85): real sources instead of the model's memory.

Nothing here is a list of places: every lookup starts from the traveller's own interests (or the quest's place) at the
moment it is needed, and only the RESULT is cached (data/research_cache.json, with a TTL). The AI writes every place.

- `interest_sources`: for the board's 5 prompt interests, good Wikipedia searches (written once per interest by the small
  `research_queries` call, cached; plain "<interest> <city>" when that fails) → the top articles → their lead and the
  sections that matter (popular culture, film, history, …). Numbered [S1], [S2]… and given to quest_batch.
- `place_sources`: the quest's own place on Wikipedia, for quest_details.
- G2 adds web sources and today's events (`RESEARCH=web`).
Network calls run in parallel with a time budget, so a slow source never blocks a board; failures just mean fewer sources.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

import httpx

from . import config

WIKI_API = "https://en.wikipedia.org/w/api.php"
WIKI_TTL_S = 7 * 24 * 3600
SOURCE_CHARS = 900  # per source sent to the AI
SECTION_WORDS = ("popular culture", "in film", "film", "media", "filming", "history", "events", "festival", "cuisine",
                 "food", "attractions", "architecture", "culture", "production", "plot", "setting", "legacy")


@dataclass
class Source:
    id: str  # "S1"…  (numbered per prompt)
    title: str
    url: str
    text: str
    kind: str = "wikipedia"  # wikipedia | web
    about: str = ""  # the interest (bubble id) or place it was found for

    def ref(self) -> dict:
        return {"id": self.id, "title": self.title, "url": self.url, "kind": self.kind}


@dataclass
class Article:
    title: str
    url: str
    lead: str
    sections: dict[str, str] = field(default_factory=dict)


def split_sections(text: str) -> tuple[str, dict[str, str]]:
    """Plain-text extract with '== Heading ==' lines → (lead, {heading: body})."""
    parts = re.split(r"\n=+\s*(.+?)\s*=+\n", "\n" + text)
    lead = parts[0].strip()
    sections = {}
    for i in range(1, len(parts) - 1, 2):
        body = parts[i + 1].strip()
        if body:
            sections[parts[i].strip()] = body
    return lead, sections


def pick_text(a: Article, keywords: set[str], limit: int = SOURCE_CHARS) -> str:
    """The lead, then the sections whose heading matches the interest's words or the culture keywords, up to `limit`."""
    def score(h: str) -> int:
        low = h.lower()
        return 2 * sum(k in low for k in keywords) + sum(w in low for w in SECTION_WORDS)
    chosen = [f"{h}: {b}" for h, b in sorted(a.sections.items(), key=lambda kv: -score(kv[0])) if score(h) > 0][:2]
    text = " ".join([a.lead[: limit // 2]] + chosen)
    return re.sub(r"\s+", " ", text)[:limit].strip()


class Research:
    """Wikipedia client with a TTL cache, parallel lookups and a time budget. `transport` / `clock` injectable for tests."""

    def __init__(self, cache_path: Path, user_agent: str, transport: httpx.BaseTransport | None = None,
                 clock: Callable[[], float] = time.time, parallel: int = 4, budget_s: float = 6.0):
        self.cache_path, self.user_agent, self._transport, self._clock = Path(cache_path), user_agent, transport, clock
        self.parallel, self.budget_s = max(1, parallel), budget_s
        self._lock = threading.Lock()
        self._cache = self._load()
        self.http_calls = 0

    # -- cache
    def _load(self) -> dict:
        try:
            return json.loads(self.cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}

    def _get(self, key: str, ttl: float | None):
        with self._lock:
            hit = self._cache.get(key)
        if hit is None or (ttl is not None and self._clock() - hit.get("t", 0) > ttl):
            return None
        return hit["v"]

    def _put(self, key: str, value) -> None:
        with self._lock:
            self._cache[key] = {"t": self._clock(), "v": value}
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.cache_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._cache, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.cache_path)

    # -- Wikipedia
    def _wiki(self, params: dict) -> dict:
        with self._lock:
            self.http_calls += 1
        with httpx.Client(transport=self._transport, timeout=6.0, headers={"User-Agent": self.user_agent}) as c:
            r = c.get(WIKI_API, params={**params, "format": "json", "formatversion": "2"})
        r.raise_for_status()
        return r.json()

    def search(self, query: str, n: int = 2) -> list[str]:
        key = f"search|{query.lower()}|{n}"
        hit = self._get(key, WIKI_TTL_S)
        if hit is not None:
            return hit
        d = self._wiki({"action": "query", "list": "search", "srsearch": query, "srlimit": str(n), "srnamespace": "0"})
        titles = [r["title"] for r in d.get("query", {}).get("search", [])]
        self._put(key, titles)
        return titles

    def article(self, title: str) -> Article | None:
        key = f"article|{title}"
        hit = self._get(key, WIKI_TTL_S)
        if hit is not None:
            return Article(**hit) if hit else None
        d = self._wiki({"action": "query", "prop": "extracts|info", "inprop": "url", "explaintext": "1",
                        "exsectionformat": "wiki", "redirects": "1", "titles": title})
        pages = d.get("query", {}).get("pages", [])
        if not pages or pages[0].get("missing") or not pages[0].get("extract"):
            self._put(key, None)
            return None
        p = pages[0]
        lead, sections = split_sections(p["extract"])
        a = Article(title=p["title"], url=p.get("fullurl") or f"https://en.wikipedia.org/wiki/{p['title'].replace(' ', '_')}",
                    lead=lead, sections=sections)
        self._put(key, asdict(a))
        return a

    # -- the two entry points
    def run_budgeted(self, jobs: list[Callable[[], object]]) -> list[object]:
        """Run jobs in parallel; whatever is not done within the time budget is skipped (None)."""
        if not jobs:
            return []
        pool = ThreadPoolExecutor(max_workers=self.parallel)
        futs = [pool.submit(j) for j in jobs]
        done, _ = wait(futs, timeout=self.budget_s)
        pool.shutdown(wait=False, cancel_futures=True)
        out = []
        for f in futs:
            try:
                out.append(f.result() if f in done else None)
            except Exception:  # a failed lookup is just a missing source
                out.append(None)
        return out

    def sources_for_queries(self, queries: list[str], keywords: set[str], about: str, per_query: int = 2) -> list[Source]:
        """Search each query, read the top articles, keep the relevant text (no ids yet)."""
        def one(q: str) -> list[Article]:
            return [a for t in self.search(q, per_query) if (a := self.article(t))]
        found: list[Source] = []
        seen: set[str] = set()
        for arts in self.run_budgeted([lambda q=q: one(q) for q in queries]):
            for a in arts or []:
                if a.title in seen:
                    continue
                seen.add(a.title)
                text = pick_text(a, keywords)
                if text:
                    found.append(Source("", a.title, a.url, text, "wikipedia", about))
        return found


def number(groups: list[list[Source]], prefix: str = "S") -> list[Source]:
    """Give every source a prompt id ([S1]…) in order, skipping duplicates by title."""
    out, seen = [], set()
    for g in groups:
        for s in g:
            if s.title in seen:
                continue
            seen.add(s.title)
            s.id = f"{prefix}{len(out) + 1}"
            out.append(s)
    return out


def render(sources: list[Source], label: dict[str, str] | None = None) -> str:
    """The <research> block: sources grouped by what they were found for."""
    if not sources:
        return "    (no sources found: write only what you are sure of, without specific names or dates)"
    lines, last = [], None
    for s in sources:
        if s.about != last:
            lines.append(f"  For {label.get(s.about, s.about) if label else s.about}:")
            last = s.about
        lines.append(f'    [{s.id}] {s.title} ({s.url}): "{s.text}"')
    return "\n".join(lines)


def make_research() -> Research | None:
    """The app's research client, or None when research is off (RESEARCH=off, or offline mock mode)."""
    s = config.get_settings()
    if s.research == "off" or s.llm_mock:
        return None
    return Research(s.data_path / "research_cache.json", s.nominatim_user_agent, parallel=s.research_parallel,
                    budget_s=s.research_budget_s)


# ---- research for a board / a mission ------------------------------------------------------------------------------
def interest_queries(r: Research, llm, city: str, interests: list[tuple[str, str]]) -> dict[str, list[str]]:
    """2 good Wikipedia searches per interest, written once by the small `research_queries` call and cached forever per
    (city, interest). If the call fails: '<interest> <city>'.   # TODO(prompt-review): prompts/research_queries.v1.txt"""
    out: dict[str, list[str]] = {}
    todo: list[tuple[str, str]] = []
    for bid, name in interests:
        hit = r._get(f"queries|{city.lower()}|{name.lower()}", None)
        if hit:
            out[bid] = hit
        else:
            todo.append((bid, name))
    if todo and llm is not None:
        try:
            res = llm.call("research_queries", {
                "city": city.title(), "interests": "\n".join(f"    {n}" for _, n in todo),
            }, {"city": city, "interests": [n for _, n in todo]})
            if res.ok:
                by_name = {it.interest.strip().lower(): [q.strip() for q in it.queries if q.strip()][:2]
                           for it in res.output.items}  # type: ignore[attr-defined]
                for bid, name in todo:
                    qs = by_name.get(name.lower())
                    if qs:
                        r._put(f"queries|{city.lower()}|{name.lower()}", qs)
                        out[bid] = qs
        except Exception:  # includes the budget guard: plain queries instead
            pass
    for bid, name in todo:
        out.setdefault(bid, [f"{name} {city.title()}"])
    return out


def interest_sources(r: Research, llm, city: str, interests: list[tuple[str, str]], per_interest: int = 3) -> list[Source]:
    """Sources for the board's interests, all lookups in ONE parallel, time-budgeted batch, numbered [S1]…"""
    queries = interest_queries(r, llm, city, interests)
    jobs, owners = [], []
    for bid, name in interests:
        for q in queries.get(bid, []):
            words = {w for w in re.findall(r"[a-z]+", name.lower()) if len(w) > 3}
            jobs.append(lambda q=q, w=words, b=bid: r.sources_for_queries([q], w, b))
            owners.append(bid)
    groups: dict[str, list[Source]] = {bid: [] for bid, _ in interests}
    for bid, found in zip(owners, r.run_budgeted(jobs)):
        groups[bid].extend(found or [])
    return number([g[:per_interest] for g in groups.values()])


def place_sources(r: Research, place: str, city: str, keywords: set[str], already: set[str]) -> list[Source]:
    """The quest's own place on Wikipedia (for quest_details), minus articles the card already cited."""
    found = r.sources_for_queries([f"{place} {city.title()}", place], keywords, place, per_query=1)
    return [s for s in found if s.title not in already][:2]
