"""Offline evaluation of the Thompson-sampling exercise recommender against simple baselines.

    python -m eval.run_recommender_eval --set dev      # tuning / sanity check
    python -m eval.run_recommender_eval --set fresh    # once, after SHIP_RULE is fixed

Simulated users have hidden preferences per exercise (each exercise has a population-level
appeal plus a user-specific offset) and a dropout hazard that rises after sessions with
disliked exercises. Every number in the simulator is an assumption, not measured from
real users; the README records this explicitly.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from app.training.exercises import Exercise, candidates
from app.training.program import SPLITS, TEMPLATES
from app.training.recommend import choose, posterior

SEEDS = {"dev": 2_000, "fresh": 92_000}
USERS = 2_000
WEEKS = 12
DAYS_PER_WEEK = 3
BOOTSTRAP = 2_000
METHODS = ("thompson", "fixed", "random", "eps_greedy")
RESULTS = Path(__file__).parent / "results"

SHIP_RULE = """Ship Thompson sampling in program_view only if, on the fresh split:
  1. Mean sessions completed over 12 weeks beats the fixed ranking with a 95% bootstrap CI
     (resampling users) that excludes 0;
  2. Disliked-exercise repeat rate is no higher than the fixed ranking's;
  3. Mean cumulative regret is lower than both fixed and random."""


@dataclass
class SimUser:
    equipment: str
    level: int
    prefs: dict[str, float]  # exercise_key -> P(rating == 'good')
    base_keep: float
    dislike_penalty: float


def _exercise_pools() -> dict[tuple[str, int, str], list[Exercise]]:
    pools: dict[tuple[str, int, str], list[Exercise]] = {}
    for eq in ("none", "dumbbells", "gym"):
        for lvl in (1, 2, 3):
            for tpl in SPLITS[DAYS_PER_WEEK]:
                for pat in TEMPLATES[tpl]:
                    key = (eq, lvl, pat)
                    if key not in pools:
                        pools[key] = candidates(pat, eq, lvl, set())
    return pools


def _make_users(rng: random.Random, n: int) -> tuple[list[SimUser], dict[str, float]]:
    # Population appeal per exercise (hidden ground truth).
    pop_appeal: dict[str, float] = {}
    for eq in ("gym",):
        for pat in (
            "squat",
            "h_push",
            "h_pull",
            "hinge",
            "v_push",
            "v_pull",
            "single_leg",
            "core",
            "biceps",
            "triceps",
            "side_delt",
            "rear_delt",
            "calves",
        ):
            for ex in candidates(pat, eq, 3, set()):
                if ex.key not in pop_appeal:
                    pop_appeal[ex.key] = rng.uniform(0.35, 0.85)

    users: list[SimUser] = []
    for _ in range(n):
        eq = rng.choice(("none", "dumbbells", "gym"))
        lvl = rng.choice((1, 2, 3))
        prefs = {k: min(0.95, max(0.05, p + rng.gauss(0.0, 0.22))) for k, p in pop_appeal.items()}
        users.append(
            SimUser(
                equipment=eq,
                level=lvl,
                prefs=prefs,
                base_keep=rng.uniform(0.975, 0.995),
                dislike_penalty=rng.uniform(0.015, 0.035),
            )
        )
    return users, pop_appeal


@dataclass
class UserOutcome:
    sessions_done: int
    cum_regret: float
    disliked_repeats: int
    total_picks: int


def _simulate_user(
    u: SimUser,
    method: str,
    pools: dict[tuple[str, int, str], list[Exercise]],
    algo_rng: random.Random,
    env_rng: random.Random,
    pop_counts: dict[str, tuple[int, int]] | None,
) -> UserOutcome:
    # Per-(slot, exercise) counts for this user
    user_counts: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    disliked_ever: set[str] = set()
    sessions_done = 0
    cum_regret = 0.0
    disliked_repeats = 0
    total_picks = 0
    start = date(2026, 1, 5)  # Monday

    active = True
    for week in range(WEEKS):
        if not active:
            break
        # Weekly RNG for Thompson sampling (plan stays stable within the week)
        week_rng = random.Random(algo_rng.getrandbits(64))
        week_picks: dict[str, Exercise] = {}

        for day_idx, tpl in enumerate(SPLITS[DAYS_PER_WEEK]):
            if not active:
                break
            _ = start + timedelta(days=week * 7 + day_idx)
            used: set[str] = set()
            dislikes_in_session = 0

            for pat in TEMPLATES[tpl][:6]:
                opts = [e for e in pools[(u.equipment, u.level, pat)] if e.key not in used]
                if not opts:
                    continue
                slot = f"{tpl}:{pat}"

                if method == "fixed":
                    pick = opts[0]
                elif method == "random":
                    pick = algo_rng.choice(opts)
                elif method == "eps_greedy":
                    if algo_rng.random() < 0.15:
                        pick = algo_rng.choice(opts)
                    else:
                        sc = user_counts[slot]
                        # Mean empirical rate (default 0.5 for untried)
                        pick = max(
                            opts,
                            key=lambda e: (
                                (sc[e.key][0] / (sc[e.key][0] + sc[e.key][1]))
                                if (sc[e.key][0] + sc[e.key][1]) > 0
                                else 0.5
                            ),
                        )
                elif method == "thompson":
                    if slot not in week_picks or week_picks[slot].key in used:
                        uc = {k: (v[0], v[1]) for k, v in user_counts[slot].items()}
                        post = posterior(None, 0, slot, user_counts=uc, pop_counts=pop_counts)
                        week_picks[slot] = choose(opts, post, week_rng, pop_counts=pop_counts)
                    pick = week_picks[slot]
                else:
                    raise ValueError(method)

                used.add(pick.key)
                total_picks += 1
                if pick.key in disliked_ever:
                    disliked_repeats += 1

                best_p = max(u.prefs.get(e.key, 0.5) for e in opts)
                p_like = u.prefs.get(pick.key, 0.5)
                cum_regret += best_p - p_like

                if env_rng.random() < p_like:
                    user_counts[slot][pick.key][0] += 1
                else:
                    user_counts[slot][pick.key][1] += 1
                    disliked_ever.add(pick.key)
                    dislikes_in_session += 1

            sessions_done += 1
            keep_p = max(0.2, u.base_keep - dislikes_in_session * u.dislike_penalty)
            if env_rng.random() > keep_p:
                active = False

    return UserOutcome(sessions_done, cum_regret, disliked_repeats, total_picks)


def _bootstrap_diff_ci(a: list[float], b: list[float], reps: int, seed: int) -> tuple[float, float, float]:
    """Mean(b - a) and 95% percentile CI resampling paired users."""
    rng = random.Random(seed)
    n = len(a)
    diffs = [b[i] - a[i] for i in range(n)]
    point = sum(diffs) / n
    samples: list[float] = []
    for _ in range(reps):
        s = sum(diffs[rng.randrange(n)] for _ in range(n)) / n
        samples.append(s)
    samples.sort()
    lo = samples[int(0.025 * reps)]
    hi = samples[int(0.975 * reps)]
    return (point, lo, hi)


def run(split: str) -> dict:
    seed = SEEDS[split]
    rng = random.Random(seed)
    pools = _exercise_pools()
    users, _ = _make_users(rng, USERS)

    # Warm-start population counts from 100 separate prior users (not in the eval cohort).
    pop_counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    prior_users, _ = _make_users(random.Random(seed + 1), 100)
    for pu in prior_users:
        for pat in ("squat", "h_push", "h_pull", "hinge", "v_push", "v_pull"):
            for ex in pools[(pu.equipment, pu.level, pat)]:
                if rng.random() < pu.prefs.get(ex.key, 0.5):
                    pop_counts[ex.key][0] += 1
                else:
                    pop_counts[ex.key][1] += 1
    pop = {k: (v[0], v[1]) for k, v in pop_counts.items()}

    outcomes: dict[str, list[UserOutcome]] = {}
    for m in METHODS:
        algo_rng = random.Random(seed + hash(m) % 10_000)
        outcomes[m] = [
            _simulate_user(
                u,
                m,
                pools,
                algo_rng,
                random.Random(seed + 50_000 + idx),
                pop if m == "thompson" else None,
            )
            for idx, u in enumerate(users)
        ]

    summary: dict[str, dict[str, float]] = {}
    for m, outs in outcomes.items():
        tot_picks = sum(o.total_picks for o in outs)
        tot_repeats = sum(o.disliked_repeats for o in outs)
        summary[m] = {
            "mean_sessions": round(sum(o.sessions_done for o in outs) / len(outs), 3),
            "mean_regret": round(sum(o.cum_regret for o in outs) / len(outs), 3),
            "disliked_repeat_rate": round(tot_repeats / max(1, tot_picks), 4),
        }

    adh_diff = _bootstrap_diff_ci(
        [float(o.sessions_done) for o in outcomes["fixed"]],
        [float(o.sessions_done) for o in outcomes["thompson"]],
        BOOTSTRAP,
        seed + 99,
    )
    ship = (
        adh_diff[1] > 0.0
        and summary["thompson"]["disliked_repeat_rate"] <= summary["fixed"]["disliked_repeat_rate"]
        and summary["thompson"]["mean_regret"] < summary["fixed"]["mean_regret"]
        and summary["thompson"]["mean_regret"] < summary["random"]["mean_regret"]
    )
    return {
        "split": split,
        "seed": seed,
        "users": USERS,
        "weeks": WEEKS,
        "ship_rule_hash": hashlib.sha256(SHIP_RULE.encode()).hexdigest()[:12],
        "summary": summary,
        "thompson_minus_fixed_sessions": {
            "diff": round(adh_diff[0], 3),
            "ci95_low": round(adh_diff[1], 3),
            "ci95_high": round(adh_diff[2], 3),
        },
        "ship": ship,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--set", choices=("dev", "fresh"), default="dev")
    args = parser.parse_args()
    res = run(args.set)
    RESULTS.mkdir(parents=True, exist_ok=True)
    out_path = RESULTS / f"recommender_{args.set}.json"
    out_path.write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
