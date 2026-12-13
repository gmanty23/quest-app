"""Raw LLM output models (one per call). Kept strict-JSON-schema friendly: no defaults.

Every field is required; optional values are `X | None` (the LLM must send null). See llm.strict_schema().
Length bounds (Field(min_length=..., max_length=...)) are checked by Pydantic AFTER the reply and stripped from the
schema sent to the provider; a violation triggers the repair retry that tells the model what to fix (Phase 2 P2).
Bounds are deliberately looser than the prompt's targets: they catch broken output, not style.
"""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field

Text = Annotated[str, Field(min_length=1)]

NoteType = Literal["LORE", "HINT", "SURVIVAL"]


class RawFieldNote(BaseModel):
    type: NoteType
    title: Text
    text: Text


class RawQuest(BaseModel):
    """A SHORT quest card (stage 1 of the two-stage generation, Phase 2 P4). The full mission is `QuestDetails`."""

    title: Text
    place_query: Text  # a real, geocodable place name in the city
    neighborhood: str
    used_bubble_ids: Annotated[list[str], Field(max_length=6)]  # exploit 1-3 favourites; probe 1 probe + 0-2 favourites; [] wildcard
    # (code fills missing ones from the quest text and caps them at 3: app/tagging.py; the loose bound here only catches junk)
    role: Literal["exploit", "probe", "wildcard"]
    hook: Text  # 1-2 vivid sentences
    indoor: bool
    social_level: Literal[1, 2, 3]
    cost_tier: Literal["free", "budget", "mid", "high"]
    badge_motto: str
    angle: str  # the specific, real link between the place and the interest (Phase 2, DECISIONS #85); "" if none
    source_ids: Annotated[list[str], Field(max_length=4)]  # the [S#] research sources that support the angle
    new_tag: str | None  # wildcard quests only: the brand-new interest (2-4 words) the quest tests (Phase 2 P3)
    # v8 (DECISIONS #123): a "Speak local" conversation quest. Default only for v7 replies and test fakes (the schema
    # sent to the provider has no defaults: strict_schema drops them).
    talk: bool = False


class QuestBatch(BaseModel):
    quests: Annotated[list[RawQuest], Field(max_length=12)]  # quest_batch asks for 12 (#105); quest_retry for the missing ones


class DetailNote(BaseModel):
    type: NoteType
    title: Text
    text: Text
    # SURVIVAL language help in the CITY's language (DECISIONS #100): neutral names, so the model is never asked for
    # "zh" in Tokyo. Stored as FieldNote.phrase_zh / phrase_pinyin + phrase_lang (details._phrase).
    phrase_local: str | None
    phrase_romanised: str | None
    phrase_en: str | None
    source_ids: Annotated[list[str], Field(max_length=4)]  # the [S#] sources a specific fact comes from


class RawStepPhrase(BaseModel):
    step: int
    local: Text
    romanised: Text
    en: Text
    hear_local: str | None
    hear_romanised: str | None
    hear_en: str | None


class QuestDetails(BaseModel):
    """The full mission (stage 2, Phase 2 P4): written once per quest, when the traveller opens or accepts it."""

    lore: Text
    main_mission: Text
    subquests: Annotated[list[Text], Field(min_length=2, max_length=6)]  # the prompt asks for 3-5
    field_notes: Annotated[list[DetailNote], Field(min_length=2, max_length=12)]  # as many as useful
    # v5 (DECISIONS #120): one BeReal photo idea per subquest, same order. Default [] only so v4 replies and test fakes still
    # validate; strict_schema drops the default, so the provider must send it. Code checks the length (photo_prompts.py).
    photo_prompts: Annotated[list[Text], Field(max_length=6)] = []
    # v6 (DECISIONS #123): phrase cards for the steps where the traveller speaks; checked in details.clean_step_phrases
    step_phrases: Annotated[list[RawStepPhrase], Field(max_length=12)] = []


class ExtractedBubble(BaseModel):
    merge_id: str | None  # id of an existing bubble the text re-states
    new_tag: str | None  # a new short tag (2-4 words)
    avoid: bool  # true when the text says the traveller wants to AVOID this


class BubbleExtract(BaseModel):
    bubbles: Annotated[list[ExtractedBubble], Field(max_length=8)]  # the prompt asks for at most 5


class DeclinePart(BaseModel):
    kind: Literal["SITUATIONAL", "TASTE_DISLIKE"]
    constraint: Literal["raining", "tired", "too_far", "budget_only", "soft"] | None
    avoid_theme: str | None
    text: str


class DeclineReason(BaseModel):
    parts: Annotated[list[DeclinePart], Field(min_length=1, max_length=4)]


class FieldNoteAnswer(BaseModel):
    category: NoteType
    title: Text
    answer: Text
    extracted_bubble: str | None


class ArchetypeOut(BaseModel):
    title: Text  # <= 4 words
    bio: Text  # 2 sentences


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


class ResearchQuery(BaseModel):
    interest: Text
    queries: Annotated[list[str], Field(min_length=1, max_length=3)]  # Wikipedia search queries


class ResearchQueries(BaseModel):
    """Phase 2, DECISIONS #85: turn each interest into good encyclopedia searches (language work; code does the lookups)."""

    items: Annotated[list[ResearchQuery], Field(max_length=10)]


class WebFact(BaseModel):
    text: Text  # one specific fact, in the source's words as far as possible
    url: Text  # the page it comes from (code keeps it only if the web search really returned that page)


class WebFacts(BaseModel):
    """Phase 2 G2, DECISIONS #87: specific facts about an interest in a city, from a live web search."""

    facts: Annotated[list[WebFact], Field(max_length=5)]


class EventItem(BaseModel):
    name: Text
    venue: str  # a place name a map search can find; "" when the page does not say
    start_date: str | None  # YYYY-MM-DD as the page says it; null when it does not say
    end_date: str | None  # YYYY-MM-DD; null for a one-day event
    time_text: str  # opening / start times exactly as the page states them, or ""
    url: Text
    category: str  # e.g. music, exhibition, festival, market, film, sport


class EventsToday(BaseModel):
    """Phase 2 G2, DECISIONS #87: events from a live web search. Code keeps only today's, with a real page."""

    events: Annotated[list[EventItem], Field(max_length=12)]


# ---- shared output of every LLM-based learner (fewshot now; cot / fusion later; DECISIONS #91) -------------------
# The same model is the API's response_format AND is printed into the prompt as {output_schema}
# (learners/llm_ranking.output_schema_text), so the instructions and the check can never disagree.
# Extend it by subclassing (e.g. a CoT ranker adds reasoning fields); keep `scores` as it is.
class CandidateScore(BaseModel):
    id: Text = Field(description="the candidate's id exactly as given in the prompt (q1, q2, ...)")
    score: int = Field(description="integer from 0 to 100: how likely the traveller is to accept this quest; "
                                   "50 = no evidence either way")


class RankerScores(BaseModel):
    """Scores for the candidate quests: exactly one entry per candidate id."""

    scores: list[CandidateScore] = Field(description="one entry per candidate, each id exactly once")


# ---- chain-of-thought ranker (learner `chain_of_thoughts`; DECISIONS #92-#94) ----------------------------------------------------
# NOT a subclass of RankerScores: an inherited `scores` field would come FIRST and make the model score before it
# reasons. It reuses CandidateScore under the same name `scores`, so the shared parse_scores works unchanged.
class CardReason(BaseModel):
    id: Text = Field(description="the candidate's id exactly as given in the prompt (q1, q2, ...)")
    reason: Annotated[str, Field(min_length=1, max_length=200)] = Field(
        description="one short sentence (at most 15 words) the traveller reads on the card: why this quest fits them "
                    "or not; speaks to the traveller as 'you'; no ids, no scores")


class CoTRank(BaseModel):
    """Reason first, then score: the fields are written in this order."""

    evidence: Annotated[list[str], Field(max_length=8)] = Field(
        description="up to 5 short observations about this traveller's taste, each pointing to a mission "
                    "(e.g. mission2) or an interest by name; only what the data shows")
    traveller_model: Annotated[str, Field(max_length=400)] = Field(
        description="at most 40 words: what this traveller enjoys and avoids")
    scores: list[CandidateScore] = Field(description="one entry per candidate, each id exactly once, consistent with "
                                                     "the evidence")
    card_reasons: list[CardReason] = Field(description="one entry per candidate, each id exactly once")


# ---- Method Actor (evaluation only, eval/trials/actor.py, Milestone 4 test L6; DECISIONS #137) ----------------------------
# An LLM role-plays a written traveller and answers each card like the app's buttons. Never used by the app itself.
class ActorCardAnswer(BaseModel):
    id: Text = Field(description="the card's id exactly as given (c1, c2, ...)")
    thought: Annotated[str, Field(min_length=1, max_length=240)] = Field(
        description="one short first-person sentence: your honest reaction to this card, written BEFORE you decide")
    decision: Literal["accept", "not_interested", "tired", "raining", "too_far", "too_expensive", "skip"] = Field(
        description="accept = you would go; not_interested = not your taste; tired / raining / too_far / too_expensive = "
                    "a reason about today, not your taste; skip = you would not react to this card at all")
    fit: int = Field(ge=1, le=5, description="1-5: how well this card fits who you are, whatever you decided today")


class ActorAnswers(BaseModel):
    """One answer per card, each id exactly once."""

    answers: list[ActorCardAnswer] = Field(description="one entry per card, each id exactly once")


# ---- Milestone 4 harness tests (eval only, DECISIONS #144) ---------------------------------------------------------
class DirectQuest(BaseModel):
    """One activity from the direct-prompting baseline: what a plain chat prompt gives, no app tags."""

    title: Text
    place: Text  # the real place's name
    neighborhood: str
    description: Text


class DirectQuests(BaseModel):
    quests: Annotated[list[DirectQuest], Field(max_length=12)]


class JudgedCard(BaseModel):
    """An independent judge's reading of one card (eval only): labels the app's code rules depend on."""

    id: Text = Field(description="the card id exactly as given (c1, c2, ...)")
    indoor: bool = Field(description="true if the activity is mostly indoors or under a roof, so it works in rain")
    social: Literal[1, 2, 3] = Field(description="the Social Battery level the activity needs, on the scale given in "
                                                 "the labels (1 = alone and quiet ... 3 = talking to strangers / a group)")
    cost: Literal["free", "budget", "mid", "high"] = Field(description="free; budget = under about 10 USD; mid = 10-40 "
                                                                       "USD; high = over 40 USD")
    interest: str = Field(description="the ONE listed interest this card really serves, spelled exactly as listed, "
                                      "or 'none' if the link is missing or only nominal")


class HarnessJudge(BaseModel):
    cards: list[JudgedCard] = Field(description="one entry per card, each id exactly once")


class GroundedCard(BaseModel):
    """Eval only (M4, DECISIONS #145): is the card's factual claim backed by the research sources the writer was given?"""

    id: Text = Field(description="the card id exactly as given (c1, c2, ...)")
    claim: Text = Field(description="the card's most specific factual claim about the place, in at most 15 words; "
                                    "empty if the card states no fact (only an invitation or a feeling)")
    fact: Literal["none", "supported", "unsupported", "contradicted", "wrong"] = Field(
        description="none = no factual claim; supported = a source states it; unsupported = no source states it and you "
                    "cannot tell; contradicted = a source says otherwise; wrong = no source covers it but you know it is false")


class GroundingJudge(BaseModel):
    cards: list[GroundedCard] = Field(description="one entry per card, each id exactly once")
