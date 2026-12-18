"""Evaluate plateau detection on simulated weigh-ins (eval/PLATEAU_PROTOCOL.md).

Run from ``backend/``::

    python -m eval.run_plateau_eval --seed-set dev        # seeds 7000-7399: sets each method's one threshold
    python -m eval.run_plateau_eval --seed-set heldout    # seeds 8000-8999: run once, with the frozen thresholds

Writes ``eval/results/plateau_eval_<seed-set>.md`` and ``.json``. The held-out run reads its thresholds from the
development results file and refuses to run without it.
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from datetime import timedelta
from pathlib import Path

from app.coach.plateau import stall_probability, trend_drop
from eval.plateau_sim import CHECK_DAYS, START, sample_person
from eval.stats import cluster_bootstrap_diff, discordant, mcnemar_exact, wilson

RESULTS = Path(__file__).parent / "results"
SEEDS = {"dev": range(7000, 7400), "heldout": range(8000, 9000)}
FALSE_ALARM_TARGET = 0.10
DETECT_WITHIN = 21


def scores(seed: int) -> dict:
    """Each method's score at every weekly check: CP's stall probability, R's 14-day trend drop."""
    p = sample_person(seed)
    cp, rule = [], []
    for day in CHECK_DAYS:
        today = START + timedelta(days=day)
        fit = stall_probability(p.readings, today)
        cp.append(None if fit is None else fit.probability)
        rule.append(trend_drop(p.readings, today))
    return {"seed": seed, "stall": p.stall, "onset": p.onset, "schedule": p.schedule, "cp": cp, "rule": rule}


def alarms(person: dict, cp_p: float, rule_delta: float) -> dict[str, list[bool]]:
    return {
        "cp": [s is not None and s > cp_p for s in person["cp"]],
        "rule": [s is not None and s < rule_delta for s in person["rule"]],
    }


def quantile(values: list[float], q: float) -> float:
    values = sorted(values)
    return values[min(len(values) - 1, max(0, int(q * len(values))))]


def tune(people: list[dict]) -> dict[str, float]:
    """Thresholds that give FALSE_ALARM_TARGET of steady people at least one alarm."""
    steady = [p for p in people if not p["stall"]]
    cp_max = [max((s for s in p["cp"] if s is not None), default=0.0) for p in steady]
    rule_min = [min((s for s in p["rule"] if s is not None), default=99.0) for p in steady]
    return {"cp_p": quantile(cp_max, 1 - FALSE_ALARM_TARGET), "rule_delta": quantile(rule_min, FALSE_ALARM_TARGET)}


def summarise(people: list[dict], th: dict[str, float]) -> dict:
    out: dict = {"thresholds": th, "n": len(people)}
    steady = [p for p in people if not p["stall"]]
    stalls = [p for p in people if p["stall"]]
    detected: dict[str, list[bool]] = {"cp": [], "rule": []}
    delays: dict[str, list[int]] = {"cp": [], "rule": []}
    early: dict[str, int] = {"cp": 0, "rule": 0}
    by_schedule: dict[str, dict[str, list[bool]]] = {}
    for p in stalls:
        a = alarms(p, th["cp_p"], th["rule_delta"])
        for m in ("cp", "rule"):
            hits = [d for d, hit in zip(CHECK_DAYS, a[m], strict=True) if hit]
            early[m] += any(d < p["onset"] for d in hits)
            after = [d for d in hits if d >= p["onset"]]
            ok = any(d <= p["onset"] + DETECT_WITHIN for d in after)
            detected[m].append(ok)
            by_schedule.setdefault(p["schedule"], {"cp": [], "rule": []})[m].append(ok)
            if after:
                delays[m].append(after[0] - p["onset"])
    for m in ("cp", "rule"):
        k = sum(detected[m])
        fa = sum(any(alarms(p, th["cp_p"], th["rule_delta"])[m]) for p in steady)
        out[m] = {
            "detected_21d": k / len(stalls),
            "detected_ci": wilson(k, len(stalls)),
            "false_alarm_steady": fa / len(steady),
            "false_alarm_ci": wilson(fa, len(steady)),
            "alarm_before_onset": early[m] / len(stalls),
            "median_delay_days": statistics.median(delays[m]) if delays[m] else None,
            "by_schedule": {s: sum(v[m]) / len(v[m]) for s, v in sorted(by_schedule.items())},
        }
    b, c = discordant(detected["rule"], detected["cp"])
    diff, lo, hi = cluster_bootstrap_diff([([r], [q]) for r, q in zip(detected["rule"], detected["cp"], strict=True)])
    out["cp_minus_rule"] = {
        "diff": diff,
        "ci": [lo, hi],
        "only_rule": b,
        "only_cp": c,
        "mcnemar_p": mcnemar_exact(b, c),
    }
    out["n_steady"], out["n_stall"] = len(steady), len(stalls)
    return out


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def write(seed_set: str, res: dict, seconds: float) -> None:
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"plateau_eval_{seed_set}.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    th, d = res["thresholds"], res["cp_minus_rule"]
    lines = [
        f"# Plateau detection: {seed_set} seeds ({res['n']} people: {res['n_steady']} steady, {res['n_stall']} stall)",
        "",
        f"Protocol: `eval/PLATEAU_PROTOCOL.md`. Thresholds (tuned on development seeds for 10% false alarms): "
        f"CP stall probability > {th['cp_p']:.3f}; rule trend drop < {th['rule_delta']:.3f} kg in 14 days.",
        "",
        "| Method | Detected within 21 days | False alarms, steady | Alarm before onset | Median delay |",
        "|---|---|---|---|---|",
    ]
    for m, name in (("rule", "R fixed rule"), ("cp", "CP change point")):
        r = res[m]
        lo, hi = r["detected_ci"]
        flo, fhi = r["false_alarm_ci"]
        delay = "–" if r["median_delay_days"] is None else f"{r['median_delay_days']:.0f} days"
        lines.append(
            f"| {name} | {pct(r['detected_21d'])} ({pct(lo)}–{pct(hi)}) | {pct(r['false_alarm_steady'])} "
            f"({pct(flo)}–{pct(fhi)}) | {pct(r['alarm_before_onset'])} | {delay} |"
        )
    lines += [
        "",
        f"CP minus R, detected within 21 days: {100 * d['diff']:+.1f} points (95% CI {100 * d['ci'][0]:+.1f} to "
        f"{100 * d['ci'][1]:+.1f}); only R {d['only_rule']}, only CP {d['only_cp']}, McNemar p = {d['mcnemar_p']:.2g}.",
        "",
        "Detected within 21 days, by weigh-in habit:",
        "",
        "| Habit | R | CP |",
        "|---|---|---|",
    ]
    for s in res["cp"]["by_schedule"]:
        lines.append(f"| {s} | {pct(res['rule']['by_schedule'][s])} | {pct(res['cp']['by_schedule'][s])} |")
    lines += ["", f"Run time {seconds:.0f} s."]
    (RESULTS / f"plateau_eval_{seed_set}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed-set", choices=SEEDS, required=True)
    args = ap.parse_args()
    t0 = time.time()
    people = [scores(s) for s in SEEDS[args.seed_set]]
    if args.seed_set == "dev":
        th = tune(people)
    else:
        dev = RESULTS / "plateau_eval_dev.json"
        if not dev.exists():
            raise SystemExit("Run the development seeds first: the thresholds come from them.")
        th = json.loads(dev.read_text(encoding="utf-8"))["thresholds"]
    res = summarise(people, th)
    write(args.seed_set, res, time.time() - t0)
    print((RESULTS / f"plateau_eval_{args.seed_set}.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
