"""Re-time the planner on the fresh people, with nothing else running (see PLANNER_PROTOCOL.md, Deviations).

The fresh run's solve times were measured while the same laptop ran test suites and builds. This measures only
the planner's solve time again for the same 1,000 people, checks that every plan is identical to the run's (so
the quality results still stand), and applies ship rule 3 to the new p95.

    python -m eval.retime_planner --checkpoint eval/data/planner_fresh_d1241db.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

from app.nutrition.catalog import get_catalog
from app.planner.optimise import objective, solve_planner
from app.planner.service import build_problem
from eval.run_planner_eval import commit, food_pool, make_person

RESULTS = Path(__file__).resolve().parent / "results"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", type=Path, required=True)
    args = parser.parse_args()
    run = {r["seed"]: r for r in map(json.loads, args.checkpoint.read_text(encoding="utf-8").splitlines())}
    foods, pool = get_catalog().foods, food_pool()
    ms, identical = [], 0
    for i, seed in enumerate(sorted(run), start=1):
        person = make_person(seed, pool)
        history = [e for day in person.history for e in day]
        problem = build_problem(person.targets, history, person.veg, set(), foods)
        plan = solve_planner(problem)
        ms.append(plan.seconds * 1000)
        identical += abs(objective(problem, plan) - run[seed]["planner_obj"]) < 1e-9
        if i % 100 == 0:
            print(f"{i} of {len(run)} people re-timed", file=sys.stderr, flush=True)
    ms = np.array(ms)
    before = np.array([r["planner_ms"] for r in run.values()])
    summary = {
        "people": len(run),
        "checkpoint": args.checkpoint.name,
        "commit": commit(),
        "identical_plans": identical,
        "run_p50_ms": float(np.percentile(before, 50)),
        "run_p95_ms": float(np.percentile(before, 95)),
        "quiet_p50_ms": float(np.percentile(ms, 50)),
        "quiet_p95_ms": float(np.percentile(ms, 95)),
        "quiet_max_ms": float(ms.max()),
        "quiet_over_500_ms": int((ms > 500).sum()),
    }
    summary["p95_ms_at_most_500"] = summary["quiet_p95_ms"] <= 500 and identical == len(run)
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "planner_timing_rerun.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    s = summary
    (RESULTS / "planner_timing_rerun.md").write_text(
        f"""# Daily meal planner: solve time measured again on a quiet machine

{s["people"]} fresh people (seeds 10,000-10,999), re-timed at commit `{s["commit"]}` from `{s["checkpoint"]}`.
Why: [PLANNER_PROTOCOL.md](../PLANNER_PROTOCOL.md), Deviations, 16 December 2026 after the fresh run.

| Planner solve time | p50 | p95 |
|---|---|---|
| During the fresh run (laptop also running tests and builds) | {s["run_p50_ms"]:.0f} ms | {s["run_p95_ms"]:.0f} ms |
| Quiet machine | {s["quiet_p50_ms"]:.0f} ms | {s["quiet_p95_ms"]:.0f} ms |

- Plans identical to the fresh run's: {s["identical_plans"]} of {s["people"]}.
- Quiet machine: slowest {s["quiet_max_ms"]:.0f} ms; {s["quiet_over_500_ms"]} people above 500 ms.

Rule 3 (p95 at most 500 ms, with identical plans): **{s["p95_ms_at_most_500"]}**.
""",
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
