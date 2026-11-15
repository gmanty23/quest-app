"""S4 routes: GET /board, POST /feedback."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel

from .board import NO_INTERESTS_HINT, NoInterestsError, build_board
from .pregen import pregenerate, take_pregenerated
from .flows import record_feedback
from .llm import LLMConfigError
from .models import Card, MissionAcceptedEvent
from .routes_core import StateView, build_state_view
from .state import get_store
from .suggest import maybe_suggest

router = APIRouter()


class BoardView(BaseModel):
    board: list[Card]
    meta: dict
    generated: bool
    pregenerated: bool = False  # True when the board was prepared in the background (no wait)


def _view(generated: bool, pregenerated: bool = False) -> BoardView:
    st = get_store().state
    return BoardView(board=st.visible_board(), meta=st.board_meta, generated=generated, pregenerated=pregenerated)


@router.get("/board", response_model=BoardView)
def get_board(refresh: bool = False, learner: str | None = None) -> BoardView:
    """Current board; generates the first board automatically. refresh=true generates a new one.
    `learner` overrides the trip's learner for this board only."""
    store = get_store()
    with store.lock:
        if not refresh and store.state.board_counter > 0:
            return _view(False)
        try:
            if refresh and take_pregenerated(store, learner) is not None:
                return _view(True, True)  # prepared in the background after your last answer: no wait
            build_board(store, learner)
        except NoInterestsError:
            return BoardView(board=[], meta={"note": NO_INTERESTS_HINT}, generated=False)  # no LLM call was made
        except LLMConfigError as e:
            raise HTTPException(503, str(e)) from None
        except KeyError as e:
            raise HTTPException(422, str(e.args[0])) from None
    return _view(True)


class FeedbackRequest(BaseModel):
    quest_id: str
    kind: Literal["accept", "decline"]
    reason: Literal["not_interested", "too_far", "too_expensive", "raining", "tired", "battery", "custom"] | None = None
    custom_text: str | None = None


@router.post("/feedback", response_model=StateView)
def post_feedback(req: FeedbackRequest, bg: BackgroundTasks) -> StateView:
    store = get_store()
    with store.lock:
        if req.quest_id not in store.state.candidates:
            raise HTTPException(404, "unknown quest")
        if req.quest_id not in {c.candidate.quest_id for c in store.state.visible_board()}:
            raise HTTPException(409, "quest is not on the current board")
        if req.kind == "decline" and req.reason is None and not req.custom_text:
            raise HTTPException(422, "decline needs a reason (or custom_text)")
        reason = req.reason or ("custom" if req.custom_text else None)
        try:
            record_feedback(store, req.quest_id, req.kind, reason=reason, custom_text=req.custom_text)
        except LLMConfigError as e:
            raise HTTPException(503, str(e)) from None
        if req.kind == "accept":
            store.emit(MissionAcceptedEvent(quest_id=req.quest_id))  # not undoable: the mission stays (spec §10)
    bg.add_task(maybe_suggest, store)
    bg.add_task(pregenerate, store)  # after the suggester: a new suggested bubble changes the board's inputs
    return build_state_view()
