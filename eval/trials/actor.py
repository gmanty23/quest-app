"""L6 Method Actor (LEARNER_TRIALS §3.6): an LLM role-plays a written traveller and answers from the cards' TEXT.

Units: (learner, actor, seed), `boards` boards each, on the experimental catalogue. One `method_actor` call per board
answers all 5 learner cards (shuffled, relabelled c1..c5, the learner's name never sent). Decisions map to the app's
answer kinds; y comes from `app/signals.feedback_signal` as in the app. Primary metric: exploit accept rate in boards
4-10; secondary: the actor's 1-5 fit rating and the share of situational vs taste declines.
Without --real the actor is the offline mock (hidden mock taste in actors/index.json): a pipeline check only.
"""
from __future__ import annotations

import json

import numpy as np

from eval import ASSETS, budget

from ..sim.catalogue import Catalogue
from ..sim.traveller import Traveller

ACTOR_DIR = ASSETS / "actors"
COST_PER_BOARD_ACTOR = 0.002  # LEARNER_TRIALS §7 estimate; the learner's own ranking cost comes on top
TODAY = ("A normal day: dry weather, you have the afternoon free.", "It is drizzling a little today.",
         "You walked a lot yesterday and feel a bit tired.", "A sunny, warm day.")


def load_actors() -> list[dict]:
    idx = json.loads((ACTOR_DIR / "index.json").read_text(encoding="utf-8"))["actors"]
    for a in idx:
        a["backstory"] = (ACTOR_DIR / a["file"]).read_text(encoding="utf-8").strip()
    return idx


def check_actors(cat: Catalogue) -> list[str]:
    problems = []
    try:
        actors = load_actors()
    except FileNotFoundError as e:
        return [f"actors: {e}"]
    if len(actors) < 12:
        problems.append(f"actors: {len(actors)} backstories (12 planned)")
    for a in actors:
        for t in a["typed"] + a["suggested"] + list(a["mock_taste"]):
            if t not in cat.interests:
                problems.append(f"actor {a['id']}: unknown interest {t}")
        if not a["typed"]:
            problems.append(f"actor {a['id']}: no typed interests")
        if len(a["backstory"]) < 300:
            problems.append(f"actor {a['id']}: backstory too short")
        if any(t in a["backstory"] for t in cat.interests):
            problems.append(f"actor {a['id']}: an interest id leaks into the backstory")
    return problems


def as_traveller(a: dict) -> Traveller:
    """The actor as a Traveller for the runner: typed/suggested bubbles; θ = mock taste (analysis only)."""
    return Traveller(id=a["id"], stratum="actor", theta=dict(a["mock_taste"]), typed=list(a["typed"]),
                     suggested=[x for x in a["suggested"] if x not in a["typed"]], secret=[], b=-0.5, s=0.0, m=0.0)


def card_line(card, alias: str, names: dict[str, str]) -> str:
    c = card.candidate
    interests = ", ".join(names.get(b, b) for b in c.bubble_ids)
    setting = f"{'indoor' if c.indoor else 'outdoor'}, social {c.social_level}/3, cost {c.cost_tier}"
    return f'{alias} | "{c.title}" | {c.place_query} | {interests} | {setting} | {c.hook}'


def make_answerer(a: dict, cat: Catalogue, seed: int, log: list):
    """board_answers(cards, rnd) for the runner: one method_actor call per board."""
    from app.llm import LLMService
    from learners.llm_ranking import output_schema_text

    from app.llm_schemas import ActorAnswers

    names = {k: v["name"] for k, v in cat.interests.items()}
    schema = output_schema_text(ActorAnswers)

    def answer_board(cards, rnd: int):
        rng = np.random.default_rng([seed, rnd, 4242])
        order = [int(i) for i in rng.permutation(len(cards))]
        alias = {f"c{k + 1}": i for k, i in enumerate(order)}
        variables = {"city": cat.city.title(), "backstory": a["backstory"], "board": str(rnd),
                     "today": TODAY[int(rng.integers(len(TODAY)))],
                     "cards": "\n".join(card_line(cards[i], al, names) for al, i in alias.items()),
                     "output_schema": schema}
        ctx = {"cards": [{"id": al, "bubble_ids": list(cards[i].candidate.bubble_ids)} for al, i in alias.items()],
               "mock_taste": a["mock_taste"]}
        # TODO(prompt-review): DRAFT template prompts/method_actor.v1.txt
        res = LLMService().call("method_actor", variables, ctx)
        out: list = [None] * len(cards)
        for ans in getattr(res.output, "answers", []):
            i = alias.get(ans.id.strip())
            if i is None:
                continue
            reason = None if ans.decision in ("accept", "skip") else ans.decision
            kind = "accept" if ans.decision == "accept" else ("skip" if ans.decision == "skip" else "decline")
            out[i] = (kind, reason, ans.fit)
            log.append({"r": rnd, "card": cards[i].candidate.quest_id, "role": cards[i].role, "decision": ans.decision,
                        "fit": ans.fit, "thought": ans.thought})
        return out

    return answer_board


def run(run, learners: list[str], real: bool, cap: float, city: str = "taipei", boards: int = 10, seeds: int = 2,
        workers: int = 6) -> None:
    from eval import llm_cache, store
    from eval.run import COST_PER_BOARD, SAFETY
    from eval.runner import Condition, run_episode
    from eval.sim import catalogue

    cat = catalogue.load(city)
    actors = load_actors()
    run.init({"profile": "actor", "conditions": ["actor"], "seeds": list(range(seeds)), "real": real, "city": city,
              "learners": learners, "boards": boards, "commit": store.git_commit(), "cap": cap,
              "catalogue_hash": store.asset_hash(f"catalogue_{city}.json"),
              "population_hash": store.asset_hash("actors/index.json")})
    llm_cache.install()
    done = run.done_keys()
    units = [(lr, a, s) for a in actors for s in range(seeds) for lr in learners]
    todo = [u for u in units if store.unit_key("actor", u[0], u[1]["id"], u[2]) not in done]
    per_ep = boards * (COST_PER_BOARD_ACTOR + max([COST_PER_BOARD.get(lr, 0.0) for lr in learners] or [0.0]))
    print(f"L6 Method Actor: {len(units) - len(todo)}/{len(units)} episodes done, {len(todo)} to go; "
          + (f"≈ ${len(todo) * per_ep:.2f} real (spent ${run.spend():.2f}, cap ${cap:.2f})" if real else "mock: $0"))
    cond = Condition("actor", rounds=boards, s=0.0, m=0.0)
    n = 0
    gate = budget.Gate(cap)

    def play(learner, a, seed):
        log: list = []
        before = llm_cache.meter.usd
        rec = run_episode(cat, learner, as_traveller(a), seed, cond, cost_meter=llm_cache.meter,
                          board_answers=make_answerer(a, cat, seed, log))
        rec.update(mock=not real, actor_log=log)
        return rec, llm_cache.meter.usd - before

    from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

    it = iter(todo)
    pending: dict = {}
    stop = None
    ex = ThreadPoolExecutor(workers)

    def submit() -> bool:
        nonlocal stop
        u = next(it, None)
        if u is None:
            return False
        est = per_ep * SAFETY if real else 0.0
        if real and not gate.reserve(est):
            stop = f"the trials cap: {gate.status()}"
            return False
        pending[ex.submit(play, *u)] = (u, est)
        return True

    def collect(f) -> None:
        nonlocal n, stop
        (learner, a, seed), est = pending.pop(f)
        try:
            rec, cost = f.result()
        finally:
            gate.release(est)
        run.add_spend(cost)
        run.append(rec)
        n += 1
        print(f"  {n}/{len(todo)} {learner} × {a['id']} seed {seed} (${cost:.4f})", flush=True)
        if real and stop is None:
            stop = budget.failing(llm_cache.meter)

    try:
        for _ in range(workers):
            if not submit():
                break
        while pending:
            finished, _ = wait(list(pending), return_when=FIRST_COMPLETED)
            for f in finished:
                collect(f)
                if stop is None:
                    submit()
        ex.shutdown(wait=True)
        if stop:
            print(f"STOP: {stop}; finished episodes are kept, the same command resumes")
            run.log(f"stopped: {stop}")
    except KeyboardInterrupt:
        ex.shutdown(wait=False, cancel_futures=True)
        print(f"\nStopped after {n} episodes; run the same command to resume (calls in flight are cached).")
    finally:
        run.close()
