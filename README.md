# Smarty: gym trainer and diet planner

Smarty builds your workouts, plans and tracks your diet for your goal, and adjusts both from what you lift, eat
and weigh. It is built for Indian food: you log meals the way you would say them. Women get every feature plus
**Sakhi**, a separate section with cycle-aware care.

**Live:** [smartyfit.vercel.app](https://smartyfit.vercel.app). Click **Try the demo** for an
account with 8 weeks of simulated history (no sign-up). The API runs on a free Render instance that sleeps
when idle, so the first request after a quiet spell can take up to a minute.
Frontend on Vercel, FastAPI on Render, Postgres on Neon.

The previous version of this project (v1) is kept on the
[`archive/v1`](https://github.com/AadityaUniyal/Fitness_Smarty/tree/archive/v1) branch.

- **Pick a look, get a roadmap:** say what you want to look like (muscular, fit and athletic, slim and toned,
  strong, or healthy) and Smarty turns it into a body-fat band, then plans phases to get there: lean out, build,
  recomposition, diet breaks and maintenance, with calories, protein (1.6 to 2.0 g/kg) and the training focus for
  each. A body model (an unscented Kalman filter over fat mass, lean mass and an energy-balance offset, using the
  Forbes/Hall partition of weight change) estimates where you are from weigh-ins, food logs, training and an
  optional tape measure (US Navy formula). A model-predictive planner searches the phase plans over the model's
  uncertainty, uses only the first week, and re-plans every Monday. Home shows this week's phase and Progress
  charts the path with an 80% range. Design: [ROADMAP_DESIGN.md](docs/ROADMAP_DESIGN.md).
- **Tabs:** Home (dashboard: roadmap, today's calories, today's workout, weight), Eat (today's food and the meal
  plan), Log, Train, Progress (roadmap, this week's target, charts, check-ins) and Me. Sign in with email or Google.
- **Type a meal in Hinglish:** "2 roti, ek katori dal aur thoda chawal", "poha with curd and chai",
  "1 plate rajma chawal". A deterministic parser splits the meal, reads Hindi and English quantities and
  household units (katori, plate, glass, chammach), and matches each food to the Indian Nutrient Databank.
  It says when it is unsure and lets you correct the food or the grams before anything is saved.
- **Ask AI, only when you press it:** when the parser can't find a food, the Log page offers to send the meal
  text (nothing else) to Groq, which rewrites it as plain items such as "2 piece litti". Smarty's own parser
  and food table then pick the foods and grams, so the AI never supplies nutrients, and you check every item.
  Daily caps (15 per user, 90 for the server) keep it on Groq's free tier. **Not yet evaluated:** its
  pre-registered test ([AI_READER_PROTOCOL.md](backend/eval/AI_READER_PROTOCOL.md)) hasn't been run. If Groq
  is missing or fails, Google Gemini reads the text instead.
- **Snap your plate:** pick or take a photo of a meal; it is shrunk on the phone (which drops its location data)
  and sent to Google Gemini, which only names the foods and rough portions. Smarty's parser and food table again
  supply the grams and nutrients, and you check them before saving. Caps of 8 photos per user and 100 for the
  server a day. Gemini's free tier may not serve the EU, EEA, UK or Switzerland, so both Gemini features are off
  when the browser's time zone or the host's country header points there
  ([region.py](backend/app/ai/region.py)). **Not evaluated:** how well it names foods from photos is unknown.
- **Mess mode, for hostel students:** tick what the mess served today (common dishes are one tap, and the
  menu is remembered per weekday, since mess menus repeat). Smarty picks how much of each dish to take, and
  suggests add-ons to keep in your room or buy nearby (curd, milk, peanuts, sprouts, eggs) only when the mess
  food can't reach your protein, each at one meal and in a sensible amount. On 1,000 simulated students it met
  the targets 52% of the time, against 2% for a normal plate of everything scaled to your calories. When it
  can't, it says protein is short rather than piling on curd. The menus were simulated, not surveyed.
- **This week:** seven daily plans from today in one tap, each day's mess menu taken from that weekday, with a
  rough rupee cost per day and for the week (the developer's price estimates). A planner that handles the whole
  week, with variety and a budget, was tested and did not pass its own rule, so it is not used (see Results).
- **Plans learn what you swap:** each swapped dish counts against it and each planned day you didn't change counts
  for its dishes, so dishes you keep dropping come up less. In simulation this raised the share of planned dishes
  kept from 65.5% to 74.4% without missing the target more often.
- **A target that adapts to you:** the first week's target comes from a standard formula, which can be off
  by several hundred calories for one person. Each Monday the coach compares how your weight trend moved with
  what you logged, estimates what you actually burn, and resets the target. Every number comes with a
  plain-English explanation and a confidence level.
- **Diet and training adjust each other:** training days get up to 10% more calories as carbs and rest days give
  it back, so the week's total is unchanged to the gram (switch it off in Train). **Live workout mode** walks through
  a session set by set with a rest timer, keeps the screen on, adjusts the next set's load from how many reps you
  had left, survives a reload or going offline, and ends with a summary and any new bests.
- **Plateau check:** a change-point test on the last six weeks of weigh-ins says when weight loss has really
  stalled rather than being hidden by water, how sure it is, and what to check. It never cuts calories on top of
  the weekly re-plan. On 1,000 held-out simulated people it caught 30% of stalls within 3 weeks against 26% for a
  fixed rule at about 10% false alarms: better, narrowly, and still slow, because water noise is large.
- **Reminders (push notifications):** at most two a day, only for habits you already have (weighing in,
  logging, training) and only while still undone. Off until the server has push keys.
- **Works offline:** meals and workout sets saved without a connection are queued on the device (IndexedDB) and
  synced exactly once when the connection returns; the app itself opens offline (service worker + web app
  manifest). With two phones, the newest recorded save wins whatever order saves arrive in, and an edit to an
  entry deleted elsewhere is refused ([rules](docs/RUNBOOK.md#offline-saves-and-two-devices)).
- **Calories with a range:** each logged entry carries an estimated spread from how it was entered (weighed grams
  are surest, "some rice" least), shown as "give or take" on Today and beside each entry. The spreads are stated
  assumptions, not measurements.
- **Sakhi, a section for adult women:** its own look, behind a women-only 18+ check on the server. It shows
  daily iron, calcium and folate from your meals against ICMR-NIN 2020 requirements for adult women, and
  suggests up to three everyday foods that would close the gaps within a calorie budget. Its Cycle page
  predicts the next period with a Bayesian model, and the period dates are encrypted in the browser
  (AES-256-GCM, key derived from a passphrase the server never sees). A ten-second daily check-in (energy,
  bleeding, symptoms) is saved in the same encrypted vault; after two cycles of check-ins the page shows your own
  patterns (energy by part of the cycle, symptoms that recur), and cycles outside the usual FIGO 2018 ranges get a
  "worth a look with a doctor" note rather than a diagnosis. A hormonal-contraception setting pauses predictions
  and patterns. All of this runs in the browser. On a period day, or after a low-energy check-in, Train offers a
  lighter day (about 10% less weight, one set fewer, 2 more reps in reserve); the server stores only the date, and
  lighter-day sets don't change your next loads. In pregnancy or while breastfeeding, the
  coach switches to ICMR-NIN 2020's energy and protein additions with no weight-loss goal, and a meal-pattern view
  (useful with PCOS) shows regularity, protein and fibre without prescribing a diet. In the year after birth, Train
  eases you back in: until your postnatal check and for 6 weeks after you mark it, 2 more reps in reserve and a set
  fewer, with lifts last done before the birth restarting at about 70% (Smarty's own cautious rule), and running not
  before 12 weeks (Goom, Donnelly & Brockwell 2019). In perimenopause the Cycle page drops its FIGO cycle-length flags
  and check-ins log hot flushes and night sweats. After menopause, predictions stop, any logged bleeding brings a
  "see a doctor" note (NHS), and Train explains strength work for bone health. These stages leave eating targets
  alone, because ICMR-NIN's brief note has no separate values for them.
  A discreet mode (a per-device switch, for a shared phone) shows Sakhi under a neutral name, keeps cycle details off
  Train, Home and Today, blurs predictions until tapped, and locks the cycle vault whenever the tab is hidden.
- **A trainer for everyone:** pick an aim (muscle, strength, fat loss or general fitness) during onboarding or
  later, along with experience, days a week, session length and kit, and Smarty builds a week of workouts
  from a 67-exercise library, trimmed to fit the time and reporting weekly sets per muscle. Choose the split
  (full body, upper/lower, push-pull-legs, a bro split of one or two muscles a day, or build your own by naming
  each day and picking its exercises) and the weekdays you train; the week strip shows each day's session. The
  History tab shows a 12-week training calendar, a streak of full weeks, sets per week and per muscle against
  your usual, and every session with its best set. Logged sets show a rough burn (3.5 METs, Compendium of
  Physical Activities), shown for interest only and never added back to the calorie target. Log each set's
  weight, reps and reps in reserve; the next load follows from how hard the last session was, a Kalman
  filter charts estimated strength, and after five sessions a personal performance model forecasts today's
  one-rep max on each lift with an 80% range. Rate exercises after a session; marking `"pain"` immediately adds the
  exercise to your `avoid` list, and from the next day exercises you mark "didn't like" or "skipped" move down
  their slot's list while ones you keep logging stay (the card says when your ratings picked it). The aim can set the eating goal too (slow gain for muscle, about 0.5 kg a
  week loss for fat loss), except during pregnancy or breastfeeding.
- **Activity, cardio, sleep & water:** quick daily check-ins (offline-queued via outbox + `Idempotency-Key`)
  and cardio sessions shown alongside weekly strength volume, plus an activity-aware TDEE covariate that
  adapts within days when daily steps or cardio shift without double-counting steady activity.
- **Honest data:** 286 of the 1,014 Indian Nutrient Databank recipes have values that look wrong (mostly fried
  foods with all the frying oil counted). Smarty shows a warning on those foods instead of hiding the problem.

Most calorie apps either ignore Indian home food or fill it with crowd-sourced entries, and most use a
fixed formula for the target. Smarty's two ideas are a parser built for how people in India describe meals,
and an expenditure estimate learned from the user's own data. Both are evaluated against baselines, and the
results below include where they fall short: much of the parser's accuracy comes from a hand-written alias
table, and in simulation a simple weight-only controller tracks goals better than the coach.

> Not medical advice. The coach has only been evaluated in simulation (see below).

## Current state, honestly (19 December 2026)

**Real use so far: none.** The live database has 0 real accounts, 0 real food logs, 0 contributed test meals
and 0 feedback records; only demo accounts. So nothing below has been measured on real people. Every feature
works end to end on the live site (checked with a demo account: log, parse, Ask AI, coach, plan, trainer,
weights, activity, Sakhi status, data export; 0.3 to 1.2 s per request once the server is awake).

| Feature | What is known | Verdict |
|---|---|---|
| Meal parser | 94% top-1 on 49 test items, but written by the developer, and the alias-only baseline gets 76% | Works on the developer's style; untested on anyone else's |
| Ask AI (Groq) | Works live; test protocol written, not run | Unevaluated: treat as a convenience, not a proven gain |
| Meal photos (Gemini) | Built and unit-tested with a fake Gemini; no accuracy test | Unevaluated: portions from photos are rough by nature |
| Roadmap (look → phases) | 18.4% of 500 held-out simulated people in their band at 16 weeks vs 9.2% for the current coach (CI of the gap +6.6 to +11.8 points); 80% ranges held 79%; no unsafe weeks | Clear gain in simulation, but low in absolute terms; a simpler weight-only re-planner got 15.4% |
| Google sign-in | Token checks and the account pre-hijacking rule tested; off until the owner adds a client id | Ready; untested live |
| Adaptive coach | Beats fixed formulas in simulation; a simpler weight-only controller beats the coach | Usable, but its extra complexity isn't justified by the evidence yet |
| Weight forecast | 80% band held 83% in simulation, where everyone keeps their target | Real coverage will be lower |
| Meal planner | Version 2: 100% of simulated plans meet the targets, vegetarian up from 52% after adding tofu, soya chunks, hung curd and low-fat milk | Works in simulation; real adherence is measured in the app; p95 time 487 ms is close to the 500 ms limit |
| Learning from swaps | Greedy kept 74.4% of planned dishes in weeks 5–8 vs 65.5% with no learning (CI of the gap +8.3 to +9.4) and beat Thompson sampling, with no loss of days on target | Ships for daily and weekly plans; the simulated likes are invented, so the real gain is unknown |
| Learning from exercise ratings | Greedy kept 76.0% of planned exercises in weeks 5–8 vs 74.8% with the fixed order (CI of the gap +0.9 to +1.4) and changed the plan no more often; Thompson sampling changed 19% more slots a week and failed the guard | Ships; a small gain, because swaps already fix most dislikes in the simulation. The likes and rating rates are invented |
| Weekly plan | Planning the 7 days together gave 54% "good weeks" (on target, within budget, varied) vs 0% day by day, but 0.24 fewer days on target (CI lower end −0.32, past the pre-registered −0.3 margin) | Did not ship: This week shows seven daily plans with estimated costs and no budget |
| Mess mode | 52% of simulated students meet the targets from their mess menu plus sensible add-ons, vs 2% for a scaled thali; most misses are protein | Useful portion guidance; mess food often can't reach 1.6 g/kg protein. Menus are assumed: needs real students and menus |
| Sakhi nutrients, suggestions, cycle prediction | All pass their pre-registered rules in simulation | Not checked on real logs or real cycles |
| Trainer | Program builder uses cited defaults; next-load rule chosen by a pre-registered test | Reasonable; the program uses a fixed exercise ranking |
| Performance forecast | 20% lower forecast error than the old tracker and calibrated ranges, in simulation; fatigue readout failed its test | Forecasts ship; the fatigue readout stays off |
| Offline logging, privacy, security | Meals, workout sets and activity queue on the device, with two-device rules, and signing out asks before leaving unsent saves behind; tested; session revoke, rate limits and CSP verified on the live site; Trusted Types enforced; dependency audit in CI; password reset by email (off until SMTP is set) | Solid for a student project |
| Reliability | End-to-end browser tests in CI (sign-up journey and the week plan), one structured log line per crash, 5xx or slow request with its request id, an uptime check every 3 hours, a weekly encrypted backup (off until its secrets are set), a [runbook](docs/RUNBOOK.md) | No paid monitoring: a failed uptime check emails the owner only if GitHub Actions notifications are on |
| Sign-up funnel | Events for setup finished, first log, week-1 and week-4 return: one dated row per person and event, nothing about what was logged, demo accounts excluded; read with `GET /api/jobs/funnel` behind `JOB_TOKEN` | Ready for the pilot; no real users yet, so no numbers |

**Biggest gaps, in order:** (1) no real users or contributed meals, so every accuracy number is from the
developer's own meals or a simulator; (2) the food table is still thin on high-protein vegetarian *dishes* (the planner now leans on plain tofu, soya, hung curd and milk); (3) the
free Render server sleeps, so the first request can take up to a minute (the app now says so while it waits); (4) the Ask AI test hasn't run. The
[pilot study protocol](docs/STUDY_PROTOCOL.md) (10–20 adults, 4 weeks, pre-registered bars, university ethics
approval first; not started) is the next step for (1). The sign-in token stays in localStorage behind a strict CSP
for the pilot; [TOKEN_STORAGE.md](docs/TOKEN_STORAGE.md) explains why, and the move to an httpOnly cookie through a
Vercel proxy before any wider release.

## Results

### Meal parser (80 meals written by the developer)

80 hand-written meal descriptions are split 40 dev / 40 test. Rules were developed against the dev meals, and
the test meals are reported separately. **This is not a clean held-out result.** The test meals, the alias table
and the parser were written by the same person and first committed together, so the history cannot show that
the split came before the tuning. Two combo rules (`kadhi chawal`, `idli sambar`) match only test meals.

| Metric | Dev (40 meals, 50 items) | Test (40 meals, 49 items) |
|---|---|---|
| Items split correctly | 100% | 98% |
| Right food chosen (top 1) | 100% | 94% (95% CI 83–98%) |
| Right food in top 3 suggestions | 100% | 96% |
| Quantity and unit read correctly | 100% | 98% |
| *Baseline: alias table only, no fuzzy matching* | *90% (45/50)* | *76% (37/49, 95% CI 62–85%)* |

- **Most of the accuracy is the alias table.** Looking each food up in `aliases.csv` and nothing else, with the
  same splitting and quantity reading, already gets 37 of 49 test items right; 34 of the 49 are exact alias
  hits. The fuzzy matcher adds 9 items on top. A baseline like this belongs next to any accuracy figure.
- **The set is easy.** 31 of the 40 test meals contain one food, and 23 of the 49 items are a single serving
  with no unit.
- On the test set, 3 of 3 foods missing from the database were reported as not found rather than guessed;
  one known food ("kadhi") was wrongly reported missing.

A test set written by other people is the real measure: see "Next" below. Full report:
[backend/eval/results/parser_eval.md](backend/eval/results/parser_eval.md).

### Food search: trigram index

Matching used to run rapidfuzz against every one of the ~1,800 food names and aliases. A character-trigram
inverted index now picks the 30 most similar foods first, and only those are scored.

| `Catalog.match`, 250 queries × 5 rounds | p50 | p95 |
|---|---|---|
| Before (score every name) | 16.5 ms | 52.4 ms |
| Trigram index + same scorer | 2.1 ms (7.9× faster) | 8.7 ms |

The target food is among the 30 candidates for 46/46 DEV items and 164/164 synthetic queries, and the
found / not-found decision is identical on 250/250 queries. Typeahead search (`Catalog.search`) is 9.9×
faster at p50. Absolute times depend on the laptop; the configurations were interleaved, so the ratios are
the meaningful part. Report: [backend/eval/results/search_bench.md](backend/eval/results/search_bench.md).

### Next: a test set written by other people (in progress)

The 80-meal set has two limits. It was written by the developer, so it only measures one person's style,
and its test half is too small to compare matchers. With 49 items, McNemar's test can only confirm a gain of
about 17 points, while the shipped matcher has 6 points of headroom left
([power.md](backend/eval/results/power.md)).

So the next step is real data, collected under a protocol written before any of it exists
([PROTOCOL.md](backend/eval/PROTOCOL.md)):

- **Contributed meals, labelled blind.** Classmates write meals under pseudonymous codes. They are labelled
  on a Label page that never shows the parser's answer, so the labels can't lean towards it, and about 10%
  are labelled twice to measure agreement.
- **Split by author.** Whole writers are held out for test, so tuning can't learn a test writer's style.
  A test meal whose text also appears in dev is dropped.
- **Paired statistics.** Wilson intervals for accuracy; an exact McNemar test plus a bootstrap over meals
  for comparisons; a target of at least 400 test items.
- **A ship rule set in advance.** Every test run is logged with the commit it evaluated.
- **Corrections while logging.** When someone changes a suggested food or amount, the app stores the
  suggestion next to their choice. This is analysed as implicit feedback (mean reciprocal rank, real
  portion error), not used as a test set, because people tend to keep the first suggestion.

How to collect the data: [docs/CONTRIBUTING_DATA.md](docs/CONTRIBUTING_DATA.md).

### Roadmap: look → phases (simulation, 500 fresh held-out people)

Protocol written before any results ([ROADMAP_PROTOCOL.md](backend/eval/ROADMAP_PROTOCOL.md)). Each simulated person
has hidden fat and lean mass, a hidden training response, water noise, under-reporting and missed logging. Settings
were frozen on development seeds 5000–5299; the held-out seeds 6000–6499 were run once. Main metric: body fat inside
the chosen look's band at week 16.

| Method | In band at week 16 |
|---|---|
| Fixed formula | 7.0% |
| Current coach | 9.2% |
| Weight-only re-planner | 15.4% |
| **v3 body model + planner** | **18.4%** |

v3 minus the current coach: +9.2 points (bootstrap 95% CI +6.6 to +11.8; McNemar p = 2.3e-12). The 80% body-fat
range held 76–79% of the time at weeks 4 to 16, and no week broke a safety rule. Body-fat error at week 16 was 2.29
points for v3 against 3.87 for a BMI formula alone, and 0.73 for people who add tape measurements. A re-plan takes
11 ms (median). **Limits:** many simulated people start far from their band, so 16 weeks is too short for most;
the gap to the weight-only re-planner (3 points) was not tested; and for muscular and fit looks v3 leans people out
first, so their lean mass falls slightly (−0.6 kg) where the current coach gains some. Full results:
[roadmap_eval_heldout.md](backend/eval/results/roadmap_eval_heldout.md).

### Plateau detection (simulation, 1,000 fresh held-out people)

Protocol written first ([PLATEAU_PROTOCOL.md](backend/eval/PLATEAU_PROTOCOL.md)). Half the simulated people keep
losing (with a gradual slowdown), half stall from a random day; water noise, spikes and monthly water cycles are
added, and people weigh in daily, three times a week or weekly. Each method's one threshold was set on development
seeds for 10% false alarms, then the held-out seeds were run once.

| Method | Stalls caught within 21 days | False alarms (steady losers) | Median delay |
|---|---|---|---|
| Fixed rule: trend weight fell less than a set amount in 14 days | 26.1% | 9.9% | 26 days |
| **Change point: two-piece line, probability the recent slope is flat** | **30.2%** | 10.5% | 24 days |

Difference +4.1 points (95% CI +0.2 to +8.0; McNemar p = 0.054), so it passed the pre-registered rule, narrowly.
**Limits:** both are slow and miss most stalls within three weeks; the change point almost never decides for weekly
weighers (4%), since it needs four readings after the bend. Full results:
[plateau_eval_heldout.md](backend/eval/results/plateau_eval_heldout.md).

### Weighting intake by each entry's range (simulation, 500 fresh held-out people): no effect

Protocol written first ([INTAKE_UNCERTAINTY_PROTOCOL.md](backend/eval/INTAKE_UNCERTAINTY_PROTOCOL.md)). Logged days
were split into entries whose true errors are heavy-tailed and up to twice as large (or half as large) as the app
claims, on top of under-reporting. Letting the body filter weight each day by its entries' spread changed body-fat
error at week 16 by +0.000 points (95% CI −0.002 to +0.003); both versions' 80% ranges held about 79%. So the filter
keeps a flat 10%, and the ranges are only shown on screen. The rule would also have moved the flat value to 20%;
that was not done after a check outside the protocol, recorded as a departure in the protocol file. Full results:
[intake_eval_heldout.md](backend/eval/results/intake_eval_heldout.md).

### Adaptive coach (simulation, 500 fresh held-out users)

Each simulated user has a hidden true metabolism, water-weight noise, under-reporting (0–30%), missed logging
days and imperfect adherence. Every user was run for 12 weeks under each policy with identical noise. Seeds
1000–1499 were used for all development. Seeds 50000–50499 were the held-out set of an earlier report, so they
have been looked at; the table below uses a fresh set (seeds 70000–70499), run once after every choice was frozen.

| Policy | Average miss vs goal rate (kg/week) | Within ±0.1 kg/week of goal |
|---|---|---|
| Static formula (Mifflin-St Jeor × activity) | 0.444 | 10.4% |
| Formula recomputed weekly | 0.473 | 10.4% |
| **Adaptive coach, regression estimator (28-day window, shipped)** | **0.205** | **29.6%** |
| Adaptive variant (42-day window) | 0.173 | 40.6% |
| *Baseline C: weight-only controller, 1,200/1,500 kcal floor* | *0.157* | *45.6%* |
| *Baseline C: weight-only controller, coach's 25%-deficit floor* | *0.262* | *30.0%* |

- Shipped coach minus static formula: −0.238 kg/week (95% CI −0.259 to −0.218); the coach was closer to the goal
  for 87% of users. The formulas never adjust, though, so beating them is a low bar.
- **A simpler baseline beats the coach.** Baseline C never reads the food log. Each week it moves the target by
  half the gap between the goal rate and the slope of the last 3 weeks of weigh-ins (gain 0.5, not tuned).
  With only the 1,200/1,500 kcal floor it misses the goal by 0.048 kg/week less than the coach (95% CI 0.040
  to 0.056). Among the 120 users for whom no policy hit a calorie floor, it still does better (0.080 vs 0.108).
  With the coach's stricter 25%-deficit floor it does worse (0.262), so part of the gap is the safety floor
  and part is the controller. In this simulation, the coach's regression adds a burn estimate it can explain to
  the user ("you burn about 2,800 ± 180 kcal"), but it does not track goals better than weight feedback alone.
  This baseline was added after an audit, once every coach choice was frozen, and is not used for any ship
  decision.
- **The simulator favours closed-loop policies by construction.** It models under-reporting as a constant
  share of intake and missed logging days as random. These are exactly the errors that any feedback on weight
  corrects, while the static formula is hurt by every one of them. Real users drift, travel and change habits.
- The burn estimate's error is about 190–200 kcal/day at weeks 4–12. Its uncertainty is somewhat over-confident:
  63% of true values fall within ±1 sd (ideal 68%) and 92% within ±2 sd (ideal 95%).
- The 42-day window did better again in this simulation. The 28-day default was kept: a shorter window reacts
  faster when someone's burn really changes (new job, new training), which the simulator does not model, and
  switching on the strength of held-out results would be tuning on the test set. Whether 42 days is better for
  real users is untested.
- **Disclosure:** the calorie floor was changed after seeing the earlier held-out results (seeds 50000–50499).
  The original floor (never below resting burn) gave larger errors there (0.27 vs 0.22 kg/week). It was replaced
  with "at most a 25% deficit, never below 1,200 kcal (women) or 1,500 kcal (men)", which all numbers above use.

Full report, including results by goal type, by logging coverage and by under-reporting:
[backend/eval/results/coach_eval.md](backend/eval/results/coach_eval.md).

### Activity-aware TDEE covariate (simulation, 1,000 fresh users)

To adapt faster when someone's activity level changes without double-counting steady exercise into calorie
targets, [backend/app/coach/expenditure.py](backend/app/coach/expenditure.py) (`estimate_expenditure_with_activity`)
models recent 7-day vs prior 21-day step and cardio deltas as an exogenous covariate. In
[backend/eval/run_activity_coach_eval.py](backend/eval/run_activity_coach_eval.py) (`--set fresh`):

- **Step-shift users (±5,000 steps/day at week 4):** RMSE dropped from **118.3** to **59.3 kcal/day**
  (**−59.0 kcal/day**, 95% CI −63.6 to −54.4).
- **Steady-state users:** RMSE changed by **+0.2 kcal/day** (57.1 vs 57.3 kcal/day, 95% CI −0.3 to +0.7).
- **Shipped** (`ship: true`). Result file: [backend/eval/results/activity_coach_fresh.json](backend/eval/results/activity_coach_fresh.json).

### Weight forecast (simulation, 500 fresh held-out users)

Settings were chosen on 200 development users (seeds 1000–1199), a ship rule was written down, then the forecast
was run on 500 fresh simulated users (seeds 80000–80499).

**Forecast.** The Progress tab shows where your weight should be each week for 8 weeks if you keep this week's
target, with a band that 8 in 10 weigh-ins should fall in. It is an energy balance: today's weight level from a
line through the last 28 days of weigh-ins, the coach's burn estimate, your recent logged intake against target,
and burn that falls as weight falls. The band adds up four uncertainties (today's level, your burn, how much
you'll really eat, and day-to-day water). Pure Python, about a millisecond.

| Forecast, 14,023 later weigh-ins | Inside 80% band | Mean abs error | CRPS (lower is better) |
|---|---|---|---|
| **This forecast** | **83%** (1–2 wk 82%, 3–4 wk 81%, 5–8 wk 84%) | **1.15 kg** | **0.819** |
| No change (today's level; band from level and water noise) | 48% | 1.29 kg | 1.025 |
| Extend the weigh-in trend | 49% | 1.75 kg | 1.368 |

CRPS per user against "no change": −0.191 (95% CI −0.252 to −0.130). The ship rule (80% band holding 75–85%,
CRPS below both baselines with the CI below zero) was met.

- **Disclosure:** as first derived, the band was too narrow: 65% of weigh-ins fell inside the 80% band on the
  development users. Water spikes give heavier tails than a normal curve, and the burn estimate is pulled
  towards the formula. The two parts of the spread were scaled (×1.2 for today's level and water, ×1.5 for the
  part that grows with time) by minimising CRPS on development users only, a standard post-hoc recalibration.
  The two baselines were not recalibrated, which flatters the CRPS comparison; the forecast's lower mean
  absolute error does not depend on the band.
- The simulated users all keep their target. Real people don't, so real coverage will be lower.

Full report: [backend/eval/results/forecast_eval.md](backend/eval/results/forecast_eval.md).

### Daily meal planner (simulation, 1,000 fresh people)

The Plan page builds a day of breakfast, lunch, snack and dinner for the week's calorie, protein, carb and fat
targets, preferring foods the person already logs. It picks one to three foods per meal, at half to double a
portion, from 57 everyday foods (53 in version 1) plus up to 8 of the person's own foods per meal at their usual portion. One
weighted objective covers calories, protein shortfall, fat over target, carbs, each meal's share of the day,
unfamiliar foods and repeats from yesterday's plan. The **planner** that ships enumerates every combination per
meal with NumPy, then runs a beam search and one- and two-meal improvement steps. The **exact** method solves the
same objective as an integer program with HiGHS, as the ceiling. Simulated people have 8 weeks of logged Indian
meals; there is no public set of real Indian food logs at dish level.

Success means calories within ±5%, protein at least 90% and fat at most 115% of target.

| Version 1, 1,000 people | Success | Vegetarian (607) | Non-vegetarian (393) | Solve time p95 |
|---|---|---|---|---|
| **Planner (ships)** | **69.8%** | 50.2% | 100.0% | 383 ms (see below) |
| Exact (integer program) | 70.1% | 50.7% | 100.0% | 24.4 s |
| Best logged day, scaled to target | 3.5% | 2.6% | 4.8% | |
| Fixed template, scaled to target | 0.0% | | | |

- Planner minus exact: −0.3 points (95% CI −0.8 to +0.1). Planner minus best logged day: +66.3 points (95% CI
  +63.4 to +69.2). The planner reached the exact optimum for 59.4% of people, and 72% of planned calories came
  from foods the person had logged.
- Every planner failure was vegetarian, and all 302 were short on protein (median 73% of target): the food table
  has few high-protein vegetarian dishes. The plan says so in its notes instead of hiding it.
- **Timing, honestly:** during the fresh run the laptop was also running tests and builds, and the planner's p95
  was 767 ms, failing the 500 ms rule written before the run. One timing-only re-measurement, declared in the
  protocol before it ran, gave a p95 of 383 ms on a quiet machine (p50 206 ms; 7 people over 500 ms), with all
  1,000 plans identical. On Render's free instance a plan request took 0.9 to 1.4 s from India, network included
  (4 requests).
- Real use is measured separately: each plan the app makes is stored, and adherence (planned calories that were
  then logged) is shown on the Plan page as measured, without comparing it to the simulation.

**Version 2 (17 December 2026, 1,000 new fresh people).** Version 1 failures were vegetarian protein shortfalls
that the exact method couldn't fix either, so the food list was the limit, not the search. Four plain vegetarian
protein foods from USDA SR Legacy joined the list (firm tofu, dry soya chunks, nonfat hung curd, 1% milk), and the
protein target now uses the BMI-25 weight for the person's height when that is lower than body weight. Each
condition ran on the same people, written down before the run:

| 1,000 people (586 vegetarian) | All | Vegetarian | Non-vegetarian |
|---|---|---|---|
| A: version 1 foods, old protein rule | 72.0% | 52.2% | 100.0% |
| B: new foods, old protein rule | 100.0% | 100.0% | 100.0% |
| **C: new foods, new protein rule (ships)** | **100.0%** | **100.0%** | **100.0%** |

- Effect of the foods on vegetarians (B − A): +47.8 points (95% CI +43.7 to +51.9). The new foods supplied 16% of
  calories in vegetarian plans, even with the penalty for foods the person hasn't logged.
- The protein rule lowered the target for 70% of people, by 34 g on average for them. It can't show a gain here
  because B was already at 100%. It is an easier target, not a better plan, and is reported that way.
- In C, planner and exact both reached 100% on the first 300 people. Planner p95 was 487 ms (p50 141 ms) on a
  quiet machine, inside the 500 ms rule but with little room.
- **Swap a dish:** swapping the first non-staple lunch dish kept 98.3% of days on target (p95 58 ms).
- Caveats: tofu and soya values are raw, so cooking oil isn't counted (the portion text says "oil extra").
  Simulated people never ate the new foods, and real people may not want tofu or soya every day.

Full version 2 report: [planner_v2_eval.md](backend/eval/results/planner_v2_eval.md).

Full reports: [planner_eval.md](backend/eval/results/planner_eval.md),
[planner_timing_rerun.md](backend/eval/results/planner_timing_rerun.md). Protocol and deviations:
[PLANNER_PROTOCOL.md](backend/eval/PLANNER_PROTOCOL.md).

### Mess mode (simulation, 1,000 fresh students)

Smarty's first target user is a hostel student, who can't choose dishes, only which served dishes to take
and how much. Mess mode plans breakfast, lunch and dinner from the ticked menu, using the planner's objective
and meal rules. Add-ons cost the usual 2-point penalty for a food the person hasn't logged, so one is suggested
only when it clearly helps. Each is offered at one meal with a cap: milk and eggs at breakfast, curd at lunch,
and banana, peanuts, sprouts or hung curd at the snack. Rules written before the run:
[MESS_PROTOCOL.md](backend/eval/MESS_PROTOCOL.md).

| 1,000 students (576 vegetarian), run 2 | All | Vegetarian | Non-vegetarian |
|---|---|---|---|
| Scaled thali: every dish at one portion, scaled to calories | 2.4% | 3.3% | 1.2% |
| Menu, add-ons at the snack only | 45.9% | 44.3% | 48.1% |
| **Menu + add-ons (ships)** | **52.2%** | **48.6%** | **57.1%** |

- Menu + add-ons beat the scaled thali by +49.8 points (95% CI +46.6 to +52.9), and add-ons at breakfast and
  lunch added +6.3 points (95% CI +4.8 to +7.9) over add-ons at the snack only. Planner p95 30 ms. The baseline
  is weak: a fixed plate of everything, roti and rice included, is far from most targets.
- Of the 478 days that missed, 312 were short on protein: mess food plus a sensible amount of curd, milk and
  eggs often can't reach 1.6 g/kg. The plan says so instead of hiding it.
- **Deviation, stated plainly:** the first fresh run (seeds 30,000–30,999) scored 96.6%, but a plan made in
  the app put about 1.4 kg of curd and hung curd in one day. Add-ons could repeat across meals at double
  portions, and the success measure doesn't check whether a plan is eatable. Each add-on now has one meal and
  a cap, and the rerun on new seeds gives the 52.2% above. Run 1 is kept in
  [mess_eval_run1.md](backend/eval/results/mess_eval_run1.md).
- Limits: menus come from an assumed list of North Indian mess dishes, and INDB recipes assume home-style oil,
  while mess food is often oilier. A plan never puts both roti and rice in one meal, though many students eat
  both. "Meets the target" still doesn't measure whether a plan is pleasant to eat. Next step: real students,
  real mess menus, and measured adherence.

Full report: [mess_eval.md](backend/eval/results/mess_eval.md).

### Weekly meal plan: the week together vs day by day (simulation, 500 fresh held-out people)

The Plan page's **This week** view makes seven days at once. The question was whether planning the week as one
problem beats chaining the daily planner. It adds a cost for using a non-staple dish on several days, and a
rupee budget for the week (budget = the day-by-day week's cost × a random factor from 0.7 to 1.2). Prices are the
developer's estimates per portion, not a survey. Rules, written before any run:
[WEEK_PLAN_PROTOCOL.md](backend/eval/WEEK_PLAN_PROTOCOL.md). A "good week" has the target met on at least 6 of 7
days, stays within budget, and has no non-staple dish on more than 3 days.

| 500 people (held out) | Good week | Within budget | No dish on 4+ days | Days on target | Different dishes |
|---|---|---|---|---|---|
| Day by day (B0) | 0.0% | 41.6% | 0.0% | 7.00 | 12.2 |
| Week planner (W, w_var 3, w_budget 2, tuned on 200 dev people) | 54.0% | 95.4% | 59.0% | 6.76 | 26.3 |

- W minus B0, good week: +54.0 points (95% CI +49.6 to +58.4). Days on target: −0.24 (95% CI −0.32 to −0.17).
  Week planning time p95 1.16 s on the laptop; 12 s for a real request on the free Render server.
- **W did not ship.** The pre-registered rule also required the days-on-target interval to stay above −0.3. Its
  lower end is −0.32, so the rule fails, narrowly. As the protocol says for that case, **This week** shows seven
  daily plans (each avoiding the day before) with their estimated cost, and has no budget box. The tuning grid
  showed the trade-off directly: more variety bought more good weeks and cost days on target.
- Limits: simulated people, assumed prices, and "good week" is the protocol's own definition. The mess week was
  not evaluated.

Full reports: [week_eval_heldout.md](backend/eval/results/week_eval_heldout.md),
[week_eval_dev.md](backend/eval/results/week_eval_dev.md).

### Learning from swaps (simulation, 300 fresh held-out people over 8 weeks)

Each swap counts against a dish and each planned day that passes counts for its dishes (a Beta(1 + kept,
1 + swapped) per dish). The planner then adds `w_pref × (0.5 − θ)` to each dish, where θ is a dish's estimated
keep rate: greedy uses the posterior mean, Thompson sampling one random draw per dish per week. Simulated people
have hidden likes (familiar dishes liked more) and keep or swap each planned dish by chance. Rules, written before
any run: part B of [WEEK_PLAN_PROTOCOL.md](backend/eval/WEEK_PLAN_PROTOCOL.md), including one recorded deviation
(the penalty is centred so "no learning" leaves plans unchanged).

| 300 people (held out), w_pref 4 (tuned on 100 dev people) | Dishes kept, weeks 5–8 | Days on target per week |
|---|---|---|
| No learning | 65.5% | 7.00 |
| Thompson sampling | 72.5% | 7.00 |
| **Greedy (ships)** | **74.4%** | **7.00** |

- Greedy minus no learning: +8.9 points (95% CI +8.3 to +9.4); Thompson minus no learning: +7.0 (+6.4 to +7.6);
  greedy minus Thompson: +1.9 (+1.5 to +2.3). By the protocol's rule greedy ships: it beat Thompson, and both
  beat no learning without costing days on target.
- Why greedy won: Thompson keeps trying dishes it is unsure about, which costs swaps in early weeks, and a person's
  likes don't change in this simulator, so that exploration doesn't pay off within 8 weeks.
- w_pref 4 was the largest value in the pre-registered grid (1, 2, 4), so a larger one might do better; it was
  not tried. The likes and keep/swap behaviour are invented, so the size of the gain on real people is unknown.

Full reports: [swap_eval_heldout.md](backend/eval/results/swap_eval_heldout.md),
[swap_eval_dev.md](backend/eval/results/swap_eval_dev.md).

### Learning from exercise ratings (simulation, 400 fresh held-out people over 8 weeks)

The trainer used to fill each slot with the first exercise in a fixed library order; "didn't like" and "skipped"
ratings were stored but never read. Now each exercise gets a Beta(1 + kept, 1 + turned down) score (kept = a day
it was logged without a negative rating, turned down = a "didn't like" or "skipped" rating) and each unswapped
slot puts its options in score order. Simulated people have hidden likes unrelated to the library order. Each week
they keep or turn down each planned exercise; a turn-down is a swap to their favourite option 30% of the time
(generous to today's app) or otherwise a rating half the time. Rules, written before the run:
[EXERCISE_PREF_PROTOCOL.md](backend/eval/EXERCISE_PREF_PROTOCOL.md).

| Method | Kept, weeks 5–8 | Slots changed per week, weeks 5–8 |
|---|---|---|
| Fixed order (before) | 74.8% | 8.3% |
| Thompson sampling | 74.5% | 26.9% |
| **Greedy (ships)** | **76.0%** | **8.4%** |

- Greedy minus fixed: +1.1 points kept (95% CI +0.9 to +1.4) and +0.2 points of slots changed (−0.0 to +0.3), so
  it meets both pre-registered conditions. Thompson changed 18.7 points more slots a week (17.6 to 19.8), which
  would keep restarting load progression, and kept no more.
- The gain is small. Swaps already let these simulated people fix a disliked slot, and bodyweight programs have
  one option in most slots (+0.5 points there, +1.5 at a gym). With every turn-down rated, the gain is +1.6; with
  one in five rated, +0.7. How often real users rate exercises is unknown.

Full reports: [exercise_pref_heldout.md](backend/eval/results/exercise_pref_heldout.md),
[exercise_pref_dev.md](backend/eval/results/exercise_pref_dev.md).

### Sakhi food suggestions: exact optimiser vs greedy (simulation, 600 fresh people)

Choosing whole portions of a few foods to close three nutrient gaps within a calorie budget is a small integer
covering problem. Two solvers optimise the same objective (close the gap first, then add the fewest calories,
then prefer familiar foods and fewer foods): an **integer program** solved exactly by HiGHS, and a **greedy**
search that adds the portion closing the most gap per calorie. Candidates are 32 hand-picked everyday foods
with household portions. Simulated people eat a week of common Indian meals; there is no public set of real
Indian women's food logs at dish level.

| 475 people with a gap | Every gap closed | Mean foods suggested | Solve time p95 |
|---|---|---|---|
| Integer program | 97.1% | 1.21 | 25.0 ms |
| **Greedy (ships)** | **96.4%** | 1.46 | 1.6 ms |

The integer program was never worse and had a lower objective for 298 of 475 people, mostly by suggesting fewer
foods. But it closed every gap for only 0.6 points more people (McNemar p = 0.38), short of the 3-point bar in
the ship rule written before the fresh run, so the simpler greedy search ships. The gaps in the simulated weeks
are small (median intake: iron 16 mg against an EAR of 15, calcium 694 mg against 800), and greedy rarely gets
trapped on easy problems.

Full report: [backend/eval/results/suggestion_eval.md](backend/eval/results/suggestion_eval.md).

### Sakhi next-period prediction (simulation, 2,000 fresh people per scenario)

Cycle lengths are modelled as Normal with each person's own mean and spread, under a Normal-Inverse-Gamma
prior; the next cycle then follows a Student-t, which gives a best guess and 50% / 80% ranges. The prior comes
from Bull et al. 2019 (npj Digital Medicine 2:83, Table 2: 612,613 cycles, length 29.3 ± 5.2 days, per-user SD
2.6 ± 2.5 days). It runs in the browser, because the dates are encrypted and the server can't read them.

| Scenario | MAE, Bayesian | Mean of last 3 | Last cycle | Always 28 days | 80% range holds the start |
|---|---|---|---|---|---|
| Main (model's assumptions) | **2.37 d** | 2.46 d | 2.95 d | 4.03 d | 83.6% |
| Heavy-tailed cycle lengths | **1.91 d** | 2.00 d | 2.37 d | 3.72 d | 87.4% |
| 5% of periods not logged | **2.48 d** | 3.63 d | 4.26 d | 4.04 d | 84.2% |
| Cycle length drifting ±2 d | **2.59 d** | 2.63 d | 3.07 d | 4.13 d | 80.3% |

Errors are over predictions after 1–12 logged cycles; coverage after 3 or more. The Bayesian predictor passed
all five checks of the ship rule written before the fresh run (never worse than the mean of the last 3 by more
than 0.25 days, 80% ranges holding 75–85% of starts), so it ships with its ranges. The main scenario uses the
model's own assumptions and its prior as the population, so it favours the model by construction; the clearest
gain is robustness to a forgotten log, which the model sets aside as an implausible 50+ day cycle. Two changes
were made after dev-split runs and before the fresh run: ranges are turned into whole days with a continuity
correction (plain rounding made "80%" ranges hold 89%), and the prior matches the reported mean and SD of the
per-person SD itself rather than only its square. Ranges from the prior alone, before any cycle is logged, held
the start only 67% of the time, and the page says those are rough.

Full report: [frontend/eval/results/cycle_eval.md](frontend/eval/results/cycle_eval.md). It has not yet been
checked on real cycle data.

### Sakhi cycle-adjusted weight trend (simulation, 2,000 fresh people over 90 days)

To separate pre-period water retention from fat gain without sending cycle dates to the server,
[frontend/src/her/cycle/weightTrend.ts](frontend/src/her/cycle/weightTrend.ts) runs in the browser on the
decrypted vault and `/api/weights`. Evaluated in
[frontend/eval/run_cycle_weight_eval.ts](frontend/eval/run_cycle_weight_eval.ts) (`--split fresh`, assumed
late-luteal water swings of 0.3–1.5 kg and daily weigh-in SD 0.35 kg):

- **False "you're gaining" rate (weight-stable):** dropped from **28.7%** (raw EMA) to **9.5%** (−19.2 pp,
  95% CI −19.7 to −18.7 pp).
- **True-gain detection by day 21 (+0.25 kg/week):** rose from **30.6%** to **71.7%** (+41.1 pp, 95% CI
  +37.9 to +44.1 pp).
- **Shipped** on the Cycle page; server-side coach targets remain unchanged so cycle dates stay private.

### Trainer load prescription (simulation, 2,000 fresh lifters per scenario)

Two ways to pick the next session's weight were compared. The **Kalman tracker** follows each lift's estimated
one-rep max (Epley formula on the top set, adjusted for reps in reserve) as a local linear trend on the log scale,
so it separates real progress from day-to-day noise and carries a trend through breaks. The **RIR rule** takes
the last session's first set and changes the weight by 2.5% for each rep of reserve above or below the target.
Also compared: fixed linear increments, double progression, and repeating the last weight. Simulated lifters
have their own starting strength, fading gains, daily readiness swings, fatigue across sets, breaks, and errors
in judging how many reps they had left. A prescription is on target when the lifter really had 1–3 reps left
on the first set (target 2).

| Scenario | Kalman | RIR rule | Linear | Kalman − RIR rule (95% CI) | Too heavy: Kalman / RIR rule |
|---|---|---|---|---|---|
| Main | **51.4%** | 47.5% | 40.2% | +3.8 (+3.1 to +4.5) | 9.2% / 17.5% |
| Noisy days | **34.0%** | 31.2% | 29.9% | +2.8 (+2.3 to +3.4) | 16.0% / 31.8% |
| Noisy reserve reports | **52.6%** | 42.0% | 40.1% | +10.6 (+9.9 to +11.3) | 11.2% / 22.8% |
| Reserve under-reported by 1 | 41.9% | **44.4%** | 40.2% | −2.5 (−3.1 to −1.8) | 6.5% / 10.6% |
| Frequent breaks | **52.1%** | 46.2% | 39.0% | +5.9 (+5.2 to +6.7) | 12.9% / 20.8% |

The ship rule, written before the fresh run, required the Kalman tracker to stay within 2 points of the best
baseline in every robustness scenario. It failed when lifters report one rep less in reserve than they had,
so **the app uses the RIR rule for next loads** and the Kalman tracker only draws the strength chart, even
though the tracker was better in the other four scenarios and less often prescribed a weight that was too heavy.
A process mistake to record: after tuning the observation noise on the dev split I also raised the noise for
high-rep sets without re-checking dev; the dev run with that change already failed the same scenario (−3.0),
and the fresh run was made anyway. The decision was not changed after seeing fresh results. The simulator uses
Epley's formula for reps to failure, the same formula as the tracker, which favours it.

Full report: [backend/eval/results/strength_eval.md](backend/eval/results/strength_eval.md). The program
builder's defaults are cited in [backend/app/training/program.py](backend/app/training/program.py): ACSM 2009
for 2–3 full-body days for beginners, and the Schoenfeld, Ogborn and Krieger meta-analysis for weekly sets per
muscle (dose-response resolved up to about 10 sets). Rep ranges, rest times and reserve targets are common
coaching defaults, not study findings.

### Personal performance model (simulation, 1,000 fresh lifters per scenario)

Forecasts the next session's estimated one-rep max on every lift, with a full predictive distribution. It is
a **fitness–fatigue state-space model** over all of a person's lifts at once
([backend/app/training/performance.py](backend/app/training/performance.py)):

- a local linear trend per lift, plus Banister's two training terms: **fitness** (every hard set, decaying over
  21 days) raises performance, and **fatigue** (that lift's own hard sets and all hard sets, decaying over a
  few days) lowers it;
- each person's fitness and fatigue coefficients live in the same Kalman state as the trends, with a
  **population prior** (hierarchical: fitted across development lifters by empirical Bayes, with the prior
  SDs chosen by type-II maximum likelihood), so the posterior is exact for a given time constant;
- the noise scale is learned per person with a conjugate inverse-gamma prior, so forecasts are **Student-t**
  and stay wide until there are a few sessions;
- the fatigue time constant (2, 4, 7 or 12 days, or no fatigue) is **averaged by marginal likelihood**
  (Bayesian model averaging), not picked by hand.

The test plan, including the ship rule, was committed before any model code existed
([backend/eval/PERFORMANCE_PROTOCOL.md](backend/eval/PERFORMANCE_PROTOCOL.md)). Simulated lifters do 30
full-body sessions; the main simulator's fatigue is delayed and saturating, deliberately **not** the model's
form. Score: CRPS, which rewards sharp forecasts only when they are calibrated (log units × 100, lower is
better), compared with the tracker the app already had.

| Scenario | This model | No fatigue term | Old tracker | Last value | Model / old tracker (95% CI) | 80% range held |
|---|---|---|---|---|---|---|
| Main | **3.03** | 3.05 | 3.80 | 3.72 | 0.797 (0.790–0.803) | 77% (old: 99%) |
| No fatigue at all | 2.97 | **2.95** | 3.80 | 3.68 | 0.783 (0.777–0.790) | 78% |
| Fatigue in the model's own form | **3.03** | 3.13 | 3.83 | 3.82 | 0.791 (0.784–0.797) | 77% |
| Noisy reserve reports | **3.55** | 3.56 | 4.10 | 4.48 | 0.864 (0.859–0.869) | 76% |
| Reserve under-reported by 1 | **2.77** | 2.80 | 3.65 | 3.28 | 0.761 (0.754–0.767) | 78% |
| Frequent breaks | **3.11** | 3.15 | 3.85 | 3.78 | 0.807 (0.800–0.814) | 78% |
| Same volume every session | **2.97** | 2.98 | 3.74 | 3.67 | 0.795 (0.788–0.801) | 77% |

What this does and doesn't show:

- **About 20% lower forecast error than the old tracker in every scenario, and honest ranges:** the old
  tracker's 80% range held 97–99% of sessions because it assumed too much noise; this model's holds 76–78%.
  Most of the gain comes from learning each person's noise level, which the ablation without the fatigue
  term shares.
- **The fatigue term adds a small, real gain** (0.6% on main, 3.3% when fatigue follows the model's own form)
  and costs 0.9% when there is no fatigue at all.
- **The fatigue readout does not ship.** Its estimate tracks the simulator's true fatigue (rank correlation
  0.56 on main), but for lifters with no fatigue it still reports about 0.7%, because the population prior
  pulls everyone toward the average. That failed the pre-registered ±0.5% bound, so the app shows forecasts
  only and never says "fatigue is costing you X%".
- Three changes were made on development data before the fresh run and are logged in the protocol. The
  first version's "fatigue" channel helped most when there was no fatigue: it was absorbing the benefit of
  training. Adding the fitness term fixed that, and the readout check was added then.
- Everything is simulated by the same person who wrote the model, and the population prior comes from
  simulated lifters. With real logs the prior should be refitted, and the numbers could differ.

Full report: [backend/eval/results/performance_eval.md](backend/eval/results/performance_eval.md).

### API latency

- **In-process API benchmark** ([backend/eval/bench_api.py](backend/eval/bench_api.py), 100 requests each):
  `/api/foods/search` **p50 6.75 ms / p95 9.08 ms** (130.3 rps); `/api/foods/parse` **p50 7.51 ms / p95 10.1 ms**
  (124.1 rps); `/api/log` **p50 15.36 ms / p95 21.3 ms** (61.4 rps). Live route and model-inference p50/p95
  metrics are exposed at `GET /metrics`.
- **Live load test** ([load_test.py](backend/eval/load_test.py), 19 December 2026, commit `999238e`, free Render
  instance with 0.1 CPU, measured from the developer's laptop so the network is included): 40 requests per step of a
  read-mostly mix (day log, coach, plan, food search, health), 0 errors in 120.

  | At once | p50 | p95 | Throughput |
  |---|---|---|---|
  | 1 | 124 ms | 208 ms | 6.9 req/s |
  | 5 | 291 ms | 824 ms | 13.7 req/s |
  | 10 | 700 ms | 1,561 ms | 11.0 req/s |

  Throughput stops growing at about 11–14 requests a second and latency rises with concurrency, as expected on
  a tenth of a CPU; the coach endpoint is the slowest (p95 1.7 s at 10 at once). One small run from one place,
  with a warm server: a cold start adds up to a minute. Full report:
  [load_live-2026-12-19.md](backend/eval/results/load_live-2026-12-19.md).

## Food data

| Source | What | Licence | In this repo |
|---|---|---|---|
| [Indian Nutrient Databank (INDB)](https://github.com/lindsayjaacks/Indian-Nutrient-Databank-INDB-) | 1,014 Indian recipes with per-100 g nutrients and standard servings, built on the Indian Food Composition Tables 2017 (ICMR–National Institute of Nutrition) | No licence file in the source repo | **Not redistributed.** `build_food_db.py` downloads it at setup |
| [USDA FoodData Central, SR Legacy (2018)](https://fdc.nal.usda.gov/) | 36 staples (milk, eggs, fruit, bread, nuts…) | Public domain | `backend/nutrition_data/staples.json` |

Nutrient values are never edited. Rows that fail a sanity check are flagged and shown with a warning:

| Flag | Rule | INDB rows |
|---|---|---|
| Frying oil probably over-counted | More than 450 kcal per 100 g and more than 55% of energy from fat | 123 |
| No standard serving | No serving size given | 97 |
| Large serving | One serving over 1,200 kcal | 84 |
| Energy mismatch | Calories more than 15% off 4/4/9 × protein/carbs/fat | 39 |
| Implausible serving | Serving outside 5–700 g | 36 |
| **Any flag** | | **286 of 1,014** |

### Portion assumptions

When a meal names a unit, the food's own INDB serving is used if it matches (e.g. "2 roti" → 2 × the standard
roti). Otherwise these rough everyday sizes are used. They are assumptions, not measurements, so check them
against your own utensils:

| Unit | Grams | Unit | Grams |
|---|---|---|---|
| katori | 150 | tbsp / chammach | 15 |
| bowl | 250 | tsp | 5 |
| plate (rice, pulao) | 250 | handful | 30 |
| glass | 250 | slice | 30 |
| cup (tea) | 150 | small / large | × 0.7 / × 1.4 |

Vague amounts like "thoda" count as half a serving and are marked as guesses. Unknown portions default to
100 g with low confidence.

## How it works

**Parser** ([backend/app/nutrition/](backend/app/nutrition/)): splits on commas and conjunctions (aur, and,
plus, then…), and on "with" / "ke saath" unless the whole phrase is a known dish such as "poha with curd". It expands
combos (rajma chawal → rajma + rice; a bare count goes to the part eaten by the piece, so "3 idli sambar" is
three idlis and one bowl of sambar), reads number words (ek, do, dedh, dhai, aadha), units and sizes, then
finds candidate foods with a trigram index, then matches in order: curated alias → exact name → fuzzy match
(rapidfuzz) with penalties for missing words and flagged foods. The same index powers search-as-you-type in
the Log composer. Each item gets a confidence level of high, medium, low or not found. No LLM is involved, so
results are fast, free and reproducible.

**Coach** ([backend/app/coach/](backend/app/coach/), standard library only):

1. Prior: Mifflin-St Jeor × activity factor, with a wide uncertainty (sd ≈ 12%, widened further for logging error).
2. Data: over the last 28 days, the slope of a least-squares fit to weigh-ins (needs 4 or more over 10 or more days)
   and the mean intake on logged days only (needs 7 or more days; unlogged days are left out, not counted as zero).
   Burn ≈ intake − slope × 7,700 kcal/kg.
3. Combine the two by precision (inverse variance). Confidence is high when sd ≤ 125 kcal and medium when ≤ 250.
4. Target = burn − goal rate × 7,700 / 7, with safety rules: loss capped at 1% of body weight a week, gain at
   0.5%; a deficit of at most 25% and never below 1,200 / 1,500 kcal; weekly changes smoothed to ±150 kcal.
   Protein is 1.6 g per kg of a reference weight (capped at 35% of calories), fat about 25%, and carbs make up
   the rest. The reference weight is body weight, or the weight at BMI 25 for the person's height if that is
   lower: an app default, because protein needs follow lean mass more than total weight.

Because intake and burn are both measured in *logged* calories, consistent under-reporting cancels out of the
target.

**Meal planner** ([backend/app/planner/](backend/app/planner/), NumPy, no solver): for each meal it lists every
allowed combination of foods and portion levels (exactly one staple or one-pot dish at breakfast, lunch and
dinner; at lunch and dinner a staple needs a main; no staple, one-pot dish or main curry at the snack), keeps the 300 best by a quick score, searches the
day with a beam of 300, then improves it by swapping one meal, or two meals at once, for better combinations.
Two restarts. It plans today or tomorrow, and "Ate this, log it" sends a planned meal through the offline queue.
"Swap" on a dish re-plans only that meal without it, keeping the meal's other foods when it can and the rest of
the day as it is.

**Offline-first logging** ([frontend/src/lib/outbox.ts](frontend/src/lib/outbox.ts)): every meal is written to an
IndexedDB queue first, then sent with a client-generated UUID. The server keeps a unique `(user, client_id)` pair
and returns the stored entries for a repeat (201 the first time, 200 after), so a retry after a timeout or a dropped
connection can never log a meal twice. The queue is flushed on start-up, when the browser comes back online, and on
an exponential backoff with jitter (2 s doubling to 5 minutes). Input the server rejects (4xx) is shown to the user
instead of being retried; queued meals are only ever sent with the token of the person who logged them.

**App shell and reads:** a hand-written service worker ([frontend/public/sw.js](frontend/public/sw.js)) caches the
shell (network first for pages, cache first for content-hashed assets), so the app opens with no network. Recent
API reads are kept in a small LRU cache in `localStorage` and served when the server cannot be reached; it is cleared
on sign-out. Parsing a meal and searching foods still need the server, so offline the Log page offers your usual foods
(ranked by use count with a 14-day half-life) and manual entry.

**Trainer** ([backend/app/training/](backend/app/training/)): templates for 2–6 days a week (full body, upper
and lower, push-pull-legs) are filled slot by slot with the best exercise the person's kit and level allow;
slots that don't fit the session length are dropped, accessories first. Users can swap any exercise for
another with the same movement pattern. Each logged exercise-day is replaced as a whole, so resending is safe.

**Backend plumbing:** Alembic migrations run at start-up under a Postgres advisory lock, so several instances
starting at once migrate only once (existing pre-migration databases are stamped, then upgraded), and a test fails if
the models drift from the migrations. Token-bucket rate limits on sign-up, sign-in, demo creation and password
changes live in a database table, so every instance shares them, and they key on an IP the client can't forge
(Cloudflare's `CF-Connecting-IP` on Render, never the leftmost `X-Forwarded-For` entry). JWT auth with bcrypt password
hashes; changing the password or "sign out everywhere" revokes older tokens. The API and the site send security
headers, including a strict Content Security Policy on the site.

**Container:** [backend/Dockerfile](backend/Dockerfile) builds an image that runs with `docker run`; the INDB table
is built inside it, so never push it to a public registry.

## Running it locally

Requirements: Python 3.11+ and Node 20+.

```bash
# Backend
cd backend
python -m venv .venv
.venv/Scripts/activate            # Windows; on macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
python -m nutrition_data.build_food_db   # downloads INDB (~1 MB) and builds the food table
uvicorn app.main:app --reload            # http://localhost:8000, API docs at /docs

# Frontend (second terminal)
cd frontend
npm install
npm run dev                              # http://localhost:5173
```

Click **Try the demo** for an account with 8 weeks of simulated history, or create your own. Without the INDB
step the app still runs, but only the 36 USDA staples are available.

Configuration lives in environment variables; see [backend/.env.example](backend/.env.example) and
[frontend/.env.example](frontend/.env.example). SQLite is used locally; set `DATABASE_URL` to a Postgres URL in
production. With `ENVIRONMENT=production` the API refuses to start without a JWT secret of at least 32 characters.

### Tests and evaluations

```bash
cd backend
pytest                                   # API, parser, portions, coach (unit + simulation sanity)
ruff check . && ruff format --check .
python -m eval.run_parser_eval           # needs the INDB build step
python -m eval.bench_search              # index speed and candidate recall
python -m eval.power                     # test-set size needed to detect a gain
python -m eval.export_labels             # contributed meals -> eval/data/collected.jsonl (author split)
python -m eval.run_parser_eval --data eval/data/collected.jsonl
python -m eval.export_feedback           # analysis of corrections made while logging
python -m eval.run_coach_eval            # seeded; reproduces the numbers above
python -m eval.run_forecast_eval --set fresh   # weight forecast (--set dev for tuning)
python -m eval.run_suggestion_eval --set fresh # Sakhi suggestions: integer program vs greedy (needs scipy)
python -m eval.run_planner_eval --set fresh    # daily meal planner vs exact vs logged days (needs scipy)
python -m eval.retime_planner --checkpoint eval/data/planner_fresh_<commit>.jsonl  # planner time, quiet machine
python -m eval.run_planner_v2_eval --set fresh  # version 2: new vegetarian foods, protein rule, swapping a dish
python -m eval.run_mess_eval --set fresh        # mess mode vs scaled thali vs add-ons at the snack only
python -m eval.run_strength_eval --set fresh   # trainer: Kalman tracker vs progression rules
python -m eval.run_performance_eval --set fresh   # performance model (--set dev; --fit-prior for the prior)
python -m eval.run_activity_coach_eval --set fresh # activity-aware TDEE covariate
python -m eval.bench_api                       # API p50/p95 latency benchmark

cd ../frontend
npm test                                 # vitest
npx playwright install chromium          # once
npm run e2e                              # end-to-end: real backend + frontend in Chromium (needs Python deps)
node --experimental-strip-types eval/run_cycle_eval.ts --split fresh   # Sakhi period prediction (Node 22+)
node --experimental-strip-types eval/run_cycle_weight_eval.ts --split fresh # Sakhi cycle-adjusted weight trend
npm run build                            # type-check + production build
```

## Project layout

```
backend/
  app/
    routers/        auth, profile, foods (search + parse), log (idempotent writes, correction capture),
                    weights, coach (incl. opt-in phase flag), labels (blind labelling), her, training, activity
    nutrition/      catalog (matching), trigram index, parser, portions
    coach/          profile formula, weight trend, expenditure (regression + activity covariate), targets,
                    weight forecast, simulator, baselines
    services/       weekly target storage, demo accounts
    her/            Sakhi: 18+ check, ICMR-NIN requirements, nutrient summary, food suggestions (solvers);
                    routers/her.py stores the encrypted cycle vault (compare-and-swap, ciphertext only)
    training/       exercise library, program builder, Kalman strength tracker (+ RIR bias calibration),
                    RIR rule, fitness-fatigue performance model, program view
    telemetry.py    request & ML-inference latency/version tracking (/metrics)
    idempotency.py  shared client_id / Idempotency-Key deduplication
    planner/        daily meal planner: plannable foods, NumPy search, plans and adherence
    migrate.py      runs Alembic at start-up (advisory lock); ratelimit.py shared token buckets
  migrations/       Alembic versions
  nutrition_data/   INDB download + quality flags, USDA staples, aliases
  eval/             parser test set, protocol, statistics, label export, search benchmark, coach and
                    forecast simulations, results
  tests/
  Dockerfile        container image for docker run
frontend/
  public/           service worker, web app manifest, icon
  src/
    her/            Sakhi: its own theme, Chandni the mascot, Nourish and suggestions, Cycle (cycle/: WebCrypto
                    vault, Bayesian period predictor)
    pages/          Landing (scroll story), Auth, Onboarding (step-by-step), Today, Log, Plan, Coach (incl.
                    progress), Train, Me, Privacy
    components/     UI kit, logo and 3D hero, watch-style rings, motion helpers, meal review rows, food search
    lib/            API client + read cache, auth, outbox (offline queue), recents, meal-draft logic, claims
```

## Limitations

- **The coach has only been tested in simulation.** The simulator's assumptions (energy per kg, water noise,
  under-reporting, missed days at random) were chosen by us, not fitted to real users. Real people often skip
  logging on high-intake days, which biases any log-based estimate low.
- **INDB values for fried foods are often too high**, and some standard servings are unrealistic (one poori is
  listed as about 125 g; a real one is closer to 25–35 g). The app flags the first problem but cannot detect
  every bad serving.
- **Coverage gaps:** common foods such as chicken biryani, momos and instant noodles are not in INDB. They can be
  entered as custom foods.
- **Household portions vary a lot**: a katori can hold 100–250 ml. The parser's grams are estimates that you should
  correct.
- The parser test set is small (80 meals) and was written by the developer, so it reflects one person's way of
  describing meals.
- **Sakhi's suggestions have only been tested in simulation**, and on algorithm quality alone: nothing shows that
  people will eat them or that their iron status will change. The targets are for adult women who are not
  pregnant or breastfeeding.
- **Pregnancy and breastfeeding targets** use ICMR-NIN's population additions on top of a formula estimate; they
  don't account for weight gain advice, twins, or medical conditions. ICMR-NIN's brief note gives no pregnancy
  values for iron, calcium or folate, so none are shown.
- **The period predictor has only been tested in simulation**, built from summary statistics of one app's
  users (Sweden, UK, US; PCOS excluded; ovulatory cycles only). It is not contraception or fertility advice, and
  it will be less accurate for irregular cycles. A forgotten passphrase means the cycle dates are lost.
- **The trainer's load rule has only been tested in simulation**, with lifters whose behaviour we assumed. It
  can't see form, pain or injury; the exercise library has no medical screening, and anyone with a condition
  should check with a professional first. The plan is a default, not personal coaching.
- The calorie floor binds for about half of the simulated users, mostly those asking for fast loss. For them
  progress is slower than requested, by design.

## Licence

Code: MIT (see [LICENSE](LICENSE)). INDB data is not included and remains under its authors' terms; USDA data is
public domain.
