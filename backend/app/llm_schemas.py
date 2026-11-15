"""Raw LLM output models (one per call). Kept strict-JSON-schema friendly: no defaults, no numeric bounds.

Every field is required; optional values are `X | None` (the LLM must send null). See llm.strict_schema().
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

NoteType = Literal["LORE", "HINT", "SURVIVAL"]


class RawFieldNote(BaseModel):
    type: NoteType
    title: str
    text: str


class RawQuest(BaseModel):
    title: str
    place_query: str  # a real, geocodable place name in the city
    neighborhood: str
    used_bubble_ids: list[str]  # 1-2 favourites (exploit) or exactly 1 probe bubble; [] only with wildcard_tag
    role: Literal["exploit", "probe"]
    why_this_fits: str
    indoor: bool
    social_level: Literal[1, 2, 3]
    cost_tier: Literal["free", "budget", "mid", "high"]
    badge_motto: str
    main_mission: str
    subquests: list[str]
    field_notes: list[RawFieldNote]
    wildcard_tag: str | None  # a brand-new interest, only on at most one probe quest (DECISIONS #41)


class QuestBatch(BaseModel):
    quests: list[RawQuest]


class ExtractedBubble(BaseModel):
    merge_id: str | None  # id of an existing bubble the text re-states
    new_tag: str | None  # a new short tag (2-4 words)
    avoid: bool  # true when the text says the traveller wants to AVOID this


class BubbleExtract(BaseModel):
    bubbles: list[ExtractedBubble]


class DeclinePart(BaseModel):
    kind: Literal["SITUATIONAL", "TASTE_DISLIKE"]
    constraint: Literal["raining", "tired", "too_far", "budget_only", "soft"] | None
    avoid_theme: str | None
    text: str


class DeclineReason(BaseModel):
    parts: list[DeclinePart]


class FieldNoteAnswer(BaseModel):
    category: NoteType
    title: str
    answer: str
    extracted_bubble: str | None


class ArchetypeOut(BaseModel):
    title: str  # <= 4 words
    bio: str  # 2 sentences


class SuggestedBubble(BaseModel):
    tag: str
    reason: str


class BubbleSuggest(BaseModel):
    bubbles: list[SuggestedBubble]  # at most 2


Theme = Literal["food", "culture", "nature", "nightlife", "shopping", "wellness", "city", "other"]


class RelateItem(BaseModel):
    tag: str
    relation: Literal["same", "related", "different"]  # same = a synonym of an existing bubble
    same_as: str | None  # id of that bubble when relation == "same"
    related_to: list[str]  # up to 2 ids when relation == "related" ("because you like ...")
    theme: Theme  # one of the fixed themes
    reason: str  # short, shown to the traveller for "related" ("Because you like Night Markets")


class BubbleRelate(BaseModel):
    items: list[RelateItem]
