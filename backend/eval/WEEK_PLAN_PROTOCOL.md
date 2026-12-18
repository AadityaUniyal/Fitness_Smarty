# Evaluation protocol: weekly meal plan and learning from swaps

Written 18 December 2026, before the week planner or the preference learner was written or run on any seed. The
git history of this file is the record of what was decided in advance. Any later change goes under **Deviations**
at the end, with a date and a reason; nothing above that heading is edited after results exist.

Two questions, each with its own decision rule. Part B uses whichever planner part A ships.

## Part A: does planning the week at once beat planning each day on its own?

### Simulated people

From the daily planner's simulator (`eval/run_planner_eval.py`, `make_person`, with today's food list): a calorie
and macro target, vegetarian or not, and 30 days of logged history. Seeds: development 30000–30199 (tuning only),
held-out 31000–31499 (run once, after freezing). Every day of the week has the same target (no training-day split)
and every person cooks at home (no mess menu).

**Budget.** Each person's weekly budget is the cost of their week under B0 (below) times a factor drawn uniformly
from 0.7 to 1.2, from its own random stream. So the budget is tighter than today's planner for most people and
looser for some. Costs use `app/planner/prices.py`, the developer's estimates (not a survey).

### Methods

| Name | How the week is made |
|---|---|
| B0, day by day | Today's daily planner run for each day in order, with the previous day's plan as "yesterday" (what the app does when someone plans each morning). No budget. |
| W, week planner | Same foods, portions, meal rules and objective as the daily planner, plus three terms: a variety penalty `w_var` per other day of the week the same non-staple food is planned; the existing repeat penalty for the day before **and** after; and a budget term `w_budget × max(0, day cost − allowance) / allowance × 100`. Pass 1 plans the days in order with allowance = remaining budget / remaining days. Pass 2 re-plans each day with the other six fixed, allowance = budget − their cost. |

"Non-staple" means every role except `staple` (roti, rice, bread, idli and dosa may repeat daily).

### Tuning (development seeds only)

`w_var` from {0.5, 1, 2, 3} and `w_budget` from {0.5, 1, 2}: the pair with the highest main metric; ties go to the
lower median planning time. Frozen and written to the results file before the held-out run.

### Metrics (held-out)

1. **Main: a good week.** Share of people whose week has all three of: the day target met (`meets_target`: kcal
   within 5%, protein at least 90%, fat at most 115%) on at least 6 of 7 days; cost within the budget; no
   non-staple food on more than 3 of the 7 days.
2. Each of the three parts on its own; mean days meeting the target; distinct non-staple foods per week; week cost
   as a share of the budget.
3. Time to plan a week on the development machine, median and 95th percentile.

Statistics: exact McNemar test and paired bootstrap 95% interval (people resampled, 10,000 draws, seed 0) for W
minus B0 in metric 1 and in mean days meeting the target; Wilson intervals for shares.

### Decision rule

W ships if, on the held-out seeds:

1. W minus B0 in the main metric has a 95% interval above zero;
2. W minus B0 in mean days meeting the target has a 95% interval whose lower end is above −0.3 days; and
3. W's 95th-percentile time to plan a week is at most 3 seconds on the development machine.

Otherwise the app's week view is seven daily plans from B0, with the cost shown but no budget.

The mess week (a remembered menu per weekday) is a product feature built on the same planner and is **not**
evaluated here: mess dishes are fixed by the menu, so there is little to vary.

## Part B: does learning from swaps make plans people keep?

### Simulated people

Same simulator. Seeds: development 32000–32099, held-out 33000–33299. Each person has a hidden chance of keeping
each food when it is planned: `logit(p) = 1.0` for foods in their history, `−0.5` for others, plus a normal draw
with standard deviation 1.2 per person and food. For 8 weeks the planner makes a week; for each planned item the
person keeps it with probability `p`, otherwise swaps it. Only the first decision on each planned item counts, and
it is the only signal the learner gets: kept adds 1 to the food's `α`, swapped adds 1 to its `β`.

### Methods

All add `w_pref × (1 − θ)` to a food's penalty when it is planned, where `θ` is:

| Name | θ |
|---|---|
| N, no learning | 0.5 for every food (a constant, so plans are unchanged) |
| G, greedy | the posterior mean `(1 + α) / (2 + α + β)` |
| T, Thompson sampling | a draw from Beta(1 + α, 1 + β), made once per food per week |

`w_pref` from {1, 2, 4}, tuned on development seeds for T's main metric, frozen before the held-out run. G uses the
same value.

### Metrics (held-out)

1. **Main: share of planned items kept in weeks 5 to 8.**
2. Kept share by week; mean days per week meeting the target (before swaps).

Statistics: paired bootstrap 95% intervals (people resampled, 10,000 draws, seed 0).

### Decision rule

T ships if, on the held-out seeds, T minus N in the main metric has a 95% interval above zero and T minus N in mean
days meeting the target has a lower end above −0.3 days. If G minus T in the main metric has a 95% interval above
zero, G ships instead, under the same two conditions against N. If neither meets them, nothing is learned from
swaps and the result is published as it is.

## Deviations

**18 December 2026, before any part B run.** The preference term is `w_pref × (0.5 − θ)`, not `w_pref × (1 − θ)`.
With the written form, method N adds `0.5 × w_pref` to every planned food, which favours meals with fewer foods
and so changes plans, contradicting "a constant, so plans are unchanged". Subtracting the same constant from every
food leaves every comparison between foods as written and makes N exactly today's planner. Part B also plans
without a budget (the protocol does not give one).
