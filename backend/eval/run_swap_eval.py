"""Part B of eval/WEEK_PLAN_PROTOCOL.md: does learning from swaps make plans people keep?

Run from ``backend/`` after part A has decided which planner ships::

    python -m eval.run_swap_eval --seed-set dev --planner week       # seeds 32000-32099: tunes w_pref
    python -m eval.run_swap_eval --seed-set heldout --planner week   # seeds 33000-33299, once, frozen w_pref

``--planner week`` uses the week planner with part A's frozen settings; ``--planner day`` plans each day on its
own (B0). Every method sees the same people, the same hidden likes and the same keep/swap draws (paired).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import statistics
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

import app.planner.service as service
from app.nutrition.catalog import get_catalog
from app.planner.foods import MEALS
from app.planner.optimise import meets_target, solve_planner, totals
from app.planner.prefs import penalties
from app.planner.week import WeekSettings, day_keys, solve_week
from eval import run_planner_eval as v1

WEEKS = 8
LATE_WEEKS = range(4, 8)  # weeks 5 to 8
SEED_SETS = {"dev": range(32000, 32100), "heldout": range(33000, 33300)}
W_PREF_GRID = (1.0, 2.0, 4.0)
RESULTS = Path(__file__).resolve().parent / "results"
FROZEN = RESULTS / "swap_eval_frozen.json"
WEEK_FROZEN = RESULTS / "week_eval_frozen.json"

_POOL = None


def _person(seed: int):
    global _POOL
    if _POOL is None:
        _POOL = v1.food_pool()
    person = v1.make_person(seed, _POOL)
    return person, [e for d in person.history for e in d]


def keep_chance(seed: int, key: str, familiar: bool) -> float:
    z = (1.0 if familiar else -0.5) + random.Random(f"swap-like:{seed}:{key}").gauss(0.0, 1.2)
    return 1.0 / (1.0 + math.exp(-z))


def plan_week(problem, planner: str, settings: WeekSettings, pref: dict[str, float]):
    if planner == "week":
        week = solve_week([problem] * 7, None, settings, pref)
        return None if week is None else week.days
    days, prev = [], set()
    for _ in range(7):
        extra = {
            m: np.array(
                [pref.get(c.key, 0.0) + (1.0 if c.key in prev else 0.0) for c in problem.candidates[m]], dtype=float
            )
            for m in MEALS
        }  # the daily planner's own repeat penalty for yesterday (W_REPEAT = 1.0), plus the preference
        plan = solve_planner(problem, extra=extra)
        if plan is None:
            return None
        days.append(plan)
        prev = day_keys(plan)
    return days


def run_person(seed: int, method: str, w_pref: float, planner: str, settings: WeekSettings) -> dict | None:
    person, history = _person(seed)
    familiar = {h.code for h in history}
    problem = service.build_problem(person.targets, history, person.veg, set(), get_catalog().foods)
    keys = sorted({c.key for cands in problem.candidates.values() for c in cands})
    chance = {k: keep_chance(seed, k, k in familiar) for k in keys}
    counts: dict[str, tuple[int, int]] = {}
    weeks = []
    for w in range(WEEKS):
        rng = random.Random(f"swap-ts:{seed}:{method}:{w}")
        pref = penalties(keys, counts, method, w_pref, rng) if method != "none" else {}
        days = plan_week(problem, planner, settings, pref)
        if days is None:
            return None
        kept = total = 0
        for d, plan in enumerate(days):
            for key in sorted(day_keys(plan)):
                u = random.Random(f"swap-u:{seed}:{w}:{d}:{key}").random()
                k, s = counts.get(key, (0, 0))
                if u < chance[key]:
                    kept += 1
                    counts[key] = (k + 1, s)
                else:
                    counts[key] = (k, s + 1)
                total += 1
        met = sum(meets_target(person.targets, totals(p)) for p in days)
        weeks.append({"kept": kept, "total": total, "days_met": met})
    late = [weeks[i] for i in LATE_WEEKS]
    return {
        "kept_late": sum(x["kept"] for x in late) / sum(x["total"] for x in late),
        "kept_by_week": [x["kept"] / x["total"] for x in weeks],
        "days_met": statistics.fmean(x["days_met"] for x in weeks),
    }


def run_seed(args) -> dict | None:
    seed, configs, planner, settings = args
    row = {"seed": seed}
    for method, w_pref in configs:
        r = run_person(seed, method, w_pref, planner, settings)
        if r is None:
            return None
        row[f"{method}:{w_pref}"] = r
    return row


def paired_bootstrap(a: list[float], b: list[float], reps: int = 10_000, seed: int = 0) -> tuple[float, float]:
    rng = random.Random(seed)
    n = len(a)
    diffs = sorted(statistics.fmean(a[i] - b[i] for i in (rng.randrange(n) for _ in range(n))) for _ in range(reps))
    return diffs[int(0.025 * reps)], diffs[int(0.975 * reps) - 1]


def summarise(rows: list[dict], w_pref: float) -> dict:
    names = {"N": "none:0.0", "G": f"greedy:{w_pref}", "T": f"thompson:{w_pref}"}
    out = {"n": len(rows), "w_pref": w_pref, "methods": {}, "diffs": {}}
    for short, key in names.items():
        out["methods"][short] = {
            "kept_late": statistics.fmean(r[key]["kept_late"] for r in rows),
            "days_met": statistics.fmean(r[key]["days_met"] for r in rows),
            "kept_by_week": [statistics.fmean(r[key]["kept_by_week"][w] for r in rows) for w in range(WEEKS)],
        }
    for a, b in (("T", "N"), ("G", "N"), ("G", "T")):
        ka = [r[names[a]]["kept_late"] for r in rows]
        kb = [r[names[b]]["kept_late"] for r in rows]
        da = [r[names[a]]["days_met"] for r in rows]
        db = [r[names[b]]["days_met"] for r in rows]
        out["diffs"][f"{a}-{b}"] = {
            "kept_late": statistics.fmean(ka) - statistics.fmean(kb),
            "kept_late_ci": paired_bootstrap(ka, kb),
            "days_met": statistics.fmean(da) - statistics.fmean(db),
            "days_met_ci": paired_bootstrap(da, db),
        }
    t_ok = out["diffs"]["T-N"]["kept_late_ci"][0] > 0 and out["diffs"]["T-N"]["days_met_ci"][0] > -0.3
    g_ok = out["diffs"]["G-N"]["kept_late_ci"][0] > 0 and out["diffs"]["G-N"]["days_met_ci"][0] > -0.3
    g_better = out["diffs"]["G-T"]["kept_late_ci"][0] > 0
    ships = "greedy" if g_better and g_ok else "thompson" if t_ok else "nothing"
    out["decision"] = {"T_ok": t_ok, "G_ok": g_ok, "G_beats_T": g_better, "ships": ships}
    return out


def markdown(s: dict, seed_set: str, planner: str, grid: dict | None) -> str:
    lines = [
        f"# Learning from swaps: {seed_set} seeds (n = {s['n']}, planner = {planner}, w_pref = {s['w_pref']})",
        "",
        "Protocol: `eval/WEEK_PLAN_PROTOCOL.md`, part B.",
        "",
        "| Method | Kept, weeks 5–8 | Days on target per week | Kept by week (1 → 8) |",
        "|---|---|---|---|",
    ]
    for name, m in s["methods"].items():
        by_week = " ".join(f"{x:.0%}" for x in m["kept_by_week"])
        lines.append(f"| {name} | {m['kept_late']:.1%} | {m['days_met']:.2f} | {by_week} |")
    lines.append("")
    for k, d in s["diffs"].items():
        lo, hi = d["kept_late_ci"]
        dlo, dhi = d["days_met_ci"]
        lines.append(
            f"**{k}:** kept {d['kept_late']:+.1%} (95% CI {lo:+.1%} to {hi:+.1%}); days on target "
            f"{d['days_met']:+.2f} (95% CI {dlo:+.2f} to {dhi:+.2f})."
        )
    lines += ["", f"Decision rule: {s['decision']}."]
    if grid:
        lines += ["", "## Tuning grid (Thompson)", "", "| w_pref | Kept, weeks 5–8 |", "|---|---|"]
        lines += [f"| {k} | {v:.1%} |" for k, v in grid.items()]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed-set", choices=sorted(SEED_SETS), default="dev")
    parser.add_argument("--planner", choices=("week", "day"), required=True)
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    frozen_week = json.loads(WEEK_FROZEN.read_text(encoding="utf-8"))
    settings = WeekSettings(frozen_week["w_var"], frozen_week["w_budget"])
    seeds = list(SEED_SETS[args.seed_set])[: args.limit]
    if args.seed_set == "dev":
        configs = [("none", 0.0)] + [(m, w) for w in W_PREF_GRID for m in ("greedy", "thompson")]
    else:
        w = json.loads(FROZEN.read_text(encoding="utf-8"))["w_pref"]
        configs = [("none", 0.0), ("greedy", w), ("thompson", w)]
    with ProcessPoolExecutor(args.workers) as pool:
        jobs = [(s, configs, args.planner, settings) for s in seeds]
        rows = [r for r in pool.map(run_seed, jobs, chunksize=1) if r is not None]
    grid = None
    if args.seed_set == "dev":
        grid = {w: statistics.fmean(r[f"thompson:{w}"]["kept_late"] for r in rows) for w in W_PREF_GRID}
        w_pref = max(W_PREF_GRID, key=lambda w: grid[w])
        if not args.limit:
            FROZEN.write_text(json.dumps({"w_pref": w_pref, "grid": grid}, indent=2), encoding="utf-8", newline="\n")
    else:
        w_pref = configs[1][1]
    summary = summarise(rows, w_pref)
    RESULTS.mkdir(exist_ok=True)
    stem = RESULTS / (f"swap_eval_{args.seed_set}" + (f"_first{args.limit}" if args.limit else ""))
    stem.with_suffix(".json").write_text(
        json.dumps({"summary": summary, "grid": grid}, indent=2), encoding="utf-8", newline="\n"
    )
    text = markdown(summary, args.seed_set, args.planner, grid)
    stem.with_suffix(".md").write_text(text, encoding="utf-8", newline="\n")
    print(text.encode("ascii", "replace").decode())


if __name__ == "__main__":
    main()
