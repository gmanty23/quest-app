"""S4 routes: GET /board, POST /feedback."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel

from .board import NO_INTERESTS_HINT, NoInterestsError, build_board
from .logs import get_logger
from .pregen import pregenerate, take_pregenerated
from .details import details_in_background
from .flows import pre_classify, record_feedback, resolve_wildcard
from .llm import LLMConfigError
from .models import Card, MissionAcceptedEvent
from .routes_core import StateView, build_state_view, llm_http_error
from .state import get_store
from .suggest import maybe_suggest

router = APIRouter()


class BoardView(BaseModel):
    board: list[Card]  # as StateView.board: unanswered + accepted cards (DECISIONS #98)
    board_accepted: list[str] = []
    meta: dict
    generated: bool
    pregenerated: bool = False  # True when the board was prepared in the background (no wait)


def _view(generated: bool, pregenerated: bool = False) -> BoardView:
    st = get_store().state
    return BoardView(board=st.shown_board(), board_accepted=st.accepted_on_board(), meta=st.board_meta, generated=generated,
                     pregenerated=pregenerated)


@router.get("/board", response_model=BoardView)
def get_board(refresh: bool = False, learner: str | None = None) -> BoardView:
    """Current board; generates the first board automatically. refresh=true generates a new one.
    `learner` overrides the trip's learner for this board only.

    Generation runs under `store.board_lock` (one board at a time) but NOT under `store.lock`, so the app stays
    responsive while the LLM writes (Phase 2 P2)."""
    store = get_store()
    with store.lock:
        if not refresh and store.state.board_counter > 0:
            return _view(False)
    with store.board_lock:
        with store.lock:  # another request may have made the first board while we waited
            if not refresh and store.state.board_counter > 0:
                return _view(False)
        log = get_logger()
        with store.lock:
            name = learner or store.state.trip.learner
        log.info("Refresh pressed (learner '%s')" if refresh else "first board (learner '%s')", name)
        try:
            if refresh and take_pregenerated(store, learner) is not None:
                log.info("  -> showing the board prepared in the background after your last answer (no wait)")
                return _view(True, True)  # prepared in the background after your last answer: no wait
            if refresh:
                log.info("  -> no up-to-date background board: building a new one now")
            build_board(store, learner)
        except NoInterestsError:
            return BoardView(board=[], meta={"note": NO_INTERESTS_HINT}, generated=False)  # no LLM call was made
        except LLMConfigError as e:
            raise llm_http_error(e) from None
        except KeyError as e:
            raise HTTPException(422, str(e.args[0])) from None
    with store.lock:
        return _view(True)


class FeedbackRequest(BaseModel):
    quest_id: str
    kind: Literal["accept", "decline"]
    reason: Literal["not_interested", "too_far", "too_expensive", "raining", "tired", "battery", "custom"] | None = None
    custom_text: str | None = None


@router.post("/feedback", response_model=StateView)
def post_feedback(req: FeedbackRequest, bg: BackgroundTasks) -> StateView:
    store = get_store()

    def check() -> None:
        if req.quest_id not in store.state.candidates:
            raise HTTPException(404, "unknown quest")
        if req.quest_id not in {c.candidate.quest_id for c in store.state.visible_board()}:
            raise HTTPException(409, "quest is not on the current board")

    if req.kind == "decline" and req.reason is None and not req.custom_text:
        raise HTTPException(422, "decline needs a reason (or custom_text)")
    reason = req.reason or ("custom" if req.custom_text else None)
    with store.lock:
        check()
    try:  # a free-text reason is classified, and a wildcard's new interest judged, by the LLM BEFORE taking the lock
        cls = pre_classify(store, req.quest_id, req.kind, reason, req.custom_text)
        wild = resolve_wildcard(store, req.quest_id, req.kind, reason, req.custom_text, cls)
    except LLMConfigError as e:
        raise llm_http_error(e) from None
    with store.lock:
        check()  # the board may have changed while the LLM was thinking
        record_feedback(store, req.quest_id, req.kind, reason=reason, custom_text=req.custom_text, classification=cls,
                        wildcard=wild)
        if req.kind == "accept":
            store.emit(MissionAcceptedEvent(quest_id=req.quest_id))  # not undoable: the mission stays (spec §10)
    if req.kind == "accept":  # write the full mission now, so it is ready when the traveller opens it (Phase 2 P4)
        bg.add_task(details_in_background, store, req.quest_id)
    bg.add_task(maybe_suggest, store)
    bg.add_task(pregenerate, store)  # after the suggester: a new suggested bubble changes the board's inputs
    return build_state_view()
