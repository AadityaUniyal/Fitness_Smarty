# Smarty: Indian food log and adaptive calorie coach

Smarty lets you log Indian meals the way you would say them, and sets your calorie target from what your
own weigh-ins show you burn.

- **Type a meal in Hinglish:** "2 roti, ek katori dal aur thoda chawal", "poha with curd and chai",
  "1 plate rajma chawal". A deterministic parser splits the meal, reads Hindi and English quantities and
  household units (katori, plate, glass, chammach), and matches each food to the Indian Nutrient Databank.
  It says when it is unsure and lets you correct the food or the grams before anything is saved.
- **A target that adapts to you:** the first week's target comes from a standard formula, which can be off
  by several hundred calories for one person. Each Monday the coach compares how your weight trend moved with
  what you logged, estimates what you actually burn, and resets the target. Every number comes with a
  plain-English explanation and a confidence level.
- **Honest data:** 286 of the 1,014 Indian Nutrient Databank recipes have values that look wrong (mostly fried
  foods with all the frying oil counted). Smarty shows a warning on those foods instead of hiding the problem.

Most calorie apps either ignore Indian home food or fill it with crowd-sourced entries, and most use a
fixed formula for the target. Smarty's two ideas are a parser built for how people in India describe meals,
and an expenditure estimate learned from the user's own data, both evaluated on held-out sets.

> Not medical advice. The coach has only been evaluated in simulation (see below).

## Results

### Meal parser (held-out test set)

80 hand-written meal descriptions were split 40 dev / 40 test before tuning. The parser was tuned on the dev
set only; the test numbers below were not tuned on.

| Metric | Dev (40 meals, 50 items) | Test (40 meals, 49 items) |
|---|---|---|
| Items split correctly | 100% | 98% |
| Right food chosen (top 1) | 100% | 94% |
| Right food in top 3 suggestions | 100% | 96% |
| Quantity and unit read correctly | 100% | 98% |

On the test set, 3 of 3 foods missing from the database were reported as not found rather than guessed; one
known food ("kadhi") was wrongly reported missing. Full report: [backend/eval/results/parser_eval.md](backend/eval/results/parser_eval.md).

### Adaptive coach (simulation, 500 held-out users)

Each simulated user has a hidden true metabolism, water-weight noise, under-reporting (0–30%), missed logging
days and imperfect adherence. Every user was run for 12 weeks under each policy with identical noise. Seeds
1000–1499 were used during development; the 500 users below (seeds 50000–50499) were not looked at until the
estimator was fixed.

| Policy | Average miss vs goal rate (kg/week) | Within ±0.1 kg/week of goal |
|---|---|---|
| Static formula (Mifflin-St Jeor × activity) | 0.454 | 9.2% |
| Formula recomputed weekly | 0.483 | 9.8% |
| **Adaptive coach (28-day window, shipped)** | **0.224** | **28.4%** |
| Adaptive variant (42-day window) | 0.188 | 36.2% |

- Adaptive minus static formula: −0.230 kg/week (95% CI −0.251 to −0.210); the adaptive coach was closer to
  the goal for 85% of users.
- The burn estimate's error falls from about 411 kcal/day (formula) to about 200–220 kcal/day after 4–12 weeks.
- Its uncertainty is somewhat over-confident: about 59% of true values fall within ±1 sd (ideal 68%) and 89%
  within ±2 sd (ideal 95%).
- The 42-day window did better in this simulation (paired difference +0.035 kg/week in its favour). The 28-day
  default was kept: a shorter window reacts faster when someone's burn really changes (new job, new training),
  which the simulator does not model, and switching on the strength of held-out results would be tuning on the
  test set. Whether 42 days is better for real users is untested.
- **Disclosure:** the calorie floor was changed after seeing these held-out results. The original floor (never
  below resting burn) was hit slightly more often (56%) and gave larger errors (0.27 vs 0.22 kg/week). It was
  replaced with "at most a 25% deficit, never below 1,200 kcal (women) or 1,500 kcal (men)". The table shows the
  new floor.

Full report, including results by goal type, by logging coverage and by under-reporting:
[backend/eval/results/coach_eval.md](backend/eval/results/coach_eval.md).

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
combos (rajma chawal → rajma + rice), reads number words (ek, do, dedh, dhai, aadha), units and sizes, then
matches in order: curated alias → exact name → fuzzy match (rapidfuzz) with penalties for missing words and
flagged foods. Each item gets a confidence level of high, medium, low or not found. No LLM is involved, so
results are fast, free and reproducible.

**Coach** ([backend/app/coach/](backend/app/coach/), standard library only):

1. Prior: Mifflin-St Jeor × activity factor, with a wide uncertainty (sd ≈ 12%, widened further for logging error).
2. Data: over the last 28 days, the slope of a least-squares fit to weigh-ins (needs 4 or more over 10 or more days)
   and the mean intake on logged days only (needs 7 or more days; unlogged days are left out, not counted as zero).
   Burn ≈ intake − slope × 7,700 kcal/kg.
3. Combine the two by precision (inverse variance). Confidence is high when sd ≤ 125 kcal and medium when ≤ 250.
4. Target = burn − goal rate × 7,700 / 7, with safety rules: loss capped at 1% of body weight a week, gain at
   0.5%; a deficit of at most 25% and never below 1,200 / 1,500 kcal; weekly changes smoothed to ±150 kcal.
   Protein is 1.6 g/kg (capped at 35% of calories), fat about 25%, and carbs make up the rest.

Because intake and burn are both measured in *logged* calories, consistent under-reporting cancels out of the
target.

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
python -m eval.run_coach_eval            # seeded; reproduces the numbers above

cd ../frontend
npm test                                 # vitest
npm run build                            # type-check + production build
```

## Project layout

```
backend/
  app/
    routers/        auth, profile, foods (search + parse), log, weights, coach
    nutrition/      catalog (matching), parser, portions
    coach/          profile formula, weight trend, expenditure estimate, targets, simulator, baselines
    services/       weekly target storage, demo accounts
  nutrition_data/   INDB download + quality flags, USDA staples, aliases
  eval/             parser test set, coach simulation, results
  tests/
frontend/
  src/
    pages/          Landing, Auth, Onboarding, Today, Log, Coach, Progress, Profile
    components/     UI kit, meal review rows, food search
    lib/            API client, auth, meal-draft logic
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
- The calorie floor binds for about half of the simulated users, mostly those asking for fast loss. For them
  progress is slower than requested, by design.

## Licence

Code: MIT (see [LICENSE](LICENSE)). INDB data is not included and remains under its authors' terms; USDA data is
public domain.
