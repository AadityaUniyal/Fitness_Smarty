# Evaluation protocol: weighting logged intake by how sure each entry is

Written 18 December 2026, before the per-entry weighting was added to the body model or run on any seed. The git
history of this file is the record of what was decided in advance. Any later change goes under **Deviations** at
the end, with a date and a reason; nothing above that heading is edited after results exist.

## Question

The body filter (`app/coach/body.py`) treats every logged day as accurate to ±10% of its calories. Each saved entry
now carries its own estimated spread (`app/nutrition/uncertainty.py`: weighed grams are surer than "a katori",
which is surer than "some rice"). If the filter uses the day's spread built from its entries instead of a flat
10%, are its body-fat estimates more accurate, and are its 80% ranges honest?

## Why the test is not circular

The per-entry spreads are assumptions. If the simulator drew errors from exactly those spreads, the weighted
filter would win by construction. So the simulated errors deliberately do **not** match what the app claims:

* **Heavy tails.** Each entry's true error is a Student-t draw with 3 degrees of freedom (rescaled to unit
  variance), times the claimed spread, not a normal draw.
* **Wrong scale per person.** Each person's true errors are the claimed spread times a factor `m` drawn once per
  person, uniformly from 0.5 to 2.0. Some people are much sloppier than the app thinks, some much more careful.
* **Under-reporting is untouched.** The base simulator's per-person under-reporting (0–30%), missed days (0–40%)
  and 4% day-level report noise stay as they are. Per-entry weighting cannot fix systematic under-reporting; it
  is there so the test reflects real logs.

## Simulated people

Seeds: development 9000–9299 (tuning only), held-out 9500–9999 (run once, after freezing).

Each person comes from `sample_body_user(seed)` and is run for 16 weeks by `simulate_body_user` with the
**current coach** policy for every method, so all methods see the same true bodies, weigh-ins, tape readings and
logged days. This tests the filter's estimates only; it does not test whether better estimates change the plan.

On every logged day the day's logged calories are split into 3 to 7 entries (count uniform; shares from a flat
Dirichlet). Each person has a logging style drawn once:

* Portion kind of each entry: weighed grams with probability `w ~ U(0, 0.5)`; the rest split between count,
  household unit and vague in proportions drawn from a flat Dirichlet.
* Food kind of each entry: chosen 50%, parser suggestion 35%, custom 15%. No quality flags.

The claimed spread of each entry is `entry_rel_sd(kind, food)` from the app. The logged entry is the original
share plus its true error (`share × claimed × m × t₃/√3`), floored at zero. The day's logged total is the sum.

## Methods

| Name | Day's intake spread in the filter |
|---|---|
| F, flat | `r × day total` (today the app uses `r = 0.10`) |
| E, per entry | `k × √(Σ entry spreads²)` |

Each method has one setting tuned on the development seeds only: `r` from {0.05, 0.10, 0.15, 0.20, 0.30} and `k`
from {0.75, 1.0, 1.5, 2.0, 3.0}. The value chosen is the one whose 80% body-fat range covers the truth at week 16
for the share of people closest to 80%; ties go to the smaller mean absolute body-fat error at week 16. Values
are frozen and written to the results file before the held-out run.

## Metrics (held-out, weeks 8 and 16)

1. **Main: mean absolute body-fat error at week 16**, percentage points.
2. Mean absolute fat-mass error, kg.
3. **Calibration:** share of people whose true body fat is inside the filter's 80% range.
4. The same metrics for the sloppy third (`m > 1.5`) and the careful third (`m < 1.0`).

Statistics: paired bootstrap 95% interval for E minus F in metric 1 (people resampled, 10,000 draws, seed 0);
Wilson 95% intervals for coverage.

## Decision rule

E replaces F in the app if, on the held-out seeds:

1. E minus F in mean absolute body-fat error at week 16 has a 95% interval entirely below zero; **or** its upper
   end is below +0.10 points and E's week-16 coverage is within 70–90% while F's is not; and
2. E's week-16 coverage is within 65–95%.

Otherwise the filter keeps a flat spread, at F's tuned `r` if that differs from 0.10 and F's held-out week-16
coverage is within 65–95%; else it stays at 0.10. The ranges shown next to intake on screen are reported as
estimates either way, since they describe the assumption rather than the filter. The result is published as it
is.

## Deviations

**18 December 2026, after the held-out run.** Results: `results/intake_eval_dev.md`, `results/intake_eval_heldout.md`.

* Per-entry weighting does not ship: on the held-out seeds E minus F in body-fat error at week 16 was +0.000
  points (95% CI −0.002 to +0.003), and both methods covered the truth about 79.5% of the time. In this
  simulation the day's intake spread barely matters to body-fat estimates; weigh-ins and tape readings carry them.
* **Departure from the rule as written.** The flat-spread clause would move `r` from 0.10 to 0.20 (F's held-out
  coverage 79.6%). It was not applied. Across the whole development grid `r` changed coverage by under one point
  (77.7% to 78.3%) and body-fat error by 0.01 points, so the pick of 0.20 was noise. A check that was **not**
  pre-registered then ran the roadmap evaluation's development seeds with `r = 0.20`: people inside their band at
  week 16 under v3 went from 18.0% to 17.0% (3 fewer of 300; body-model errors unchanged;
  `results/intake_eval_roadmap_check_r020.md`). The roadmap's own held-out result was obtained at 0.10. With no
  measured gain and a possible small loss, `r` stays 0.10. This is a judgement made after seeing results, and is
  recorded here as one.
* The per-entry spreads are still stored and shown as ranges next to intake, labelled as estimates.
