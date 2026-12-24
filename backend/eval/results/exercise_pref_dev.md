# Learning from exercise ratings: dev seeds (n = 100)

Protocol: `eval/EXERCISE_PREF_PROTOCOL.md`. Swap rate 0.3, rating rate 0.5 (main).

| Method | Kept, weeks 5–8 | Slots changed per week, weeks 5–8 | Kept by week (1 → 8) |
|---|---|---|---|
| N | 73.9% | 7.4% | 66% 68% 71% 72% 73% 74% 75% 73% |
| G | 74.9% | 8.1% | 66% 68% 71% 73% 74% 75% 75% 74% |
| T | 73.3% | 26.4% | 64% 68% 71% 70% 73% 74% 73% 73% |

**G-N:** kept +0.9% (95% CI +0.5% to +1.4%); slots changed +0.8% (95% CI +0.5% to +1.1%).
**T-N:** kept -0.6% (95% CI -1.4% to +0.1%); slots changed +19.0% (95% CI +16.5% to +21.6%).
**T-G:** kept -1.6% (95% CI -2.3% to -0.9%); slots changed +18.2% (95% CI +15.8% to +20.7%).

## By kit (weeks 5–8)

| Kit | n | N kept | G kept | T kept | N changed | G changed | T changed |
|---|---|---|---|---|---|---|---|
| gym | 41 | 77.7% | 78.7% | 76.3% | 9.1% | 9.9% | 37.1% |
| dumbbells | 36 | 73.5% | 74.6% | 73.6% | 7.2% | 8.2% | 22.5% |
| none | 23 | 66.0% | 66.6% | 65.7% | 3.5% | 3.9% | 9.6% |

## Sensitivity: rating rate (not part of the decision)

| Rating rate | G−N kept | T−N kept | G−N changed | T−N changed |
|---|---|---|---|---|
| 0.2 | +0.8% (+0.4% to +1.2%) | -0.3% (-1.1% to +0.5%) | +0.3% | +18.5% |
| 1.0 | +1.1% (+0.5% to +1.6%) | +0.4% (-0.4% to +1.2%) | +1.2% | +18.6% |

Decision rule: {'G_ok': True, 'T_ok': False, 'T_beats_G': False, 'ships': 'greedy'}.
