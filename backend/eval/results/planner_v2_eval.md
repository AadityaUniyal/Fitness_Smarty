# Daily meal planner, version 2: fresh simulation results

1000 simulated people (seeds 20,000-20,999), evaluated at commit `703e890`. Protocol: [PLANNER_PROTOCOL.md](../PLANNER_PROTOCOL.md), section "Version 2". Success = kcal within 5%, protein at least 90% and fat at most 115% of target.

| Condition | All | Vegetarian | Non-vegetarian |
|---|---|---|---|
| A: version 1 foods, old protein rule | 72.0% | 52.2% | 100.0% |
| B: version 2 foods, old protein rule | 100.0% | 100.0% | 100.0% |
| C: version 2 foods, new protein rule (ships) | 100.0% | 100.0% | 100.0% |

- Effect of the foods, vegetarian (B - A): +47.8 points (95% CI +43.7 to +51.9).
- Effect of the foods, non-vegetarian (B - A): +0.0 points (95% CI +0.0 to +0.0).
- Effect of the easier protein target (C - B): +0.0 points (95% CI +0.0 to +0.0). This is an easier target, not a better plan.
- The new rule lowered the protein target for 70.1% of people, by 34 g on average for them.
- In C on the first 300 people: planner 100.0%, exact 100.0%; planner - exact +0.0 points (95% CI +0.0 to +0.0).
- Planner time in C: p50 141 ms, p95 487 ms.
- Swapping the first non-staple lunch dish (1000 people): 98.3% of swapped days meet the target (98.3% of those that met it before); swap time p50 24 ms, p95 58 ms.
- Share of calories from the four new foods in vegetarian B plans: 16%.

Ship rule for the foods: veg_B_minus_A_at_least_10 = True, nonveg_B_minus_A_lo_above_minus_2 = True, C_planner_minus_exact_lo_above_minus_3 = True, C_p95_ms_at_most_500 = True. **ship foods = True**.
