# Personal performance model: dev split

1000 simulated lifters per scenario, 30 sessions of three lifts, seeds from 1000.
Protocol: `eval/PERFORMANCE_PROTOCOL.md`. Forecasts of next session's log e1RM, sessions 6-30.
CRPS is in log units x 100 (roughly percent); lower is better. R = CRPS / CRPS of the shipped tracker.
Order in the last two columns: ffss / trend_t / kalman / last; error vs truth is the median's, x100.

| Scenario | ffss | trend_t | kalman | last | R(ffss) (95% CI) | ffss / trend_t (95% CI) | 80% cover | Error vs truth |
|---|---|---|---|---|---|---|---|---|
| main | 3.01 | 3.03 | 3.77 | 3.71 | 0.798 (0.791-0.804) | 0.993 (0.990-0.995) | 77% / 77% / 99% / 78% | 3.89 / 3.90 / 4.33 / 4.87 |
| no_fatigue | 2.96 | 2.93 | 3.79 | 3.64 | 0.780 (0.774-0.787) | 1.008 (1.007-1.010) | 78% / 78% / 98% / 79% | 3.80 / 3.76 / 4.38 / 4.76 |
| banister | 3.03 | 3.12 | 3.83 | 3.79 | 0.791 (0.784-0.797) | 0.969 (0.966-0.973) | 77% / 77% / 98% / 78% | 3.90 / 4.01 / 4.38 / 4.97 |
| noisy_rir | 3.60 | 3.60 | 4.15 | 4.54 | 0.868 (0.863-0.873) | 0.998 (0.997-1.000) | 76% / 76% / 97% / 78% | 3.88 / 3.89 / 4.20 / 5.34 |
| rir_bias | 2.79 | 2.82 | 3.66 | 3.32 | 0.761 (0.755-0.768) | 0.989 (0.987-0.992) | 78% / 78% / 99% / 80% | 4.70 / 4.67 / 5.29 / 5.28 |
| breaks | 3.11 | 3.16 | 3.84 | 3.77 | 0.811 (0.804-0.818) | 0.985 (0.983-0.988) | 77% / 77% / 99% / 78% | 3.96 / 3.99 / 4.09 / 4.91 |
| constant_volume | 2.98 | 2.99 | 3.75 | 3.69 | 0.794 (0.788-0.801) | 0.997 (0.995-0.999) | 77% / 78% / 99% / 78% | 3.84 / 3.83 / 4.26 / 4.84 |

## Ship rule (written before the fresh run)

ffss:
- PASS: 1 main: R(ffss) <= 0.97 and CI upper < 1
- PASS: 2 main: ffss 80% coverage in 75-85%
- PASS: 3 no_fatigue: CI upper of R(ffss) <= 1.01
- PASS: 3 noisy_rir: CI upper of R(ffss) <= 1.01
- PASS: 3 rir_bias: CI upper of R(ffss) <= 1.01
- PASS: 3 breaks: CI upper of R(ffss) <= 1.01
- PASS: 3 constant_volume: CI upper of R(ffss) <= 1.01
- PASS: 4 main: ffss beats trend_t (CI upper < 1)

trend_t (fallback):
- PASS: 1 main: R(trend_t) <= 0.97 and CI upper < 1
- PASS: 2 main: trend_t 80% coverage in 75-85%
- PASS: 3 no_fatigue: CI upper of R(trend_t) <= 1.01
- PASS: 3 noisy_rir: CI upper of R(trend_t) <= 1.01
- PASS: 3 rir_bias: CI upper of R(trend_t) <= 1.01
- PASS: 3 breaks: CI upper of R(trend_t) <= 1.01
- PASS: 3 constant_volume: CI upper of R(trend_t) <= 1.01

Fatigue readout (deviation 1 in the protocol):
- PASS: 5 main: Spearman(readout, true fatigue) >= 0.3
- FAIL: 5 no_fatigue: mean readout within +/-0.5% 

Mean fatigue readout x100 and its rank correlation with the simulator's true fatigue, by scenario: main 2.025 (rho 0.548), no_fatigue 0.583 (rho n/a), banister 2.844 (rho 0.707), noisy_rir 1.916 (rho 0.522), rir_bias 2.319 (rho 0.577), breaks 1.743 (rho 0.734), constant_volume 1.821 (rho 0.553).

**Decision: ship ffss forecasts, no fatigue readout.**

Code: model sha256 `a0f7b07305495ad3cf5ef7020384a68bf7a30848e53ce8cde3d5d5cef186a067`, this script sha256 `779f725e7e416cc4495bb03483ebc91ce852d893dac75fb484ccab2e384028b9` (LF line endings),
on commit `aa74ae9` with uncommitted changes.
