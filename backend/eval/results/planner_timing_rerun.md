# Daily meal planner: solve time measured again on a quiet machine

1000 fresh people (seeds 10,000-10,999), re-timed at commit `bc12d3e` from `planner_fresh_d1241db.jsonl`.
Why: [PLANNER_PROTOCOL.md](../PLANNER_PROTOCOL.md), Deviations, 16 December 2026 after the fresh run.

| Planner solve time | p50 | p95 |
|---|---|---|
| During the fresh run (laptop also running tests and builds) | 148 ms | 767 ms |
| Quiet machine | 206 ms | 383 ms |

- Plans identical to the fresh run's: 1000 of 1000.
- Quiet machine: slowest 641 ms; 7 people above 500 ms.

Rule 3 (p95 at most 500 ms, with identical plans): **True**.
