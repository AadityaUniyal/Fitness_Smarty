"""Compare the two ways Sakhi could choose foods to close iron, calcium and folate gaps.

    python -m eval.run_suggestion_eval --set dev     # development: prints, writes nothing
    python -m eval.run_suggestion_eval --set fresh   # the held-out run: writes results/suggestion_eval.*

Seed sets: dev = 1000-1299 (all development), fresh = 90000-90599 (never used by any other evaluation; run once,
after the solvers, the simulator and the ship rule below were committed).

What is simulated. There is no public set of Indian women's food logs at the level of dishes and grams, so each
simulated person eats a week of common Indian meals: breakfast, a roti or rice meal with dal and sabzi (or a meat,
fish or egg curry for non-vegetarians), a snack and dinner, scaled to a daily calorie target. Their average
intake gives the gaps below the EAR, the foods they ate count as familiar, and they have a calorie budget for
additions of 150, 250 or 400 kcal. Vegetarians are offered only vegetarian foods. Two thirds are vegetarian;
that is a design choice for the mix, not a population estimate.

What this does and does not show. Both solvers get identical problems and optimise the same objective
(app/her/optimise.py), so the comparison is fair for the algorithm. It says nothing about whether people would
follow the suggestions, or whether their iron status would improve: that needs real users.

Nutrient values come from the food table, so this needs the INDB build (nutrition_data/build_food_db.py).
"""

from __future__ import annotations

import argparse
import json
import random
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.her.foods import SUGGESTABLE
from app.her.optimise import (
    NUTRIENTS,
    Option,
    Plan,
    Problem,
    kcal,
    objective,
    shortfall,
    solve_greedy,
    solve_ilp,
)
from app.her.reference import ADULT_WOMEN
from app.nutrition.catalog import get_catalog
from eval.stats import discordant, mcnemar_exact, wilson

RESULTS = Path(__file__).parent / "results"
SEED_SETS = {"dev": range(1000, 1300), "fresh": range(90_000, 90_600)}
BUDGETS = (150, 250, 400)
BOOTSTRAP = 10_000

SHIP_RULE = """Fixed before the fresh run.
The integer program replaces the greedy heuristic only if, on fresh people with at least one gap, all three hold:
(1) mean remaining shortfall is lower, with the 95% paired bootstrap CI of (ILP - greedy) entirely below zero;
(2) the share of people with every gap closed is at least 3 percentage points higher, McNemar p < 0.05;
(3) the 95th percentile ILP solve time is at most 150 ms on the evaluation machine.
Otherwise greedy ships: it is simpler and needs no solver."""

# Meals as (food code, grams). Codes, not names: name matching sent "toor dal" to dal makhani.
KATORI = 150
BREAKFASTS = [
    [("BFP045", 200)],  # vegetable poha
    [("BFP039", 200)],  # upma
    [("ASC144", 100), ("ASC167", KATORI)],  # 4 idli, sambar
    [("BFP148", 72), ("ASC167", KATORI)],  # 2 dosa, sambar
    [("ASC098", 187), ("USDA171284", 100)],  # 2 aloo paratha, curd
    [("OSR100", 104)],  # 2 besan chilla
    [("USDA174924", 50), ("USDA173410", 7)],  # bread and butter
    [("USDA173904", 40), ("USDA171265", 200)],  # oats with milk
]
NONVEG_BREAKFASTS = [
    [("USDA173424", 100), ("USDA174924", 50)],  # 2 boiled eggs, bread
    [("ASC059", 140), ("USDA174924", 50)],  # egg bhurji, bread
]
CHAI = ("ASC001", 150)
STAPLES = [[("ASC096", 72)], [("ASC096", 108)], [("ASC113", KATORI)], [("ASC096", 72), ("ASC113", 100)]]
DALS = ["ASC151", "ASC157", "BFP172", "ASC165", "ASC162", "ASC167", "ASC153"]
SABZIS = ["ASC171", "BFP269", "ASC215", "ASC191", "ASC173", "ASC175"]
NONVEG_MAINS = ["ASC240", "ASC246", "BFP240", "BFP194"]  # chicken, fish, egg curry, mutton korma
SIDES = [("ASC273", 100), ("ASC260", 100), ("USDA171284", 100)]  # raita, salad, curd
ONE_POT = [[("BFP144", 300)], [("ASC115", 250)]]  # khichdi, veg pulao
SNACKS = [
    [],
    [CHAI, ("USDA171867", 17)],  # chai and 3 Marie biscuits
    [("USDA173944", 118)],  # banana
    [("USDA171688", 182)],  # apple
    [("USDA173806", 30)],  # peanuts
    [("BFP431", 100)],  # samosa
    [("ASC052", 150)],  # chiwda
]


@dataclass
class Person:
    seed: int
    veg: bool
    budget: float
    intake: dict[str, float]  # average per day over the simulated week
    problem: Problem


def _main_meal(rng: random.Random, veg: bool) -> list[tuple[str, float]]:
    if rng.random() < 0.15:
        return list(rng.choice(ONE_POT))
    meal = list(rng.choice(STAPLES))
    meal.append((rng.choice(NONVEG_MAINS) if not veg and rng.random() < 0.35 else rng.choice(DALS), KATORI))
    meal.append((rng.choice(SABZIS), KATORI))
    meal += [side for side in SIDES if rng.random() < 0.3]
    return meal


def _day(rng: random.Random, veg: bool) -> list[tuple[str, float]]:
    pool = BREAKFASTS + ([] if veg else NONVEG_BREAKFASTS)
    day = list(rng.choice(pool)) + ([CHAI] if rng.random() < 0.8 else [])
    day += _main_meal(rng, veg) + list(rng.choice(SNACKS)) + _main_meal(rng, veg)
    return day


def make_person(seed: int) -> Person:
    rng = random.Random(seed)
    catalog = get_catalog()
    veg = rng.random() < 2 / 3
    target = rng.uniform(1400, 2300)
    budget = float(rng.choice(BUDGETS))
    totals = dict.fromkeys(NUTRIENTS, 0.0)
    eaten: set[str] = set()
    for _ in range(7):
        day = _day(rng, veg)
        day_kcal = sum(catalog.get(code).kcal_100g * g / 100 for code, g in day)
        scale = min(1.8, max(0.5, target * rng.gauss(1.0, 0.1) / day_kcal))
        for code, grams in day:
            eaten.add(code)
            micro = catalog.get(code).micronutrients_for(grams * scale)
            for n in NUTRIENTS:
                totals[n] += micro[n] or 0.0  # unknown counts as zero, as in the app
    ears = {r.key: r.ear for r in ADULT_WOMEN}
    gaps = {n: max(0.0, ears[n] - totals[n] / 7) for n in NUTRIENTS}
    options = []
    for s in SUGGESTABLE:
        food = catalog.get(s.code)
        if food is None or (veg and not s.veg):
            continue
        micro = food.micronutrients_for(s.grams)
        if any(micro[n] is None for n in NUTRIENTS):
            continue
        kcal_portion = food.kcal_100g * s.grams / 100
        options.append(Option(s.code, kcal_portion, micro, s.max_portions, familiar=s.code in eaten))
    intake = {n: totals[n] / 7 for n in NUTRIENTS}
    return Person(seed, veg, budget, intake, Problem(gaps, ears, tuple(options), budget))


def _paired_ci(diffs: np.ndarray) -> tuple[float, float]:
    rng = np.random.default_rng(0)
    means = rng.choice(diffs, size=(BOOTSTRAP, len(diffs)), replace=True).mean(axis=1)
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def _closed(problem: Problem, plan: Plan) -> bool:
    return shortfall(problem, plan) < 1e-9


def evaluate(seeds: range) -> dict:
    people = [make_person(s) for s in seeds]
    solve_ilp(people[0].problem)  # warm-up: the first HiGHS call loads the solver
    rows = []
    for p in people:
        intake = {n: round(p.intake[n], 1) for n in NUTRIENTS}
        if all(g <= 0 for g in p.problem.gaps.values()):
            rows.append({"seed": p.seed, "gap": False, "intake": intake})
            continue
        ilp, greedy = solve_ilp(p.problem), solve_greedy(p.problem)
        rows.append(
            {
                "seed": p.seed,
                "gap": True,
                "veg": p.veg,
                "budget": p.budget,
                "intake": intake,
                "gaps": {n: round(p.problem.gaps[n], 2) for n in NUTRIENTS},
                **{
                    f"{name}_{k}": v
                    for name, plan in (("ilp", ilp), ("greedy", greedy))
                    for k, v in {
                        "shortfall": shortfall(p.problem, plan),
                        "closed": _closed(p.problem, plan),
                        "kcal": kcal(p.problem, plan),
                        "foods": len(plan.portions),
                        "objective": objective(p.problem, plan),
                        "ms": plan.seconds * 1000,
                        "plan": plan.portions,
                    }.items()
                },
            }
        )
    return summarise(rows)


def summarise(rows: list[dict]) -> dict:
    gap = [r for r in rows if r["gap"]]
    n = len(gap)
    out: dict = {"people": len(rows), "with_gap": n, "no_gap": len(rows) - n}
    for name in ("ilp", "greedy"):
        closed = sum(r[f"{name}_closed"] for r in gap)
        ms = np.array([r[f"{name}_ms"] for r in gap])
        out[name] = {
            "closed": closed,
            "closed_rate": closed / n,
            "closed_ci": wilson(closed, n),
            "mean_shortfall": float(np.mean([r[f"{name}_shortfall"] for r in gap])),
            "mean_kcal": float(np.mean([r[f"{name}_kcal"] for r in gap])),
            "mean_foods": float(np.mean([r[f"{name}_foods"] for r in gap])),
            "ms_p50": float(np.percentile(ms, 50)),
            "ms_p95": float(np.percentile(ms, 95)),
        }
    diffs = np.array([r["ilp_shortfall"] - r["greedy_shortfall"] for r in gap])
    only_ilp, only_greedy = discordant([r["ilp_closed"] for r in gap], [r["greedy_closed"] for r in gap])
    tol = 1e-6
    out["paired"] = {
        "shortfall_diff": float(diffs.mean()),
        "shortfall_diff_ci": _paired_ci(diffs),
        "closed_only_ilp": only_ilp,
        "closed_only_greedy": only_greedy,
        "closed_diff_points": 100 * (only_ilp - only_greedy) / n,
        "mcnemar_p": mcnemar_exact(only_ilp, only_greedy),
        "objective_ilp_better": sum(r["ilp_objective"] < r["greedy_objective"] - tol for r in gap),
        "objective_equal": sum(abs(r["ilp_objective"] - r["greedy_objective"]) <= tol for r in gap),
        "objective_greedy_better": sum(r["greedy_objective"] < r["ilp_objective"] - tol for r in gap),
    }
    out["by_budget"] = {
        str(int(b)): {
            "n": len(sub),
            "ilp_closed_rate": sum(r["ilp_closed"] for r in sub) / len(sub),
            "greedy_closed_rate": sum(r["greedy_closed"] for r in sub) / len(sub),
            "ilp_shortfall": float(np.mean([r["ilp_shortfall"] for r in sub])),
            "greedy_shortfall": float(np.mean([r["greedy_shortfall"] for r in sub])),
        }
        for b in BUDGETS
        if (sub := [r for r in gap if r["budget"] == b])
    }
    out["intake"] = {
        nut: {q: float(np.percentile([r["intake"][nut] for r in rows], q)) for q in (10, 50, 90)} for nut in NUTRIENTS
    }
    out["gap_rates"] = {nut: sum(r["gaps"][nut] > 0 for r in gap) / n for nut in NUTRIENTS}
    out["rows"] = rows
    return out


def ship_decision(s: dict) -> dict:
    lo, hi = s["paired"]["shortfall_diff_ci"]
    checks = {
        "shortfall_lower": hi < 0,
        "closed_3_points_higher": s["paired"]["closed_diff_points"] >= 3 and s["paired"]["mcnemar_p"] < 0.05,
        "p95_within_150ms": s["ilp"]["ms_p95"] <= 150,
    }
    return {"checks": checks, "ships": "ilp" if all(checks.values()) else "greedy"}


def _pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def markdown(set_name: str, s: dict, ship: dict, commit: str) -> str:
    p, i, g = s["paired"], s["ilp"], s["greedy"]
    lines = [
        "# Food suggestions: integer program vs greedy",
        "",
        f"Set: **{set_name}** ({s['people']} simulated people, {s['with_gap']} with at least one gap below the EAR). "
        f"Code: `{commit}`. Generated by `eval/run_suggestion_eval.py`, which documents the simulator and its limits.",
        "",
        "## Ship rule",
        "",
        SHIP_RULE,
        "",
        f"**Decision: {ship['ships']} ships.** "
        + ", ".join(f"{k.replace('_', ' ')}: {'yes' if v else 'no'}" for k, v in ship["checks"].items()),
        "",
        "## Results",
        "",
        "| | Integer program | Greedy |",
        "|---|---|---|",
        f"| Every gap closed | {_pct(i['closed_rate'])} ({_pct(i['closed_ci'][0])} to {_pct(i['closed_ci'][1])}) "
        f"| {_pct(g['closed_rate'])} ({_pct(g['closed_ci'][0])} to {_pct(g['closed_ci'][1])}) |",
        f"| Mean remaining shortfall (sum of fractions of each EAR) | {i['mean_shortfall']:.3f} "
        f"| {g['mean_shortfall']:.3f} |",
        f"| Mean kcal added | {i['mean_kcal']:.0f} | {g['mean_kcal']:.0f} |",
        f"| Mean foods suggested | {i['mean_foods']:.2f} | {g['mean_foods']:.2f} |",
        f"| Solve time p50 / p95 | {i['ms_p50']:.1f} / {i['ms_p95']:.1f} ms "
        f"| {g['ms_p50']:.1f} / {g['ms_p95']:.1f} ms |",
        "",
        f"Paired: remaining shortfall ILP minus greedy {p['shortfall_diff']:+.4f} "
        f"(95% bootstrap CI {p['shortfall_diff_ci'][0]:+.4f} to {p['shortfall_diff_ci'][1]:+.4f}). "
        f"Every gap closed by only the ILP for {p['closed_only_ilp']} people and only greedy for "
        f"{p['closed_only_greedy']} ({p['closed_diff_points']:+.1f} points, exact McNemar p = {p['mcnemar_p']:.3g}).",
        "",
        f"Objective (the quantity both solvers minimise): ILP lower for {p['objective_ilp_better']}, equal for "
        f"{p['objective_equal']}, greedy lower for {p['objective_greedy_better']}. The ILP is exact, so greedy can "
        "only tie or lose; a greedy win would mean a bug.",
        "",
        "### By calorie budget",
        "",
        "| Budget | n | Closed: ILP | Closed: greedy | Shortfall: ILP | Shortfall: greedy |",
        "|---|---|---|---|---|---|",
    ]
    for b, r in s["by_budget"].items():
        lines.append(
            f"| {b} kcal | {r['n']} | {_pct(r['ilp_closed_rate'])} | {_pct(r['greedy_closed_rate'])} "
            f"| {r['ilp_shortfall']:.3f} | {r['greedy_shortfall']:.3f} |"
        )
    lines += [
        "",
        "Share of people with a gap in each nutrient: "
        + ", ".join(f"{k} {_pct(v)}" for k, v in s["gap_rates"].items())
        + ".",
        "",
        "Simulated intake per day (10th / 50th / 90th percentile, all people): "
        + "; ".join(f"{k} {v[10]:.0f} / {v[50]:.0f} / {v[90]:.0f}" for k, v in s["intake"].items())
        + ". Compare with the EARs: iron 15 mg, calcium 800 mg, folate 180 ug.",
        "",
        "Simulated people, real food values: this compares the algorithms on the same problems. It does not show "
        "that anyone would eat the suggestions or that their nutrient status would change.",
        "",
    ]
    return "\n".join(lines)


def _commit() -> str:
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True).stdout.strip()
    return head + (" (uncommitted changes)" if dirty else "")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=sorted(SEED_SETS), default="dev")
    args = ap.parse_args()
    s = evaluate(SEED_SETS[args.set])
    ship = ship_decision(s)
    md = markdown(args.set, s, ship, _commit())
    print(md)
    if args.set == "fresh":
        RESULTS.mkdir(exist_ok=True)
        (RESULTS / "suggestion_eval.md").write_text(md, encoding="utf-8")
        summary = {k: v for k, v in s.items() if k != "rows"}
        payload = {"set": args.set, "ship_rule": SHIP_RULE, "decision": ship, "summary": summary, "rows": s["rows"]}
        (RESULTS / "suggestion_eval.json").write_text(json.dumps(payload, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
