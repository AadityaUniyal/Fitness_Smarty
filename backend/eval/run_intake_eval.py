"""Flat vs per-entry intake spread in the body filter (eval/INTAKE_UNCERTAINTY_PROTOCOL.md).

Run from ``backend/``::

    python -m eval.run_intake_eval --seed-set dev        # seeds 9000-9299: tunes r and k
    python -m eval.run_intake_eval --seed-set heldout    # seeds 9500-9999, run once with the frozen values

Writes ``eval/results/intake_eval_<seed-set>.md`` and ``.json``.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import statistics
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta
from pathlib import Path

from app.coach.body import estimate_body
from app.coach.roadmap_policies import POLICIES
from app.coach.simulate_body import BodySimResult, sample_body_user, simulate_body_user
from app.nutrition.uncertainty import entry_rel_sd
from eval.stats import wilson

WEEKS = 16
CHECKPOINTS = (8, 16)
Z80 = 1.2816
SEED_SETS = {"dev": range(9000, 9300), "heldout": range(9500, 10000)}
R_GRID = (0.05, 0.10, 0.15, 0.20, 0.30)
K_GRID = (0.75, 1.0, 1.5, 2.0, 3.0)
FROZEN_PATH = Path(__file__).parent / "results" / "intake_eval_frozen.json"
RESULTS_DIR = Path(__file__).parent / "results"
PORTION_TEXT = {"mass": "100 g", "count": "2", "household": "1 katori", "vague": "some"}
FOOD_KINDS = (("chosen", 0.50), ("parsed", 0.35), ("custom", 0.15))


def _t3(rng: random.Random) -> float:
    """Student-t with 3 degrees of freedom, rescaled to unit variance."""
    z = rng.gauss(0.0, 1.0)
    chi2 = sum(rng.gauss(0.0, 1.0) ** 2 for _ in range(3))
    return z / math.sqrt(chi2 / 3.0) / math.sqrt(3.0)


def entry_logs(seed: int, result: BodySimResult) -> tuple[dict[date, float], dict[date, float], float]:
    """Re-log each logged day as 3-7 entries with heavy-tailed, miscalibrated errors.

    Returns (logged totals, claimed day spreads in kcal, the person's true/claimed scale m)."""
    rng = random.Random(f"intake-eval:{seed}")
    m = rng.uniform(0.5, 2.0)
    w = rng.uniform(0.0, 0.5)
    rest = [rng.expovariate(1.0) for _ in range(3)]
    mix = [w] + [(1.0 - w) * r / sum(rest) for r in rest]
    kinds = list(PORTION_TEXT)
    claimed_rel = {
        (p, f): entry_rel_sd(PORTION_TEXT[p], f) for p in kinds for f, _ in FOOD_KINDS
    }  # fmt: skip
    totals: dict[date, float] = {}
    sds: dict[date, float] = {}
    for day in sorted(result.intakes):
        kcal = result.intakes[day]
        n = rng.randint(3, 7)
        raw = [rng.expovariate(1.0) for _ in range(n)]
        total = 0.0
        var = 0.0
        for share in raw:
            part = kcal * share / sum(raw)
            portion = rng.choices(kinds, weights=mix)[0]
            food = rng.choices([f for f, _ in FOOD_KINDS], weights=[p for _, p in FOOD_KINDS])[0]
            rel = claimed_rel[(portion, food)]
            logged = max(part * (1.0 + rel * m * _t3(rng)), 0.0)
            total += logged
            var += (rel * logged) ** 2  # the app only knows the logged amount
        totals[day] = round(total)
        sds[day] = math.sqrt(var)
    return totals, sds, m


def run_seed(args: tuple[int, list[tuple[str, float]]]) -> dict:
    seed, settings = args
    user = sample_body_user(seed)
    result = simulate_body_user(seed, WEEKS, POLICIES["current"](), user=user)
    totals, claimed, m = entry_logs(seed, result)
    p = user.profile
    row = {"seed": seed, "m": m, "checks": {}}
    for method, value in settings:
        sds = {d: value * v for d, v in totals.items()} if method == "F" else {d: value * s for d, s in claimed.items()}
        for week in CHECKPOINTS:
            day = week * 7
            as_of = result.start + timedelta(days=day - 1)
            weights = {d: v for d, v in result.weigh_ins.items() if d <= as_of}
            est = estimate_body(
                p, result.start, p.weight_kg, as_of, totals, weights, result.body_fat_readings, result.training,
                experience=user.experience, intake_sds=sds,
            )  # fmt: skip
            err = est.body_fat - result.true_body_fat(day)
            row["checks"][f"{method}:{value}:{week}"] = {
                "bf_err": abs(err) * 100,
                "fm_err": abs(est.fm - result.fat[day]),
                "covered": abs(err) <= Z80 * est.body_fat_sd,
            }
    return row


def _mean(rows, key, metric):
    return statistics.fmean(r["checks"][key][metric] for r in rows)


def _coverage(rows, key):
    hits = sum(r["checks"][key]["covered"] for r in rows)
    return hits / len(rows), wilson(hits, len(rows))


def _pick(rows, method, grid):
    """Coverage at week 16 closest to 80%; ties to the smaller body-fat error."""
    return min(grid, key=lambda v: (round(abs(_coverage(rows, f"{method}:{v}:16")[0] - 0.80), 4),
                                    _mean(rows, f"{method}:{v}:16", "bf_err")))  # fmt: skip


def paired_bootstrap(a: list[float], b: list[float], reps: int = 10_000, seed: int = 0) -> tuple[float, float]:
    rng = random.Random(seed)
    n = len(a)
    diffs = sorted(statistics.fmean(a[i] - b[i] for i in (rng.randrange(n) for _ in range(n))) for _ in range(reps))
    return diffs[int(0.025 * reps)], diffs[int(0.975 * reps) - 1]


def summarise(rows, r, k) -> dict:
    out = {"n": len(rows), "r": r, "k": k, "methods": {}}
    groups = {"all": rows, "sloppy (m>1.5)": [x for x in rows if x["m"] > 1.5],
              "careful (m<1.0)": [x for x in rows if x["m"] < 1.0]}  # fmt: skip
    for name, key in (("F", f"F:{r}"), ("E", f"E:{k}")):
        out["methods"][name] = {
            g: {
                str(week): {
                    "bf_err": _mean(sub, f"{key}:{week}", "bf_err"),
                    "fm_err": _mean(sub, f"{key}:{week}", "fm_err"),
                    "coverage": _coverage(sub, f"{key}:{week}")[0],
                    "coverage_ci": _coverage(sub, f"{key}:{week}")[1],
                    "n": len(sub),
                }
                for week in CHECKPOINTS
            }
            for g, sub in groups.items()
            if sub
        }
    e = [x["checks"][f"E:{k}:16"]["bf_err"] for x in rows]
    f = [x["checks"][f"F:{r}:16"]["bf_err"] for x in rows]
    out["diff_bf_err_16"] = statistics.fmean(e) - statistics.fmean(f)
    out["diff_ci"] = paired_bootstrap(e, f)
    cov_e = out["methods"]["E"]["all"]["16"]["coverage"]
    cov_f = out["methods"]["F"]["all"]["16"]["coverage"]
    lo, hi = out["diff_ci"]
    better = hi < 0 or (hi < 0.10 and 0.70 <= cov_e <= 0.90 and not 0.70 <= cov_f <= 0.90)
    out["decision"] = {
        "E_ships": bool(better and 0.65 <= cov_e <= 0.95),
        "flat_r_if_not": r if 0.65 <= cov_f <= 0.95 else 0.10,
    }
    return out


def markdown(s: dict, seed_set: str) -> str:
    lines = [f"# Intake spread in the body filter: {seed_set} seeds (n = {s['n']})", "",
             f"Settings: F r = {s['r']}, E k = {s['k']}.", "",
             "| Method | Group | Week | Body-fat error (pts) | Fat-mass error (kg) | 80% coverage (95% CI) | n |",
             "|---|---|---|---|---|---|---|"]  # fmt: skip
    for name, groups in s["methods"].items():
        for g, weeks in groups.items():
            for week, v in weeks.items():
                lo, hi = v["coverage_ci"]
                lines.append(f"| {name} | {g} | {week} | {v['bf_err']:.2f} | {v['fm_err']:.2f} | "
                             f"{v['coverage']:.1%} ({lo:.1%} to {hi:.1%}) | {v['n']} |")  # fmt: skip
    lo, hi = s["diff_ci"]
    lines += ["", f"E minus F, body-fat error at week 16: {s['diff_bf_err_16']:+.3f} points (95% CI {lo:+.3f} to "
              f"{hi:+.3f}).", "", f"Decision rule: E ships = {s['decision']['E_ships']}; flat r if not = "
              f"{s['decision']['flat_r_if_not']}."]  # fmt: skip
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed-set", choices=sorted(SEED_SETS), default="dev")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    seeds = list(SEED_SETS[args.seed_set])[: args.limit]
    if args.seed_set == "dev":
        settings = [("F", r) for r in R_GRID] + [("E", k) for k in K_GRID]
    else:
        frozen = json.loads(FROZEN_PATH.read_text(encoding="utf-8"))
        settings = [("F", frozen["r"]), ("E", frozen["k"])]
    with ProcessPoolExecutor(args.workers) as pool:
        rows = list(pool.map(run_seed, [(s, settings) for s in seeds], chunksize=4))
    if args.seed_set == "dev":
        r, k = _pick(rows, "F", R_GRID), _pick(rows, "E", K_GRID)
        grid = {f"{m}:{v}": {"coverage_16": _coverage(rows, f"{m}:{v}:16")[0],
                             "bf_err_16": _mean(rows, f"{m}:{v}:16", "bf_err")} for m, v in settings}  # fmt: skip
        if not args.limit:
            FROZEN_PATH.write_text(json.dumps({"r": r, "k": k, "grid": grid}, indent=2), encoding="utf-8")
    else:
        r, k, grid = settings[0][1], settings[1][1], None
    summary = summarise(rows, r, k)
    summary["grid"] = grid
    RESULTS_DIR.mkdir(exist_ok=True)
    stem = RESULTS_DIR / (f"intake_eval_{args.seed_set}" + (f"_first{args.limit}" if args.limit else ""))
    stem.with_suffix(".json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    text = markdown(summary, args.seed_set)
    if grid:
        text += "\n## Tuning grid (week 16)\n\n| Setting | Coverage | Body-fat error |\n|---|---|---|\n" + "".join(
            f"| {key} | {v['coverage_16']:.1%} | {v['bf_err_16']:.2f} |\n" for key, v in grid.items()
        )
    stem.with_suffix(".md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
