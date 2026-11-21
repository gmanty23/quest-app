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
from . import photos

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
        out = {"id": self.id, "title": self.title, "url": self.url, "kind": self.kind}
        if self.kind != "wikipedia":  # web facts and events are not re-fetched later: keep their words with the reference
            out["text"] = self.text
        return out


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

    def photo(self, title: str, box: dict | None, city_label: str) -> dict | None:
        """The free lead photo of a Wikipedia article about a place in the city, with its credit (DECISIONS #101)."""
        key = f"photo|{title}"
        hit = self._get(key, WIKI_TTL_S)
        if hit is not None:
            return hit or None
        page = photos.parse_pageimages(self._wiki(photos.pageimages_params([title])), [title]).get(title)
        out = None
        if page and photos.in_city(page, box, city_label):
            info = photos.parse_imageinfo(self._wiki(photos.imageinfo_params([page["file"]])))
            out = photos.make_photo(page, info.get(page["file"]))
        self._put(key, out or {})
        return out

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
    """Wikipedia sources for the board's interests, numbered [S1]… (see `gather_board` for the full batch)."""
    return gather_board(r, llm, {"label": city.title()}, interests, web=False, per_interest=per_interest)[0]


def place_sources(r: Research, place: str, city: str, keywords: set[str], already: set[str]) -> list[Source]:
    """The quest's own place on Wikipedia (for quest_details), minus articles the card already cited."""
    found = r.sources_for_queries([f"{place} {city.title()}", place], keywords, place, per_query=1)
    return [s for s in found if s.title not in already][:2]


# ---- G2: web facts and today's events (RESEARCH=web, DECISIONS #87) ------------------------------------------------
def local_today(city_cfg: dict, now=None):
    """Today's date in the city (events are 'today' for the traveller, not for the server)."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    tz = ZoneInfo(city_cfg.get("timezone") or "UTC")
    return (now or datetime.now(tz)).astimezone(tz).date()


def _host(url: str) -> str:
    m = re.match(r"https?://([^/]+)", url)
    return m.group(1).removeprefix("www.") if m else url


def _verified(items: list, url_of: Callable, citations: list[dict]) -> list:
    """Keep only items whose url the web search really returned (no invented links). No citations → nothing is kept."""
    real = {c["url"].rstrip("/") for c in citations}
    return [it for it in items if url_of(it).rstrip("/") in real]


def web_sources(r: Research, llm, city: str, interests: list[tuple[str, str]], today) -> list[Callable[[], list[Source]]]:
    """One job per interest: a live web search (cached per city, interest and day). Jobs cache their own result, so a
    search that outlives a board's time budget still serves the next board."""
    def job(bid: str, name: str) -> list[Source]:
        key = f"web|{city.lower()}|{name.lower()}|{today.isoformat()}"
        hit = r._get(key, None)
        if hit is None:
            res = llm.call("web_research", {"city": city.title(), "interest": name},  # TODO(prompt-review): web_research.v1
                           {"city": city, "interest": name})
            titles = {c["url"].rstrip("/"): c["title"] for c in res.citations}
            facts = _verified(list(res.output.facts), lambda f: f.url, res.citations) if res.ok else []  # type: ignore[attr-defined]
            hit = [{"title": titles.get(f.url.rstrip("/"), _host(f.url)), "url": f.url, "text": f.text} for f in facts]
            r._put(key, hit)
        return [Source("", h["title"], h["url"], h["text"][:SOURCE_CHARS], "web", bid) for h in hit]
    return [lambda b=bid, n=name: job(b, n) for bid, name in interests]


def parse_day(s: str | None):
    from datetime import date

    if not s:
        return None
    try:
        return date.fromisoformat(s.strip()[:10])
    except ValueError:
        return None


def is_today(start: str | None, end: str | None, today) -> bool:
    """Code decides 'today' (never the model): start ≤ today ≤ end (end = start for one day); no valid start → not kept."""
    a = parse_day(start)
    b = parse_day(end) or a
    return a is not None and b is not None and a <= today <= b and (b - a).days <= 400


def todays_events(r: Research, llm, city_cfg: dict, interests: list[str], today) -> list[dict]:
    """Today's events in the city from one live web search (cached for the day), filtered in code."""
    city = city_cfg.get("label") or city_cfg.get("city", "")
    key = f"events|{city.lower()}|{today.isoformat()}"
    hit = r._get(key, None)
    if hit is None:
        res = llm.call("events_today", {  # TODO(prompt-review): DRAFT template prompts/events_today.v1.txt
            "city": city, "today": today.isoformat(), "weekday": today.strftime("%A"), "interests": ", ".join(interests) or "any",
        }, {"city": city, "today": today.isoformat(), "interests": interests})
        evs = _verified(list(res.output.events), lambda e: e.url, res.citations) if res.ok else []  # type: ignore[attr-defined]
        hit = [e.model_dump() for e in evs if e.venue.strip() and is_today(e.start_date, e.end_date, today)]
        r._put(key, hit)
    return hit


def event_sources(events: list[dict]) -> list[Source]:
    """Today's events as [E#] sources for the quest writer."""
    out = []
    for i, e in enumerate(events[:8], start=1):
        when = e["start_date"] if not e.get("end_date") or e["end_date"] == e["start_date"] else f"{e['start_date']} to {e['end_date']}"
        text = f"{e['name']} at {e['venue']} ({e.get('category') or 'event'}); dates {when}; times: {e.get('time_text') or 'see the page'}"
        out.append(Source(f"E{i}", e["name"], e["url"], text, "event", "today"))
    return out


def gather_board(r: Research, llm, city_cfg: dict, interests: list[tuple[str, str]], web: bool,
                 per_interest: int = 3) -> tuple[list[Source], list[Source]]:
    """Everything a board's quest writer gets, in ONE parallel, time-budgeted batch: Wikipedia for each interest, and
    with RESEARCH=web also a web search per interest and today's events. → ([S#] sources, [E#] events)."""
    city = city_cfg.get("label") or city_cfg.get("city", "")
    queries = interest_queries(r, llm, city, interests)
    jobs, owners = [], []
    for bid, name in interests:
        words = {w for w in re.findall(r"[a-z]+", name.lower()) if len(w) > 3}
        for q in queries.get(bid, []):
            jobs.append(lambda q=q, w=words, b=bid: r.sources_for_queries([q], w, b))
            owners.append(bid)
    events_at = None
    if web and llm is not None:
        today = local_today(city_cfg)
        for bid, j in zip([b for b, _ in interests], web_sources(r, llm, city, interests, today)):
            jobs.append(j)
            owners.append(bid)
        events_at = len(jobs)
        jobs.append(lambda: todays_events(r, llm, city_cfg, [n for _, n in interests], today))
    results = r.run_budgeted(jobs)
    groups: dict[str, list[Source]] = {bid: [] for bid, _ in interests}
    events: list[dict] = []
    for i, res in enumerate(results):
        if i == events_at:
            events = res or []
        elif res:
            groups[owners[i]].extend(res)
    return number([g[:per_interest] for g in groups.values()]), event_sources(events)


def render_events(events: list[Source]) -> str:
    if not events:
        return "    (none found for today)"
    return "\n".join(f'    [{e.id}] {e.text} ({e.url})' for e in events)
