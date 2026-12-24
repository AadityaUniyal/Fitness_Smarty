# Learning from exercise ratings: heldout seeds (n = 400)

Protocol: `eval/EXERCISE_PREF_PROTOCOL.md`. Swap rate 0.3, rating rate 0.5 (main).

| Method | Kept, weeks 5–8 | Slots changed per week, weeks 5–8 | Kept by week (1 → 8) |
|---|---|---|---|
| N | 74.8% | 8.3% | 65% 68% 70% 71% 74% 75% 75% 75% |
| G | 76.0% | 8.4% | 65% 69% 72% 73% 75% 76% 76% 76% |
| T | 74.5% | 26.9% | 65% 69% 70% 72% 73% 74% 75% 75% |

**G-N:** kept +1.1% (95% CI +0.9% to +1.4%); slots changed +0.2% (95% CI -0.0% to +0.3%).
**T-N:** kept -0.3% (95% CI -0.7% to +0.1%); slots changed +18.7% (95% CI +17.6% to +19.8%).
**T-G:** kept -1.5% (95% CI -1.9% to -1.1%); slots changed +18.5% (95% CI +17.5% to +19.6%).

## By kit (weeks 5–8)

| Kit | n | N kept | G kept | T kept | N changed | G changed | T changed |
|---|---|---|---|---|---|---|---|
| gym | 195 | 77.8% | 79.3% | 77.2% | 9.7% | 9.8% | 34.2% |
| dumbbells | 130 | 73.2% | 74.0% | 72.8% | 8.1% | 8.3% | 23.3% |
| none | 75 | 68.1% | 68.6% | 68.5% | 3.7% | 3.7% | 9.5% |

## Sensitivity: rating rate (not part of the decision)

| Rating rate | G−N kept | T−N kept | G−N changed | T−N changed |
|---|---|---|---|---|
| 0.2 | +0.7% (+0.5% to +0.9%) | -0.5% (-0.9% to -0.1%) | +0.1% | +19.0% |
| 1.0 | +1.6% (+1.3% to +1.8%) | +0.3% (-0.1% to +0.7%) | +0.4% | +18.1% |

Decision rule: {'G_ok': True, 'T_ok': False, 'T_beats_G': False, 'ships': 'greedy'}.
