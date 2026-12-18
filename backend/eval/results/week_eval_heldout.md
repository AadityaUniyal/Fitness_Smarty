# Week planner vs day by day: heldout seeds (n = 500)

Protocol: `eval/WEEK_PLAN_PROTOCOL.md`, part A. W settings (w_var:w_budget) = 3.0:2.0.

| Method | Good week | Target on 6+ days | Within budget | No food on 4+ days | Days on target | Distinct foods | Cost / budget |
|---|---|---|---|---|---|---|---|
| B0 | 0.0% (0.0%–0.8%) | 100.0% (99.2%–100.0%) | 41.6% (37.4%–46.0%) | 0.0% (0.0%–0.8%) | 7.00 | 12.2 | 1.08 |
| W | 54.0% (49.6%–58.3%) | 93.8% (91.3%–95.6%) | 95.4% (93.2%–96.9%) | 59.0% (54.6%–63.2%) | 6.76 | 26.3 | 0.93 |

**W minus B0, good week:** +54.0% (95% CI +49.6% to +58.4%); only W 270, only B0 0, exact McNemar p = 1.05e-81.
**W minus B0, days on target:** -0.24 (95% CI -0.32 to -0.17).

**Time to plan a week** (W, one process, first 100 people): median 0.78 s, 95th percentile 1.16 s.

Decision rule: good-week interval above zero = True; days-on-target lower end above -0.3 = False; p95 at most 3 s = True; **W ships = False**.
