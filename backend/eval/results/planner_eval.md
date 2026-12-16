# Daily meal planner: fresh simulation results

1000 simulated people (seeds 10,000-10,999), evaluated at commit `d1241db`. Protocol: [PLANNER_PROTOCOL.md](../PLANNER_PROTOCOL.md). Success = kcal within 5%, protein at least 90% and fat at most 115% of target.

| Method | Success |
|---|---|
| Planner | 69.8% |
| Exact (MILP) | 70.1% |
| Best logged day, scaled | 3.5% |
| Fixed template, scaled | 0.0% |

- Planner - exact: -0.3 points (95% CI -0.8 to +0.1).
- Planner - best logged day: +66.3 points (95% CI +63.4 to +69.2).
- Planner time: p50 148 ms, p95 767 ms; exact p50 2354 ms, p95 24387 ms.
- Planner reached the exact optimum for 59.4% of people.
- Share of planned calories from foods the person had logged: 72%.
- Success, vegetarian: planner 50.2%, exact 50.7%, best day 2.6%; non-vegetarian: planner 100.0%, exact 100.0%, best day 4.8%.

Ship rule: within_3_of_exact = True, beats_best_day_by_10 = True, p95_ms_at_most_500 = False. **ship = False**.
