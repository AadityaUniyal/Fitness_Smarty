"""Evaluate the weight forecast against simulated users whose truth is known.

    python -m eval.run_forecast_eval --set dev       # development: prints, writes nothing
    python -m eval.run_forecast_eval --set fresh     # the held-out run: writes results/forecast_eval.*

Seed sets: dev = 1000-1199 (all tuning), fresh = 80000-80499 (never used by any other evaluation; run once,
after every setting and the ship rule below were frozen).

Each user is coached by the adaptive policy for 6 weeks; the week-6 target is then held for 8 weeks, which is
the scenario the forecast describes ("if you keep this target"). The forecast is made from data up to the end
of week 5 and scored on every later weigh-in: interval coverage (does 80% of the data fall in the 80% band?),
absolute error, and CRPS (a proper score that rewards both accuracy and honest width). Two baselines use the
same weigh-ins but no food log: **no change** (today's level) and **extend the trend** (today's level plus the
recent slope, with its uncertainty growing with the horizon).
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from app.coach.expenditure import estimate_expenditure
from app.coach.forecast import Z_50, Z_80, Z_95, fit_level, forecast_weight
from app.coach.policies import (
    Policy,
    PolicyContext,
    adaptive_policy,
    profile_with_current_weight,
)
from app.coach.simulate import simulate_user
from app.coach.targets import WeeklyTarget

RESULTS = Path(__file__).parent / "results"
SEED_SETS = {"dev": range(1000, 1200), "fresh": range(80_000, 80_500)}

FORECAST_FROM_WEEK = 6
FORECAST_WEEKS = 8
HORIZON_BUCKETS = ((1, 14, "1-2 weeks"), (15, 28, "3-4 weeks"), (29, 56, "5-8 weeks"))

SHIP_RULE = """Fixed before the fresh run.
The forecast is shown in the app only if, on the fresh users, (1) its pooled 80% interval holds between 75% and
85% of later weigh-ins, and (2) its mean CRPS is lower than both weigh-in-only baselines, with the 95% CI of the
per-user paired difference below zero. If it fails and "extend the trend" passes both, that is shown instead."""


def _hold_after(week: int, policy: Policy) -> Policy:
    def held(ctx: PolicyContext) -> WeeklyTarget:
        return policy(ctx) if ctx.week <= week or ctx.previous is None else ctx.previous

    return held


@dataclass(frozen=True)
class Scored:
    days_ahead: int
    error: dict[str, float]
    crps: dict[str, float]
    z: dict[str, float]


def _crps_normal(y: float, mean: float, sd: float) -> float:
    z = (y - mean) / sd
    pdf = math.exp(-0.5 * z * z) / math.sqrt(2.0 * math.pi)
    cdf = 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))
    return sd * (z * (2.0 * cdf - 1.0) + 2.0 * pdf - 1.0 / math.sqrt(math.pi))


def forecast_user(seed: int) -> list[Scored]:
    weeks = FORECAST_FROM_WEEK + FORECAST_WEEKS
    result = simulate_user(seed, weeks, _hold_after(FORECAST_FROM_WEEK, adaptive_policy))
    as_of = result.start + timedelta(days=FORECAST_FROM_WEEK * 7 - 1)
    weights = {d: w for d, w in result.weigh_ins.items() if d <= as_of}
    intakes = {d: k for d, k in result.logged_intakes.items() if d <= as_of}
    profile = profile_with_current_weight(result.user.profile, weights)
    estimate = estimate_expenditure(profile, intakes, weights, as_of=as_of)
    daily_targets = {
        result.start + timedelta(days=i): float(result.targets[i // 7].calories) for i in range(FORECAST_FROM_WEEK * 7)
    }
    target = result.targets[FORECAST_FROM_WEEK].calories
    forecast = forecast_weight(profile, estimate, target, intakes, weights, daily_targets, as_of)
    level = fit_level(weights, as_of)
    if forecast is None or level is None:
        return []
    models: dict[str, Callable[[int], tuple[float, float]]] = {
        "forecast": forecast.predict,
        "no change": lambda h: (level.level_kg, math.hypot(level.level_se_kg, level.noise_sd_kg)),
        "extend the trend": lambda h: (
            level.level_kg + level.slope_kg_per_day * h,
            math.sqrt(level.level_se_kg**2 + (level.slope_se_kg_per_day * h) ** 2 + level.noise_sd_kg**2),
        ),
    }
    scored = []
    for day, y in sorted(result.weigh_ins.items()):
        h = (day - as_of).days
        if h < 1:
            continue
        preds = {name: fn(h) for name, fn in models.items()}
        scored.append(
            Scored(
                days_ahead=h,
                error={n: y - m for n, (m, _) in preds.items()},
                crps={n: _crps_normal(y, m, s) for n, (m, s) in preds.items()},
                z={n: (y - m) / s for n, (m, s) in preds.items()},
            )
        )
    return scored


def forecast_report(seeds: range) -> dict:
    per_user = [forecast_user(s) for s in seeds]
    per_user = [u for u in per_user if u]
    rows = [r for u in per_user for r in u]
    names = list(rows[0].crps)
    out: dict = {"users": len(per_user), "weigh_ins": len(rows), "models": {}}
    for name in names:
        model = {}
        for lo, hi, label in (*HORIZON_BUCKETS, (1, 56, "all")):
            sel = [r for r in rows if lo <= r.days_ahead <= hi]
            model[label] = {
                "n": len(sel),
                "cover50": _share(sel, lambda r, n=name: abs(r.z[n]) <= Z_50),
                "cover80": _share(sel, lambda r, n=name: abs(r.z[n]) <= Z_80),
                "cover95": _share(sel, lambda r, n=name: abs(r.z[n]) <= Z_95),
                "mae": statistics.mean(abs(r.error[name]) for r in sel),
                "bias": statistics.mean(r.error[name] for r in sel),
                "crps": statistics.mean(r.crps[name] for r in sel),
            }
        out["models"][name] = model
    for base in ("no change", "extend the trend"):
        diffs = [statistics.mean(r.crps["forecast"] - r.crps[base] for r in u) for u in per_user]
        mean = statistics.mean(diffs)
        half = 1.96 * statistics.stdev(diffs) / math.sqrt(len(diffs))
        out[f"crps_minus_{base}"] = {"mean": mean, "low": mean - half, "high": mean + half}
    return out


def _share(rows: list, pred: Callable) -> float:
    return sum(1 for r in rows if pred(r)) / len(rows) if rows else float("nan")


# ── Report ───────────────────────────────────────────────────────────────────────────────────────────


def ship_decision(fc: dict) -> dict:
    f_all = fc["models"]["forecast"]["all"]
    forecast_ok = 0.75 <= f_all["cover80"] <= 0.85 and all(
        fc[f"crps_minus_{b}"]["high"] < 0 for b in ("no change", "extend the trend")
    )
    trend_all = fc["models"]["extend the trend"]["all"]
    return {"forecast_ships": forecast_ok, "trend_baseline_calibrated": 0.75 <= trend_all["cover80"] <= 0.85}


def markdown(set_name: str, fc: dict, ship: dict) -> str:
    seeds = SEED_SETS[set_name]
    lines = [
        "# Weight forecast: simulation evaluation",
        "",
        f"Generated by `python -m eval.run_forecast_eval --set {set_name}` on simulated users "
        f"{seeds.start}-{seeds.stop - 1}. Method and scenarios: see the module docstring.",
        "",
        "## Ship rule",
        "",
        SHIP_RULE,
        "",
        "## Forecast",
        "",
        f"{fc['users']} users, {fc['weigh_ins']} later weigh-ins scored.",
        "",
        "| Model | Horizon | Weigh-ins | In 50% band | In 80% band | In 95% band | Mean abs error (kg) | Mean CRPS |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name, model in fc["models"].items():
        for label, m in model.items():
            lines.append(
                f"| {name} | {label} | {m['n']} | {m['cover50']:.0%} | {m['cover80']:.0%} | {m['cover95']:.0%} | "
                f"{m['mae']:.2f} | {m['crps']:.3f} |"
            )
    lines += [""]
    for base in ("no change", "extend the trend"):
        d = fc[f"crps_minus_{base}"]
        lines.append(
            f"- Forecast minus {base}, mean CRPS per user: {d['mean']:+.3f} "
            f"(95% CI {d['low']:+.3f} to {d['high']:+.3f})"
        )
    lines += [
        "",
        "## Ship decision",
        "",
        f"- Forecast: {'ships' if ship['forecast_ships'] else 'does not ship'}.",
        "",
        "## Limits",
        "",
        "- Simulated users only. The simulator's noise is AR(1) water plus spikes, under-reporting is a constant "
        "share and adherence noise is independent day to day; real people drift, travel and binge.",
        "- The forecast assumes the target is kept. Real users change targets and habits, so real coverage will be "
        "lower than in this scenario.",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=list(SEED_SETS), default="dev")
    args = ap.parse_args(argv)
    seeds = SEED_SETS[args.set]
    fc = forecast_report(seeds)
    ship = ship_decision(fc)
    md = markdown(args.set, fc, ship)
    print(md)
    if args.set == "fresh":
        RESULTS.mkdir(exist_ok=True)
        (RESULTS / "forecast_eval.json").write_text(
            json.dumps({"set": args.set, "forecast": fc, "ship": ship}, indent=1), encoding="utf-8"
        )
        (RESULTS / "forecast_eval.md").write_text(md, encoding="utf-8")


if __name__ == "__main__":
    main()
