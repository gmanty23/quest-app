"""Feedback -> signal y / session constraints / battery change. NO learning here (SKELETON_SPEC §5)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .models import Constraint, ReasonPart

# Known decline reasons from the UI chips.
CHIP_CONSTRAINTS: dict[str, tuple[str, str]] = {
    "too_far": ("Too far", "too_far"),
    "too_expensive": ("Too expensive", "budget_only"),
    "raining": ("Raining", "raining"),
    "tired": ("Tired", "tired"),
}

# PROVISIONAL (DECISIONS #48): keyword table for free text -> known constraint kind.
KEYWORDS: dict[str, list[str]] = {
    "raining": ["rain", "raining", "wet", "storm", "drizzle", "umbrella", "typhoon"],
    "tired": ["tired", "exhausted", "sleepy", "low energy", "need a rest", "worn out"],
    "too_far": ["too far", "far away", "nearby", "close by", "walkable", "short walk", "within walking"],
    "budget_only": ["expensive", "cheap", "budget", "afford", "pricey", "free only", "low cost"],
}


def constraint_from_text(text: str) -> Constraint:
    """Free text -> Constraint. Known kind if a keyword matches, else a 'soft' hint (#32)."""
    t = text.strip()
    low = t.lower()
    for kind, words in KEYWORDS.items():
        if any(re.search(rf"\b{re.escape(w)}\b", low) for w in words):
            return Constraint(text=t, kind=kind)  # type: ignore[arg-type]
    return Constraint(text=t, kind="soft")


@dataclass
class Signal:
    y: float | None = None
    constraints: list[Constraint] = field(default_factory=list)
    battery_delta: int = 0  # -1 = lower the social battery by one step
    avoid_themes: list[str] = field(default_factory=list)


def feedback_signal(
    kind: str,
    reason: str | None = None,
    stars: int | None = None,
    save_pref: bool = False,
    custom_text: str | None = None,
    classification: list[ReasonPart] | None = None,
) -> Signal:
    """Map one user action to (y, constraints, battery change).

    accept -> y=1 · decline/abandon: not_interested -> y=0; too_far/too_expensive/raining/tired -> y=None +
    constraint; battery -> y=None + battery -1; custom -> `classification` (TASTE_DISLIKE y=0 + avoid theme,
    SITUATIONAL y=None + constraint) · rate/save -> y=1 if save_pref else (stars-1)/4.
    Abandon without a reason gives y=None.
    """
    if kind == "accept":
        return Signal(y=1.0)
    if kind in ("rate", "save"):
        if save_pref:
            return Signal(y=1.0)
        if stars:
            return Signal(y=(max(1, min(5, stars)) - 1) / 4)
        return Signal()
    if kind in ("decline", "abandon"):
        if reason is None and not custom_text:
            return Signal()
        if reason == "not_interested":
            return Signal(y=0.0)
        if reason in CHIP_CONSTRAINTS:
            text, ckind = CHIP_CONSTRAINTS[reason]
            return Signal(constraints=[Constraint(text=text, kind=ckind)])  # type: ignore[arg-type]
        if reason == "battery":
            return Signal(battery_delta=-1)
        # custom free text
        text = (custom_text or reason or "").strip()
        if not text:
            return Signal()
        if not classification:  # LLM unavailable / failed: keep it as a soft situational hint
            return Signal(constraints=[constraint_from_text(text)])
        sig = Signal()
        for part in classification:
            if part.kind == "TASTE_DISLIKE":
                sig.y = 0.0
                if part.avoid_theme:
                    sig.avoid_themes.append(part.avoid_theme)
            else:
                c = constraint_from_text(part.text)
                if part.constraint:
                    c = Constraint(text=part.text.strip() or c.text, kind=part.constraint)
                sig.constraints.append(c)
        return sig
    raise ValueError(f"unknown feedback kind: {kind}")
