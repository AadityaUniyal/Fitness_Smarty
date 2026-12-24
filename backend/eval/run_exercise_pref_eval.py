"""eval/EXERCISE_PREF_PROTOCOL.md: does ordering each slot's options by what people keep make programs they keep?

Run from ``backend/``::

    python -m eval.run_exercise_pref_eval --seed-set dev       # seeds 34000-34099, for debugging only
    python -m eval.run_exercise_pref_eval --seed-set heldout   # seeds 35000-35399, once

Every method sees the same people, the same hidden likes and the same draws (paired).
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from app.training.exercises import candidates
from app.training.program import LEVEL, build_program

WEEKS = 8
LATE_WEEKS = range(4, 8)  # weeks 5 to 8
SEED_SETS = {"dev": range(34000, 34100), "heldout": range(35000, 35400)}
METHODS = ("N", "G", "T")
SWAP_RATE = 0.3
RATE_MAIN = 0.5
RATE_SENSITIVITY = (0.2, 1.0)
MINUTES = 75
RESULTS = Path(__file__).resolve().parent / "results"


@dataclass
class Person:
    seed: int
    goal: str
    experience: str
    days: int
    equipment: str


def make_person(seed: int) -> Person:
    rng = random.Random(f"ex-person:{seed}")
    goal = rng.choice(["muscle", "strength", "fat_loss", "fitness"])
    experience = rng.choice(["beginner", "intermediate", "advanced"])
    days = rng.randint(2, 6)
    u = rng.random()
    equipment = "gym" if u < 0.5 else "dumbbells" if u < 0.8 else "none"
    return Person(seed, goal, experience, days, equipment)


def keep_chance(seed: int, key: str) -> float:
    z = 0.8 + random.Random(f"ex-like:{seed}:{key}").gauss(0.0, 1.2)
    return 1.0 / (1.0 + math.exp(-z))


def _draw(tag: str, seed: int, week: int, day: int, slot: str, key: str) -> float:
    return random.Random(f"{tag}:{seed}:{week}:{day}:{slot}:{key}").random()


@dataclass
class Outcome:
    kept: list[int] = field(default_factory=lambda: [0] * WEEKS)
    planned: list[int] = field(default_factory=lambda: [0] * WEEKS)
    changed: list[int] = field(default_factory=lambda: [0] * WEEKS)
    compared: list[int] = field(default_factory=lambda: [0] * WEEKS)


def simulate(person: Person, method: str, rate: float) -> Outcome:
    alpha: dict[str, int] = {}
    beta: dict[str, int] = {}
    swaps: dict[str, str] = {}
    out = Outcome()
    previous: dict[tuple[int, str], str] = {}
    level = LEVEL[person.experience]
    for week in range(WEEKS):
        if method == "N":
            pref = None
        elif method == "G":
            pref = {k: (1 + alpha.get(k, 0)) / (2 + alpha.get(k, 0) + beta.get(k, 0)) for k in alpha.keys() | beta}
        else:  # T: one draw per exercise per week; unseen exercises draw from Beta(1, 1) too
            rng = np.random.default_rng([person.seed, week, 7])
            keys = sorted({e.key for p in _patterns(person) for e in candidates(p, person.equipment, level, set())})
            pref = {k: float(rng.beta(1 + alpha.get(k, 0), 1 + beta.get(k, 0))) for k in keys}
        program = build_program(
            person.goal, person.experience, person.days, MINUTES, person.equipment, set(), dict(swaps), "auto", pref
        )
        current: dict[tuple[int, str], str] = {}
        for session in program.sessions:
            in_session = {p.exercise.key for p in session.exercises}
            for planned, slot in zip(session.exercises, session.slots, strict=True):
                key = planned.exercise.key
                current[(session.day, slot)] = key
                out.planned[week] += 1
                if _draw("keep", person.seed, week, session.day, slot, key) < keep_chance(person.seed, key):
                    out.kept[week] += 1
                    alpha[key] = alpha.get(key, 0) + 1
                    continue
                if _draw("swap", person.seed, week, session.day, slot, key) < SWAP_RATE:
                    pattern = slot.rsplit(":", 1)[-1]
                    others = [
                        e.key
                        for e in candidates(pattern, person.equipment, level, set())
                        if e.key != key and e.key not in in_session
                    ]
                    if others:
                        swaps[slot] = max(others, key=lambda k: keep_chance(person.seed, k))
                elif _draw("rate", person.seed, week, session.day, slot, key) < rate:
                    beta[key] = beta.get(key, 0) + 1
        for position, key in current.items():
            if position in previous:
                out.compared[week] += 1
                out.changed[week] += int(previous[position] != key)
        previous = current
    return out


def _patterns(person: Person) -> set[str]:
    from app.training.program import SPLITS, TEMPLATES

    return {p for t in SPLITS[person.days] for p in TEMPLATES[t]}


def _late(values: list[int]) -> int:
    return sum(values[w] for w in LATE_WEEKS)


def paired_ci(num_a, den_a, num_b, den_b, reps=10_000, seed=0) -> tuple[float, float, float]:
    """Ratio of sums for B minus A, with a percentile interval from resampling people."""
    num_a, den_a, num_b, den_b = map(np.asarray, (num_a, den_a, num_b, den_b))
    point = num_b.sum() / den_b.sum() - num_a.sum() / den_a.sum()
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(num_a), size=(reps, len(num_a)))
    draws = num_b[idx].sum(1) / den_b[idx].sum(1) - num_a[idx].sum(1) / den_a[idx].sum(1)
    lo, hi = np.percentile(draws, [2.5, 97.5])
    return float(point), float(lo), float(hi)


def run(seeds, rate: float) -> dict:
    people = [make_person(s) for s in seeds]
    outcomes = {m: [simulate(p, m, rate) for p in people] for m in METHODS}

    def late(m, attr):
        return [_late(getattr(o, attr)) for o in outcomes[m]]

    summary: dict = {"n": len(people), "rate": rate, "methods": {}, "diffs": {}, "by_kit": {}}
    for m in METHODS:
        kept, planned = late(m, "kept"), late(m, "planned")
        changed, compared = late(m, "changed"), late(m, "compared")
        summary["methods"][m] = {
            "kept_late": sum(kept) / sum(planned),
            "changed_late": sum(changed) / max(1, sum(compared)),
            "kept_by_week": [
                sum(o.kept[w] for o in outcomes[m]) / sum(o.planned[w] for o in outcomes[m]) for w in range(WEEKS)
            ],
        }
    for a, b in (("N", "G"), ("N", "T"), ("G", "T")):
        summary["diffs"][f"{b}-{a}"] = {
            "kept": paired_ci(late(a, "kept"), late(a, "planned"), late(b, "kept"), late(b, "planned")),
            "changed": paired_ci(late(a, "changed"), late(a, "compared"), late(b, "changed"), late(b, "compared")),
        }
    for kit in ("gym", "dumbbells", "none"):
        idx = [i for i, p in enumerate(people) if p.equipment == kit]
        summary["by_kit"][kit] = {"n": len(idx)}
        for m in METHODS:
            k = sum(_late(outcomes[m][i].kept) for i in idx)
            n = sum(_late(outcomes[m][i].planned) for i in idx)
            c = sum(_late(outcomes[m][i].changed) for i in idx)
            d = sum(_late(outcomes[m][i].compared) for i in idx)
            summary["by_kit"][kit][m] = {"kept_late": k / max(1, n), "changed_late": c / max(1, d)}
    return summary


def decide(s: dict) -> dict:
    def qualifies(m):
        kept = s["diffs"][f"{m}-N"]["kept"]
        changed = s["diffs"][f"{m}-N"]["changed"]
        return kept[1] > 0 and changed[2] <= 0.05

    g_ok, t_ok = qualifies("G"), qualifies("T")
    t_beats_g = s["diffs"]["T-G"]["kept"][1] > 0
    if g_ok and t_ok:
        ships = "thompson" if t_beats_g else "greedy"
    elif g_ok:
        ships = "greedy"
    elif t_ok:
        ships = "thompson"
    else:
        ships = "nothing"
    return {"G_ok": g_ok, "T_ok": t_ok, "T_beats_G": t_beats_g, "ships": ships}


def _pct(x: float) -> str:
    return f"{x * 100:+.1f}%"


def report(name: str, main: dict, sensitivity: list[dict], decision: dict) -> str:
    lines = [
        f"# Learning from exercise ratings: {name} seeds (n = {main['n']})",
        "",
        "Protocol: `eval/EXERCISE_PREF_PROTOCOL.md`. Swap rate 0.3, rating rate 0.5 (main).",
        "",
        "| Method | Kept, weeks 5–8 | Slots changed per week, weeks 5–8 | Kept by week (1 → 8) |",
        "|---|---|---|---|",
    ]
    for m in METHODS:
        r = main["methods"][m]
        weeks = " ".join(f"{x * 100:.0f}%" for x in r["kept_by_week"])
        lines.append(f"| {m} | {r['kept_late'] * 100:.1f}% | {r['changed_late'] * 100:.1f}% | {weeks} |")
    lines.append("")
    for d, v in main["diffs"].items():
        k, c = v["kept"], v["changed"]
        lines.append(
            f"**{d}:** kept {_pct(k[0])} (95% CI {_pct(k[1])} to {_pct(k[2])}); "
            f"slots changed {_pct(c[0])} (95% CI {_pct(c[1])} to {_pct(c[2])})."
        )
    lines += ["", "## By kit (weeks 5–8)", ""]
    lines.append("| Kit | n | N kept | G kept | T kept | N changed | G changed | T changed |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for kit, v in main["by_kit"].items():
        kept = " | ".join(f"{v[m]['kept_late'] * 100:.1f}%" for m in METHODS)
        changed = " | ".join(f"{v[m]['changed_late'] * 100:.1f}%" for m in METHODS)
        lines.append(f"| {kit} | {v['n']} | {kept} | {changed} |")
    lines += ["", "## Sensitivity: rating rate (not part of the decision)", ""]
    lines.append("| Rating rate | G−N kept | T−N kept | G−N changed | T−N changed |")
    lines.append("|---|---|---|---|---|")
    for s in sensitivity:
        g, t = s["diffs"]["G-N"], s["diffs"]["T-N"]
        lines.append(
            f"| {s['rate']} | {_pct(g['kept'][0])} ({_pct(g['kept'][1])} to {_pct(g['kept'][2])}) "
            f"| {_pct(t['kept'][0])} ({_pct(t['kept'][1])} to {_pct(t['kept'][2])}) "
            f"| {_pct(g['changed'][0])} | {_pct(t['changed'][0])} |"
        )
    lines += ["", f"Decision rule: {decision}."]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed-set", choices=SEED_SETS, required=True)
    args = parser.parse_args()
    seeds = SEED_SETS[args.seed_set]
    main_run = run(seeds, RATE_MAIN)
    sensitivity = [run(seeds, r) for r in RATE_SENSITIVITY]
    decision = decide(main_run)
    RESULTS.mkdir(exist_ok=True)
    stem = RESULTS / f"exercise_pref_{args.seed_set}"
    with open(stem.with_suffix(".json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"main": main_run, "sensitivity": sensitivity, "decision": decision}, f, indent=2)
    with open(stem.with_suffix(".md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(report(args.seed_set, main_run, sensitivity, decision))
    sys.stdout.reconfigure(encoding="utf-8")
    print(report(args.seed_set, main_run, sensitivity, decision))


if __name__ == "__main__":
    main()
