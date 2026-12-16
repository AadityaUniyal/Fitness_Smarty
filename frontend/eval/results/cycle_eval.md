# Next-period prediction: fresh split

Simulated people (2000 per scenario, 13 cycles each, seeds from 90000); see the header of
`eval/run_cycle_eval.ts` for how they are generated and why the main scenario favours the Bayesian model.
Errors are in days between the predicted and the actual next start, over predictions made after 1-12 logged
cycles. Coverage is over predictions made after 3 or more logged cycles.

| Scenario | MAE Bayes | MAE mean of last 3 | MAE last cycle | MAE 28 days | Bayes - mean3 (95% CI) | Within 2 d, Bayes | Within 2 d, mean3 | 50% range covers | 80% range covers |
|---|---|---|---|---|---|---|---|---|---|
| main | 2.366 | 2.457 | 2.951 | 4.029 | -0.092 (-0.115 to -0.069) | 0.703 | 0.698 | 0.576 | 0.836 |
| heavy | 1.907 | 2 | 2.372 | 3.716 | -0.093 (-0.118 to -0.066) | 0.776 | 0.766 | 0.656 | 0.874 |
| missed | 2.482 | 3.634 | 4.263 | 4.043 | -1.152 (-1.234 to -1.072) | 0.681 | 0.61 | 0.579 | 0.842 |
| drift | 2.589 | 2.625 | 3.073 | 4.131 | -0.037 (-0.063 to -0.01) | 0.668 | 0.673 | 0.513 | 0.803 |

## By number of cycles logged (MAE, days; range coverage)

**main**

| Cycles logged | n | Bayes | Mean of last 3 | Last cycle | 28 days | 50% range | 80% range |
|---|---|---|---|---|---|---|---|
| 0 | 2000 | 3.815 | 3.982 | 3.982 | 3.982 | 0.352 | 0.674 |
| 1 | 2000 | 2.982 | 2.936 | 2.936 | 4.083 | 0.489 | 0.799 |
| 2 | 2000 | 2.594 | 2.529 | 2.971 | 3.999 | 0.537 | 0.826 |
| 3-5 | 6000 | 2.386 | 2.377 | 2.952 | 4.055 | 0.577 | 0.834 |
| 6-12 | 14000 | 2.236 | 2.414 | 2.95 | 4.015 | 0.576 | 0.837 |

**heavy**

| Cycles logged | n | Bayes | Mean of last 3 | Last cycle | 28 days | 50% range | 80% range |
|---|---|---|---|---|---|---|---|
| 0 | 2000 | 3.602 | 3.763 | 3.763 | 3.763 | 0.36 | 0.704 |
| 1 | 2000 | 2.53 | 2.333 | 2.333 | 3.696 | 0.532 | 0.867 |
| 2 | 2000 | 2.26 | 2.149 | 2.348 | 3.828 | 0.602 | 0.859 |
| 3-5 | 6000 | 1.938 | 1.935 | 2.41 | 3.706 | 0.643 | 0.872 |
| 6-12 | 14000 | 1.754 | 1.958 | 2.365 | 3.707 | 0.661 | 0.874 |

**missed**

| Cycles logged | n | Bayes | Mean of last 3 | Last cycle | 28 days | 50% range | 80% range |
|---|---|---|---|---|---|---|---|
| 0 | 2000 | 3.893 | 4.048 | 4.048 | 4.048 | 0.347 | 0.661 |
| 1 | 2000 | 2.97 | 2.951 | 2.951 | 4.106 | 0.485 | 0.805 |
| 2 | 2000 | 2.667 | 3.728 | 4.151 | 4.003 | 0.55 | 0.813 |
| 3-5 | 6000 | 2.517 | 3.659 | 4.401 | 4.042 | 0.569 | 0.833 |
| 6-12 | 14000 | 2.371 | 3.708 | 4.407 | 4.041 | 0.584 | 0.846 |

**drift**

| Cycles logged | n | Bayes | Mean of last 3 | Last cycle | 28 days | 50% range | 80% range |
|---|---|---|---|---|---|---|---|
| 0 | 2000 | 4.056 | 4.207 | 4.207 | 4.207 | 0.321 | 0.641 |
| 1 | 2000 | 3.104 | 3.152 | 3.152 | 4.173 | 0.482 | 0.785 |
| 2 | 2000 | 2.813 | 2.795 | 3.179 | 4.187 | 0.525 | 0.807 |
| 3-5 | 6000 | 2.478 | 2.526 | 3.052 | 4.078 | 0.555 | 0.822 |
| 6-12 | 14000 | 2.53 | 2.568 | 3.056 | 4.14 | 0.495 | 0.795 |

## Ship rule (written before the fresh run)

```
Ship the Bayesian predictor, with its ranges, only if on the fresh split:
  1. main scenario: its mean absolute error (predictions after 1-12 logged cycles) is not higher than the
     mean-of-last-3 baseline's by more than 0.25 days: the upper end of the 95% bootstrap CI of
     (Bayes - mean3), resampling people, is at most +0.25 days;
  2. main scenario: its 80% range contains the actual start for 75-85% of predictions made after 3 or more
     logged cycles;
  3. heavy, missed and drift scenarios: condition 1 holds in each.
Otherwise ship the mean of the last 3 cycles as a single date, without ranges.
```

- PASS: 1 main: not worse than mean3 by > 0.25 d
- PASS: 2 main: 80% range covers 75-85%
- PASS: 3 heavy: not worse than mean3 by > 0.25 d
- PASS: 3 missed: not worse than mean3 by > 0.25 d
- PASS: 3 drift: not worse than mean3 by > 0.25 d

**Decision: ship bayes.**

Code: predictor sha256 `d12f609ba0192099951c914a90d98981065b0df9d21ecd0f7d2e5ccd6c9ea44c`, this script sha256 `264bfb28fdcf50c2ad2f14f199a7bd005bda92b81b0a3693757a58dc6ee7ffba`,
on commit `8a7b534` with uncommitted changes.
