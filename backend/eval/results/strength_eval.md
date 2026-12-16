# Load prescription: fresh split

2000 simulated lifters per scenario, 24 sessions each, seeds from 90000; see the header
of `eval/run_strength_eval.py` for the simulator and its assumptions. "On target" means the lifter really had
1-3 reps in reserve on the first set at the prescribed load (target 2). Sessions 3-24.

| Scenario | Kalman | RIR rule | Linear | Double | Repeat | Best | Kalman - best (95% CI) | Too heavy: Kalman / best |
|---|---|---|---|---|---|---|---|---|
| main | 51.4% | 47.5% | 40.2% | 22.6% | 13.8% | rir_rule | +3.8% (+3.1% to +4.5%) | 9.2% / 17.5% |
| noisy_day | 34.0% | 31.2% | 29.9% | 22.4% | 13.3% | rir_rule | +2.8% (+2.3% to +3.4%) | 16.0% / 31.8% |
| noisy_rir | 52.6% | 42.0% | 40.1% | 22.3% | 13.0% | rir_rule | +10.6% (+9.9% to +11.3%) | 11.2% / 22.8% |
| rir_bias | 41.9% | 44.4% | 40.2% | 23.9% | 13.2% | rir_rule | -2.5% (-3.1% to -1.8%) | 6.5% / 10.6% |
| breaks | 52.1% | 46.2% | 39.0% | 19.3% | 13.3% | rir_rule | +5.9% (+5.2% to +6.7%) | 12.9% / 20.8% |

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
