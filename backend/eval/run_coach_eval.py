"""Offline evaluation of the adaptive calorie coach on simulated users.

Run from ``backend/``::

    python -m eval.run_coach_eval                       # all seed sets, writes eval/results/
    python -m eval.run_coach_eval --seed-sets dev --out-dir /tmp/dev   # development only

Simulates ``N_USERS`` users for ``WEEKS`` weeks under each policy (same users, same noise:
a paired comparison) and writes ``coach_eval.md`` and ``coach_eval.json``. Everything is
seeded, so re-running reproduces the numbers exactly (also with several worker processes).

Seed sets (see ``SEED_SETS``): development and all tuning used ``dev`` only; ``previous_heldout``
was the held-out set of the earlier report and has been looked at, so it is reported but not used
for decisions; ``fresh_heldout`` was run once, after every coach setting was frozen, and is the set the
main results use.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from app.coach.expenditure import estimate_expenditure
from app.coach.policies import (
    Estimator,
    Policy,
    make_adaptive_policy,
    make_weight_feedback_policy,
    profile_with_current_weight,
    static_formula_policy,
    weekly_formula_policy,
)
from app.coach.simulate import SimResult, sample_user, simulate_user

N_USERS = 500
WEEKS = 12
DEV_SEEDS = (1000, 1499)
EVAL_FROM_WEEK = 4  # achieved rate measured over weeks 5-12 (days 28..84)
CHECKPOINT_WEEKS = (4, 8, 12)
WITHIN_KG_PER_WEEK = 0.1
RESULTS_DIR = Path(__file__).parent / "results"


@dataclass(frozen=True)
class SeedSet:
    first: int
    n: int
    role: str

    @property
    def seeds(self) -> range:
        return range(self.first, self.first + self.n)

    @property
    def label(self) -> str:
        return f"{self.first}-{self.first + self.n - 1}"


SEED_SETS: dict[str, SeedSet] = {
    "fresh_heldout": SeedSet(
        70_000,
        N_USERS,
        "Fresh held-out set, never used before. Run once, after every coach setting was frozen. "
        "The main results use only these users.",
    ),
    "previous_heldout": SeedSet(
        50_000,
        N_USERS,
        "Held-out set of the earlier report, so it has already been looked at. Reported for "
        "comparison only; not used for any decision.",
    ),
    "dev": SeedSet(
        DEV_SEEDS[0],
        DEV_SEEDS[1] - DEV_SEEDS[0] + 1,
        "Development set. All estimator development and tuning used only these users.",
    ),
}
PRIMARY_SET = "fresh_heldout"

ESTIMATORS: dict[str, Estimator] = {"ols": estimate_expenditure}
ESTIMATOR_LABELS = {"ols": "Regression (current)"}

DEFAULT_POLICY = "adaptive_ols"
POLICIES: dict[str, Policy] = {
    "A_static_formula": static_formula_policy,
    "B_weekly_formula": weekly_formula_policy,
    DEFAULT_POLICY: make_adaptive_policy(estimator=estimate_expenditure),
    "adaptive_ols_42d": make_adaptive_policy(window_days=42, estimator=estimate_expenditure),
    # Added after the audit of 2026-12-15, once every coach choice was frozen; not used for any decision.
    "C_weight_feedback": make_weight_feedback_policy(),
    "C_weight_feedback_floor25": make_weight_feedback_policy(deficit_floor=True),
}
POLICY_LABELS = {
    "A_static_formula": "A: static formula",
    "B_weekly_formula": "B: weekly formula",
    DEFAULT_POLICY: "Adaptive, regression estimator (28-day window, current default)",
    "adaptive_ols_42d": "Adaptive, regression estimator (42-day window)",
    "C_weight_feedback": "C: weight-only controller (sex-based floor only)",
    "C_weight_feedback_floor25": "C: weight-only controller (coach's 25%-deficit floor)",
}


@dataclass(frozen=True)
class OutcomeRow:
    """Per-user, per-policy outcome."""

    seed: int
    goal_kind: str
    goal_rate: float
    achieved_rate: float
    hit_floor: bool
    under_report_bucket: str

    @property
    def abs_error(self) -> float:
        return abs(self.achieved_rate - self.goal_rate)


@dataclass(frozen=True)
class EstimateRow:
    """One estimator checkpoint compared to the hidden truth."""

    seed: int
    estimator: str
    week: int
    has_data: bool
    error: float  # estimate - effective true TDEE (logged units)
    perfect_data_error: float  # estimate - what noise-free data would give
    formula_error: float  # formula prior - effective true TDEE
    sd: float
    confidence: str
    coverage_bucket: str
    weigh_schedule: str
    under_report_bucket: str


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed-sets", nargs="+", choices=list(SEED_SETS), default=list(SEED_SETS))
    parser.add_argument("--out-dir", type=Path, default=RESULTS_DIR)
    parser.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    args = parser.parse_args(argv)

    report = {
        "config": {
            "n_users_per_set": N_USERS,
            "weeks": WEEKS,
            "seed_sets": {
                name: {"seeds": SEED_SETS[name].label, "role": SEED_SETS[name].role} for name in args.seed_sets
            },
            "achieved_rate_window": f"weeks {EVAL_FROM_WEEK + 1}-{WEEKS}, true tissue mass",
            "within_kg_per_week": WITHIN_KG_PER_WEEK,
        },
        "results": {name: evaluate(SEED_SETS[name].seeds, args.workers) for name in args.seed_sets},
    }
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "coach_eval.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (args.out_dir / "coach_eval.md").write_text(_markdown(report), encoding="utf-8")
    print(f"Wrote {args.out_dir / 'coach_eval.md'} and coach_eval.json")


def evaluate(seeds: range, workers: int = 1) -> dict:
    """Run every policy and the estimator on ``seeds`` and summarise."""
    if workers > 1:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            per_seed = list(pool.map(_run_seed, seeds, chunksize=8))
    else:
        per_seed = [_run_seed(s) for s in seeds]
    outcomes: dict[str, list[OutcomeRow]] = {name: [] for name in POLICIES}
    estimates: dict[str, list[EstimateRow]] = {name: [] for name in ESTIMATORS}
    for seed_outcomes, seed_estimates in per_seed:
        for name, row in seed_outcomes.items():
            outcomes[name].append(row)
        for row in seed_estimates:
            estimates[row.estimator].append(row)

    return {
        "seeds": [seeds[0], seeds[-1]],
        "population": _population(seeds),
        "policies": {name: _policy_metrics(rows) for name, rows in outcomes.items()},
        "policies_no_floor": _no_floor_metrics(outcomes),
        "paired_vs_default": {
            name: _paired(outcomes[DEFAULT_POLICY], rows) for name, rows in outcomes.items() if name != DEFAULT_POLICY
        },
        "estimator": {name: _estimator_metrics(rows) for name, rows in estimates.items()},
    }


# --------------------------------------------------------------------------- simulation


def _run_seed(seed: int) -> tuple[dict[str, OutcomeRow], list[EstimateRow]]:
    outcomes, estimates = {}, []
    for name, policy in POLICIES.items():
        result = simulate_user(seed, WEEKS, policy)
        outcomes[name] = _outcome(seed, result)
        if name == DEFAULT_POLICY:
            for est_name, estimator in ESTIMATORS.items():
                estimates.extend(_estimate_rows(seed, result, est_name, estimator))
    return outcomes, estimates


def _outcome(seed: int, result: SimResult) -> OutcomeRow:
    goal = result.user.goal
    sign = {"lose": -1.0, "maintain": 0.0, "gain": 1.0}[goal.kind]
    start_day, end_day = EVAL_FROM_WEEK * 7, WEEKS * 7
    achieved = (result.tissue_kg[end_day] - result.tissue_kg[start_day]) / (WEEKS - EVAL_FROM_WEEK)
    return OutcomeRow(
        seed=seed,
        goal_kind=goal.kind,
        goal_rate=sign * goal.rate_kg_per_week,
        achieved_rate=achieved,
        hit_floor=any(t.hit_floor for t in result.targets),
        under_report_bucket=_under_report_bucket(result.user.truth.under_report),
    )


def _estimate_rows(seed: int, result: SimResult, est_name: str, estimator: Estimator) -> list[EstimateRow]:
    truth = result.user.truth
    coverage = len(result.logged_intakes) / len(result.true_tdee)
    rows = []
    for week in CHECKPOINT_WEEKS:
        last_day = week * 7 - 1
        as_of = result.start + timedelta(days=last_day)
        weights = {d: w for d, w in result.weigh_ins.items() if d <= as_of}
        intakes = {d: v for d, v in result.logged_intakes.items() if d <= as_of}
        profile = profile_with_current_weight(result.user.profile, weights)
        est = estimator(profile, intakes, weights, as_of=as_of)
        first_day = max(0, last_day - est.window_days + 1)
        effective = result.effective_tdee(first_day, last_day)
        rows.append(
            EstimateRow(
                seed=seed,
                estimator=est_name,
                week=week,
                has_data=est.data_tdee is not None,
                error=est.tdee - effective,
                perfect_data_error=est.tdee - result.perfect_data_tdee(first_day, last_day),
                formula_error=est.prior_tdee - effective,
                sd=est.sd,
                confidence=est.confidence,
                coverage_bucket=_bucket(coverage, [(0.75, "60-75%"), (0.90, "75-90%")], "90-100%"),
                weigh_schedule=truth.weigh_schedule,
                under_report_bucket=_under_report_bucket(truth.under_report),
            )
        )
    return rows


def _under_report_bucket(under_report: float) -> str:
    return _bucket(under_report, [(0.10, "0-10%"), (0.20, "10-20%")], "20-30%")


def _bucket(value: float, edges: list[tuple[float, str]], last: str) -> str:
    for upper, label in edges:
        if value < upper:
            return label
    return last


# --------------------------------------------------------------------------- metrics


def _population(seeds: Iterable[int]) -> dict:
    users = [sample_user(s) for s in seeds]

    def share(pred: Callable) -> float:
        return round(100.0 * sum(1 for u in users if pred(u)) / len(users), 1)

    return {
        "goal_lose_pct": share(lambda u: u.goal.kind == "lose"),
        "goal_maintain_pct": share(lambda u: u.goal.kind == "maintain"),
        "goal_gain_pct": share(lambda u: u.goal.kind == "gain"),
        "female_pct": share(lambda u: u.profile.sex == "female"),
        "weigh_daily_pct": share(lambda u: u.truth.weigh_schedule == "daily"),
        "weigh_3x_week_pct": share(lambda u: u.truth.weigh_schedule == "3x_week"),
        "weigh_weekly_pct": share(lambda u: u.truth.weigh_schedule == "weekly"),
    }


def _policy_metrics(rows: list[OutcomeRow]) -> dict:
    metrics = _rate_metrics(rows)
    metrics["floor_hit_pct"] = _pct(sum(r.hit_floor for r in rows), len(rows))
    metrics["floor_hit_pct_by_under_report"] = {
        bucket: _pct(sum(r.hit_floor for r in group), len(group))
        for bucket, group in sorted(_group_by(rows, lambda r: r.under_report_bucket).items())
    }
    losers = [r for r in rows if r.goal_kind == "lose"]
    metrics["lose_mae_by_floor"] = {
        label: _rate_metrics(group) if group else None
        for label, group in (
            ("hit_floor", [r for r in losers if r.hit_floor]),
            ("never_hit_floor", [r for r in losers if not r.hit_floor]),
        )
    }
    metrics["by_goal"] = {
        kind: _rate_metrics([r for r in rows if r.goal_kind == kind]) for kind in ("lose", "maintain", "gain")
    }
    return metrics


def _rate_metrics(rows: list[OutcomeRow]) -> dict:
    errors = [r.abs_error for r in rows]
    return {
        "n": len(rows),
        "mae_kg_per_week": round(statistics.fmean(errors), 3),
        "median_abs_error_kg_per_week": round(statistics.median(errors), 3),
        "within_pct": _pct(sum(e <= WITHIN_KG_PER_WEEK for e in errors), len(errors)),
        "mean_signed_error_kg_per_week": round(statistics.fmean(r.achieved_rate - r.goal_rate for r in rows), 3),
    }


def _no_floor_metrics(outcomes: dict[str, list[OutcomeRow]]) -> dict:
    """Metrics restricted to users for whom no policy ever hit the calorie floor."""
    floored = {r.seed for rows in outcomes.values() for r in rows if r.hit_floor}
    return {name: _rate_metrics([r for r in rows if r.seed not in floored]) for name, rows in outcomes.items()}


def _paired_raw(a_rows: list[OutcomeRow], b_rows: list[OutcomeRow]) -> tuple[float, float, float, float]:
    """Mean of per-user (|error| under a) - (|error| under b), its 95% CI, and share where a is closer."""
    diffs = [a.abs_error - b.abs_error for a, b in zip(a_rows, b_rows, strict=True)]
    mean = statistics.fmean(diffs)
    half_width = 1.96 * statistics.stdev(diffs) / math.sqrt(len(diffs))
    return mean, mean - half_width, mean + half_width, _pct(sum(d < 0 for d in diffs), len(diffs))


def _paired(a_rows: list[OutcomeRow], b_rows: list[OutcomeRow]) -> dict:
    mean, low, high, a_better = _paired_raw(a_rows, b_rows)
    return {
        "mean_diff_kg_per_week": round(mean, 4),
        "ci95": [round(low, 4), round(high, 4)],
        "first_better_pct": a_better,
    }


def _estimator_metrics(rows: list[EstimateRow]) -> dict:
    by_week = {}
    for week in CHECKPOINT_WEEKS:
        week_rows = [r for r in rows if r.week == week]
        by_week[str(week)] = {
            "overall": _error_summary(week_rows),
            "by_coverage": _grouped(week_rows, lambda r: r.coverage_bucket),
            "by_weigh_schedule": _grouped(week_rows, lambda r: r.weigh_schedule),
            "by_under_report": _grouped(week_rows, lambda r: r.under_report_bucket),
            "by_confidence": _grouped(week_rows, lambda r: r.confidence),
        }
    return {"by_week": by_week, "pooled": _error_summary(rows)}


def _grouped(rows: list[EstimateRow], key: Callable[[EstimateRow], str]) -> dict:
    return {k: _error_summary(v) for k, v in sorted(_group_by(rows, key).items())}


def _group_by(rows: list, key: Callable) -> dict[str, list]:
    groups: dict[str, list] = {}
    for r in rows:
        groups.setdefault(key(r), []).append(r)
    return groups


def _error_summary(rows: list[EstimateRow]) -> dict:
    return {
        "n": len(rows),
        "mae_kcal": round(statistics.fmean(abs(r.error) for r in rows), 1),
        "bias_kcal": round(statistics.fmean(r.error for r in rows), 1),
        "formula_mae_kcal": round(statistics.fmean(abs(r.formula_error) for r in rows), 1),
        "mae_vs_perfect_data_kcal": round(statistics.fmean(abs(r.perfect_data_error) for r in rows), 1),
        "bias_vs_perfect_data_kcal": round(statistics.fmean(r.perfect_data_error for r in rows), 1),
        "with_data_pct": _pct(sum(r.has_data for r in rows), len(rows)),
        "within_1sd_pct": _pct(sum(abs(r.error) <= r.sd for r in rows), len(rows)),
        "within_2sd_pct": _pct(sum(abs(r.error) <= 2 * r.sd for r in rows), len(rows)),
        "mean_reported_sd_kcal": round(statistics.fmean(r.sd for r in rows), 1),
        "high_confidence_pct": _pct(sum(r.confidence == "high" for r in rows), len(rows)),
    }


def _pct(count: float, total: int) -> float:
    return round(100.0 * count / total, 1) if total else 0.0


# --------------------------------------------------------------------------- report


def _markdown(report: dict) -> str:
    cfg, results = report["config"], report["results"]
    primary = PRIMARY_SET if PRIMARY_SET in results else next(iter(results))
    r = results[primary]
    lines = [
        "# Adaptive calorie coach - simulation evaluation",
        "",
        "Generated by `python -m eval.run_coach_eval` (from `backend/`). Fully seeded; re-running "
        "reproduces these numbers.",
        "",
    ]
    lines += _seed_section(cfg, primary, r)
    lines += _headline(r, primary)
    lines += _goal_table(r["policies"])
    lines += _no_floor_table(r["policies_no_floor"])
    lines += _estimator_section(r["estimator"])
    lines += _other_sets(results, primary)
    lines += _shortfalls(r)
    lines += _LIMITATIONS
    return "\n".join(lines) + "\n"


def _seed_section(cfg: dict, primary: str, r: dict) -> list[str]:
    pop = r["population"]
    lines = [
        "## Which simulated users were used for what",
        "",
        "| Seed set | Seeds | Role |",
        "|---|---|---|",
    ]
    for name, info in cfg["seed_sets"].items():
        lines.append(f"| {name} | {info['seeds']} | {info['role']} |")
    lines += [
        "",
        f"Seeds {DEV_SEEDS[0]}-{DEV_SEEDS[1]} were used while developing the regression estimator, where "
        "they revealed over-confident intervals and a pull towards the formula. Three estimator constants "
        "changed as a result (typical scale noise 0.5 -> 0.6 kg, logging uncertainty on the formula "
        "10% -> 15%, small-sample correction of weigh-in autocorrelation). Seeds 50000-50499 were not "
        "looked at before those choices were fixed; they were the held-out set of the previous report.",
        "",
        f"Main results below are for the **{primary}** set (seeds {cfg['seed_sets'][primary]['seeds']}): "
        f"{N_USERS} simulated users, {cfg['weeks']} weeks each, every user run under every policy with "
        f"identical noise (paired comparison). Goals: {pop['goal_lose_pct']}% lose, "
        f"{pop['goal_maintain_pct']}% maintain, {pop['goal_gain_pct']}% gain. Weigh-ins: "
        f"{pop['weigh_daily_pct']}% daily, {pop['weigh_3x_week_pct']}% 3x/week, {pop['weigh_weekly_pct']}% "
        f"weekly. Achieved rate = change in the simulator's true tissue mass over "
        f"{cfg['achieved_rate_window'].split(',')[0]} (no scale noise), compared with the goal rate.",
    ]
    return lines


def _headline(r: dict, primary: str) -> list[str]:
    lines = [
        "",
        f"## Headline ({primary}): did users lose/gain at the rate they asked for?",
        "",
        "| Policy | MAE vs goal (kg/wk) | Median abs error | Within ±0.1 kg/wk "
        "| Mean signed error | Target hit floor |",
        "|---|---|---|---|---|---|",
    ]
    for name, m in r["policies"].items():
        lines.append(
            f"| {POLICY_LABELS[name]} | {m['mae_kg_per_week']:.3f} | "
            f"{m['median_abs_error_kg_per_week']:.3f} | {m['within_pct']:.1f}% | "
            f"{m['mean_signed_error_kg_per_week']:+.3f} | {m['floor_hit_pct']:.1f}% |"
        )
    lines += [
        "",
        "Paired difference in absolute error, current default (regression) minus each other policy "
        "(negative = current default better).",
        "",
    ]
    for name, d in r["paired_vs_default"].items():
        lines.append(
            f"- vs {POLICY_LABELS[name]}: {d['mean_diff_kg_per_week']:+.3f} kg/wk "
            f"(95% CI {d['ci95'][0]:+.3f} to {d['ci95'][1]:+.3f}); current default closer to goal for "
            f"{d['first_better_pct']:.1f}% of users."
        )
    return lines


def _goal_table(policies: dict) -> list[str]:
    lines = [
        "",
        "## By goal type (MAE kg/wk, within ±0.1)",
        "",
        "| Policy | Lose | Maintain | Gain |",
        "|---|---|---|---|",
    ]
    for name, m in policies.items():
        cells = [
            f"{m['by_goal'][k]['mae_kg_per_week']:.3f} ({m['by_goal'][k]['within_pct']:.0f}%)"
            for k in ("lose", "maintain", "gain")
        ]
        lines.append(f"| {POLICY_LABELS[name]} | " + " | ".join(cells) + " |")
    return lines


def _no_floor_table(no_floor: dict) -> list[str]:
    n = next(iter(no_floor.values()))["n"]
    lines = [
        "",
        f"## Users for whom no policy hit the calorie floor (n={n})",
        "",
        "| Policy | MAE vs goal (kg/wk) | Within ±0.1 kg/wk | Mean signed error |",
        "|---|---|---|---|",
    ]
    for name, m in no_floor.items():
        lines.append(
            f"| {POLICY_LABELS[name]} | {m['mae_kg_per_week']:.3f} | {m['within_pct']:.1f}% | "
            f"{m['mean_signed_error_kg_per_week']:+.3f} |"
        )
    return lines


def _estimator_section(estimator: dict) -> list[str]:
    lines = [
        "",
        "## Expenditure estimate vs truth (28-day window)",
        "",
        "The estimator is applied to the logs and weigh-ins produced under the current default adaptive "
        "coach. Truth is the simulator's mean true TDEE over the estimate's 28-day window, "
        "scaled into *logged units* (x (1 - under-reporting)), because that is what a log-based estimate "
        "should recover. 'Formula MAE' is the Mifflin-St Jeor x activity prior against the same truth. "
        "Calibration = share of users whose truth lies within the reported ±1 sd / ±2 sd (ideal for a "
        "normal error: 68% / 95%).",
        "",
        "Second reference ('vs perfect data'): with noise-free data a log-based estimate converges "
        "to TDEE - under-reporting x actual intake, because weight change is measured in true "
        "calories while intake is logged. It differs from the first truth by under-reporting x "
        "deficit (positive for losers, negative for gainers). That gap is by design: it cancels "
        "when the coach subtracts the goal deficit, so it does not make targets wrong. Error against "
        "this reference isolates noise, the kcal/kg mismatch and the pull towards the formula.",
        "",
        "| Week | Estimator | MAE (kcal/day) | Bias | MAE vs perfect data | Bias vs perfect data | Formula MAE "
        "| Has data estimate | Within ±1 sd | Within ±2 sd | Mean reported sd | High confidence |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for week in CHECKPOINT_WEEKS:
        for name in ESTIMATORS:
            o = estimator[name]["by_week"][str(week)]["overall"]
            lines.append(
                f"| {week} | {ESTIMATOR_LABELS[name]} | {o['mae_kcal']:.0f} | {o['bias_kcal']:+.0f} | "
                f"{o['mae_vs_perfect_data_kcal']:.0f} | {o['bias_vs_perfect_data_kcal']:+.0f} | "
                f"{o['formula_mae_kcal']:.0f} | {o['with_data_pct']:.0f}% | {o['within_1sd_pct']:.0f}% | "
                f"{o['within_2sd_pct']:.0f}% | {o['mean_reported_sd_kcal']:.0f} | {o['high_confidence_pct']:.0f}% |"
            )
    for title, key in (
        ("logging coverage (share of days logged)", "by_coverage"),
        ("weigh-in frequency", "by_weigh_schedule"),
        ("under-reporting", "by_under_report"),
        ("reported confidence", "by_confidence"),
    ):
        lines += ["", f"### MAE (kcal/day) by {title}", ""]
        groups = sorted({g for est in estimator.values() for block in est["by_week"].values() for g in block[key]})
        lines.append("| Week | Estimator | " + " | ".join(groups) + " |")
        lines.append("|---" * (len(groups) + 2) + "|")
        for week in CHECKPOINT_WEEKS:
            for name in ESTIMATORS:
                block = estimator[name]["by_week"][str(week)][key]
                cells = [f"{block[g]['mae_kcal']:.0f} (n={block[g]['n']})" if g in block else "-" for g in groups]
                lines.append(f"| {week} | {ESTIMATOR_LABELS[name]} | " + " | ".join(cells) + " |")
    return lines


def _other_sets(results: dict, primary: str) -> list[str]:
    others = [name for name in results if name != primary]
    if not others:
        return []
    lines = [
        "",
        "## Same comparison on the other seed sets",
        "",
        "| Seed set | MAE vs goal: " + " / ".join(POLICY_LABELS[p].split(" (")[0] for p in POLICIES) + " "
        "| Estimate MAE wk 4/8/12 (kcal/day) | Within ±1 sd, wk 12 |",
        "|---|---|---|---|",
    ]
    for name in others:
        r = results[name]
        est = r["estimator"]["ols"]["by_week"]
        maes = " / ".join(f"{r['policies'][p]['mae_kg_per_week']:.3f}" for p in POLICIES)
        wk = " / ".join(f"{est[str(w)]['overall']['mae_kcal']:.0f}" for w in CHECKPOINT_WEEKS)
        lines.append(
            f"| {name} ({r['seeds'][0]}-{r['seeds'][1]}) | {maes} | {wk} | "
            f"{est['12']['overall']['within_1sd_pct']:.0f}% |"
        )
    return lines


def _shortfalls(r: dict) -> list[str]:
    """Where the current default adaptive coach does not deliver, with numbers from this run."""
    pol, est = r["policies"], r["estimator"]["ols"]["by_week"]
    adaptive, static = pol[DEFAULT_POLICY], pol["A_static_formula"]
    w4 = est["4"]
    weekly_w4 = w4["by_weigh_schedule"].get("weekly", {}).get("mae_kcal", float("nan"))
    daily_w4 = w4["by_weigh_schedule"].get("daily", {}).get("mae_kcal", float("nan"))
    by_bias = adaptive["floor_hit_pct_by_under_report"]
    floor_split = adaptive["lose_mae_by_floor"]
    floor_text = ", ".join(f"{pct:.0f}% at {bucket} under-reporting" for bucket, pct in by_bias.items())
    split_text = ""
    if floor_split["hit_floor"] and floor_split["never_hit_floor"]:
        split_text = (
            f" Among weight-loss users, MAE is {floor_split['hit_floor']['mae_kg_per_week']:.2f} kg/wk "
            f"for those who hit the floor (n={floor_split['hit_floor']['n']}) vs "
            f"{floor_split['never_hit_floor']['mae_kg_per_week']:.2f} for those who did not "
            f"(n={floor_split['never_hit_floor']['n']})."
        )
    return [
        "",
        "## Where the current adaptive coach falls short",
        "",
        f"- **Calorie floor.** {adaptive['floor_hit_pct']:.0f}% of users hit the floor at least once "
        f"with the adaptive coach vs {static['floor_hit_pct']:.0f}% with the static formula. The "
        "floor (max of 1,200/1,500 kcal and 75% of estimated burn, i.e. at most a 25% deficit) "
        "binds mainly for faster weight-loss goals that would need a bigger deficit, and for "
        "lighter people near the absolute minimum. It binds more often under the adaptive coach "
        "because its targets are in logged calories, which are lower for under-reporters "
        f"({floor_text})."
        f"{split_text} This is a deliberate safety trade-off: the app cannot tell under-reporting "
        "apart from a genuinely low burn. (An earlier floor at resting burn (BMR) bound slightly "
        "more often (56%) and gave larger errors (MAE 0.27 vs 0.22 kg/wk) on seeds 50000-50499; it was "
        "replaced after that evaluation.)",
        f"- **Residual pull towards the formula.** Against the perfect-data reference the estimate is "
        f"biased by about {w4['overall']['bias_vs_perfect_data_kcal']:+.0f} kcal/day at week 4 and "
        f"{est['12']['overall']['bias_vs_perfect_data_kcal']:+.0f} at week 12, and users still drift "
        f"above their goal rate (mean signed error {adaptive['mean_signed_error_kg_per_week']:+.3f} "
        "kg/wk; the 150 kcal/week smoothing also slows the catch-up). The formula predicts true burn, "
        "which is above logged-units burn for under-reporters, so blending it in pulls estimates up. "
        "A longer window (42 days, see headline table) reduces this at the cost of reacting more "
        "slowly to real changes.",
        f"- **Weekly weigh-ins.** At week 4 the estimate's MAE is {weekly_w4:.0f} kcal/day for weekly "
        f"weighers vs {daily_w4:.0f} for daily weighers: four readings cannot separate trend from "
        "water noise well, so the estimate leans on the formula for longer.",
        f"- **Intervals are somewhat over-confident.** {est['12']['overall']['within_1sd_pct']:.0f}% of "
        f"truths fall within ±1 sd and {est['12']['overall']['within_2sd_pct']:.0f}% within ±2 sd at "
        "week 12 (ideal 68% / 95%). The bias above is part of the reason, and so are water spikes and "
        "the energy density of weight change varying between users.",
        "- **Early weeks.** Glycogen and water shifts at the start of a deficit or surplus inflate "
        "the measured rate in the first 1-2 weeks, which biases the first data-based estimates.",
    ]


_LIMITATIONS = [
    "",
    "## Limitations",
    "",
    "- This is a simulation, not clinical validation. Results show the methods behave sensibly "
    "under the stated assumptions; they are not evidence of real-world accuracy.",
    "- Simulator assumptions (all chosen by us, not fitted to data): energy per kg of weight change "
    "6,000-8,500 kcal; resting-rate deviation from Mifflin-St Jeor sd 7%; true activity factor "
    "log-normal around the reported bucket (sd ~10%, ~3% lower on average); adaptive thermogenesis "
    "up to 5%; AR(1) water noise sd 0.3-0.9 kg with spikes; glycogen shift up to 1.2 kg early in a "
    "diet; under-reporting 0-30%; 0-40% of days unlogged; adherence noise 5-15%/day.",
    "- Unlogged days are missing at random in the simulator. Real users often skip logging on "
    "high-intake days, which would bias any log-based estimate low; the estimator only widens its "
    "uncertainty for low coverage, it cannot remove that bias.",
    "- Users are perfectly persistent for 12 weeks (no drop-out, no goal changes, no holidays) and "
    "under-reporting is constant per user. Real logging behaviour drifts.",
    "- Achieved rate is measured on true tissue mass, which a real app cannot observe.",
    "- The baselines share the adaptive coach's safety rules (rate caps, floor, smoothing), so the "
    "comparison isolates the expenditure estimate, not the whole product.",
]


if __name__ == "__main__":
    main()
