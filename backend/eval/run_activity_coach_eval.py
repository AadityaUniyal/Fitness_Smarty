"""Offline evaluation of activity-aware TDEE (exogenous step/cardio covariate) vs baseline OLS.

    python -m eval.run_activity_coach_eval --set dev
    python -m eval.run_activity_coach_eval --set fresh
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
from datetime import date, timedelta
from pathlib import Path

from app.coach.expenditure import estimate_expenditure, estimate_expenditure_with_activity
from app.coach.profile import Profile

SEEDS = {"dev": 4_000, "fresh": 94_000}
USERS = 1_000
BOOTSTRAP = 2_000
RESULTS = Path(__file__).parent / "results"

SHIP_RULE = """Ship activity-aware TDEE covariate if, on the fresh split:
  1. On step-shift users (weeks 5-6 after a +/-5,000 step/day shift), RMSE is lower than baseline
     by at least 30 kcal/day with 95% bootstrap CI excluding 0;
  2. On steady-state users, RMSE is no more than 15 kcal/day worse than baseline."""


def _rmse(errs: list[float]) -> float:
    return math.sqrt(sum(e * e for e in errs) / len(errs))


def _bootstrap_rmse_diff(base_errs: list[float], new_errs: list[float], seed: int) -> dict:
    rng = random.Random(seed)
    n = len(base_errs)
    point = _rmse(new_errs) - _rmse(base_errs)
    samples: list[float] = []
    for _ in range(BOOTSTRAP):
        idxs = [rng.randrange(n) for _ in range(n)]
        r_b = math.sqrt(sum(base_errs[i] ** 2 for i in idxs) / n)
        r_n = math.sqrt(sum(new_errs[i] ** 2 for i in idxs) / n)
        samples.append(r_n - r_b)
    samples.sort()
    return {
        "diff_kcal": round(point, 2),
        "ci95_low": round(samples[int(0.025 * BOOTSTRAP)], 2),
        "ci95_high": round(samples[int(0.975 * BOOTSTRAP)], 2),
    }


def run(split: str) -> dict:
    rng = random.Random(SEEDS[split])
    start = date(2026, 1, 1)
    profile = Profile(sex="female", age=28, height_cm=165, weight_kg=65.0, activity="light")

    shift_base_errs: list[float] = []
    shift_act_errs: list[float] = []
    steady_base_errs: list[float] = []
    steady_act_errs: list[float] = []

    for i in range(USERS):
        is_shift = i < USERS // 2
        base_tdee = rng.uniform(1750, 2350)
        base_steps = rng.randint(4500, 7500)
        delta_steps = rng.choice((-5000, 5000)) if is_shift else 0

        intakes: dict[date, float] = {}
        weights: dict[date, float] = {}
        steps_by_day: dict[date, int] = {}
        cardio_by_day: dict[date, int] = {}

        w_true = 65.0
        for d in range(42):
            day = start + timedelta(days=d)
            step_offset = delta_steps if d >= 28 else 0
            today_steps = max(500, int(base_steps + step_offset + rng.gauss(0, 800)))
            true_tdee = base_tdee + 0.04 * (today_steps - base_steps)
            intake = rng.gauss(base_tdee, 120)
            w_true += (intake - true_tdee) / 7700.0
            intakes[day] = intake
            weights[day] = w_true + rng.gauss(0, 0.3)
            steps_by_day[day] = today_steps

        as_of = start + timedelta(days=41)
        true_recent = base_tdee + 0.04 * delta_steps
        est_base = estimate_expenditure(profile, intakes, weights, as_of=as_of).tdee
        est_act = estimate_expenditure_with_activity(
            profile, intakes, weights, steps_by_day, cardio_by_day, as_of=as_of
        ).tdee

        if is_shift:
            shift_base_errs.append(est_base - true_recent)
            shift_act_errs.append(est_act - true_recent)
        else:
            steady_base_errs.append(est_base - true_recent)
            steady_act_errs.append(est_act - true_recent)

    shift_diff = _bootstrap_rmse_diff(shift_base_errs, shift_act_errs, SEEDS[split] + 1)
    steady_diff = _bootstrap_rmse_diff(steady_base_errs, steady_act_errs, SEEDS[split] + 2)
    ship = shift_diff["ci95_high"] <= -30.0 and steady_diff["ci95_high"] <= 15.0

    return {
        "split": split,
        "seed": SEEDS[split],
        "users": USERS,
        "ship_rule_hash": hashlib.sha256(SHIP_RULE.encode()).hexdigest()[:12],
        "step_shift": {
            "baseline_rmse": round(_rmse(shift_base_errs), 2),
            "activity_rmse": round(_rmse(shift_act_errs), 2),
            **shift_diff,
        },
        "steady_state": {
            "baseline_rmse": round(_rmse(steady_base_errs), 2),
            "activity_rmse": round(_rmse(steady_act_errs), 2),
            **steady_diff,
        },
        "ship": ship,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--set", choices=("dev", "fresh"), default="dev")
    args = parser.parse_args()
    res = run(args.set)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"activity_coach_{args.set}.json").write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
