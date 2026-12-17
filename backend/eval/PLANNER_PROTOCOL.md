# Evaluation protocol: daily meal planner

Written 16 December 2026, before any planner code or result exists. The git history of this file is the record
of what was decided in advance. Any later change goes under **Deviations** at the end, with a date and a reason.

## What the planner does

Given a day's calorie, protein, carb and fat target (from the coach) and the foods a person has logged in the
last 30 days, it proposes breakfast, lunch, an evening snack and dinner in household portions. It prefers foods
the person already eats, avoids repeating yesterday's plan, never uses foods with data-quality flags, and can be
limited to vegetarian foods.

## Objective (shared by every method)

All terms are in percentage points of the day's target, so they can be added:

| Term | Weight |
|---|---|
| Calories: distance from target (either side) | 1.0 |
| Protein: shortfall below target | 1.0 |
| Protein: more than 30% above target | 0.25 |
| Fat: above target | 0.5 |
| Carbs: distance from target | 0.25 |
| Each meal: distance of its calories from its share (25 / 35 / 10 / 30%) | 0.2 |
| Each food the person hasn't logged in 30 days | 2.0 |
| Each food also in yesterday's plan | 1.0 |

Each meal has 1 to 3 foods; each food is 0.5, 1, 1.5 or 2 of its household portion (capped per food).

## Methods compared

1. **Planner (candidate to ship):** pure Python. Enumerate every meal combination from that meal's candidate
   foods, keep the best per meal, beam-search the four meals on the full objective, then improve by swapping
   one food or portion at a time until nothing helps.
2. **Exact:** the same objective as a mixed-integer program solved by HiGHS (SciPy), with absolute deviations
   linearised. It is the ceiling for this objective.
3. **Best logged day:** the person's past logged day closest to the calorie target, every food scaled by the
   same factor to hit calories exactly. This is what a person can do without a planner.
4. **Fixed template:** the four-meal template day used by the demo, scaled to calories.

## Simulated people

Each person gets a calorie target (uniform 1,400 to 3,200 kcal) and body weight (uniform 45 to 110 kg), with
macros from the app's own `app/coach/targets.py` rules; 60% are vegetarian. Their history is 14 logged days
built from 3 to 6 foods per meal drawn from the planner's everyday food list and the demo's foods, with
portion sizes that vary ±30%. These are assumptions, not measured eating patterns.

Development: seeds 0 to 199. Fresh: seeds 10,000 to 10,999, run once after the planner is frozen.

## Measures

- **Success (primary):** calories within ±5% of target, protein at least 90% of target, and fat at most 115%.
- Familiar share: fraction of planned calories from foods the person has logged.
- Solve time per day (p50, p95) on the development laptop.

## Ship rule (fresh split)

The planner ships if all three hold:

1. Its success rate is within 3 points of the exact method: the lower end of the 95% paired bootstrap
   interval of (planner − exact) is above −3 points.
2. It beats the best logged day by at least 10 points, with the 95% interval excluding 0.
3. Its p95 solve time is at most 500 ms.

If (1) fails but the exact method's p95 time is at most 2 s, the exact method ships instead (adding SciPy to
the API). If (2) fails, no planner ships.

## Real use

Each plan the app makes is stored. Adherence for a planned day is the share of planned calories whose food
was logged that day (each food counted up to its planned amount). It is reported as measured, with the number
of planned days, and not compared to any simulated figure.

## Deviations

- **16 December 2026, before the first development run.** The planner is implemented with NumPy arrays
  rather than plain Python loops, because enumerating up to about 70,000 combinations per meal in plain Python
  took several seconds. It still uses no optimisation solver. NumPy becomes an explicit API dependency (it was
  already installed on Render through pandas). The improvement step changes one whole meal at a time, and then two
  meals at once over each meal's 200 best combinations, instead of one food or portion at a time: on a small
  test problem the single-meal step stopped short of the brute-force optimum, and the two-meal step reached it.
  For speed the planner drops meal combinations below 0.25 or above 2 times that meal's calorie share. The exact
  method keeps every combination, so it remains the ceiling.
- **16 December 2026, after the development run (ship rule passed on dev: planner and exact both 70.0%, best
  logged day 6.0%, planner p95 465 ms).** The first fresh run was stopped by a session restart before it printed
  or wrote anything, so no fresh result was seen. The evaluation script now saves each person's result to a
  git-ignored checkpoint (`eval/data/`), keyed by commit, so an interrupted run resumes. The planner, the
  simulated people, the measures and the ship rule are unchanged; the fresh run is repeated from the start.
- **16 December 2026, after the fresh run (planner 69.8%, exact 70.1%, best logged day 3.5%; rules 1 and 2
  pass; planner p95 767 ms, so rule 3 fails and the planner does not ship on this run).** While the run was
  going, the same laptop also ran test suites, production builds and a browser for other work on the project,
  which the protocol did not intend. As a diagnosis (plans identical, nothing decided from it), the planner was
  re-timed for the 50 people who were slowest in the run: median 369 ms instead of 958 ms, slowest 614 ms
  instead of 5,247 ms; for 50 random people the median was 198 ms against 145 ms. Four of those 50 still took
  more than 500 ms, so a quiet p95 could still fail. Declared before running it: the planner's solve time is
  measured once more for all 1,000 fresh people with nothing else running, by `eval/retime_planner.py`, on code
  whose planner, nutrition and evaluation files are unchanged since `d1241db`. It also checks that every plan
  is identical to the run's. Rule 3 is decided by that p95, rules 1 and 2 keep the results above, there is no
  further re-run, and both timings are reported. If the p95 is above 500 ms, the planner does not ship.

## Version 2: vegetarian protein foods, protein from a reference weight, and swapping a dish

Written 17 December 2026, after the three changes were coded and before any version 2 result (development or
fresh) was seen. The version 1 results above stand as they were.

**What changed.**
1. Four plain vegetarian protein foods from USDA SR Legacy join the planner's list: firm tofu, dry soya chunks
   (as defatted soy flour), nonfat hung curd and 1% milk. Version 1's vegetarian success (50.2%) matched the
   exact method's (50.7%), so the food list, not the search, limited vegetarian plans.
2. The coach's protein target uses 1.6 g per kg of a reference weight: the person's weight, or the weight at
   BMI 25 for their height if that is lower. This is a nutrition default, chosen because protein needs follow
   lean mass more than total weight. It makes targets easier for heavier people, so it is **not** judged by
   plan success; its effect is reported separately and labelled as an easier target.
3. A person can swap one dish: the rest of the day stays, and that meal is re-planned without the dish.

**Conditions.** A: version 1 foods, version 1 protein rule. B: version 2 foods, version 1 protein rule.
C: version 2 foods, version 2 protein rule (what ships). B − A is the effect of the foods; C − B is the effect
of the easier protein target.

**Simulated people.** As in version 1 (calorie target 1,400–3,200 kcal, weight 45–110 kg, 60% vegetarian,
14 days of history), plus sex (50/50) and height: women Normal(155, 6) cm, men Normal(168, 7) cm, clipped to
140–195 cm. Heights are an assumption, not measured data. Histories are drawn from the version 1 food pool in
every condition, so nobody has "eaten" the new foods and they carry the not-logged penalty.
Development: seeds 0–199. Fresh: seeds 20,000–20,999, run once.

**Measures.** Success as in version 1. The planner runs in A, B and C; the exact method runs in C for the first
300 fresh people only (it is slow). Planner time is measured in C with nothing else running on the laptop.
Swapping is measured in C: for each person the first non-staple lunch dish is swapped once, and the share of
swapped plans that still meet the target and the swap time are reported.

**Ship rule for the foods (fresh split).**
1. Vegetarian success B − A is at least +10 points, with the lower end of the 95% paired bootstrap CI above 0.
2. Non-vegetarian success B − A has the lower end of its 95% CI above −2 points.
3. In C, planner − exact on the 300 people has the lower end of its 95% CI above −3 points.
4. In C, the planner's p95 time is at most 500 ms.

If any fails, the four foods are taken out of the planner's list (they stay in the food table for logging).
The protein rule and swapping ship either way; their numbers are reported as measured.
