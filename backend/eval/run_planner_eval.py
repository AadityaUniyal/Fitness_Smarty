"""Evaluate the daily meal planner as fixed in eval/PLANNER_PROTOCOL.md.

    python -m eval.run_planner_eval --set dev     # development: seeds 0-199, prints, writes nothing
    python -m eval.run_planner_eval --set fresh   # held-out: seeds 10,000-10,999, writes results/planner_eval.*

Each simulated person has a calorie target (uniform 1,400-3,200 kcal) and body weight (uniform 45-110 kg), with
protein, carbs and fat from the app's own rules (app/coach/targets.py); 60% are vegetarian. Their history is 14
logged days built from 3 to 6 foods per meal, drawn from the planner's food list and the demo's foods, at portions
that vary by +/-30%. These are assumptions, not measured eating patterns.

Methods: the planner (app/planner/optimise.solve_planner), the exact MILP (solve_exact), the person's best logged
day scaled to the calorie target, and the demo's fixed template day scaled the same way. All four are scored by
the same success measure: kcal within 5%, protein at least 90% and fat at most 115% of target.

Nutrient values come from the food table, so this needs the INDB build (nutrition_data/build_food_db.py).
"""

from __future__ import annotations

import argparse
import json
import random
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.coach.targets import _macros
from app.nutrition.catalog import get_catalog
from app.planner.foods import MEALS, PLANNABLE, guess_role
from app.planner.optimise import (
    BASE_ROLES,
    MEAL_ROLES,
    Targets,
    meets_target,
    objective,
    solve_exact,
    solve_planner,
    totals,
)
from app.planner.service import Logged, build_problem, is_veg_name
from app.services.demo_service import DAY_TEMPLATES

SEED_SETS = {"dev": range(0, 200), "fresh": range(10_000, 11_000)}
VEG_SHARE = 0.6
HISTORY_DAYS = 14
BOOTSTRAP = 10_000
RESULTS = Path(__file__).resolve().parent / "results"
CHECKPOINTS = Path(__file__).resolve().parent / "data"  # git-ignored
LEVELS = (0.5, 1.0, 1.5, 2.0)


@dataclass
class Food:
    code: str
    grams: float  # one portion
    role: str
    max_level: float
    veg: bool


def food_pool() -> dict[str, list[Food]]:
    """Foods a simulated person may eat at each meal: the planner's list plus the demo template foods."""
    catalog = get_catalog()
    pool: dict[str, dict[str, Food]] = {m: {} for m in MEALS}
    for p in PLANNABLE:
        if catalog.get(p.code) is None:
            continue
        for m in p.meals:
            pool[m][p.code] = Food(p.code, p.grams, p.role, p.max_level, p.veg)
    for template in DAY_TEMPLATES:
        for meal, items in template:
            for name, servings in items:
                food = catalog.match(name, limit=1)[0].food
                role = guess_role(food.name)
                if food.code in pool[meal] or role not in MEAL_ROLES[meal] or food.quality_flags:
                    continue
                grams = servings * (food.serving_g or 100.0)
                pool[meal][food.code] = Food(food.code, grams, role, 2.0, is_veg_name(food.name))
    return {m: list(v.values()) for m, v in pool.items()}


@dataclass
class Person:
    seed: int
    targets: Targets
    veg: bool
    history: list[list[Logged]]  # per day


def make_person(seed: int, pool: dict[str, list[Food]]) -> Person:
    rng = random.Random(seed)
    kcal = rng.uniform(1400, 3200)
    weight = rng.uniform(45, 110)
    veg = rng.random() < VEG_SHARE
    protein, carbs, fat = _macros(round(kcal), weight)
    targets = Targets(round(kcal), protein, carbs, fat)

    usual: dict[str, list[Food]] = {}
    for m in MEALS:
        options = [f for f in pool[m] if f.veg or not veg]
        bases = [f for f in options if f.role in BASE_ROLES]
        others = [f for f in options if f.role not in BASE_ROLES]
        k = rng.randint(3, 6)
        if m == "snack":
            usual[m] = rng.sample(others, min(k, len(others)))
        else:
            n_base = min(len(bases), max(1, k // 2))
            usual[m] = rng.sample(bases, n_base) + rng.sample(others, min(k - n_base, len(others)))

    history = []
    for _ in range(HISTORY_DAYS):
        day = []
        for m in MEALS:
            foods = usual[m]
            bases = [f for f in foods if f.role in BASE_ROLES]
            others = [f for f in foods if f.role not in BASE_ROLES]
            if m == "snack" or not bases:
                picked = rng.sample(others, min(len(others), rng.randint(1, 2)))
            else:
                picked = [rng.choice(bases)] + rng.sample(others, min(len(others), rng.randint(0, 2)))
            for f in picked:
                level = rng.choice([lv for lv in LEVELS if lv <= f.max_level])
                day.append(Logged(m, f.code, f.grams * level * rng.uniform(0.7, 1.3)))
        history.append(day)
    return Person(seed, targets, veg, history)


def day_totals(entries: list[Logged], scale: float = 1.0) -> dict[str, float]:
    catalog = get_catalog()
    out = {"kcal": 0.0, "protein": 0.0, "carbs": 0.0, "fat": 0.0}
    for e in entries:
        n = catalog.get(e.code).nutrients_for(e.grams * scale)
        out["kcal"] += n["kcal"]
        out["protein"] += n["protein_g"]
        out["carbs"] += n["carbs_g"]
        out["fat"] += n["fat_g"]
    return out


def best_logged_day(person: Person) -> dict[str, float]:
    days = [(abs(day_totals(d)["kcal"] - person.targets.kcal), i) for i, d in enumerate(person.history)]
    best = person.history[min(days)[1]]
    raw = day_totals(best)["kcal"]
    return day_totals(best, person.targets.kcal / raw)


def template_day(person: Person) -> dict[str, float]:
    catalog = get_catalog()
    templates = [t for t in DAY_TEMPLATES if not person.veg or all(is_veg_name(n) for _, items in t for n, _ in items)]
    template = templates[person.seed % len(templates)]
    entries = []
    for meal, items in template:
        for name, servings in items:
            food = catalog.match(name, limit=1)[0].food
            entries.append(Logged(meal, food.code, servings * (food.serving_g or 100.0)))
    raw = day_totals(entries)["kcal"]
    return day_totals(entries, person.targets.kcal / raw)


def familiar_share(plan, familiar: set[str]) -> float:
    total = sum(c.kcal * lv for items in plan.meals.values() for c, lv in items)
    known = sum(c.kcal * lv for items in plan.meals.values() for c, lv in items if c.key in familiar)
    return known / total if total else 0.0


def paired_ci(a: np.ndarray, b: np.ndarray, rng: np.random.Generator) -> tuple[float, float, float]:
    """Mean of a - b in points, with a 95% bootstrap interval over people."""
    d = (a.astype(float) - b.astype(float)) * 100
    idx = rng.integers(0, len(d), size=(BOOTSTRAP, len(d)))
    means = d[idx].mean(axis=1)
    return float(d.mean()), float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def _checkpoint(name: str, head: str) -> tuple[Path, dict[int, dict]]:
    """Rows already computed for this seed set at this commit (git-ignored), so an interrupted run resumes."""
    path = CHECKPOINTS / f"planner_{name}_{head}.jsonl"
    done: dict[int, dict] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                done[row["seed"]] = row
    return path, done


def evaluate(seeds: range, name: str = "dev") -> dict:
    catalog = get_catalog()
    foods = catalog.foods
    pool = food_pool()
    path, done = _checkpoint(name, commit())
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [done[s] for s in seeds if s in done]
    if rows:
        print(f"resuming: {len(rows)} of {len(seeds)} people already done ({path.name})", file=sys.stderr)
    for seed in seeds:
        if seed in done:
            continue
        person = make_person(seed, pool)
        history = [e for d in person.history for e in d]
        problem = build_problem(person.targets, history, person.veg, set(), foods)
        planner = solve_planner(problem)
        exact = solve_exact(problem)
        familiar = {e.code for e in history}
        t = person.targets
        rows.append(
            {
                "seed": seed,
                "kcal": t.kcal,
                "protein": t.protein,
                "veg": person.veg,
                "planner": meets_target(t, totals(planner)),
                "exact": meets_target(t, totals(exact)),
                "best_day": meets_target(t, best_logged_day(person)),
                "template": meets_target(t, template_day(person)),
                "planner_obj": objective(problem, planner),
                "exact_obj": objective(problem, exact),
                "planner_ms": planner.seconds * 1000,
                "exact_ms": exact.seconds * 1000,
                "planner_familiar": familiar_share(planner, familiar),
                "planner_protein_ratio": totals(planner)["protein"] / t.protein,
                "best_day_protein_ratio": best_logged_day(person)["protein"] / t.protein,
            }
        )
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rows[-1]) + "\n")
        if len(rows) % 50 == 0:
            print(f"{len(rows)} of {len(seeds)} people done", file=sys.stderr, flush=True)
    return summarise(rows)


def summarise(rows: list[dict]) -> dict:
    rng = np.random.default_rng(0)
    col = {k: np.array([r[k] for r in rows]) for k in rows[0]}
    rate = {m: float(col[m].mean() * 100) for m in ("planner", "exact", "best_day", "template")}
    vs_exact = paired_ci(col["planner"], col["exact"], rng)
    vs_best = paired_ci(col["planner"], col["best_day"], rng)
    p95 = float(np.percentile(col["planner_ms"], 95))
    rule = {
        "within_3_of_exact": vs_exact[1] > -3.0,
        "beats_best_day_by_10": vs_best[0] >= 10.0 and vs_best[1] > 0,
        "p95_ms_at_most_500": p95 <= 500.0,
    }
    veg = col["veg"]
    return {
        "n": len(rows),
        "success_pct": rate,
        "planner_minus_exact": dict(zip(("mean", "lo", "hi"), vs_exact, strict=True)),
        "planner_minus_best_day": dict(zip(("mean", "lo", "hi"), vs_best, strict=True)),
        "planner_ms": {"p50": float(np.percentile(col["planner_ms"], 50)), "p95": p95},
        "exact_ms": {
            "p50": float(np.percentile(col["exact_ms"], 50)),
            "p95": float(np.percentile(col["exact_ms"], 95)),
        },
        "planner_matches_exact_objective_pct": float(np.mean(col["planner_obj"] <= col["exact_obj"] + 1e-6) * 100),
        "planner_familiar_share_mean": float(col["planner_familiar"].mean()),
        "success_by_diet_pct": {
            "veg": {m: float(col[m][veg].mean() * 100) for m in ("planner", "exact", "best_day")},
            "non_veg": {m: float(col[m][~veg].mean() * 100) for m in ("planner", "exact", "best_day")},
        },
        "protein_ratio_mean": {
            "planner": float(col["planner_protein_ratio"].mean()),
            "best_day": float(col["best_day_protein_ratio"].mean()),
        },
        "ship_rule": rule,
        "ship": all(rule.values()),
        "exact_ships_instead": (not rule["within_3_of_exact"])
        and rule["beats_best_day_by_10"]
        and float(np.percentile(col["exact_ms"], 95)) <= 2000.0,
    }


def commit() -> str:
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True).stdout.strip()
    return head + ("-dirty" if dirty else "")


def write_markdown(s: dict, path: Path) -> None:
    r = s["success_pct"]
    lines = [
        "# Daily meal planner: fresh simulation results",
        "",
        f"{s['n']} simulated people (seeds 10,000-10,999), evaluated at commit `{s['commit']}`. Protocol: "
        "[PLANNER_PROTOCOL.md](../PLANNER_PROTOCOL.md). Success = kcal within 5%, protein at least 90% and fat at "
        "most 115% of target.",
        "",
        "| Method | Success |",
        "|---|---|",
        f"| Planner | {r['planner']:.1f}% |",
        f"| Exact (MILP) | {r['exact']:.1f}% |",
        f"| Best logged day, scaled | {r['best_day']:.1f}% |",
        f"| Fixed template, scaled | {r['template']:.1f}% |",
        "",
        f"- Planner - exact: {s['planner_minus_exact']['mean']:+.1f} points "
        f"(95% CI {s['planner_minus_exact']['lo']:+.1f} to {s['planner_minus_exact']['hi']:+.1f}).",
        f"- Planner - best logged day: {s['planner_minus_best_day']['mean']:+.1f} points "
        f"(95% CI {s['planner_minus_best_day']['lo']:+.1f} to {s['planner_minus_best_day']['hi']:+.1f}).",
        f"- Planner time: p50 {s['planner_ms']['p50']:.0f} ms, p95 {s['planner_ms']['p95']:.0f} ms; exact p50 "
        f"{s['exact_ms']['p50']:.0f} ms, p95 {s['exact_ms']['p95']:.0f} ms.",
        f"- Planner reached the exact optimum for {s['planner_matches_exact_objective_pct']:.1f}% of people.",
        f"- Share of planned calories from foods the person had logged: {s['planner_familiar_share_mean']:.0%}.",
        f"- Success, vegetarian: planner {s['success_by_diet_pct']['veg']['planner']:.1f}%, exact "
        f"{s['success_by_diet_pct']['veg']['exact']:.1f}%, best day {s['success_by_diet_pct']['veg']['best_day']:.1f}%;"
        f" non-vegetarian: planner {s['success_by_diet_pct']['non_veg']['planner']:.1f}%, exact "
        f"{s['success_by_diet_pct']['non_veg']['exact']:.1f}%, best day "
        f"{s['success_by_diet_pct']['non_veg']['best_day']:.1f}%.",
        "",
        "Ship rule: "
        + ", ".join(f"{k} = {v}" for k, v in s["ship_rule"].items())
        + f". **ship = {s['ship']}**"
        + (", exact method ships instead." if s["exact_ships_instead"] else "."),
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=sorted(SEED_SETS), default="dev")
    args = ap.parse_args()
    s = evaluate(SEED_SETS[args.set], args.set)
    s["commit"] = commit()
    s["set"] = args.set
    print(json.dumps(s, indent=2))
    if args.set == "fresh":
        RESULTS.mkdir(exist_ok=True)
        (RESULTS / "planner_eval.json").write_text(json.dumps(s, indent=2), encoding="utf-8")
        write_markdown(s, RESULTS / "planner_eval.md")


if __name__ == "__main__":
    main()
