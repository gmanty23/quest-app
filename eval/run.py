"""Learner trials CLI (docs/LEARNER_TRIALS.md, DECISIONS #135-#137). Stop with Ctrl-C at any time; the same command resumes.

    python eval/run.py plan   [--profile smoke|full] [--learners ...] [--conditions ...]     units, time and cost estimate
    python eval/run.py run    [--profile ...] [--name RUN] [--workers N] [--real --cap 20]   run / resume the simulations
    python eval/run.py status RUN                                                            progress, spend, ETA
    python eval/run.py report RUN [--weights eval/weights.json]                              metrics, verdict, figures, dashboard
    python eval/run.py stability [--name RUN] [--real --cap 20]                              L9 (20 frozen boards × 3)
    python eval/run.py actor  --learners a b c [--name RUN] [--real --cap 20]                L6 Method Actor
    python eval/run.py measure --real                                                        cost of 10 real boards per AI learner

Without --real every LLM call is the offline mock (LLM_MOCK=1): free, and the AI learners' results are pipeline checks
only (marked "mock", never ranked). With --real, the AI learners make real calls: cached on disk (a re-run costs $0),
stopped before --cap would be crossed. The cap is for ALL real trial runs together (eval/budget.py): every real run logs
to eval/results/llm_usage_trials.jsonl and runs with LLM_BUDGET_USD = the cap, so data/llm_usage.jsonl is not used.
"""
from __future__ import annotations

import argparse
import os
import signal
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# per board, measured on Gemini 3.8 Flash (LEARNER_TRIALS §7); `measure` refreshes them
COST_PER_BOARD = {"fewshot": 0.00207, "chain_of_thoughts": 0.00398, "fusion": 0.00185,  # measured 9 Dec 2026
                  "llm_direct": 0.016, "llm_direct_flash": 0.005}  # 10 Dec: measured over 10 rounds × 1.6 (the history grows)
SAFETY = 1.25  # estimate margin for the cap check
SECONDS_PER_ROUND = {"fewshot": 3.0, "chain_of_thoughts": 6.3, "fusion": 2.6, "llm_direct": 8.0,
                     "llm_direct_flash": 3.5}  # real-call latency, for the ETA
FREE_SECONDS_PER_ROUND = 0.0007


def setup_env(real: bool, run_dir: Path | None, cap: float = 20.0) -> None:
    """Must run before anything imports app.config."""
    if real:
        from eval.budget import TRIALS_USAGE

        TRIALS_USAGE.parent.mkdir(parents=True, exist_ok=True)
        os.environ["LLM_MOCK"] = "0"
        os.environ["LLM_USAGE_PATH"] = str(TRIALS_USAGE)  # the trials' own spend, checked against the trials cap
        os.environ["LLM_BUDGET_USD"] = str(cap)
    else:
        os.environ["LLM_MOCK"] = "1"
        if run_dir is not None:
            run_dir.mkdir(parents=True, exist_ok=True)
            os.environ["LLM_USAGE_PATH"] = str(run_dir / "llm_usage_mock.jsonl")
    os.environ["GEO_MOCK"] = "1"  # the simulations never geocode
    os.environ.setdefault("PREGEN", "0")
    import logging

    logging.getLogger("quest").setLevel(logging.WARNING)


# ---- worker side ---------------------------------------------------------------------------------------------
_W: dict = {}


def _init_worker(city: str, real: bool, run_dir: str) -> None:
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # the main process handles Ctrl-C
    setup_env(real, Path(run_dir))
    from eval.sim import catalogue, population

    _W["cat"] = catalogue.load(city)
    _W["trav"] = {t.id: t for name in ("test", "tune") for t in population.load(name, city)}


def _play_paid(cat, trav, unit, real: bool) -> tuple[dict, float]:
    """One AI-learner episode in a worker thread; returns (record, this thread's fresh spend)."""
    from eval import llm_cache
    from eval.runner import run_episode
    from eval.trials import CONDITIONS

    cond, learner, tid, seed = unit
    before = llm_cache.meter.usd
    rec = run_episode(cat, learner, trav[tid], seed, CONDITIONS[cond], cost_meter=llm_cache.meter, trace=True)
    rec["mock"] = not real
    return rec, llm_cache.meter.usd - before


def _play(unit: tuple[str, str, str, int]) -> dict:
    from eval.runner import run_episode
    from eval.trials import CONDITIONS

    cond, learner, tid, seed = unit
    return run_episode(_W["cat"], learner, _W["trav"][tid], seed, CONDITIONS[cond])


# ---- helpers ---------------------------------------------------------------------------------------------------
def strata(travellers) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for t in travellers:
        out.setdefault(t.stratum, []).append(t.id)
    return out


def all_units(args):
    from eval.sim import population
    from eval.trials import ALL_LEARNERS, PROFILES, units

    prof = PROFILES[args.profile]
    from dataclasses import replace

    if getattr(args, "ai_seeds", None):
        prof = replace(prof, ai_seeds=list(args.ai_seeds))
    if getattr(args, "ai_mc", None):
        prof = replace(prof, ai_mc=int(args.ai_mc))
    learners = args.learners or ALL_LEARNERS
    test, tune = population.load("test", args.city), population.load("tune", args.city)
    return prof, units(prof, strata(test), strata(tune), learners, args.conditions)


def rounds_of(cond: str) -> int:
    from eval.trials import CONDITIONS

    return CONDITIONS[cond].rounds


def estimate(us, real: bool) -> tuple[float, float]:
    from eval.trials import AI_LEARNERS

    cost = secs = 0.0
    for cond, learner, _, _ in us:
        r = rounds_of(cond) + 1  # + the Mirror call
        if learner in AI_LEARNERS and real:
            cost += r * COST_PER_BOARD[learner]
            secs += r * SECONDS_PER_ROUND[learner]
        else:
            secs += r * FREE_SECONDS_PER_ROUND * (3 if learner in AI_LEARNERS else 1)
    return cost, secs


def fmt_s(s: float) -> str:
    return f"{s / 3600:.1f} h" if s > 5400 else f"{s / 60:.0f} min" if s > 90 else f"{s:.0f} s"


def table(us) -> str:
    from collections import Counter

    c = Counter((u[0], u[1]) for u in us)
    conds = list(dict.fromkeys(u[0] for u in us))
    learners = list(dict.fromkeys(u[1] for u in us))
    w = max(len(x) for x in conds + ["condition"])
    lines = ["condition".ljust(w) + " " + " ".join(f"{x[:9]:>9}" for x in learners)]
    for cd in conds:
        lines.append(cd.ljust(w) + " " + " ".join(f"{c.get((cd, x), 0):>9}" for x in learners))
    return "\n".join(lines)


def run_config(args, prof) -> dict:
    from eval import store

    return {"profile": prof.name, "conditions": args.conditions or prof.conditions, "seeds": prof.seeds,
            "ai_seeds": prof.ai_seeds, "ai_mc": prof.ai_mc, "real": bool(args.real), "city": args.city, "commit": store.git_commit(),
            "catalogue_hash": store.asset_hash(f"catalogue_{args.city}.json"),
            "population_hash": store.asset_hash(f"population_test_{args.city}.json") + "/" +
            store.asset_hash(f"population_tune_{args.city}.json"),
            "started": time.strftime("%Y-%m-%d %H:%M:%S"), "cap": args.cap}


# ---- commands ----------------------------------------------------------------------------------------------------
def cmd_plan(args) -> None:
    setup_env(args.real, None)
    prof, us = all_units(args)
    cost, secs = estimate(us, args.real)
    print(table(us))
    print(f"\n{len(us)} episodes · ≈ {fmt_s(secs / max(1, args.workers if not args.real else 1))} "
          f"with {args.workers} worker(s) · real cost ≈ ${cost:.2f}" + ("" if args.real else " (mock run: $0)"))


def cmd_run(args) -> None:
    from eval import RESULTS, store

    name = args.name or f"{args.profile}{'-real' if args.real else ''}"
    setup_env(args.real, RESULTS / name, args.cap)
    from eval import budget, llm_cache
    from eval.runner import run_episode
    from eval.sim import catalogue, population
    from eval.trials import AI_LEARNERS, CONDITIONS

    prof, us = all_units(args)
    run = store.Run(name)
    mode = run.init(run_config(args, prof), force=args.force)
    done = run.done_keys()
    todo = [u for u in us if store.unit_key(*u) not in done]
    free = [u for u in todo if u[1] not in AI_LEARNERS]
    paid = [u for u in todo if u[1] in AI_LEARNERS]
    cost, secs = estimate(todo, args.real)
    print(f"run '{name}' ({mode}): {len(us) - len(todo)}/{len(us)} episodes already done, {len(todo)} to go "
          f"({len(free)} free, {len(paid)} AI-learner); ≈ {fmt_s(secs / max(1, args.workers))}"
          + (f", real cost ≈ ${cost:.2f} (this run ${run.spend():.2f}; all trials ${budget.spent():.2f} of cap ${args.cap:.2f})"
             if args.real else ""))
    print("Ctrl-C stops safely; run the same command to resume.\n")
    t0, n = time.monotonic(), 0
    total = len(todo)

    def progress(rec: dict) -> None:
        nonlocal n
        n += 1
        if n % 50 == 0 or n == total:
            el = time.monotonic() - t0
            eta = el / n * (total - n)
            print(f"  {n}/{total} · {rec['condition']} · {rec['learner']} · elapsed {fmt_s(el)} · ETA {fmt_s(eta)}", flush=True)

    try:
        if free:
            if args.workers > 1:
                with ProcessPoolExecutor(args.workers, initializer=_init_worker,
                                         initargs=(args.city, args.real, str(run.dir))) as ex:
                    it = iter(free)
                    pending = set()
                    for u in it:  # keep a bounded number of tasks in flight
                        pending.add(ex.submit(_play, u))
                        if len(pending) >= args.workers * 4:
                            break
                    try:
                        while pending:
                            finished, pending = wait(pending, return_when=FIRST_COMPLETED)
                            for f in finished:
                                rec = f.result()
                                run.append(rec)
                                progress(rec)
                                nxt = next(it, None)
                                if nxt is not None:
                                    pending.add(ex.submit(_play, nxt))
                    except KeyboardInterrupt:
                        ex.shutdown(wait=False, cancel_futures=True)
                        raise
            else:
                cat = catalogue.load(args.city)
                trav = {t.id: t for nm in ("test", "tune") for t in population.load(nm, args.city)}
                for u in free:
                    rec = run_episode(cat, u[1], trav[u[2]], u[3], CONDITIONS[u[0]])
                    run.append(rec)
                    progress(rec)
        if paid:
            stop = _run_paid(args, run, paid, progress)
            if stop:
                print(f"\nSTOP: {stop}. Finished episodes are kept; fix / raise --cap and run the same command.")
                run.log(f"stopped: {stop}")
    except KeyboardInterrupt:
        run.close()
        run.log(f"interrupted after {n} new episodes")
        print(f"\nStopped. {n} new episodes saved. Resume with the same command.")
        return
    run.close()
    run.log(f"finished ({n} new episodes)")
    print(f"\nDone: {n} new episodes. Next: python eval/run.py report {name}")


def _run_paid(args, run, paid, progress) -> str | None:
    """AI-learner episodes in a thread pool (the calls are network-bound). Before an episode starts its estimated cost
    is reserved against the trials cap; the failure gate stops a run whose calls keep failing. Ctrl-C: no new episodes,
    the ones in flight finish and are saved (a second Ctrl-C abandons them; their calls are cached, so a resume is cheap)."""
    from concurrent.futures import ThreadPoolExecutor

    from eval import budget, llm_cache
    from eval.sim import catalogue, population

    llm_cache.install()
    cat = catalogue.load(args.city)
    trav = {t.id: t for t in population.load("test", args.city)}
    gate = budget.Gate(args.cap)
    it = iter(paid)
    pending: dict = {}
    stop: str | None = None

    def submit(ex) -> bool:
        nonlocal stop
        u = next(it, None)
        if u is None:
            return False
        est = (rounds_of(u[0]) + 1) * COST_PER_BOARD[u[1]] * SAFETY if args.real else 0.0
        if args.real and not gate.reserve(est):
            stop = f"the next episode (≈ ${est:.3f}) would cross the cap: {gate.status()}"
            return False
        pending[ex.submit(_play_paid, cat, trav, u, args.real)] = est
        return True

    def collect(f) -> None:
        nonlocal stop
        est = pending.pop(f)
        try:
            rec, delta = f.result()
        finally:
            gate.release(est)
        run.add_spend(delta)
        run.append(rec)
        progress(rec)
        if args.real and stop is None:
            stop = budget.failing(llm_cache.meter)

    ex = ThreadPoolExecutor(max(1, args.ai_workers))
    try:
        for _ in range(max(1, args.ai_workers)):
            if not submit(ex):
                break
        while pending:
            finished, _ = wait(list(pending), return_when=FIRST_COMPLETED)
            for f in finished:
                collect(f)
                if stop is None:
                    submit(ex)
    except KeyboardInterrupt:
        print(f"\nCtrl-C: finishing {len(pending)} episode(s) in flight (Ctrl-C again to abandon them) ...", flush=True)
        try:
            for f in list(pending):
                collect(f)
        except KeyboardInterrupt:
            pass
        ex.shutdown(wait=False, cancel_futures=True)
        raise
    ex.shutdown(wait=True)
    return stop


def cmd_status(args) -> None:
    from collections import Counter

    from eval import store

    run = store.Run(args.run)
    if not run.exists():
        raise SystemExit(f"no run named '{args.run}' in eval/results/")
    cfg = run.load_config()
    args.profile, args.city, args.real = cfg["profile"], cfg["city"], cfg["real"]
    args.conditions, args.learners = cfg["conditions"], None
    args.ai_seeds, args.ai_mc = cfg.get("ai_seeds"), cfg.get("ai_mc")
    setup_env(args.real, None)
    prof, us = all_units(args)
    done = run.done_keys()
    total, have = Counter(), Counter()
    for u in us:
        total[(u[0], u[1])] += 1
        have[(u[0], u[1])] += store.unit_key(*u) in done
    print(f"run '{args.run}' · profile {cfg['profile']} · {'REAL' if cfg['real'] else 'mock'} · commit {cfg['commit']}")
    conds = list(dict.fromkeys(u[0] for u in us))
    learners = list(dict.fromkeys(u[1] for u in us))
    w = max(len(c) for c in conds)
    print("condition".ljust(w) + " " + " ".join(f"{x[:9]:>9}" for x in learners))
    for c in conds:
        cells = []
        for x in learners:
            t = total.get((c, x), 0)
            cells.append(f"{'—':>9}" if not t else f"{have[(c, x)] * 100 // t:>8}%")
        print(c.ljust(w) + " " + " ".join(cells))
    n_done = sum(have.values())
    todo = [u for u in us if store.unit_key(*u) not in done]
    cost, secs = estimate(todo, cfg["real"])
    print(f"\n{n_done}/{len(us)} episodes done · spend ${run.spend():.2f}" + (f" of cap ${cfg.get('cap', 0):.2f}" if cfg["real"] else "")
          + f" · left ≈ {fmt_s(secs)} single-worker" + (f", ≈ ${cost:.2f}" if cfg["real"] else ""))
    log = run.dir / "events.log"
    if log.exists():
        print("last events:\n  " + "\n  ".join(log.read_text().strip().splitlines()[-3:]))


def cmd_report(args) -> None:
    from eval import store

    run = store.Run(args.run)
    if not run.exists():
        raise SystemExit(f"no run named '{args.run}'")
    setup_env(False, None)
    from eval.report import build

    out = build.build_report(run, weights_path=args.weights, figures=not args.no_figures, actor=args.actor,
                             stability=args.stability, merge=args.merge or [])
    print(out)


def cmd_stability(args) -> None:
    from eval import RESULTS, store

    name = args.name or f"stability{'-real' if args.real else ''}"
    setup_env(args.real, RESULTS / name, args.cap)
    from eval.trials import stability

    stability.run(store.Run(name), real=args.real, cap=args.cap, city=args.city)


def cmd_actor(args) -> None:
    from eval import RESULTS, store

    name = args.name or f"actor{'-real' if args.real else ''}"
    setup_env(args.real, RESULTS / name, args.cap)
    from eval.trials import actor

    actor.run(store.Run(name), learners=args.learners, real=args.real, cap=args.cap, city=args.city,
              boards=args.boards, seeds=args.seeds, workers=args.ai_workers)


def cmd_measure(args) -> None:
    if not args.real:
        raise SystemExit("measure makes real calls: add --real (≈ $0.05)")
    setup_env(True, None, args.cap)
    from eval import budget, llm_cache
    from eval.runner import run_episode
    from eval.sim import catalogue, population
    from eval.trials import AI_LEARNERS, CONDITIONS

    llm_cache.install()
    cat = catalogue.load(args.city)
    t = next(x for x in population.load("test", args.city) if x.stratum == "A")
    cond = CONDITIONS["clean"]
    cond = type(cond)("measure", rounds=10)
    for learner in (args.learners or AI_LEARNERS):
        before, t0 = llm_cache.meter.usd, time.monotonic()
        run_episode(cat, learner, t, 777, cond, cost_meter=llm_cache.meter)
        boards = 11
        print(f"{learner}: ${(llm_cache.meter.usd - before) / boards:.5f} per board, "
              f"{(time.monotonic() - t0) / boards:.1f} s per board ({boards} boards incl. the Mirror call)", flush=True)
    print(f"fresh calls {llm_cache.meter.calls}, failed {llm_cache.meter.fails}, cache hits {llm_cache.meter.hits}; "
          f"all trials spent ${budget.spent():.4f}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, run_args=True):
        p.add_argument("--city", default="taipei")
        p.add_argument("--real", action="store_true", help="real LLM calls for the AI learners (costs money)")
        p.add_argument("--cap", type=float, default=20.0, help="max real spend of ALL trial runs together, USD")
        if run_args:
            p.add_argument("--profile", default="full", choices=["smoke", "full"])
            p.add_argument("--learners", nargs="+")
            p.add_argument("--conditions", nargs="+")
            p.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
            p.add_argument("--ai-workers", type=int, default=6, help="parallel AI-learner episodes (threads)")
            p.add_argument("--ai-seeds", type=int, nargs="+", help="override the profile's seeds for the AI learners")
            p.add_argument("--ai-mc", type=int, help="the AI learners also play the first N Monte Carlo travellers per stratum")

    p = sub.add_parser("plan"); common(p); p.set_defaults(fn=cmd_plan)  # noqa: E702
    p = sub.add_parser("run"); common(p)  # noqa: E702
    p.add_argument("--name")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_run)
    p = sub.add_parser("status"); p.add_argument("run"); p.set_defaults(fn=cmd_status)  # noqa: E702
    p = sub.add_parser("report"); p.add_argument("run")  # noqa: E702
    p.add_argument("--weights")
    p.add_argument("--no-figures", action="store_true")
    p.add_argument("--actor", help="the L6 run to include (default: actor / actor-real)")
    p.add_argument("--stability", help="the L9 run to include (default: stability / stability-real)")
    p.add_argument("--merge", nargs="+", help="other runs whose episodes join this one (same key: this run's wins)")
    p.set_defaults(fn=cmd_report)
    p = sub.add_parser("stability"); common(p, run_args=False); p.add_argument("--name"); p.set_defaults(fn=cmd_stability)  # noqa: E702
    p = sub.add_parser("actor"); common(p, run_args=False)  # noqa: E702
    p.add_argument("--learners", nargs="+", required=True)
    p.add_argument("--name")
    p.add_argument("--boards", type=int, default=10)
    p.add_argument("--seeds", type=int, default=2)
    p.add_argument("--ai-workers", type=int, default=6)
    p.set_defaults(fn=cmd_actor)
    p = sub.add_parser("measure"); common(p, run_args=False); p.add_argument("--learners", nargs="+")  # noqa: E702
    p.set_defaults(fn=cmd_measure)
    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
