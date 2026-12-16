"""Doubly Robust Offline Policy Evaluation (OPE) for ContextualBandit vs random/fixed logging."""

from __future__ import annotations

import json
import random
from pathlib import Path

from app.training.exercises import Exercise, candidates
from app.training.recommend import ContextualBandit, doubly_robust_ope

RESULTS = Path(__file__).parent / "results"


def _features(ex: Exercise, user_level: int) -> tuple[float, ...]:
    return (
        1.0,
        1.0 if ex.loaded else 0.0,
        1.0 if ex.level <= user_level else 0.0,
        1.0 if ex.equipment == "dumbbells" else 0.0,
        0.5,
    )


def run(seed: int = 95_000, n_events: int = 1_500) -> dict:
    rng = random.Random(seed)
    pools = [candidates(p, "gym", 3, set()) for p in ("squat", "h_push", "h_pull", "hinge")]
    bandit = ContextualBandit(dim=5, l2=1.0)
    logged: list[tuple[list[Exercise], int, Exercise, float, float]] = []

    for _ in range(n_events):
        opts = rng.choice(pools)
        lvl = rng.choice((1, 2, 3))
        chosen = rng.choice(opts)
        p_log = 1.0 / len(opts)
        # True reward prefers loaded, level-appropriate exercises
        p_good = 0.45 + (0.25 if chosen.loaded else 0.0) + (0.15 if chosen.level <= lvl else -0.1)
        reward = 1.0 if rng.random() < p_good else 0.0
        bandit.update(_features(chosen, lvl), reward)
        logged.append((opts, lvl, chosen, p_log, reward))

    dr_bandit_events = []
    dr_fixed_events = []
    for opts, lvl, chosen, p_log, reward in logged:
        best_ex = max(opts, key=lambda e: bandit.predict_mean(_features(e, lvl)))
        q_hat_bandit = bandit.predict_mean(_features(best_ex, lvl))
        q_hat_fixed = bandit.predict_mean(_features(opts[0], lvl))
        p_tgt_bandit = 1.0 if chosen.key == best_ex.key else 0.0
        p_tgt_fixed = 1.0 if chosen.key == opts[0].key else 0.0
        dr_bandit_events.append((p_log, p_tgt_bandit, reward, q_hat_bandit))
        dr_fixed_events.append((p_log, p_tgt_fixed, reward, q_hat_fixed))

    res = {
        "seed": seed,
        "events": n_events,
        "dr_value_contextual_bandit": round(doubly_robust_ope(dr_bandit_events), 4),
        "dr_value_fixed": round(doubly_robust_ope(dr_fixed_events), 4),
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "contextual_ope.json").write_text(json.dumps(res, indent=2) + "\n")
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
