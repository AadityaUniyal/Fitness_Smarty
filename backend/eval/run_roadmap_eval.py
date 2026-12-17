"""Evaluate the body model and roadmap against today's coach on simulated people (eval/ROADMAP_PROTOCOL.md).

Run from ``backend/``::

    python -m eval.run_roadmap_eval --seed-set dev        # development seeds 5000-5299 (tuning only)
    python -m eval.run_roadmap_eval --seed-set heldout    # held-out seeds 6000-6499, run once, after freezing

Writes ``eval/results/roadmap_eval_<seed-set>.md`` and ``.json``. Everything is seeded and paired: every method sees
the same people and the same daily noise.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import timedelta
from pathlib import Path

from app.coach.body import deurenberg_body_fat, estimate_body
from app.coach.policies import profile_with_current_weight
from app.coach.roadmap import BANDS, HEALTHY_KG, STRONG_BF_SLACK
from app.coach.roadmap_policies import POLICIES, make_v3_policy
from app.coach.simulate_body import BodySimResult, sample_body_user, simulate_body_user
from app.coach.targets import MAX_GAIN_FRACTION_PER_WEEK, MAX_LOSS_FRACTION_PER_WEEK, MIN_CALORIES
from eval.stats import cluster_bootstrap_diff, discordant, mcnemar_exact, wilson

WEEKS = 16
CHECKPOINTS = (4, 8, 12, 16)
Z80 = 1.2816
SEED_SETS = {"dev": range(5000, 5300), "heldout": range(6000, 6500)}
METHODS = ("fixed", "current", "weight_only", "v3")
SENSITIVITY = {
    "C=7": {"forbes_c": 7.0},
    "C=14": {"forbes_c": 14.0},
    "theta=0": {"theta": 0.0},
    "theta=1": {"theta": 1.0},
}
RESULTS_DIR = Path(__file__).parent / "results"


def outcome(result: BodySimResult) -> dict:
    user = result.user
    end = WEEKS * 7
    bf_end = result.true_body_fat(end)
    bf_start = result.true_body_fat(0)
    weight_end = result.fat[end] + result.lean[end]
    weight_start = result.fat[0] + result.lean[0]
    if user.look in BANDS:
        lo, hi = BANDS[user.look][user.profile.sex]
        miss = max(lo - bf_end, 0.0) + max(bf_end - hi, 0.0)
    elif user.look == "healthy":
        miss = max(abs(weight_end - weight_start) - HEALTHY_KG, 0.0) / weight_start
    else:
        miss = max(bf_end - (bf_start + STRONG_BF_SLACK), 0.0)
    unsafe = 0
    for week, target in enumerate(result.targets):
        w = result.fat[week * 7] + result.lean[week * 7]
        rate = target.applied_rate_kg_per_week
        too_fast = rate < -MAX_LOSS_FRACTION_PER_WEEK * w * 1.05 or rate > MAX_GAIN_FRACTION_PER_WEEK * w * 1.05
        if target.calories < MIN_CALORIES[user.profile.sex] or too_fast:
            unsafe += 1
    return {
        "success": miss < 1e-9,
        "miss": miss,
        "lean_change": result.lean[end] - result.lean[0],
        "unsafe_weeks": unsafe,
    }


def body_checks(result: BodySimResult) -> dict:
    """v3's body estimates at each checkpoint against the truth, plus a Deurenberg-only baseline."""
    user = result.user
    p = user.profile
    out = {}
    for week in CHECKPOINTS:
        day = week * 7
        as_of = result.start + timedelta(days=day - 1)
        weights = {d: w for d, w in result.weigh_ins.items() if d <= as_of}
        est = estimate_body(
            p,
            result.start,
            p.weight_kg,
            as_of,
            result.intakes,
            weights,
            result.body_fat_readings,
            result.training,
            experience=user.experience,
        )
        true_bf = result.true_body_fat(day)
        current = profile_with_current_weight(p, weights)
        deur = deurenberg_body_fat(p.sex, p.age, p.height_cm, current.weight_kg)
        out[week] = {
            "fm_err": abs(est.fm - result.fat[day]),
            "ffm_err": abs(est.ffm - result.lean[day]),
            "bf_err": abs(est.body_fat - true_bf),
            "deur_bf_err": abs(deur - true_bf),
            "covered": abs(est.body_fat - true_bf) <= Z80 * est.body_fat_sd,
        }
    return out


def run_seed(args: tuple[int, dict]) -> dict:
    seed, overrides = args
    user = sample_body_user(seed, **overrides)
    row = {"seed": seed, "look": user.look, "measures": user.body.measures, "methods": {}}
    for name in METHODS if not overrides else ("current", "v3"):
        policy = POLICIES[name]()
        result = simulate_body_user(seed, WEEKS, policy, user=user)
        row["methods"][name] = outcome(result)
        if name == "v3" and not overrides:
            row["body"] = body_checks(result)
    return row


def time_replans(seeds) -> list[float]:
    """Weekly re-plan time measured in one quiet process (worker processes compete for the CPU)."""
    timings: list[float] = []
    for seed in seeds:
        inner = make_v3_policy()

        def policy(ctx, inner=inner):
            t = time.perf_counter()
            out = inner(ctx)
            timings.append(time.perf_counter() - t)
            return out

        simulate_body_user(seed, WEEKS, policy)
    return timings


def share(rows: list[dict], method: str, key: str = "success") -> tuple[int, int]:
    vals = [r["methods"][method][key] for r in rows]
    return sum(vals), len(vals)


def summarise(rows: list[dict], sensitivity: dict[str, list[dict]], timings: list[float]) -> dict:
    summary: dict = {"n": len(rows), "methods": {}, "by_look": {}}
    for m in METHODS:
        k, n = share(rows, m)
        lo, hi = wilson(k, n)
        misses = [r["methods"][m]["miss"] for r in rows if not r["methods"][m]["success"]]
        lean = [r["methods"][m]["lean_change"] for r in rows if r["look"] in ("muscular", "fit")]
        summary["methods"][m] = {
            "in_band": k / n,
            "ci": [lo, hi],
            "median_miss_points": 100 * statistics.median(misses) if misses else 0.0,
            "mean_lean_change_muscular_fit": statistics.fmean(lean) if lean else 0.0,
            "unsafe_weeks": sum(r["methods"][m]["unsafe_weeks"] for r in rows),
        }
    for look in ("muscular", "fit", "slim", "strong", "healthy"):
        sub = [r for r in rows if r["look"] == look]
        if sub:
            summary["by_look"][look] = {m: share(sub, m)[0] / len(sub) for m in METHODS} | {"n": len(sub)}
    a = [r["methods"]["current"]["success"] for r in rows]
    b = [r["methods"]["v3"]["success"] for r in rows]
    only_current, only_v3 = discordant(a, b)
    diff, lo, hi = cluster_bootstrap_diff([([x], [y]) for x, y in zip(a, b, strict=True)], reps=10_000, seed=0)
    summary["v3_vs_current"] = {
        "difference": diff,
        "ci": [lo, hi],
        "only_current": only_current,
        "only_v3": only_v3,
        "mcnemar_p": mcnemar_exact(only_current, only_v3),
    }
    body: dict = {}
    for week in CHECKPOINTS:
        checks = [r["body"][week] for r in rows]
        measured = [r["body"][week] for r in rows if r["measures"]]
        body[week] = {
            "fm_mae": statistics.fmean(c["fm_err"] for c in checks),
            "ffm_mae": statistics.fmean(c["ffm_err"] for c in checks),
            "bf_mae_points": 100 * statistics.fmean(c["bf_err"] for c in checks),
            "bf_mae_points_measuring": 100 * statistics.fmean(c["bf_err"] for c in measured) if measured else None,
            "deurenberg_bf_mae_points": 100 * statistics.fmean(c["deur_bf_err"] for c in checks),
            "coverage_80": statistics.fmean(1.0 if c["covered"] else 0.0 for c in checks),
        }
    summary["body"] = body
    times = sorted(timings)
    summary["replan_ms"] = {
        "median": 1000 * statistics.median(times),
        "p95": 1000 * times[int(0.95 * (len(times) - 1))],
    }
    summary["sensitivity"] = {
        name: {m: share(rs, m)[0] / len(rs) for m in ("current", "v3")} for name, rs in sensitivity.items()
    }
    return summary


def markdown(summary: dict, seed_set: str) -> str:
    lines = [
        f"# Roadmap evaluation: {seed_set} seeds ({summary['n']} simulated people, {WEEKS} weeks)",
        "",
        "Protocol: `eval/ROADMAP_PROTOCOL.md`. Generated by `python -m eval.run_roadmap_eval`.",
        "",
        "## Main metric: true body fat inside the look's band at week 16",
        "",
        "| Method | In band | 95% CI | Median miss (points) | Lean change, muscular+fit (kg) | Unsafe weeks |",
        "|---|---|---|---|---|---|",
    ]
    for m, s in summary["methods"].items():
        lines.append(
            f"| {m} | {s['in_band']:.1%} | {s['ci'][0]:.1%}–{s['ci'][1]:.1%} | {s['median_miss_points']:.1f} | "
            f"{s['mean_lean_change_muscular_fit']:+.2f} | {s['unsafe_weeks']} |"
        )
    c = summary["v3_vs_current"]
    lines += [
        "",
        f"**v3 minus current coach:** {c['difference']:+.1%} "
        f"(95% bootstrap CI {c['ci'][0]:+.1%} to {c['ci'][1]:+.1%}); "
        f"in band only under current {c['only_current']}, only under v3 {c['only_v3']}, exact McNemar p = "
        f"{c['mcnemar_p']:.3g}.",
        "",
        "## By look",
        "",
        "| Look | n | " + " | ".join(METHODS) + " |",
        "|---|---|" + "---|" * len(METHODS),
    ]
    for look, s in summary["by_look"].items():
        lines.append(f"| {look} | {s['n']} | " + " | ".join(f"{s[m]:.0%}" for m in METHODS) + " |")
    lines += [
        "",
        "## Body model (v3)",
        "",
        "| Week | Fat mass MAE (kg) | Lean mass MAE (kg) | Body fat MAE (points) | Same, people who measure | "
        "Deurenberg only | 80% range coverage |",
        "|---|---|---|---|---|---|---|",
    ]
    for week, b in summary["body"].items():
        measuring = f"{b['bf_mae_points_measuring']:.2f}" if b["bf_mae_points_measuring"] is not None else "–"
        lines.append(
            f"| {week} | {b['fm_mae']:.2f} | {b['ffm_mae']:.2f} | {b['bf_mae_points']:.2f} | {measuring} | "
            f"{b['deurenberg_bf_mae_points']:.2f} | {b['coverage_80']:.0%} |"
        )
    r = summary["replan_ms"]
    lines += [
        "",
        f"**Weekly re-plan time** (one process, 20 people x 16 weeks): median {r['median']:.1f} ms, "
        f"95th percentile {r['p95']:.1f} ms.",
        "",
    ]
    lines += ["## Sensitivity (main metric)", "", "| Hidden truth | current | v3 |", "|---|---|---|"]
    for name, s in summary["sensitivity"].items():
        lines.append(f"| {name} | {s['current']:.1%} | {s['v3']:.1%} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed-set", choices=sorted(SEED_SETS), default="dev")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    parser.add_argument("--limit", type=int, default=None, help="first N seeds only (quick development runs)")
    parser.add_argument("--no-sensitivity", action="store_true")
    args = parser.parse_args()
    seeds = list(SEED_SETS[args.seed_set])[: args.limit]
    with ProcessPoolExecutor(args.workers) as pool:
        rows = list(pool.map(run_seed, [(s, {}) for s in seeds], chunksize=4))
        sensitivity = {}
        if not args.no_sensitivity:
            for name, override in SENSITIVITY.items():
                sensitivity[name] = list(pool.map(run_seed, [(s, override) for s in seeds], chunksize=4))
    summary = summarise(rows, sensitivity, time_replans(seeds[:20]))
    RESULTS_DIR.mkdir(exist_ok=True)
    stem = RESULTS_DIR / f"roadmap_eval_{args.seed_set}"
    if args.limit:
        stem = RESULTS_DIR / f"roadmap_eval_{args.seed_set}_first{args.limit}"
    stem.with_suffix(".json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    stem.with_suffix(".md").write_text(markdown(summary, args.seed_set), encoding="utf-8")
    print(markdown(summary, args.seed_set))


if __name__ == "__main__":
    main()
