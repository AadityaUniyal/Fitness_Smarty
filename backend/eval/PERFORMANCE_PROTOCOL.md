# Evaluation protocol: personal performance model

Written 17 December 2026, before any model code or result exists. The git history of this file is the record
of what was decided in advance. Any later change goes under **Deviations** at the end, with a date and a reason.

## The question

Can Smarty forecast how strong a lifter will be at their next session, with error bars that mean what they
say, better than the tracker it ships today? Also, is part of the day-to-day swing explained by fatigue from
recent hard sets, so the app can say "recent training is costing you about X% today"?

## What is forecast

For each loaded exercise in a session, the observation is the log of the session's best estimated one-rep max
from logged sets, using Epley with reps in reserve: `log(w * (1 + (reps + rir) / 30))`. This is the same
observation as `app/training/strength.py`. A forecast is a full predictive distribution for that number, made
before the session from everything logged earlier.

## Methods compared

1. **Fitness–fatigue state-space model (candidate, `ffss`).** Per user, a joint state over every loaded
   exercise:
   - each exercise has a level and a slope (a local linear trend), which is the slow "fitness" channel. A
     random-walk trend replaces Banister's fixed fitness kernel, which is hard to separate from a trend;
   - a fast "fatigue" channel shared across exercises. It is a cost of `k_local * L_e(d) + k_system * S(d)`,
     where `L_e` is the exponentially decaying sum of that exercise's hard sets on earlier days, `S` is the
     same over all hard sets in all exercises, and the decay time is tau. A hard set is one with 4 or fewer
     reps in reserve. Bodyweight sets count toward `S`;
   - `k_local` and `k_system` are learned per user. They start from a population prior (the hierarchy) and are
     updated in the same Kalman filter as the levels, so the posterior is exact given tau;
   - the noise scale is unknown and learned per user with a conjugate inverse-gamma prior, so forecasts are
     Student-t: wider when there are few sessions;
   - tau is not fixed. The model averages over tau in {2, 4, 7, 12} days and a no-fatigue model, weighted by
     each one's marginal likelihood (Bayesian model averaging). Prior weight is equal for all five.
   - Population prior hyperparameters (means and SDs of the two k's, and the inverse-gamma prior) are fitted
     by empirical Bayes on the development split only, then frozen.
2. **Trend with learned noise (`trend_t`).** The same model with no fatigue channel. This is the ablation that
   separates the fatigue channel from the learned noise and Student-t forecasts.
3. **Shipped tracker (`kalman`).** `app/training/strength.track` per exercise, forecasting
   Normal(predicted level, state variance + observation variance). This is the baseline to beat.
4. **Last value (`last`).** Normal around the last observation, with the SD of that person's past
   session-to-session changes on that exercise (0.09 * sqrt(2) until three changes exist). A sanity floor.

The observation-noise factor for high-rep work (more than 12 reps to failure) is decided from the exercise's
planned rep target plus 2 reps in reserve, never from the outcome being forecast.

## Simulated lifters

There is no public dataset of logged sets with reps in reserve, so lifters are simulated, and every number
below is an assumption. To avoid grading the model on its own equations, the main simulator's fatigue is
**not** the model's form: it is delayed (peaks one to three days after the session rather than decaying at
once) and it saturates with volume.

- Full-body sessions with three loaded exercises, each with a rep target from {5, 8, 10, 12} and 2 reps in
  reserve. Loads come from the app's shipped RIR rule. 30 sessions; gaps of 1, 2, 2 or 3 days; 10% of gaps
  add a 7–21 day break, losing 0.2% a day after the first week.
- Sets per exercise per session: 2–5 (equal chance). 10% of sessions are "big days" with 6 sets of
  everything, and each exercise is skipped in 10% of sessions.
- True capacity per exercise: start 30–120 kg; gains of 0.2–1.2% per session fading with an e-folding of
  20–80 sessions; readiness shared by the session's exercises with SD 2–5%; per-exercise day noise SD 1.5%.
- Fatigue cost for exercise e on day d: `c * tanh(X_e(d) / 8)`, where
  `X_e(d) = sum over earlier days d' of (hard sets of e + 0.3 * hard sets of other exercises) * g(d - d')`
  and `g(t) = (t / theta) * exp(1 - t / theta)`, with theta 1–3 days and c 0–8%, both per lifter.
- Reps to failure follow Epley's formula at the day's capacity. Each later set in a session has 3% less
  capacity. Reported RIR has rounding and noise with SD 1 rep, clipped to 0–10.

Scenarios (each 1,000 lifters):

| Scenario | Change from main |
|---|---|
| main | none |
| no_fatigue | c = 0 for everyone (the fatigue channel can only hurt) |
| banister | fatigue is the model's own form: linear in sets, exponential decay with tau 2–7 days (reported, not used to decide) |
| noisy_rir | RIR report SD 2 reps |
| rir_bias | lifters also report one rep less in reserve than they had |
| breaks | 30% of gaps add a break |
| constant_volume | always 3 sets, no big days, no skipped exercises (fatigue barely varies) |

Development: seeds from 1,000. Fresh: seeds from 50,000, run once after the model and script are frozen.
Tuning on development is allowed: the hyperparameters, the tau grid, the trend noise ratios, the hard-set
cut-off.

## Measures

Forecasts are scored for sessions 6–30 (five sessions of history first), on every exercise performed.

- **CRPS (primary)** in log units, approximated by twice the mean pinball loss over the 1%, 2%, …, 99%
  quantiles. The same approximation is used for every method. Lower is better; it rewards sharp forecasts
  only when they are also calibrated.
- 80% interval coverage: the share of observations inside the 10%–90% forecast interval.
- Error of the forecast median against the lifter's true capacity that day (only a simulation can measure
  this).

Each lifter's scores are averaged first, so every lifter counts once. 95% CIs come from 2,000 bootstrap
resamples of lifters, paired across methods.

## Ship rule (fresh split)

Write R(m) = mean CRPS of method m / mean CRPS of `kalman`, with a paired bootstrap CI.

1. main: R(ffss) ≤ 0.97 and the upper end of its 95% CI is below 1.
2. main: ffss 80% coverage is between 75% and 85%.
3. no_fatigue, noisy_rir, rir_bias, breaks and constant_volume: the upper end of the 95% CI of R(ffss) is at
   most 1.01 (never more than 1% worse than the shipped tracker).
4. main: ffss beats `trend_t`, meaning the upper end of the 95% CI of CRPS(ffss) / CRPS(trend_t) is below 1.

Decision:
- All four pass: ship `ffss`, with forecasts and the fatigue readout.
- 1–3 fail for `ffss`, or 4 fails: if `trend_t` passes 1–3 (with `trend_t` in place of `ffss`), ship its
  forecasts **without** any fatigue readout.
- Otherwise ship nothing new. Report the negative result.

Whatever happens, the result goes in the README, and the model only draws forecasts. Load prescriptions stay
with the shipped RIR rule. This evaluation says nothing about prescriptions.

## Known limits, stated in advance

- A simulation, written by the same person as the model. Rule 3's scenarios and the non-matching fatigue form
  are the guard against that, not a cure. Real logs could behave differently.
- The population prior comes from simulated lifters. With real users it should be refitted from their logs.
- Development and fresh splits come from the same simulator, which favours the empirically-fitted prior; the
  no_fatigue scenario tests the prior when it is wrong.

## Deviations

All three were made on the development split, before the fresh split was run. None loosens the ship rule.

1. **Fitness term and a readout check (17 December 2026).** On development data the "fatigue" channel helped
   *more* in the no_fatigue scenario than in main, and its readout was negative for 90% of no-fatigue lifters.
   It was measuring the net effect of recent training. The simulator's gains come per session, which a
   calendar trend can't follow. So every variant gets Banister's positive fitness term: all hard sets, decayed
   over 21 days, with a coefficient learned like the fatigue ones. `trend_t` keeps the fitness term and drops
   only the fatigue channel, so rule 4 now tests fatigue beyond fitness. A new rule gates the readout only:
   5. main: the rank correlation between ffss's fatigue readout and the simulator's true fatigue cost, over
      all scored forecasts, is at least 0.3; and no_fatigue: the mean readout is within ±0.5%.
   If 1–4 pass and 5 fails, ffss forecasts ship without the readout.
2. **Prior SDs by type-II maximum likelihood.** The moment estimate of the between-lifter SD of the k's came
   out below zero (30 sessions can't show how lifters differ) and stopped at an arbitrary floor. The SDs are
   instead chosen from 0.0025–0.08 to maximise the summed marginal likelihood of the development lifters. The
   means are still the average per-lifter posterior under a vague prior.
3. **Observation unchanged.** I checked whether the best-of-session observation inflates on high-volume days
   (it would mimic fatigue). It does not in this simulator: later sets are weaker, which cancels the extra
   chances. The observation stays the best set, as written.
