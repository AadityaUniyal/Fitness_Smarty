# Mess mode: fresh simulation results

1000 simulated students (614 vegetarian; seeds 30,000-30,999), evaluated at commit `5f3cad0`. Protocol: [MESS_PROTOCOL.md](../MESS_PROTOCOL.md). Success = kcal within 5%, protein at least 90% and fat at most 115% of target. Menus are simulated, not surveyed.

| Method | All | Vegetarian | Non-vegetarian |
|---|---|---|---|
| Scaled thali (baseline) | 1.5% | 2.1% | 0.5% |
| Menu, add-ons at the snack only | 75.0% | 73.9% | 76.7% |
| Menu + add-ons (ships) | 96.6% | 97.1% | 95.9% |

- Menu + add-ons minus scaled thali: +95.1 points (95% CI +93.7 to +96.4).
- Menu + add-ons minus add-ons at the snack only: +21.6 points (95% CI +19.0 to +24.2).
- Protein as a share of target: thali 76%, menu + add-ons 108%.
- Add-ons per day: 2.34 (0.97 at breakfast, lunch or dinner; the snack is always add-ons); 23.1% of days need none at main meals.
- Planner time: p50 35 ms, p95 50 ms.

Ship rule: beats_thali_by_10 = True, addons_at_meals_help = True, p95_ms_at_most_500 = True. **Mess mode ships = True; add-ons at main meals ship = True.**
