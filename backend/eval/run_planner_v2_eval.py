"""Evaluate planner version 2 as fixed in eval/PLANNER_PROTOCOL.md ("Version 2").

    python -m eval.run_planner_v2_eval --set dev     # development: seeds 0-199, prints, writes nothing
    python -m eval.run_planner_v2_eval --set fresh   # held-out: seeds 20,000-20,999, writes results/planner_v2_eval.*

Conditions. A: version 1 foods, version 1 protein rule. B: version 2 foods, version 1 protein rule.
C: version 2 foods, version 2 protein rule (what ships). People and histories come from the version 1 simulator
(eval/run_planner_eval.py) with the version 1 food pool, so the new foods are never "familiar". Sex and height are
drawn from a separate random stream, so each person's targets and history match version 1's generator exactly.

Needs the INDB build (nutrition_data/build_food_db.py), like version 1.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import numpy as np

import app.planner.service as service
from app.coach.targets import _macros
from app.nutrition.catalog import get_catalog
from app.planner.foods import PLANNABLE
from app.planner.optimise import Targets, meets_target, solve_exact, solve_planner, swap_dish, totals
from eval import run_planner_eval as v1

NEW_CODES = frozenset({"USDA172475", "USDA174275", "USDA170894", "USDA170872"})
V1_PLANNABLE = tuple(p for p in PLANNABLE if p.code not in NEW_CODES)
SEED_SETS = {"dev": range(0, 200), "fresh": range(20_000, 21_000)}
EXACT_N = {"dev": 50, "fresh": 300}  # exact method on the first N people (protocol: 300 fresh)
RESULTS = Path(__file__).resolve().parent / "results"


@contextmanager
def food_list(plannable):
    """Run the planner's problem builder (and the simulator's food pool) with a given food list."""
    saved_service, saved_v1 = service.PLANNABLE, v1.PLANNABLE
    service.PLANNABLE = v1.PLANNABLE = plannable
    try:
        yield
    finally:
        service.PLANNABLE, v1.PLANNABLE = saved_service, saved_v1


def height_cm(seed: int) -> tuple[str, float]:
    rng = random.Random(f"v2-height-{seed}")
    sex = "f" if rng.random() < 0.5 else "m"
    mu, sd = (155.0, 6.0) if sex == "f" else (168.0, 7.0)
    return sex, min(195.0, max(140.0, rng.gauss(mu, sd)))


def body(seed: int) -> tuple[float, float]:
    """kcal and weight exactly as make_person draws them (its first two draws)."""
    rng = random.Random(seed)
    return rng.uniform(1400, 3200), rng.uniform(45, 110)


def swap_check(problem, plan) -> tuple[bool | None, float]:
    """Swap the first non-staple lunch dish once; whether the day still meets the target, and the time (ms)."""
    lunch = plan.meals.get("lunch", ())
    dish = next((c for c, _ in lunch if c.role != "staple"), None)
    if dish is None:
        return None, 0.0
    others = [(c, lv) for m, items in plan.meals.items() if m != "lunch" for c, lv in items]
    fixed = {k: sum(getattr(c, k) * lv for c, lv in others) for k in ("kcal", "protein", "carbs", "fat")}
    keep = {c.key for c, _ in lunch if c.key != dish.key}
    candidates = tuple(c for c in problem.candidates["lunch"] if c.key != dish.key)
    start = time.perf_counter()
    new = swap_dish(problem.targets, "lunch", candidates, keep, fixed)
    ms = (time.perf_counter() - start) * 1000
    if new is None:
        return False, ms
    day = {k: fixed[k] + sum(getattr(c, k) * lv for c, lv in new) for k in fixed}
    return bool(meets_target(problem.targets, day)), ms


def new_food_share(plan) -> float:
    total = sum(c.kcal * lv for items in plan.meals.values() for c, lv in items)
    new = sum(c.kcal * lv for items in plan.meals.values() for c, lv in items if c.key in NEW_CODES)
    return new / total if total else 0.0


def ok(t: Targets, plan) -> bool:
    return plan is not None and bool(meets_target(t, totals(plan)))


def evaluate(seeds: range, name: str) -> dict:
    foods = get_catalog().foods
    with food_list(V1_PLANNABLE):
        pool = v1.food_pool()
    path = v1.CHECKPOINTS / f"planner_v2_{name}_{v1.commit()}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    done = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                done[row["seed"]] = row
        print(f"resuming: {len(done)} people already done ({path.name})", file=sys.stderr)
    rows = []
    for n, seed in enumerate(seeds):
        if seed in done:
            rows.append(done[seed])
            continue
        person = v1.make_person(seed, pool)  # targets use the version 1 rule (weight only)
        history = [e for d in person.history for e in d]
        t_old = person.targets
        kcal, weight = body(seed)
        sex, height = height_cm(seed)
        protein, carbs, fat = _macros(round(kcal), weight, height)
        t_new = Targets(t_old.kcal, protein, carbs, fat)

        with food_list(V1_PLANNABLE):
            plan_a = solve_planner(service.build_problem(t_old, history, person.veg, set(), foods))
        with food_list(PLANNABLE):
            plan_b = solve_planner(service.build_problem(t_old, history, person.veg, set(), foods))
            problem_c = service.build_problem(t_new, history, person.veg, set(), foods)
        plan_c = solve_planner(problem_c)
        row = {
            "seed": seed,
            "veg": person.veg,
            "sex": sex,
            "height": height,
            "weight": weight,
            "protein_old": t_old.protein,
            "protein_new": t_new.protein,
            "A": ok(t_old, plan_a),
            "B": ok(t_old, plan_b),
            "C": ok(t_new, plan_c),
            "C_ms": plan_c.seconds * 1000 if plan_c else None,
            "B_new_food_share": new_food_share(plan_b) if plan_b else 0.0,
            "exact_C": None,
        }
        if n < EXACT_N[name]:
            row["exact_C"] = ok(t_new, solve_exact(problem_c))
        if plan_c is not None:
            row["swap_ok"], row["swap_ms"] = swap_check(problem_c, plan_c)
        else:
            row["swap_ok"], row["swap_ms"] = None, 0.0
        rows.append(row)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        if len(rows) % 50 == 0:
            print(f"{len(rows)} of {len(seeds)} people done", file=sys.stderr, flush=True)
    return summarise(rows)


def ci(a, b, rng) -> dict:
    mean, lo, hi = v1.paired_ci(np.asarray(a), np.asarray(b), rng)
    return {"mean": mean, "lo": lo, "hi": hi}


def summarise(rows: list[dict]) -> dict:
    rng = np.random.default_rng(0)
    col = {k: np.array([r[k] for r in rows]) for k in ("veg", "A", "B", "C", "protein_old", "protein_new")}
    veg = col["veg"].astype(bool)
    pct = lambda x: float(np.mean(x) * 100)  # noqa: E731
    ex = [r for r in rows if r["exact_C"] is not None]
    times = np.array([r["C_ms"] for r in rows if r["C_ms"] is not None])
    swaps = [r for r in rows if r["swap_ok"] is not None]
    veg_ba = ci(col["B"][veg], col["A"][veg], rng)
    nonveg_ba = ci(col["B"][~veg], col["A"][~veg], rng)
    c_vs_exact = ci([r["C"] for r in ex], [r["exact_C"] for r in ex], rng)
    p95 = float(np.percentile(times, 95))
    rule = {
        "veg_B_minus_A_at_least_10": veg_ba["mean"] >= 10.0 and veg_ba["lo"] > 0,
        "nonveg_B_minus_A_lo_above_minus_2": nonveg_ba["lo"] > -2.0,
        "C_planner_minus_exact_lo_above_minus_3": c_vs_exact["lo"] > -3.0,
        "C_p95_ms_at_most_500": p95 <= 500.0,
    }
    lowered = col["protein_new"] < col["protein_old"]
    return {
        "n": len(rows),
        "success_pct": {c: {"all": pct(col[c]), "veg": pct(col[c][veg]), "non_veg": pct(col[c][~veg])} for c in "ABC"},
        "veg_B_minus_A": veg_ba,
        "nonveg_B_minus_A": nonveg_ba,
        "all_B_minus_A": ci(col["B"], col["A"], rng),
        "C_minus_B_easier_target": ci(col["C"], col["B"], rng),
        "exact_C": {
            "n": len(ex),
            "planner_pct": pct([r["C"] for r in ex]),
            "exact_pct": pct([r["exact_C"] for r in ex]),
            "planner_minus_exact": c_vs_exact,
        },
        "C_planner_ms": {"p50": float(np.percentile(times, 50)), "p95": p95},
        "swap": {
            "n": len(swaps),
            "still_meets_target_pct": pct([r["swap_ok"] for r in swaps]),
            "of_plans_that_met_before_pct": pct([r["swap_ok"] for r in swaps if r["C"]]),
            "ms_p50": float(np.percentile([r["swap_ms"] for r in swaps], 50)),
            "ms_p95": float(np.percentile([r["swap_ms"] for r in swaps], 95)),
        },
        "protein_rule": {
            "share_with_lower_target_pct": pct(lowered),
            "mean_drop_g_when_lower": float((col["protein_old"] - col["protein_new"])[lowered].mean())
            if lowered.any()
            else 0.0,
        },
        "B_new_food_kcal_share_veg_mean": float(np.mean([r["B_new_food_share"] for r in rows if r["veg"]])),
        "ship_rule": rule,
        "ship_foods": all(rule.values()),
    }


def write_markdown(s: dict, path: Path) -> None:
    r = s["success_pct"]
    f = lambda d: f"{d['mean']:+.1f} points (95% CI {d['lo']:+.1f} to {d['hi']:+.1f})"  # noqa: E731
    lines = [
        "# Daily meal planner, version 2: fresh simulation results",
        "",
        f"{s['n']} simulated people (seeds 20,000-20,999), evaluated at commit `{s['commit']}`. Protocol: "
        '[PLANNER_PROTOCOL.md](../PLANNER_PROTOCOL.md), section "Version 2". Success = kcal within 5%, protein at '
        "least 90% and fat at most 115% of target.",
        "",
        "| Condition | All | Vegetarian | Non-vegetarian |",
        "|---|---|---|---|",
        f"| A: version 1 foods, old protein rule | {r['A']['all']:.1f}% | {r['A']['veg']:.1f}% | "
        f"{r['A']['non_veg']:.1f}% |",
        f"| B: version 2 foods, old protein rule | {r['B']['all']:.1f}% | {r['B']['veg']:.1f}% | "
        f"{r['B']['non_veg']:.1f}% |",
        f"| C: version 2 foods, new protein rule (ships) | {r['C']['all']:.1f}% | {r['C']['veg']:.1f}% | "
        f"{r['C']['non_veg']:.1f}% |",
        "",
        f"- Effect of the foods, vegetarian (B - A): {f(s['veg_B_minus_A'])}.",
        f"- Effect of the foods, non-vegetarian (B - A): {f(s['nonveg_B_minus_A'])}.",
        f"- Effect of the easier protein target (C - B): {f(s['C_minus_B_easier_target'])}. This is an easier "
        "target, not a better plan.",
        f"- The new rule lowered the protein target for {s['protein_rule']['share_with_lower_target_pct']:.1f}% of "
        f"people, by {s['protein_rule']['mean_drop_g_when_lower']:.0f} g on average for them.",
        f"- In C on the first {s['exact_C']['n']} people: planner {s['exact_C']['planner_pct']:.1f}%, exact "
        f"{s['exact_C']['exact_pct']:.1f}%; planner - exact {f(s['exact_C']['planner_minus_exact'])}.",
        f"- Planner time in C: p50 {s['C_planner_ms']['p50']:.0f} ms, p95 {s['C_planner_ms']['p95']:.0f} ms.",
        f"- Swapping the first non-staple lunch dish ({s['swap']['n']} people): "
        f"{s['swap']['still_meets_target_pct']:.1f}% of swapped days meet the target "
        f"({s['swap']['of_plans_that_met_before_pct']:.1f}% of those that met it before); swap time p50 "
        f"{s['swap']['ms_p50']:.0f} ms, p95 {s['swap']['ms_p95']:.0f} ms.",
        f"- Share of calories from the four new foods in vegetarian B plans: "
        f"{s['B_new_food_kcal_share_veg_mean']:.0%}.",
        "",
        "Ship rule for the foods: "
        + ", ".join(f"{k} = {v}" for k, v in s["ship_rule"].items())
        + f". **ship foods = {s['ship_foods']}**.",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=sorted(SEED_SETS), default="dev")
    args = ap.parse_args()
    s = evaluate(SEED_SETS[args.set], args.set)
    s["commit"] = v1.commit()
    s["set"] = args.set
    print(json.dumps(s, indent=2))
    if args.set == "fresh":
        RESULTS.mkdir(exist_ok=True)
        (RESULTS / "planner_v2_eval.json").write_text(json.dumps(s, indent=2), encoding="utf-8")
        write_markdown(s, RESULTS / "planner_v2_eval.md")


if __name__ == "__main__":
    main()
