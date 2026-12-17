"""Offline evaluation of the personal performance model (eval/PERFORMANCE_PROTOCOL.md).

    python -m eval.run_performance_eval --set dev --fit-prior   # empirical-Bayes prior from development lifters
    python -m eval.run_performance_eval --set dev               # as often as needed (tuning allowed)
    python -m eval.run_performance_eval --set fresh             # once, after the model and this script are frozen

Lifters are simulated (see the protocol for every assumption). The main scenario's fatigue is delayed and
saturating, which is not the model's own form; the "banister" scenario is the model's form and is reported only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import statistics
import subprocess
from dataclasses import dataclass
from datetime import date, timedelta
from multiprocessing import Pool
from pathlib import Path
from statistics import NormalDist

import numpy as np

from app.training import performance as perf
from app.training.strength import SetLog, autoregulate, load_for, round_to, track

SEEDS = {"dev": 1_000, "fresh": 50_000}
LIFTERS = 1_000
SESSIONS = 30
FIRST_SCORED = 5  # 0-based: sessions 6-30 are scored
EXERCISES = ("ex0", "ex1", "ex2")
TARGET_RIR = 2
INCREMENT = 2.5
BOOTSTRAP = 2_000
METHODS = ("ffss", "trend_t", "kalman", "last")
SCENARIOS = ("main", "no_fatigue", "banister", "noisy_rir", "rir_bias", "breaks", "constant_volume")
SAFETY = ("no_fatigue", "noisy_rir", "rir_bias", "breaks", "constant_volume")
LEVELS = np.arange(1, 100) / 100
Z = np.array([NormalDist().inv_cdf(a) for a in LEVELS])
I10, I50, I90 = 9, 49, 89
RESULTS = Path(__file__).parent / "results"


@dataclass
class World:
    lifts: list[perf.Lift]
    high_rep: dict[str, bool]
    days: list[date]
    true: dict[tuple[date, str], float]  # capacity (log 1RM) on the first set
    fatigue: dict[tuple[date, str], float]  # the simulator's fatigue cost in log units


def simulate(seed: int, scenario: str) -> World:
    rng = random.Random(seed * 7_919 + SCENARIOS.index(scenario))
    reps = {e: rng.choice((5, 8, 10, 12)) for e in EXERCISES}
    trend = {e: math.log(rng.uniform(30, 120)) for e in EXERCISES}
    gain0 = {e: rng.uniform(0.002, 0.012) for e in EXERCISES}
    guess = {e: rng.gauss(0, 0.2) for e in EXERCISES}
    fade = rng.uniform(20, 80)
    day_sd = rng.uniform(0.02, 0.05)
    c = 0.0 if scenario == "no_fatigue" else rng.uniform(0.0, 0.08)
    theta = rng.uniform(1, 3)
    tau_b = rng.uniform(2, 7)
    rir_sd = 2.0 if scenario == "noisy_rir" else 1.0
    bias = -1 if scenario == "rir_bias" else 0
    break_p = 0.3 if scenario == "breaks" else 0.1
    constant = scenario == "constant_volume"

    lifts: list[perf.Lift] = []
    done: dict[date, dict[str, int]] = {}
    last_first: dict[str, tuple[float, int]] = {}
    true: dict[tuple[date, str], float] = {}
    true_fatigue: dict[tuple[date, str], float] = {}
    days: list[date] = []
    day = date(2026, 1, 5)
    for n in range(SESSIONS):
        if n:
            gap = rng.choice((1, 2, 2, 3)) + (rng.randint(7, 21) if rng.random() < break_p else 0)
            day += timedelta(days=gap)
            for e in EXERCISES:
                trend[e] += gain0[e] * math.exp(-n / fade) + rng.gauss(0, 0.003) - 0.002 * max(0, gap - 7)
        readiness = rng.gauss(0, day_sd)
        if constant:
            plan = {e: 3 for e in EXERCISES}
        elif rng.random() < 0.1:
            plan = {e: 6 for e in EXERCISES}
        else:
            plan = {e: rng.randint(2, 5) for e in EXERCISES if rng.random() >= 0.1} or {EXERCISES[0]: 3}
        days.append(day)
        today: dict[str, int] = {}
        for e in EXERCISES:
            ex_noise = rng.gauss(0, 0.015)
            set_noise = [rng.gauss(0, rir_sd) for _ in range(6)]
            if e not in plan:
                continue
            x = 0.0
            for d, by_ex in done.items():
                t = (day - d).days
                load = by_ex.get(e, 0) + 0.3 * sum(v for k, v in by_ex.items() if k != e)
                if scenario == "banister":
                    x += load * math.exp(-t / tau_b)
                else:
                    x += load * (t / theta) * math.exp(1 - t / theta)
            fatigue = c * x / 8 if scenario == "banister" else c * math.tanh(x / 8)
            cap = trend[e] + readiness + ex_noise - fatigue
            if e in last_first:
                w, k = last_first[e]
                weight = autoregulate(w, k, TARGET_RIR, INCREMENT)
            else:
                weight = round_to(load_for(math.exp(trend[e] + guess[e]), reps[e], TARGET_RIR), INCREMENT)
            weight = max(INCREMENT, weight)
            count = 0
            for j in range(plan[e]):
                rtf = math.floor(30 * (math.exp(cap - 0.03 * j) / weight - 1))
                if rtf >= reps[e]:
                    r, k = reps[e], max(0, min(10, round(rtf - reps[e] + set_noise[j] + bias)))
                else:
                    r, k = max(0, rtf), 0
                if j == 0:
                    last_first[e] = (weight, k)
                if r > 0:
                    lifts.append(perf.Lift(day, e, weight, r, k))
                    count += 1
            today[e] = count
            true[(day, e)] = cap
            true_fatigue[(day, e)] = fatigue
        done[day] = today
    return World(lifts, {e: reps[e] + TARGET_RIR > perf.HIGH_REPS for e in EXERCISES}, days, true, true_fatigue)


def _crps(y: float, q: np.ndarray) -> float:
    d = y - q
    return float(2 * np.mean(np.maximum(LEVELS * d, (LEVELS - 1) * d)))


def score_lifter(args: tuple[int, str, bool]) -> dict:
    seed, scenario, vague = args
    if vague:
        _vague_prior()
    world = simulate(seed, scenario)
    obs = perf.session_observations(world.lifts)
    hard = perf.hard_sets(world.lifts)
    ffss = perf.PerformanceModel(world.high_rep)
    trend_t = perf.PerformanceModel(world.high_rep, taus=(None,))
    sets_by_ex: dict[str, list[SetLog]] = {e: [] for e in EXERCISES}
    ys_by_ex: dict[str, list[float]] = {e: [] for e in EXERCISES}
    scores: dict[str, list[tuple[float, bool, float]]] = {m: [] for m in METHODS}
    readout: list[tuple[float, float]] = []  # (ffss fatigue readout, true fatigue cost)
    for n, day in enumerate(world.days):
        today = obs.get(day, {})
        if n >= FIRST_SCORED:
            for e, y in sorted(today.items()):
                if not ffss.knows(e) or len(ys_by_ex[e]) < 1:
                    continue
                truth = world.true[(day, e)]
                qs = {
                    "ffss": ffss.forecast(e, day).quantiles(LEVELS),
                    "trend_t": trend_t.forecast(e, day).quantiles(LEVELS),
                }
                st = track(sets_by_ex[e])[-1].predict(day)
                obs_sd = 0.15 if world.high_rep[e] else 0.09
                qs["kalman"] = st.level + math.sqrt(st.p11 + obs_sd**2) * Z
                past = ys_by_ex[e]
                diffs = [b - a for a, b in zip(past, past[1:], strict=False)]
                sd = max(1e-3, statistics.stdev(diffs)) if len(diffs) >= 3 else 0.09 * math.sqrt(2)
                qs["last"] = past[-1] + sd * Z
                for m, q in qs.items():
                    scores[m].append((_crps(y, q), bool(q[I10] <= y <= q[I90]), abs(float(q[I50]) - truth)))
                readout.append((ffss.fatigue_cost(e, day), world.fatigue[(day, e)]))
        ffss.update(day, today, hard.get(day, {}))
        trend_t.update(day, today, hard.get(day, {}))
        for s in world.lifts:
            if s.day == day:
                sets_by_ex[s.exercise].append(SetLog(s.day, s.weight_kg, s.reps, s.rir))
        for e, y in today.items():
            ys_by_ex[e].append(y)
    out = {
        m: {
            "crps": float(np.mean([s[0] for s in v])),
            "cover80": float(np.mean([s[1] for s in v])),
            "median_err": float(np.mean([s[2] for s in v])),
            "n": len(v),
        }
        for m, v in scores.items()
    }
    out["prior_fit"] = _prior_stats(ffss)
    out["readout"] = readout
    return out


# ── Empirical Bayes for the population prior ──────────────────────────────────────────────────────
VAGUE_K_SD = 0.15


def _vague_prior() -> None:
    perf.K_PRIOR = {t: ((0.0, 0.0), (VAGUE_K_SD, VAGUE_K_SD)) for t in perf.TAUS if t is not None}
    perf.K_FIT_PRIOR = (0.0, VAGUE_K_SD)


def _prior_stats(model: perf.PerformanceModel) -> dict:
    """Per tau: posterior means and variances (absolute units) of (k_local, k_system, k_fit), and sigma^2."""
    out = {}
    for f in model.filters:
        sigma2 = f.b / (f.a - 1)
        key = "none" if f.tau is None else str(f.tau)
        out[key] = {"k": f.m[:3].tolist(), "kvar": (np.diag(f.P)[:3] * sigma2).tolist(), "sigma2": sigma2}
    return out


SD_GRID = (0.0025, 0.005, 0.01, 0.02, 0.04, 0.08)


def loglik_lifter(args: tuple[int, dict, tuple[float, float]]) -> dict:
    """Marginal log-likelihood of one development lifter's data under each tau's filter, for given priors."""
    seed, prior, fit_prior_ = args
    perf.K_PRIOR = prior
    perf.K_FIT_PRIOR = fit_prior_
    world = simulate(seed, "main")
    model = perf.fit(world.lifts, world.high_rep)
    return {str(f.tau): f.loglik for f in model.filters}


def type2_fit_sd(means: dict, fit_mean: float, pool: Pool, seed: int) -> float:
    """Prior SD of k_fit maximising the summed marginal likelihood of the no-fatigue filter."""
    totals = {}
    for sd in SD_GRID:
        prior = {t: (means[t], (0.01, 0.01)) for t in means}
        lls = pool.map(loglik_lifter, [(seed + i, prior, (fit_mean, sd)) for i in range(LIFTERS)], chunksize=10)
        totals[sd] = sum(ll["None"] for ll in lls)
        print(f"k_fit sd {sd}: {totals[sd]:.1f}", flush=True)
    return max(SD_GRID, key=lambda sd: totals[sd])


def type2_sd(means: dict, fit_prior_: tuple[float, float], pool: Pool, seed: int) -> dict:
    """Prior SD per tau (same for both k's) maximising the summed marginal likelihood of development lifters."""
    totals: dict[float, dict[float, float]] = {}
    for sd in SD_GRID:
        prior = {t: (means[t], (sd, sd)) for t in means}
        lls = pool.map(loglik_lifter, [(seed + i, prior, fit_prior_) for i in range(LIFTERS)], chunksize=10)
        totals[sd] = {t: sum(ll[str(t)] for ll in lls) for t in means}
        print(f"sd {sd}: " + ", ".join(f"tau {t}: {v:.1f}" for t, v in totals[sd].items()), flush=True)
    return {t: max(SD_GRID, key=lambda sd: totals[sd][t]) for t in means}


def fit_prior(per_lifter: list[dict]) -> dict:
    out: dict = {"K_PRIOR": {}}
    for tau in perf.TAUS:
        if tau is None:
            continue
        stats = [p["prior_fit"][str(tau)] for p in per_lifter]
        k = np.array([s["k"][:2] for s in stats])
        kvar = np.array([s["kvar"][:2] for s in stats])
        mean = k.mean(axis=0)
        var = np.maximum(k.var(axis=0) - kvar.mean(axis=0), 0.005**2)  # method of moments, floored
        out["K_PRIOR"][tau] = (tuple(round(float(x), 4) for x in mean), tuple(round(float(x), 4) for x in np.sqrt(var)))
    out["K_FIT_MEAN"] = round(float(np.mean([p["prior_fit"]["none"]["k"][2] for p in per_lifter])), 4)
    sig = [p["prior_fit"]["none"]["sigma2"] for p in per_lifter]
    out["IG_SIGMA2_MEAN"] = round(float(np.median(sig)), 6)
    return out


# ── Statistics and the decision ───────────────────────────────────────────────────────────────────
def ratio_ci(a: np.ndarray, b: np.ndarray, seed: int) -> dict:
    """mean(a) / mean(b) with a 95% paired bootstrap CI over lifters."""
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(a), size=(BOOTSTRAP, len(a)))
    boots = np.sort(a[idx].mean(axis=1) / b[idx].mean(axis=1))
    return {
        "ratio": round(float(a.mean() / b.mean()), 4),
        "low": round(float(boots[int(0.025 * BOOTSTRAP)]), 4),
        "high": round(float(boots[int(0.975 * BOOTSTRAP) - 1]), 4),
    }


def evaluate(scenario: str, first_seed: int, pool: Pool, vague: bool = False) -> tuple[dict, list[dict]]:
    per = pool.map(score_lifter, [(first_seed + i, scenario, vague) for i in range(LIFTERS)], chunksize=10)
    arr = {m: {k: np.array([p[m][k] for p in per]) for k in ("crps", "cover80", "median_err")} for m in METHODS}
    summary = {m: {k: round(float(arr[m][k].mean()), 5) for k in ("crps", "cover80", "median_err")} for m in METHODS}
    seed = first_seed + SCENARIOS.index(scenario)
    pairs = np.array([r for p in per for r in p["readout"]]) if per and per[0]["readout"] else np.zeros((0, 2))
    readout = {"mean_x100": round(float(pairs[:, 0].mean() * 100), 3) if len(pairs) else None}
    if len(pairs) and np.ptp(pairs[:, 1]) > 0:
        ranks = lambda v: np.argsort(np.argsort(v))  # noqa: E731
        readout["spearman"] = round(float(np.corrcoef(ranks(pairs[:, 0]), ranks(pairs[:, 1]))[0, 1]), 3)
    return (
        {
            "scenario": scenario,
            "forecasts_per_lifter": round(float(np.mean([p["ffss"]["n"] for p in per])), 1),
            "readout": readout,
            "summary": summary,
            "R_ffss": ratio_ci(arr["ffss"]["crps"], arr["kalman"]["crps"], seed),
            "R_trend_t": ratio_ci(arr["trend_t"]["crps"], arr["kalman"]["crps"], seed + 1),
            "ffss_over_trend_t": ratio_ci(arr["ffss"]["crps"], arr["trend_t"]["crps"], seed + 2),
        },
        per,
    )


def checks_for(method: str, by: dict) -> dict:
    key = f"R_{method}"
    main = by["main"]
    out = {
        f"1 main: R({method}) <= 0.97 and CI upper < 1": main[key]["ratio"] <= 0.97 and main[key]["high"] < 1,
        f"2 main: {method} 80% coverage in 75-85%": 0.75 <= main["summary"][method]["cover80"] <= 0.85,
    }
    for s in SAFETY:
        out[f"3 {s}: CI upper of R({method}) <= 1.01"] = by[s][key]["high"] <= 1.01
    return out


def decide(results: list[dict]) -> dict:
    by = {r["scenario"]: r for r in results}
    ffss = checks_for("ffss", by)
    ffss["4 main: ffss beats trend_t (CI upper < 1)"] = by["main"]["ffss_over_trend_t"]["high"] < 1
    trend = checks_for("trend_t", by)
    readout = {
        "5 main: Spearman(readout, true fatigue) >= 0.3": by["main"]["readout"].get("spearman", 0) >= 0.3,
        "5 no_fatigue: mean readout within +/-0.5% ": abs(by["no_fatigue"]["readout"]["mean_x100"]) <= 0.5,
    }
    if all(ffss.values()):
        ship = "ffss with the fatigue readout" if all(readout.values()) else "ffss forecasts, no fatigue readout"
    elif all(trend.values()):
        ship = "trend_t forecasts, no fatigue readout"
    else:
        ship = "nothing"
    return {"ffss_checks": ffss, "trend_t_checks": trend, "readout_checks": readout, "ship": ship}


def markdown(out: dict) -> str:
    rows = []
    for r in out["results"]:
        s = r["summary"]
        rows.append(
            f"| {r['scenario']} | "
            + " | ".join(f"{s[m]['crps'] * 100:.2f}" for m in METHODS)
            + f" | {r['R_ffss']['ratio']:.3f} ({r['R_ffss']['low']:.3f}-{r['R_ffss']['high']:.3f})"
            + f" | {r['ffss_over_trend_t']['ratio']:.3f} ({r['ffss_over_trend_t']['low']:.3f}-"
            f"{r['ffss_over_trend_t']['high']:.3f})"
            + " | "
            + " / ".join(f"{s[m]['cover80']:.0%}" for m in METHODS)
            + " | "
            + " / ".join(f"{s[m]['median_err'] * 100:.2f}" for m in METHODS)
            + " |"
        )
    d = out["decision"]
    checks = "\n".join(f"- {'PASS' if v else 'FAIL'}: {k}" for k, v in d["ffss_checks"].items())
    tchecks = "\n".join(f"- {'PASS' if v else 'FAIL'}: {k}" for k, v in d["trend_t_checks"].items())
    rchecks = "\n".join(f"- {'PASS' if v else 'FAIL'}: {k}" for k, v in d.get("readout_checks", {}).items())
    readouts = ", ".join(
        f"{r['scenario']} {r['readout'].get('mean_x100')} (rho {r['readout'].get('spearman', 'n/a')})"
        for r in out["results"]
    )
    return f"""# Personal performance model: {out["split"]} split

{LIFTERS} simulated lifters per scenario, {SESSIONS} sessions of three lifts, seeds from {out["first_seed"]}.
Protocol: `eval/PERFORMANCE_PROTOCOL.md`. Forecasts of next session's log e1RM, sessions 6-30.
CRPS is in log units x 100 (roughly percent); lower is better. R = CRPS / CRPS of the shipped tracker.
Order in the last two columns: ffss / trend_t / kalman / last; error vs truth is the median's, x100.

| Scenario | ffss | trend_t | kalman | last | R(ffss) (95% CI) | ffss / trend_t (95% CI) | 80% cover | Error vs truth |
|---|---|---|---|---|---|---|---|---|
{chr(10).join(rows)}

## Ship rule (written before the fresh run)

ffss:
{checks}

trend_t (fallback):
{tchecks}

Fatigue readout (deviation 1 in the protocol):
{rchecks}

Mean fatigue readout x100 and its rank correlation with the simulator's true fatigue, by scenario: {readouts}.

**Decision: ship {d["ship"]}.**

Code: model sha256 `{out["model_sha256"]}`, this script sha256 `{out["script_sha256"]}` (LF line endings),
on commit `{out["commit"]}`{" with uncommitted changes" if out["dirty"] else ""}.
"""


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--set", choices=("dev", "fresh"), required=True)
    parser.add_argument("--fit-prior", action="store_true", help="empirical Bayes on development main lifters")
    parser.add_argument("--scenarios", nargs="*", default=list(SCENARIOS))
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    split = args.set
    with Pool(args.workers) as pool:
        if args.fit_prior:
            if split != "dev":
                raise SystemExit("The prior is fitted on the development split only.")
            _, per = evaluate("main", SEEDS["dev"], pool, vague=True)
            fitted = fit_prior(per)
            means = {t: m for t, (m, _) in fitted["K_PRIOR"].items()}
            fit_sd = type2_fit_sd(means, fitted["K_FIT_MEAN"], pool, SEEDS["dev"])
            fitted["K_FIT_PRIOR"] = (fitted.pop("K_FIT_MEAN"), fit_sd)
            sds = type2_sd(means, fitted["K_FIT_PRIOR"], pool, SEEDS["dev"])
            fitted["K_PRIOR"] = {t: (means[t], (sds[t], sds[t])) for t in means}
            text = json.dumps({str(k): v for k, v in fitted.items()}, default=str)
            (RESULTS / "performance_prior_dev.json").write_text(text + "\n", encoding="utf-8")
            print(text)
            return
        if split == "fresh" and args.scenarios != list(SCENARIOS):
            raise SystemExit("The fresh run covers every scenario, once.")
        results = [evaluate(s, SEEDS[split], pool)[0] for s in args.scenarios]
    out = {
        "split": split,
        "first_seed": SEEDS[split],
        "results": results,
        "model_sha256": _sha(Path(perf.__file__)),
        "script_sha256": _sha(Path(__file__)),
        "commit": _git("rev-parse", "--short", "HEAD"),
        "dirty": _git("status", "--porcelain") != "",
    }
    if args.scenarios == list(SCENARIOS):
        out["decision"] = decide(results)
    else:
        out["decision"] = {"ffss_checks": {}, "trend_t_checks": {}, "readout_checks": {}, "ship": "(partial run)"}
    RESULTS.mkdir(exist_ok=True)
    name = "performance_eval" if split == "fresh" else "performance_eval_dev"
    (RESULTS / f"{name}.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    text = markdown(out)
    (RESULTS / f"{name}.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
