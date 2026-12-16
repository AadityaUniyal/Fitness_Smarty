# Load prescription: dev split

2000 simulated lifters per scenario, 24 sessions each, seeds from 1000; see the header
of `eval/run_strength_eval.py` for the simulator and its assumptions. "On target" means the lifter really had
1-3 reps in reserve on the first set at the prescribed load (target 2). Sessions 3-24.

| Scenario | Kalman | RIR rule | Linear | Double | Repeat | Best | Kalman - best (95% CI) | Too heavy: Kalman / best |
|---|---|---|---|---|---|---|---|---|
| main | 51.8% | 47.5% | 40.4% | 22.9% | 14.2% | rir_rule | +4.3% (+3.6% to +5.0%) | 9.4% / 17.4% |
| noisy_day | 33.7% | 31.3% | 29.7% | 21.9% | 12.9% | rir_rule | +2.4% (+1.8% to +3.0%) | 16.4% / 32.0% |
| noisy_rir | 51.9% | 41.8% | 40.1% | 22.5% | 13.5% | rir_rule | +10.1% (+9.4% to +10.8%) | 12.3% / 23.0% |
| rir_bias | 41.2% | 44.2% | 39.7% | 23.0% | 13.9% | rir_rule | -3.0% (-3.7% to -2.4%) | 6.7% / 10.4% |
| breaks | 51.3% | 46.5% | 38.9% | 19.4% | 13.8% | rir_rule | +4.8% (+4.0% to +5.6%) | 13.9% / 20.3% |

## Ship rule (written before the fresh run)

```
Ship the Kalman tracker's prescriptions only if, on the fresh split:
  1. main: its on-target rate is at least 3 points higher than the best baseline's (best = highest on-target rate
     among rir_rule, linear, double, repeat on that scenario), and the 95% bootstrap CI of the difference,
     resampling lifters, excludes 0;
  2. main: its too-heavy rate is no more than 2 points above that baseline's;
  3. noisy_day, noisy_rir, rir_bias and breaks: the lower end of the 95% CI of (Kalman - best baseline) on-target
     rate is above -2 points.
Otherwise ship the best baseline from the main scenario.
```

- PASS: 1 main: +3 points on target, CI excludes 0
- PASS: 2 main: too heavy at most +2 points
- PASS: 3 noisy_day: CI lower end above -2 points
- PASS: 3 noisy_rir: CI lower end above -2 points
- FAIL: 3 rir_bias: CI lower end above -2 points
- PASS: 3 breaks: CI lower end above -2 points

**Decision: ship rir_rule.**

Code: tracker sha256 `d2035fa112b700b1043492574df47d946ca29907c26b34008fcc7357ed7c2e7f`, this script sha256 `6f43dec82a9bf55f55b0d7994680ea61fb4560126388e1b47edf39c040732ba2` (LF line endings),
on commit `89cff50` with uncommitted changes.
