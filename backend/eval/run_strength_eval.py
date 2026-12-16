"""Offline evaluation of load prescription: the Kalman strength tracker against common progression rules.

    python -m eval.run_strength_eval --set dev      # as often as needed (tuning allowed)
    python -m eval.run_strength_eval --set fresh    # once, after SHIP_RULE is fixed

There is no public dataset of logged sets with reps in reserve, so lifters are simulated. Every number below is
an assumption, and the robustness scenarios vary the ones that matter most:
* true 1RM starts anywhere from 30 to 120 kg; per-session gains start at 0.2-1.2% and fade with an e-folding of
  20-80 sessions (beginners improve fast at first, then slower);
* day-to-day readiness moves the 1RM by an SD of 2-5% (scenario "noisy_day": 5-8%);
* people report reps in reserve with an error of SD 1 rep (scenario "noisy_rir": 2 reps; scenario "rir_bias":
  they also report one rep fewer in reserve than they had, so they think they're closer to failure);
* each later set in a session has 3% less capacity (fatigue);
* 10% of gaps between sessions are 1-3 week breaks, losing 0.2% a day after the first week ("breaks": 30%).
Reps to failure at load w follow Epley's formula, the same one the tracker uses. That favours the tracker, so
the noise in readiness, RIR reports and gains is what it has to cope with.

Each simulated lifter does one exercise for 24 sessions with a fixed rep target (5, 10 or 12) and 2 reps in
reserve. Session 1 uses the lifter's own guess of a starting weight (off by an SD of 20%) for every method.
A prescription is judged on the first set: on target if the lifter really had 1-3 reps in reserve at the
prescribed load (target 2 +/- 1), too heavy if they couldn't finish the target reps, too light if 5 or more
remained. Metrics use sessions 3-24.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import subprocess
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from app.training.strength import SetLog, load_for, prescribe, round_to

SEEDS = {"dev": 1_000, "fresh": 90_000}
LIFTERS = 2_000
SESSIONS = 24
TARGET_RIR = 2
INCREMENT = 2.5
SETS = 3
BOOTSTRAP = 2_000
METHODS = ("kalman", "rir_rule", "linear", "double", "repeat")
SCENARIOS = ("main", "noisy_day", "noisy_rir", "rir_bias", "breaks")
RESULTS = Path(__file__).parent / "results"

SHIP_RULE = """Ship the Kalman tracker's prescriptions only if, on the fresh split:
  1. main: its on-target rate is at least 3 points higher than the best baseline's (best = highest on-target rate
     among rir_rule, linear, double, repeat on that scenario), and the 95% bootstrap CI of the difference,
     resampling lifters, excludes 0;
  2. main: its too-heavy rate is no more than 2 points above that baseline's;
  3. noisy_day, noisy_rir, rir_bias and breaks: the lower end of the 95% CI of (Kalman - best baseline) on-target
     rate is above -2 points.
Otherwise ship the best baseline from the main scenario."""


@dataclass
class Lifter:
    log1rm: float
    gain0: float
    fade: float
    day_sd: float
    rir_sd: float
    rir_bias: int
    break_p: float
    reps: int
    guess_error: float


def make_lifter(rng: random.Random, scenario: str) -> Lifter:
    return Lifter(
        log1rm=math.log(rng.uniform(30, 120)),
        gain0=rng.uniform(0.002, 0.012),
        fade=rng.uniform(20, 80),
        day_sd=rng.uniform(0.05, 0.08) if scenario == "noisy_day" else rng.uniform(0.02, 0.05),
        rir_sd=2.0 if scenario == "noisy_rir" else 1.0,
        rir_bias=-1 if scenario == "rir_bias" else 0,
        break_p=0.3 if scenario == "breaks" else 0.1,
        reps=rng.choice((5, 10, 12)),
        guess_error=rng.gauss(0, 0.2),
    )


def reps_to_failure(log_capacity: float, weight: float) -> int:
    return math.floor(30 * (math.exp(log_capacity) / weight - 1))


@dataclass
class Session:
    day: date
    weight: float
    target: int
    sets: list[tuple[int, int]]  # (reps done, reported RIR)
    first_true_rir: int  # reps to failure minus target on set 1 (negative: couldn't finish)


class Method:
    """Prescribes (weight, target reps) for the next session from the lifter's logged sessions."""

    def __init__(self, name: str, reps: int):
        self.name, self.reps = name, reps

    def next(self, log: list[Session], day: date) -> tuple[float, int]:
        last = log[-1]
        first_reps, first_rir = last.sets[0]
        if self.name == "kalman":
            history = [SetLog(s.day, s.weight, r, k) for s in log for r, k in s.sets if r > 0]
            p = prescribe(history, day, self.reps, TARGET_RIR, INCREMENT)
            return (p.weight_kg if p else last.weight), self.reps
        if self.name == "repeat":
            return last.weight, self.reps
        if self.name == "rir_rule":
            # Autoregulation: change the load about 2.5% for each rep of reserve away from the target.
            return round_to(last.weight * (1 + 0.025 * (first_rir - TARGET_RIR)), INCREMENT), self.reps
        if self.name == "linear":
            if all(r >= last.target for r, _ in last.sets):
                return last.weight + INCREMENT, self.reps
            failed_twice = len(log) >= 2 and all(any(r < s.target for r, _ in s.sets) for s in log[-2:])
            return (round_to(last.weight * 0.9, INCREMENT) if failed_twice else last.weight), self.reps
        if self.name == "double":
            low, high = max(1, self.reps - 2), self.reps + 2
            if first_reps >= high and first_rir >= TARGET_RIR:
                return last.weight + INCREMENT, low
            return last.weight, min(high, max(low, first_reps + 1))
        raise ValueError(self.name)


def simulate(lifter: Lifter, method: Method, seed: int) -> list[Session]:
    rng = random.Random(seed)  # same world for every method: identical readiness, gaps and gains
    log: list[Session] = []
    true = lifter.log1rm
    day = date(2026, 1, 5)
    for n in range(SESSIONS):
        if n:
            gap = rng.choice((2, 3, 3, 4)) + (rng.randint(7, 21) if rng.random() < lifter.break_p else 0)
            day += timedelta(days=gap)
            true += lifter.gain0 * math.exp(-n / lifter.fade) + rng.gauss(0, 0.003)
            true -= 0.002 * max(0, gap - 7)
        readiness = rng.gauss(0, lifter.day_sd)
        rir_noise = [rng.gauss(0, lifter.rir_sd) for _ in range(SETS)]
        if n == 0:
            weight = round_to(load_for(math.exp(true + lifter.guess_error), lifter.reps, TARGET_RIR), INCREMENT)
            target = lifter.reps
        else:
            weight, target = method.next(log, day)
        weight = max(INCREMENT, weight)
        sets = []
        first_true = 0
        for j in range(SETS):
            rtf = reps_to_failure(true + readiness - 0.03 * j, weight)
            if j == 0:
                first_true = rtf - target
            if rtf >= target:
                reported = round(rtf - target + rir_noise[j] + lifter.rir_bias)
                sets.append((target, max(0, min(10, reported))))
            else:
                sets.append((max(0, rtf), 0))
        log.append(Session(day, weight, target, sets, first_true))
    return log


def evaluate(scenario: str, first_seed: int) -> dict:
    per_lifter: dict[str, list[dict]] = {m: [] for m in METHODS}
    for i in range(LIFTERS):
        seed = first_seed + i
        lifter = make_lifter(random.Random(seed * 31 + SCENARIOS.index(scenario)), scenario)
        for m in METHODS:
            judged = simulate(lifter, Method(m, lifter.reps), seed)[2:]
            per_lifter[m].append(
                {
                    "on": sum(abs(s.first_true_rir - TARGET_RIR) <= 1 for s in judged) / len(judged),
                    "heavy": sum(s.first_true_rir < 0 for s in judged) / len(judged),
                    "light": sum(s.first_true_rir - TARGET_RIR >= 3 for s in judged) / len(judged),
                }
            )
    mean = lambda xs: sum(xs) / len(xs)  # noqa: E731
    rates = {m: {k: round(mean([x[k] for x in per_lifter[m]]), 4) for k in ("on", "heavy", "light")} for m in METHODS}
    best = max((m for m in METHODS if m != "kalman"), key=lambda m: rates[m]["on"])
    diffs = [a["on"] - b["on"] for a, b in zip(per_lifter["kalman"], per_lifter[best], strict=True)]
    rng = random.Random(first_seed + 7)
    boots = sorted(mean([diffs[rng.randrange(len(diffs))] for _ in diffs]) for _ in range(BOOTSTRAP))
    return {
        "scenario": scenario,
        "rates": rates,
        "best_baseline": best,
        "kalman_minus_best_on": {
            "diff": round(mean(diffs), 4),
            "low": round(boots[int(0.025 * BOOTSTRAP)], 4),
            "high": round(boots[int(0.975 * BOOTSTRAP) - 1], 4),
        },
    }


def decide(results: list[dict]) -> dict:
    by = {r["scenario"]: r for r in results}
    main = by["main"]
    checks = {
        "1 main: +3 points on target, CI excludes 0": main["kalman_minus_best_on"]["diff"] >= 0.03
        and main["kalman_minus_best_on"]["low"] > 0,
        "2 main: too heavy at most +2 points": main["rates"]["kalman"]["heavy"]
        <= main["rates"][main["best_baseline"]]["heavy"] + 0.02,
    }
    for s in ("noisy_day", "noisy_rir", "rir_bias", "breaks"):
        checks[f"3 {s}: CI lower end above -2 points"] = by[s]["kalman_minus_best_on"]["low"] > -0.02
    return {"checks": checks, "ship": "kalman" if all(checks.values()) else main["best_baseline"]}


def markdown(out: dict) -> str:
    rows = []
    for r in out["results"]:
        d = r["kalman_minus_best_on"]
        rates = r["rates"]
        rows.append(
            f"| {r['scenario']} | "
            + " | ".join(f"{rates[m]['on']:.1%}" for m in METHODS)
            + f" | {r['best_baseline']} | {d['diff']:+.1%} ({d['low']:+.1%} to {d['high']:+.1%}) | "
            f"{rates['kalman']['heavy']:.1%} / {rates[r['best_baseline']]['heavy']:.1%} |"
        )
    checks = "\n".join(f"- {'PASS' if v else 'FAIL'}: {k}" for k, v in out["decision"]["checks"].items())
    return f"""# Load prescription: {out["split"]} split

{LIFTERS} simulated lifters per scenario, {SESSIONS} sessions each, seeds from {out["first_seed"]}; see the header
of `eval/run_strength_eval.py` for the simulator and its assumptions. "On target" means the lifter really had
1-3 reps in reserve on the first set at the prescribed load (target 2). Sessions 3-24.

| Scenario | Kalman | RIR rule | Linear | Double | Repeat | Best | Kalman - best (95% CI) | Too heavy: Kalman / best |
|---|---|---|---|---|---|---|---|---|
{chr(10).join(rows)}

## Ship rule (written before the fresh run)

```
{SHIP_RULE}
```

{checks}

**Decision: ship {out["decision"]["ship"]}.**

Code: tracker sha256 `{out["tracker_sha256"]}`, this script sha256 `{out["script_sha256"]}` (LF line endings),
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
    split = parser.parse_args().set
    results = [evaluate(s, SEEDS[split]) for s in SCENARIOS]
    out = {
        "split": split,
        "first_seed": SEEDS[split],
        "results": results,
        "decision": decide(results),
        "ship_rule": SHIP_RULE,
        "tracker_sha256": _sha(Path(__file__).parents[1] / "app" / "training" / "strength.py"),
        "script_sha256": _sha(Path(__file__)),
        "commit": _git("rev-parse", "--short", "HEAD"),
        "dirty": _git("status", "--porcelain") != "",
    }
    RESULTS.mkdir(exist_ok=True)
    name = "strength_eval" if split == "fresh" else "strength_eval_dev"
    (RESULTS / f"{name}.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    text = markdown(out)
    (RESULTS / f"{name}.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
