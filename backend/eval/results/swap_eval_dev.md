# Learning from swaps: dev seeds (n = 100, planner = day, w_pref = 4.0)

Protocol: `eval/WEEK_PLAN_PROTOCOL.md`, part B.

| Method | Kept, weeks 5–8 | Days on target per week | Kept by week (1 → 8) |
|---|---|---|---|
| N | 65.0% | 7.00 | 65% 66% 65% 65% 65% 65% 65% 65% |
| G | 74.9% | 7.00 | 65% 72% 73% 74% 75% 75% 76% 75% |
| T | 72.5% | 7.00 | 62% 67% 70% 70% 72% 73% 72% 73% |

**T-N:** kept +7.5% (95% CI +6.5% to +8.5%); days on target +0.00 (95% CI +0.00 to +0.00).
**G-N:** kept +9.9% (95% CI +8.9% to +10.9%); days on target +0.00 (95% CI +0.00 to +0.00).
**G-T:** kept +2.4% (95% CI +1.9% to +3.0%); days on target +0.00 (95% CI +0.00 to +0.00).

Decision rule: {'T_ok': True, 'G_ok': True, 'G_beats_T': True, 'ships': 'greedy'}.

## Tuning grid (Thompson)

| w_pref | Kept, weeks 5–8 |
|---|---|
| 1.0 | 68.2% |
| 2.0 | 70.5% |
| 4.0 | 72.5% |
