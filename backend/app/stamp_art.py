"""Trip stamps (DECISIONS #126, #131): one art style per trip, chosen in code; a unique AI picture per stamp.

On Complete the image model draws the whole stamp ("full"), frame included, in the trip's style. The code-drawn wax
seal is shown while it is being drawn and stays the fallback. (The "Seal + AI" / hybrid variant of the #126/#127 A/B
was removed in #131; its old STAMP_ART_ADDED events still replay and are ignored.)

Everything that decides how a trip's stamps belong together (shape, palette, border, font, art style) is picked here,
deterministically from the trip id with a seeded numpy Generator, so the same trip always gets the same style and the
prompt only has to describe it. The picture is stored as a file in data/photos/<trip_id>/ (like the BeReal proofs) and a
STAMP_ART_ADDED event keeps only its name: replay never calls the image model. Not a learning signal: nothing here is
sent to a learner, and the traveller's private note is never put in the prompt.
"""
from __future__ import annotations

import hashlib
import logging
import re
import struct
import threading
import zlib
from typing import Literal

import numpy as np
from pydantic import BaseModel

from . import config
from .llm import LLMConfigError, LLMService
from .models import Stamp, StampArtAddedEvent
from .proofs import BadPhoto, photos_dir, _SAFE_ID

log = logging.getLogger("quest")

ArtMode = Literal["full"]
ART_MODES: tuple[str, ...] = ("full",)

SHAPES = ("round", "postage", "oval", "hexagon")
SHAPE_WORDS = {"round": "a round rubber-stamp seal", "postage": "a rectangular postage stamp with perforated edges",
               "oval": "an oval postmark", "hexagon": "a hexagonal badge stamp"}
BORDERS = ("perforated", "double_ring", "dashed", "scalloped")
BORDER_WORDS = {"perforated": "a perforated edge", "double_ring": "a double outline", "dashed": "a dashed inner line",
                "scalloped": "a scalloped edge"}
FONTS = ("grotesk", "typewriter", "serif")
# (key, ink, paper, accent, words for the image prompt): scrapbook inks that sit well on the app's cream paper
PALETTES = (
    ("harbour", "#1f5f6b", "#f6efe0", "#e4572e", "deep teal and tomato red"),
    ("tomato", "#c8442b", "#fbf3e4", "#2f6f73", "tomato red and dark teal"),
    ("plum", "#4b2e5c", "#f3ece2", "#d9a441", "plum purple and mustard yellow"),
    ("forest", "#2e5b3a", "#f4efdf", "#c75b39", "forest green and burnt orange"),
    ("indigo", "#27408b", "#f5f0e6", "#e0a526", "indigo blue and saffron yellow"),
    ("rust", "#8a3b1f", "#f7eddc", "#3d7a8c", "rust brown and slate blue"),
)
ART_STYLES = (
    "a two-colour risograph print with visible grain and slight misregistration",
    "a hand-carved linocut print with bold, confident lines",
    "a loose watercolour wash with fine ink outlines",
    "a fine vintage engraving with cross-hatching",
    "a flat mid-century travel-poster illustration",
    "a woodblock print with flat colour areas and crisp outlines",
)


class TripStampStyle(BaseModel):
    """What every stamp of one trip shares. Picked in code (never by the LLM), the same for the same trip id."""

    trip_id: str
    city: str
    city_label: str
    shape: str
    border: str
    font: str
    palette: str
    ink: str
    paper: str
    accent: str
    ink_words: str
    art_style: str


def _rng(trip_id: str) -> np.random.Generator:
    return np.random.default_rng(int(hashlib.sha256(trip_id.encode("utf-8")).hexdigest()[:16], 16))


def trip_style(trip_id: str, city: str, city_label: str = "") -> TripStampStyle:
    """The trip's stamp style: seeded from the trip id, so it never changes and two trips (almost always) differ."""
    rng = _rng(trip_id)
    shape = SHAPES[int(rng.integers(len(SHAPES)))]
    border = BORDERS[int(rng.integers(len(BORDERS)))]
    font = FONTS[int(rng.integers(len(FONTS)))]
    key, ink, paper, accent, words = PALETTES[int(rng.integers(len(PALETTES)))]
    art = ART_STYLES[int(rng.integers(len(ART_STYLES)))]
    return TripStampStyle(trip_id=trip_id, city=city, city_label=city_label or city.replace("_", " ").title(), shape=shape,
                          border=border, font=font, palette=key, ink=ink, paper=paper, accent=accent, ink_words=words,
                          art_style=art)


def city_label(city: str) -> str:
    try:
        return config.load_city(city).get("label") or city.title()
    except FileNotFoundError:
        return city.replace("_", " ").title()


def stamp_trip_id(state, stamp: Stamp) -> str:
    """The trip a stamp belongs to. Stamps written before #126 have no trip id: the first trip in the same city (the
    current trip first), else the current trip."""
    if stamp.trip_id:
        return stamp.trip_id
    trips = [state.trip] + [t for t in state.trips.values() if t.trip_id != state.trip.trip_id]
    for t in trips:
        if t.city == stamp.city:
            return t.trip_id
    return state.trip.trip_id


def style_for_stamp(state, stamp: Stamp) -> TripStampStyle:
    tid = stamp_trip_id(state, stamp)
    trip = state.trips.get(tid)
    city = trip.city if trip else stamp.city
    return trip_style(tid, city, city_label(city))


def styles_by_quest(state) -> dict[str, TripStampStyle]:
    """Every stamp's trip style (StateView.stamp_styles): the frontend needs no rule of its own."""
    labels: dict[str, str] = {}
    out = {}
    for s in state.profile.stamps:
        tid = stamp_trip_id(state, s)
        trip = state.trips.get(tid)
        city = trip.city if trip else s.city
        if city not in labels:
            labels[city] = city_label(city)
        out[s.quest_id] = trip_style(tid, city, labels[city])
    return out


def enabled_modes(setting: str | None = None) -> list[str]:
    s = (setting if setting is not None else config.get_settings().stamp_art).strip().lower()
    return [s] if s in ART_MODES else []


def active_modes(state) -> list[str]:
    """What Complete draws: STAMP_ART's variants while the Developer Mode switch is on, nothing while it is off (#128)."""
    return enabled_modes() if state.profile.ai_stamps else []


def prompt_variables(state, stamp: Stamp, style: TripStampStyle) -> dict[str, str]:
    """The image prompt's facts: the place, the mission, its main interest and the trip style. Never the note."""
    trip = state.trips.get(style.trip_id)
    bubble = trip.bubbles.get(stamp.primary_bubble_id) if trip and stamp.primary_bubble_id else None
    if bubble is None and stamp.primary_bubble_id:  # one interest set per traveller (#95): look in the current trip too
        bubble = state.trip.bubbles.get(stamp.primary_bubble_id)
    place = stamp.osm_name or stamp.title
    return {
        "city": style.city_label,
        "place": place,
        "neighborhood": stamp.neighborhood or "(not given)",
        "title": stamp.title,
        "interest": bubble.name if bubble else "(not given)",
        "motto": stamp.badge_motto or stamp.title,
        "art_style": style.art_style,
        "inks": style.ink_words,
        "shape": SHAPE_WORDS[style.shape],
        "border": BORDER_WORDS[style.border],
    }


# ---- files ----------------------------------------------------------------------------------------
def save_art(trip_id: str, quest_id: str, mode: str, data: bytes, ext: str) -> str:
    """Write the picture and return its file name (content-addressed: a redraw never overwrites an older file)."""
    if not _SAFE_ID.match(trip_id) or not _SAFE_ID.match(quest_id):
        raise BadPhoto("unsafe trip or quest id")
    digest = hashlib.sha256(data).hexdigest()[:12]
    name = f"stamp-{re.sub(r'[^A-Za-z0-9_-]', '_', quest_id)}-{mode}-{digest}.{ext}"
    folder = photos_dir() / trip_id
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(data)
    return name


def _hex(c: str) -> tuple[int, int, int]:
    return int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)


def placeholder_png(style: TripStampStyle, mode: str, seed_text: str, size: int = 96) -> bytes:
    """Mock mode's picture: a small deterministic PNG in the trip's inks (a framed, striped square), so files, events
    and the UI run offline. Different missions get a different pattern."""
    ink, paper, accent = _hex(style.ink), _hex(style.paper), _hex(style.accent)
    k = int(hashlib.sha256(seed_text.encode()).hexdigest()[:4], 16) % 5 + 3  # stripes / rings per mission
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            edge = min(x, y, size - 1 - x, size - 1 - y)
            px = paper if edge < 4 else ink if edge < 10 else (accent if (x + y) // max(1, size // (k * 2)) % 2 else paper)
            row += bytes(px)
        rows.append(bytes(row))

    def chunk(tag: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b"")


# ---- drawing ----------------------------------------------------------------------------------------
_locks: dict[tuple[str, str], threading.Lock] = {}
_locks_guard = threading.Lock()


def _lock_for(quest_id: str, mode: str) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault((quest_id, mode), threading.Lock())


def generate_stamp_art(store, quest_id: str, mode: str, llm: LLMService | None = None, redraw: bool = False) -> bool:
    """Draw one variant of one stamp and record it (STAMP_ART_ADDED). False when nothing was drawn: an unknown stamp, an
    existing picture (unless `redraw`), a missing key / spent budget, or no image in the model's reply. The store lock is
    never held during the call. The code-drawn stamp stays the fallback in every failure."""
    if mode not in ART_MODES:
        raise ValueError(f"unknown stamp art mode: {mode}")
    with _lock_for(quest_id, mode):  # one drawing per (stamp, variant) at a time
        with store.lock:
            st = store.state
            stamp = next((s for s in st.profile.stamps if s.quest_id == quest_id), None)
            if stamp is None or (mode in stamp.art and not redraw):
                return False
            style = style_for_stamp(st, stamp)
            variables = prompt_variables(st, stamp, style)
        svc = llm or LLMService()
        try:
            res = svc.image(f"stamp_art_{mode}", variables,
                            mock=lambda: placeholder_png(style, mode, f"{quest_id}|{stamp.title}"))
        except LLMConfigError as e:  # no key / budget spent: keep the code stamp
            log.warning("[quest] stamp art (%s) for %s not drawn: %s", mode, quest_id, e)
            if redraw:
                raise
            return False
        if res is None:
            return False
        try:
            name = save_art(style.trip_id, quest_id, mode, res.data, res.ext)
        except BadPhoto as e:
            log.warning("[quest] stamp art (%s) for %s not saved: %s", mode, quest_id, e)
            return False
        with store.lock:
            store.emit(StampArtAddedEvent(trip_id=style.trip_id, quest_id=quest_id, mode=mode, file=name, model=res.model,
                                          prompt_version=res.prompt_version, cost_usd=res.cost_usd))
        return True
