# Next-period prediction: dev split

Simulated people (2000 per scenario, 13 cycles each, seeds from 1000); see the header of
`eval/run_cycle_eval.ts` for how they are generated and why the main scenario favours the Bayesian model.
Errors are in days between the predicted and the actual next start, over predictions made after 1-12 logged
cycles. Coverage is over predictions made after 3 or more logged cycles.

| Scenario | MAE Bayes | MAE mean of last 3 | MAE last cycle | MAE 28 days | Bayes - mean3 (95% CI) | Within 2 d, Bayes | Within 2 d, mean3 | 50% range covers | 80% range covers |
|---|---|---|---|---|---|---|---|---|---|
| main | 2.372 | 2.475 | 2.93 | 3.981 | -0.103 (-0.126 to -0.08) | 0.697 | 0.689 | 0.577 | 0.834 |
| heavy | 1.996 | 2.11 | 2.509 | 3.8 | -0.114 (-0.142 to -0.088) | 0.766 | 0.752 | 0.645 | 0.867 |
| missed | 2.554 | 3.658 | 4.279 | 4.138 | -1.105 (-1.186 to -1.029) | 0.674 | 0.613 | 0.581 | 0.841 |
| drift | 2.484 | 2.496 | 2.914 | 4.042 | -0.012 (-0.038 to 0.015) | 0.687 | 0.697 | 0.515 | 0.808 |

## By number of cycles logged (MAE, days; range coverage)

**main**

| Cycles logged | n | Bayes | Mean of last 3 | Last cycle | 28 days | 50% range | 80% range |
|---|---|---|---|---|---|---|---|
| 0 | 2000 | 3.85 | 3.981 | 3.981 | 3.981 | 0.356 | 0.674 |
| 1 | 2000 | 2.987 | 2.892 | 2.892 | 4.097 | 0.464 | 0.785 |
| 2 | 2000 | 2.567 | 2.57 | 2.876 | 3.95 | 0.544 | 0.829 |
| 3-5 | 6000 | 2.41 | 2.426 | 2.938 | 3.984 | 0.572 | 0.825 |
| 6-12 | 14000 | 2.24 | 2.423 | 2.94 | 3.967 | 0.579 | 0.837 |

**heavy**

| Cycles logged | n | Bayes | Mean of last 3 | Last cycle | 28 days | 50% range | 80% range |
|---|---|---|---|---|---|---|---|
| 0 | 2000 | 3.623 | 3.745 | 3.745 | 3.745 | 0.36 | 0.706 |
| 1 | 2000 | 2.717 | 2.58 | 2.58 | 3.853 | 0.519 | 0.842 |
| 2 | 2000 | 2.348 | 2.311 | 2.674 | 3.862 | 0.584 | 0.855 |
| 3-5 | 6000 | 1.995 | 2.046 | 2.482 | 3.764 | 0.641 | 0.864 |
| 6-12 | 14000 | 1.844 | 2.041 | 2.488 | 3.8 | 0.647 | 0.868 |

**missed**

| Cycles logged | n | Bayes | Mean of last 3 | Last cycle | 28 days | 50% range | 80% range |
|---|---|---|---|---|---|---|---|
| 0 | 2000 | 4.094 | 4.211 | 4.211 | 4.211 | 0.317 | 0.657 |
| 1 | 2000 | 3.083 | 3.014 | 3.014 | 4.141 | 0.463 | 0.798 |
| 2 | 2000 | 2.877 | 4.147 | 4.47 | 4.181 | 0.526 | 0.805 |
| 3-5 | 6000 | 2.662 | 3.679 | 4.377 | 4.215 | 0.565 | 0.832 |
| 6-12 | 14000 | 2.385 | 3.671 | 4.39 | 4.098 | 0.588 | 0.844 |

**drift**

| Cycles logged | n | Bayes | Mean of last 3 | Last cycle | 28 days | 50% range | 80% range |
|---|---|---|---|---|---|---|---|
| 0 | 2000 | 3.965 | 4.068 | 4.068 | 4.068 | 0.348 | 0.656 |
| 1 | 2000 | 3.079 | 3.013 | 3.013 | 4.133 | 0.487 | 0.798 |
| 2 | 2000 | 2.499 | 2.501 | 2.839 | 3.905 | 0.561 | 0.83 |
| 3-5 | 6000 | 2.431 | 2.437 | 2.908 | 4.039 | 0.559 | 0.827 |
| 6-12 | 14000 | 2.419 | 2.446 | 2.913 | 4.05 | 0.496 | 0.8 |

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
