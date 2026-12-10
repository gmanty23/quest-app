"""What runs: the simulated conditions of the trials (L1-L5, L8) and the units of each profile.

    trial   conditions                                          travellers
    L1/L2/L5 clean (25 rounds)                                  archetypes + mc_typical
    L3      drift (30 rounds, switch at 12)                     D + mc_drift
    L4      noise_0.1 / 0.2 / 0.4, sparse (m .5), fussy (b -2)  archetypes + mc_typical
            conj                                                E + mc_conj
            storm (s .5, invariance check, not scored)          archetypes + mc_typical
    ablation storm_nosplit (as storm, but situational declines reach the learner as "not interested": the
            situational/taste split switched off; DECISIONS #143, not scored)  archetypes + mc_typical
    L8      adapt_<rigid|balanced|flexible>_<clean|drift>       the TUNE population (held out from the verdict)
The AI learners (fewshot, chain_of_thoughts, fusion) cost money per board, so they play a subset (LEARNER_TRIALS §7): the
archetypes × seeds 0-2 in clean, drift, noise_0.2 and storm (`--ai-mc N` adds the first N Monte Carlo travellers of
the condition's strata, for statistical power, DECISIONS #143). Their mock runs are pipeline checks, never ranked.
L6 (Method Actor) and L9 (stability) have their own units (eval/trials/actor.py, eval/trials/stability.py).
"""
from __future__ import annotations

from dataclasses import dataclass

from eval.runner import ORACLE, Condition

BANDIT_FAMILY = ["bandit", "al_none", "al_random", "al_entropy", "al_thompson", "bandit_pairs"]
CONTROLS = ["random", "static", "passthrough"]
AI_LEARNERS = ["fewshot", "chain_of_thoughts", "fusion", "llm_direct", "llm_direct_flash"]
AI_CORE = ["fewshot", "chain_of_thoughts", "fusion"]  # the AI learners of the main run: their shared trips = the AI subset

def _registry_extras() -> list[str]:
    """Learners added to the registry later (e.g. fusion, T7) take part automatically, played like the free learners.
    A new learner that calls an LLM must be added to AI_LEARNERS (and run.COST_PER_BOARD) to be costed and subset."""
    from learners import LEARNERS

    return [n for n in LEARNERS if n not in BANDIT_FAMILY + AI_LEARNERS + CONTROLS]


EXTRAS = _registry_extras()
ALL_LEARNERS = BANDIT_FAMILY + EXTRAS + AI_LEARNERS + CONTROLS + [ORACLE]
AI_BASELINES = ["llm_direct", "llm_direct_flash"]  # the direct-prompting baseline (#143): reported, never ranked
RANKED = BANDIT_FAMILY + EXTRAS + AI_CORE + ["random", "static"]  # passthrough is reported, not ranked; oracle = ceiling

STRESS = ["noise_0.1", "noise_0.2", "noise_0.4", "sparse", "fussy", "conj"]
CONDITIONS: dict[str, Condition] = {
    "clean": Condition("clean", rounds=25),
    "drift": Condition("drift", rounds=30),
    "noise_0.1": Condition("noise_0.1", eps=0.1),
    "noise_0.2": Condition("noise_0.2", eps=0.2),
    "noise_0.4": Condition("noise_0.4", eps=0.4),
    "sparse": Condition("sparse", m=0.5),
    "fussy": Condition("fussy", b=-2.0),
    "conj": Condition("conj"),
    "storm": Condition("storm", s=0.5),
    "storm_nosplit": Condition("storm_nosplit", s=0.5, split=False),  # ablation (DECISIONS #143)
}
for _a in ("rigid", "balanced", "flexible"):
    CONDITIONS[f"adapt_{_a}_clean"] = Condition(f"adapt_{_a}_clean", rounds=25, adaptability=_a)
    CONDITIONS[f"adapt_{_a}_drift"] = Condition(f"adapt_{_a}_drift", rounds=30, adaptability=_a)

TRIAL_CONDITIONS = {"L1": ["clean"], "L2": ["clean"], "L5": ["clean"], "L3": ["drift"], "L4": STRESS + ["storm"],
                    "L8": [c for c in CONDITIONS if c.startswith("adapt_")]}
AI_CONDITIONS = ["clean", "drift", "noise_0.2", "storm"]
ARCHETYPES = ["A", "B", "C", "D", "E"]


def travellers_for(cond: str, strata: dict[str, list[str]]) -> list[str]:
    """Traveller ids of a condition, from {stratum: [ids]} of the loaded population."""
    arch = [i for s in ARCHETYPES for i in strata.get(s, [])]
    if cond == "drift":
        return strata.get("D", []) + strata.get("mc_drift", [])
    if cond == "conj":
        return strata.get("E", []) + strata.get("mc_conj", [])
    if cond.startswith("adapt_"):
        return strata.get("mc_drift", []) if cond.endswith("_drift") else strata.get("mc_typical", [])
    return arch + strata.get("mc_typical", [])


def ai_extra(ids: list[str], strata: dict[str, list[str]], n: int) -> list[str]:
    """The first n Monte Carlo travellers of each stratum that are in `ids` (stable order), for the AI learners."""
    if n <= 0:
        return []
    keep = set(ids)
    return [i for st, v in strata.items() if st.startswith("mc_") for i in [x for x in v if x in keep][:n]]


@dataclass
class Profile:
    name: str
    seeds: list[int]
    ai_seeds: list[int]
    mc_limit: int | None  # Monte Carlo travellers per stratum (None = all)
    conditions: list[str]
    ai_mc: int = 0  # Monte Carlo travellers per stratum the AI learners also play (0 = archetypes only)


PROFILES = {
    "smoke": Profile("smoke", seeds=[0], ai_seeds=[0], mc_limit=8, conditions=list(CONDITIONS)),
    "full": Profile("full", seeds=[0, 1, 2, 3, 4], ai_seeds=[0, 1, 2], mc_limit=None, conditions=list(CONDITIONS)),
}


def units(profile: Profile, strata_test: dict[str, list[str]], strata_tune: dict[str, list[str]],
          learners: list[str], conditions: list[str] | None = None) -> list[tuple[str, str, str, int]]:
    """Every (condition, learner, traveller, seed) of the profile, in a stable order (cheap learners first)."""
    lim = profile.mc_limit

    def cap(strata: dict[str, list[str]]) -> dict[str, list[str]]:
        return {k: (v if lim is None or not k.startswith("mc_") else v[:lim]) for k, v in strata.items()}

    test, tune = cap(strata_test), cap(strata_tune)
    out = []
    for cond in conditions or profile.conditions:
        adapt = cond.startswith("adapt_")
        for learner in learners:
            if adapt and learner not in BANDIT_FAMILY:
                continue
            ai = learner in AI_LEARNERS
            if ai and cond not in AI_CONDITIONS:
                continue
            ids = travellers_for(cond, tune if adapt else test)
            seeds = profile.ai_seeds if ai else profile.seeds
            if ai:
                ids = [i for i in ids if i.split("_")[0] in ARCHETYPES] + ai_extra(ids, tune if adapt else test, profile.ai_mc)
            for tid in ids:
                for seed in seeds:
                    out.append((cond, learner, tid, seed))
    return out
