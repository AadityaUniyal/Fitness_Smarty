# Personal performance model: fresh split

1000 simulated lifters per scenario, 30 sessions of three lifts, seeds from 50000.
Protocol: `eval/PERFORMANCE_PROTOCOL.md`. Forecasts of next session's log e1RM, sessions 6-30.
CRPS is in log units x 100 (roughly percent); lower is better. R = CRPS / CRPS of the shipped tracker.
Order in the last two columns: ffss / trend_t / kalman / last; error vs truth is the median's, x100.

| Scenario | ffss | trend_t | kalman | last | R(ffss) (95% CI) | ffss / trend_t (95% CI) | 80% cover | Error vs truth |
|---|---|---|---|---|---|---|---|---|
| main | 3.03 | 3.05 | 3.80 | 3.72 | 0.797 (0.790-0.803) | 0.994 (0.992-0.996) | 77% / 78% / 99% / 78% | 3.93 / 3.94 / 4.33 / 4.87 |
| no_fatigue | 2.97 | 2.95 | 3.80 | 3.68 | 0.783 (0.777-0.790) | 1.009 (1.008-1.011) | 78% / 78% / 99% / 79% | 3.84 / 3.80 / 4.38 / 4.83 |
| banister | 3.03 | 3.13 | 3.83 | 3.82 | 0.791 (0.784-0.797) | 0.967 (0.964-0.971) | 77% / 77% / 98% / 78% | 3.89 / 4.03 / 4.41 / 5.00 |
| noisy_rir | 3.55 | 3.56 | 4.10 | 4.48 | 0.864 (0.859-0.869) | 0.996 (0.994-0.997) | 76% / 76% / 97% / 78% | 3.79 / 3.81 / 4.09 / 5.25 |
| rir_bias | 2.77 | 2.80 | 3.65 | 3.28 | 0.761 (0.754-0.767) | 0.990 (0.988-0.993) | 78% / 78% / 99% / 80% | 4.67 / 4.65 / 5.29 / 5.23 |
| breaks | 3.11 | 3.15 | 3.85 | 3.78 | 0.807 (0.800-0.814) | 0.985 (0.983-0.988) | 78% / 78% / 99% / 79% | 3.94 / 3.98 / 4.08 / 4.92 |
| constant_volume | 2.97 | 2.98 | 3.74 | 3.67 | 0.795 (0.788-0.801) | 0.996 (0.995-0.998) | 77% / 78% / 99% / 78% | 3.82 / 3.82 / 4.23 / 4.80 |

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

Mean fatigue readout x100 and its rank correlation with the simulator's true fatigue, by scenario: main 2.1 (rho 0.558), no_fatigue 0.74 (rho n/a), banister 2.928 (rho 0.716), noisy_rir 1.806 (rho 0.511), rir_bias 2.241 (rho 0.573), breaks 1.752 (rho 0.72), constant_volume 1.753 (rho 0.568).

**Decision: ship ffss forecasts, no fatigue readout.**

Code: model sha256 `a0f7b07305495ad3cf5ef7020384a68bf7a30848e53ce8cde3d5d5cef186a067`, this script sha256 `779f725e7e416cc4495bb03483ebc91ce852d893dac75fb484ccab2e384028b9` (LF line endings),
on commit `2b3ee2f` with uncommitted changes.
