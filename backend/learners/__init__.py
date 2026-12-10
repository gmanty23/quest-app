"""Learner plug-ins. Adding a learner = one file + one line in LEARNERS (docs/HOW_TO_ADD_A_LEARNER.md)."""
from .active_learning import ALEntropy, ALNone, ALRandom, ALThompson
from .bandit_pairs import BanditPairs
from .bandit_ucb import BanditUCB
from .baselines import RandomBoard, StaticPrior
from .base import Feedback, History, Learner
from .cot import CoT
from .direct import DirectLLM, DirectLLMFlash
from .fewshot import FewShot
from .fusion import Fusion
from .passthrough import Passthrough

LEARNERS: dict[str, type] = {"passthrough": Passthrough, "bandit": BanditUCB, "fewshot": FewShot, "chain_of_thoughts": CoT,
                             # T4 active-learning probe strategies: the bandit with another probe rule (DECISIONS #106)
                             "al_none": ALNone, "al_random": ALRandom, "al_entropy": ALEntropy, "al_thompson": ALThompson,
                             # T2 / T3 control baselines: same board shape, no learning (DECISIONS #114)
                             "random": RandomBoard, "static": StaticPrior,
                             # F1 pair features: the bandit + a liking per pair of interests (DECISIONS #139)
                             "bandit_pairs": BanditPairs,
                             # T7 fusion: the bandit's fit blended with the few-shot AI ranker (DECISIONS #140)
                             "fusion": Fusion,
                             # M4 trials: the direct-prompting ("ChatGPT-style") baseline, whole history (DECISIONS #143)
                             "llm_direct": DirectLLM, "llm_direct_flash": DirectLLMFlash}


def make_learner(name: str) -> Learner:
    try:
        return LEARNERS[name]()
    except KeyError:
        raise KeyError(f"unknown learner '{name}' (available: {sorted(LEARNERS)})") from None


__all__ = ["LEARNERS", "make_learner", "Feedback", "History", "Learner", "Passthrough", "BanditUCB", "FewShot", "CoT",
           "ALNone", "ALRandom", "ALEntropy", "ALThompson", "RandomBoard", "StaticPrior", "BanditPairs", "Fusion",
           "DirectLLM", "DirectLLMFlash"]
