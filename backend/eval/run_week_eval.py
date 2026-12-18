"""Part A of eval/WEEK_PLAN_PROTOCOL.md: the week planner (W) against planning each day on its own (B0).

Run from ``backend/`` (needs the INDB build, like the daily planner's evaluation)::

    python -m eval.run_week_eval --seed-set dev        # seeds 30000-30199: tunes w_var and w_budget
    python -m eval.run_week_eval --seed-set heldout    # seeds 31000-31499, run once with the frozen values

Quality runs use worker processes; the planning time is measured afterwards in one process (workers compete for the
CPU), on the first 100 people of the seed set. Writes ``eval/results/week_eval_<seed-set>.md`` and ``.json``.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import app.planner.service as service
from app.nutrition.catalog import get_catalog
from app.planner.optimise import meets_target, solve_planner, totals
from app.planner.week import WeekSettings, day_cost, day_keys, solve_week
from eval import run_planner_eval as v1
from eval.stats import discordant, mcnemar_exact, wilson

DAYS = 7
SEED_SETS = {"dev": range(30000, 30200), "heldout": range(31000, 31500)}
W_VAR_GRID = (0.5, 1.0, 2.0, 3.0)
W_BUDGET_GRID = (0.5, 1.0, 2.0)
TIMING_PEOPLE = 100
RESULTS = Path(__file__).resolve().parent / "results"
FROZEN = RESULTS / "week_eval_frozen.json"

_POOL = None


def _person(seed: int):
    global _POOL
    if _POOL is None:
        _POOL = v1.food_pool()
    person = v1.make_person(seed, _POOL)
    history = [e for d in person.history for e in d]
    return person, history


def week_b0(person, history):
    foods = get_catalog().foods
    prev: set[str] = set()
    days = []
    for _ in range(DAYS):
        plan = solve_planner(service.build_problem(person.targets, history, person.veg, prev, foods))
        if plan is None:
            return None
        days.append(plan)
        prev = day_keys(plan)
    return days


def week_w(person, history, budget: float, settings: WeekSettings):
    problem = service.build_problem(person.targets, history, person.veg, set(), get_catalog().foods)
    week = solve_week([problem] * DAYS, budget, settings)
    return None if week is None else week.days


def score(days, targets, budget: float) -> dict:
    uses = Counter(k for d in days for k in day_keys(d, varied_only=True))
    met = sum(meets_target(targets, totals(d)) for d in days)
    cost = sum(day_cost(d) for d in days)
    max_days = max(uses.values()) if uses else 0
    return {
        "days_met": met,
        "cost": cost,
        "within_budget": cost <= budget + 1e-6,
        "max_days": max_days,
        "varied_ok": max_days <= 3,
        "distinct": len(uses),
        "good_week": met >= 6 and cost <= budget + 1e-6 and max_days <= 3,
    }


def budget_for(seed: int, b0_cost: float) -> float:
    return b0_cost * random.Random(f"week-budget-{seed}").uniform(0.7, 1.2)


def run_seed(args: tuple[int, list[tuple[float, float]]]) -> dict | None:
    seed, settings = args
    person, history = _person(seed)
    b0 = week_b0(person, history)
    if b0 is None:
        return None
    budget = budget_for(seed, sum(day_cost(d) for d in b0))
    row = {"seed": seed, "veg": person.veg, "budget": budget, "B0": score(b0, person.targets, budget), "W": {}}
    for w_var, w_budget in settings:
        days = week_w(person, history, budget, WeekSettings(w_var, w_budget))
        row["W"][f"{w_var}:{w_budget}"] = None if days is None else score(days, person.targets, budget)
    return row


def _share(rows, get) -> tuple[float, tuple[float, float]]:
    hits = sum(bool(get(r)) for r in rows)
    return hits / len(rows), wilson(hits, len(rows))


def paired_bootstrap(a: list[float], b: list[float], reps: int = 10_000, seed: int = 0) -> tuple[float, float]:
    rng = random.Random(seed)
    n = len(a)
    diffs = sorted(statistics.fmean(a[i] - b[i] for i in (rng.randrange(n) for _ in range(n))) for _ in range(reps))
    return diffs[int(0.025 * reps)], diffs[int(0.975 * reps) - 1]


def summarise(rows: list[dict], key: str) -> dict:
    rows = [r for r in rows if r["W"].get(key)]
    out = {"n": len(rows), "setting": key, "methods": {}}
    for name, get in (("B0", lambda r: r["B0"]), ("W", lambda r: r["W"][key])):
        out["methods"][name] = {
            "good_week": _share(rows, lambda r, g=get: g(r)["good_week"]),
            "days_met_6": _share(rows, lambda r, g=get: g(r)["days_met"] >= 6),
            "within_budget": _share(rows, lambda r, g=get: g(r)["within_budget"]),
            "varied_ok": _share(rows, lambda r, g=get: g(r)["varied_ok"]),
            "mean_days_met": statistics.fmean(get(r)["days_met"] for r in rows),
            "mean_distinct": statistics.fmean(get(r)["distinct"] for r in rows),
            "mean_cost_share": statistics.fmean(get(r)["cost"] / r["budget"] for r in rows),
        }
    a = [float(r["W"][key]["good_week"]) for r in rows]
    b = [float(r["B0"]["good_week"]) for r in rows]
    only_w, only_b = discordant([x > 0 for x in a], [x > 0 for x in b])
    out["good_week_diff"] = statistics.fmean(a) - statistics.fmean(b)
    out["good_week_ci"] = paired_bootstrap(a, b)
    out["mcnemar_p"] = mcnemar_exact(only_w, only_b)
    out["discordant"] = {"only_W": only_w, "only_B0": only_b}
    da = [float(r["W"][key]["days_met"]) for r in rows]
    db = [float(r["B0"]["days_met"]) for r in rows]
    out["days_met_diff"] = statistics.fmean(da) - statistics.fmean(db)
    out["days_met_ci"] = paired_bootstrap(da, db)
    return out


def time_weeks(seeds, settings: WeekSettings) -> dict:
    times = []
    for seed in seeds:
        person, history = _person(seed)
        b0 = week_b0(person, history)
        budget = budget_for(seed, sum(day_cost(d) for d in b0))
        problem = service.build_problem(person.targets, history, person.veg, set(), get_catalog().foods)
        t = time.perf_counter()
        solve_week([problem] * DAYS, budget, settings)
        times.append(time.perf_counter() - t)
    times.sort()
    return {"n": len(times), "p50_s": statistics.median(times), "p95_s": times[int(0.95 * len(times)) - 1]}


def markdown(s: dict, seed_set: str, timing: dict | None, grid: dict | None) -> str:
    def pct(x):
        return f"{x:.1%}"

    lines = [
        f"# Week planner vs day by day: {seed_set} seeds (n = {s['n']})",
        "",
        f"Protocol: `eval/WEEK_PLAN_PROTOCOL.md`, part A. W settings (w_var:w_budget) = {s['setting']}.",
        "",
        "| Method | Good week | Target on 6+ days | Within budget | No food on 4+ days | Days on target | "
        "Distinct foods | Cost / budget |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name, m in s["methods"].items():
        cells = []
        for k in ("good_week", "days_met_6", "within_budget", "varied_ok"):
            v, (lo, hi) = m[k]
            cells.append(f"{pct(v)} ({pct(lo)}–{pct(hi)})")
        lines.append(
            f"| {name} | " + " | ".join(cells) + f" | {m['mean_days_met']:.2f} | {m['mean_distinct']:.1f} | "
            f"{m['mean_cost_share']:.2f} |"
        )
    lo, hi = s["good_week_ci"]
    dlo, dhi = s["days_met_ci"]
    lines += [
        "",
        f"**W minus B0, good week:** {s['good_week_diff']:+.1%} (95% CI {lo:+.1%} to {hi:+.1%}); only W "
        f"{s['discordant']['only_W']}, only B0 {s['discordant']['only_B0']}, exact McNemar p = {s['mcnemar_p']:.3g}.",
        f"**W minus B0, days on target:** {s['days_met_diff']:+.2f} (95% CI {dlo:+.2f} to {dhi:+.2f}).",
    ]
    if timing:
        lines += [
            "",
            f"**Time to plan a week** (W, one process, first {timing['n']} people): median {timing['p50_s']:.2f} s, "
            f"95th percentile {timing['p95_s']:.2f} s.",
        ]
    if "decision" in s:
        lines += ["", f"Decision rule: {s['decision']}."]
    if grid:
        lines += ["", "## Tuning grid", "", "| w_var:w_budget | Good week | Days on target |", "|---|---|---|"]
        lines += [f"| {k} | {v['good_week']:.1%} | {v['days_met']:.2f} |" for k, v in grid.items()]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed-set", choices=sorted(SEED_SETS), default="dev")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    seeds = list(SEED_SETS[args.seed_set])[: args.limit]
    if args.seed_set == "dev":
        settings = [(v, b) for v in W_VAR_GRID for b in W_BUDGET_GRID]
    else:
        frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
        settings = [(frozen["w_var"], frozen["w_budget"])]
    with ProcessPoolExecutor(args.workers) as pool:
        rows = [r for r in pool.map(run_seed, [(s, settings) for s in seeds], chunksize=2) if r is not None]
    grid = None
    if args.seed_set == "dev":
        grid = {}
        for v, b in settings:
            sub = [r for r in rows if r["W"].get(f"{v}:{b}")]
            grid[f"{v}:{b}"] = {
                "good_week": statistics.fmean(r["W"][f"{v}:{b}"]["good_week"] for r in sub),
                "days_met": statistics.fmean(r["W"][f"{v}:{b}"]["days_met"] for r in sub),
            }
        best = max(grid, key=lambda k: grid[k]["good_week"])  # ties: first in grid order (protocol: then by time)
        top = [k for k in grid if abs(grid[k]["good_week"] - grid[best]["good_week"]) < 1e-12]
        if len(top) > 1:
            timed = {k: time_weeks(seeds[:20], WeekSettings(*map(float, k.split(":"))))["p50_s"] for k in top}
            best = min(top, key=lambda k: timed[k])
        w_var, w_budget = map(float, best.split(":"))
        if not args.limit:
            FROZEN.write_text(
                json.dumps({"w_var": w_var, "w_budget": w_budget, "grid": grid}, indent=2), "utf-8", newline="\n"
            )
        key = best
    else:
        key = f"{settings[0][0]}:{settings[0][1]}"
        w_var, w_budget = settings[0]
    summary = summarise(rows, key)
    timing = time_weeks(seeds[:TIMING_PEOPLE], WeekSettings(w_var, w_budget))
    summary["timing"] = timing
    if args.seed_set == "heldout":
        ok1 = summary["good_week_ci"][0] > 0
        ok2 = summary["days_met_ci"][0] > -0.3
        ok3 = timing["p95_s"] <= 3.0
        summary["decision"] = (
            f"good-week interval above zero = {ok1}; days-on-target lower end above -0.3 = {ok2}; "
            f"p95 at most 3 s = {ok3}; **W ships = {ok1 and ok2 and ok3}**"
        )
    RESULTS.mkdir(exist_ok=True)
    stem = RESULTS / (f"week_eval_{args.seed_set}" + (f"_first{args.limit}" if args.limit else ""))
    stem.with_suffix(".json").write_text(
        json.dumps({"summary": summary, "grid": grid}, indent=2), encoding="utf-8", newline="\n"
    )
    text = markdown(summary, args.seed_set, timing, grid)
    stem.with_suffix(".md").write_text(text, encoding="utf-8", newline="\n")
    print(text.encode("ascii", "replace").decode())


if __name__ == "__main__":
    main()
