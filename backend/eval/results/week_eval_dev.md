# Week planner vs day by day: dev seeds (n = 200)

Protocol: `eval/WEEK_PLAN_PROTOCOL.md`, part A. W settings (w_var:w_budget) = 3.0:2.0.

| Method | Good week | Target on 6+ days | Within budget | No food on 4+ days | Days on target | Distinct foods | Cost / budget |
|---|---|---|---|---|---|---|---|
| B0 | 0.0% (0.0%–1.9%) | 100.0% (98.1%–100.0%) | 44.0% (37.3%–50.9%) | 0.0% (0.0%–1.9%) | 7.00 | 11.9 | 1.06 |
| W | 52.0% (45.1%–58.8%) | 95.0% (91.0%–97.3%) | 97.0% (93.6%–98.6%) | 56.0% (49.1%–62.7%) | 6.76 | 25.9 | 0.93 |

**W minus B0, good week:** +52.0% (95% CI +45.0% to +59.0%); only W 104, only B0 0, exact McNemar p = 9.86e-32.
**W minus B0, days on target:** -0.24 (95% CI -0.36 to -0.12).

**Time to plan a week** (W, one process, first 100 people): median 0.72 s, 95th percentile 1.00 s.

## Tuning grid

| w_var:w_budget | Good week | Days on target |
|---|---|---|
| 0.5:0.5 | 3.5% | 6.99 |
| 0.5:1.0 | 5.0% | 6.98 |
| 0.5:2.0 | 3.5% | 6.97 |
| 1.0:0.5 | 20.0% | 6.97 |
| 1.0:1.0 | 19.5% | 6.97 |
| 1.0:2.0 | 22.5% | 6.95 |
| 2.0:0.5 | 42.0% | 6.93 |
| 2.0:1.0 | 46.0% | 6.93 |
| 2.0:2.0 | 45.0% | 6.92 |
| 3.0:0.5 | 48.5% | 6.83 |
| 3.0:1.0 | 48.0% | 6.80 |
| 3.0:2.0 | 52.0% | 6.76 |
