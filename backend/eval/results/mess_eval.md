# Mess mode: fresh simulation results

1000 simulated students (576 vegetarian; seeds 31,000-31,999, run 2 after deviation 1), evaluated at commit `6dddfca`. Protocol: [MESS_PROTOCOL.md](../MESS_PROTOCOL.md). Success = kcal within 5%, protein at least 90% and fat at most 115% of target. Menus are simulated, not surveyed.

| Method | All | Vegetarian | Non-vegetarian |
|---|---|---|---|
| Scaled thali (baseline) | 2.4% | 3.3% | 1.2% |
| Menu, add-ons at the snack only | 45.9% | 44.3% | 48.1% |
| Menu + add-ons (ships) | 52.2% | 48.6% | 57.1% |

- Menu + add-ons minus scaled thali: +49.8 points (95% CI +46.6 to +52.9).
- Menu + add-ons minus add-ons at the snack only: +6.3 points (95% CI +4.8 to +7.9).
- Protein as a share of target: thali 78%, menu + add-ons 95%.
- Add-ons per day: 2.38 (0.48 at breakfast, lunch or dinner; the snack is always add-ons); 57.9% of days need none at main meals.
- Planner time: p50 22 ms, p95 30 ms.

Ship rule: beats_thali_by_10 = True, addons_at_meals_help = True, p95_ms_at_most_500 = True. **Mess mode ships = True; add-ons at main meals ship = True.**
