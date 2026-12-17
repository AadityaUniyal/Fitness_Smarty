# Evaluation protocol: body model and roadmap (Smarty v3)

Written 18 December 2026, before the body model, the roadmap planner or the simulator changes were run on any
seed. The git history of this file is the record of what was decided in advance. Any later change goes under
**Deviations** at the end, with a date and a reason; nothing above that heading is edited after results exist.

Design: `docs/ROADMAP_DESIGN.md`, sections 4, 5 and 7.

## Question

Starting from the same simulated people with the same chosen look and a 16-week deadline, does the body model
plus weekly re-planning (v3) leave more people inside their look's target body-fat band at the deadline than the
coach Smarty runs today?

## Simulated people (`app/coach/simulate_body.py`)

Built on the existing simulator (`app/coach/simulate.py`): the same profiles, expenditure, water noise, logging and
weigh-in habits. Added hidden truth that the v3 model does **not** share:

* **Fat/lean split.** Forbes' constant `C_true` is drawn per person from 7 to 14 kg (v3 assumes 10.4). Energy
  per kg: fat drawn from 9,000 to 9,800 kcal, lean from 1,600 to 2,000 (v3 assumes 9,440 and 1,816).
* **Training effect.** `θ_true` drawn from 0 to 1, independent of v3's prior. The realistic lean-gain cap by
  experience is multiplied by a draw from 0.6 to 1.4.
* **Training done.** Each person does a share of their planned sets drawn from 0.4 to 1.0, with day-to-day
  noise. The planner is told only what was logged.
* **Starting body fat.** Drawn around the Deurenberg BMI estimate with a standard deviation of 5 percentage
  points, so the app's starting estimate is wrong by a realistic amount.
* **Tape measurements.** Half the people measure waist and neck each week; the reading is the true body fat
  plus noise with a standard deviation of 3.5 percentage points.
* **Look.** Muscular 30%, fit / athletic 25%, slim / toned 30%, strong 5%, healthy 10%. Experience: beginner
  50%, intermediate 35%, advanced 15%.

## Methods

All methods use the same safety rules (calorie floor, rate caps) through `compute_target`.

| Name | Calories | Plan |
|---|---|---|
| B0 fixed | formula estimate, set once | the look's default rate held for 16 weeks |
| B1 current coach | today's adaptive estimator | the look's default rate (`DIET_FOR_GOAL` through the training goal), re-estimated weekly |
| B2 weight-only re-planning | today's adaptive estimator | a target weight worked out once at the start from the band, assuming lean mass stays the same; weekly rate = remaining distance / remaining weeks, capped |
| **v3** | body-model expenditure (formula + `b`) | MPC roadmap, re-planned weekly from the body filter |

## Metrics

* **Main:** share of people whose *true* body fat is inside their look's band at the end of week 16. For
  "healthy" the band is ±1 kg of starting weight; for "strong" it is body fat no more than 2 points above the
  start. Reported overall and by look.
* Distance outside the band at week 16, for those outside.
* True lean-mass change for muscular and fit people.
* Body-model error at weeks 4, 8, 12 and 16: absolute error of fat mass, lean mass and body fat (v3 only, and
  against a Deurenberg-only baseline that never updates).
* **Calibration:** share of people whose true body fat falls inside v3's 80% range at weeks 8 and 16. Target
  70% to 90%.
* **Safety:** number of person-weeks below the calorie floor or beyond the rate caps. Must be zero for every
  method.
* **Run time:** median and 95th-percentile time of one weekly re-plan on this machine.
* **Sensitivity:** the main metric repeated with all people's `C_true` set to 7 and then 14, and `θ_true` set to
  0 and then 1.

## Seeds and procedure

* **Development:** seeds 5000–5299. All tuning (filter noise, score weights, grids) uses these only.
* **Held-out:** seeds 6000–6499, run **once**, after every v3 setting is frozen in a commit. The main results
  are from this set.
* Every method sees the same people and the same daily noise (paired comparison).

## Statistics

* Wilson 95% intervals for each share.
* v3 against B1: exact McNemar test on the paired in-band outcome, and a bootstrap 95% interval for the
  difference in shares (people resampled, 10,000 draws, seed 0).

## Decision rule

v3 replaces the current weekly target in the app only if, on the held-out seeds, all of these hold:

1. The difference in the main metric, v3 minus B1, has a 95% interval that excludes zero, in v3's favour.
2. Calibration of the 80% range at week 16 is between 70% and 90%.
3. Zero safety violations.

If v3 fails, the result is published as it is, the app keeps today's coach for calories, and the roadmap is shown
as guidance only.

## Deviations

None yet.
