# Smarty: gym trainer and diet planner

Smarty plans your workouts and your diet for the body you want, then adjusts both from what you lift, eat and
weigh. It is built for Indian food: you log meals the way you would say them, in English or Hinglish.

**Live:** [smartyfit.vercel.app](https://smartyfit.vercel.app). Click **Try the demo** for an account with eight
weeks of sample history, no sign-up needed. The free server sleeps when idle, so the first load can take up to a
minute.

> Not medical advice. Every model has been tested in simulation only; see [Evaluations](docs/EVALUATIONS.md).

## What it does

**Diet**
- Type a meal like *"2 roti, ek katori dal aur thoda chawal"* and Smarty finds the foods, grams and nutrients.
  You check every item before it is saved.
- Optional AI help, only when you ask: rewrite a meal Smarty can't read, or name the foods in a photo.
- Daily meal plans for your calories and protein, built from foods you already eat. Plans learn from the
  dishes you swap.
- **Mess mode** for hostel students: tick what the mess served and Smarty says how much of each dish to take.

**Training**
- A weekly program for your aim (muscle, strength, fat loss or fitness), days, session length and equipment.
- Live workout mode with a rest timer. It sets the next weight from how hard the last set felt, and works
  offline.
- Strength forecasts, training history, and exercise choices that learn from your ratings.

**Progress**
- Pick a look (muscular, athletic, slim, strong or healthy). Smarty turns it into a roadmap of phases and
  re-plans every week.
- A calorie target that adapts to your real burn, a weight forecast with a range, and a plateau check.

**Sakhi, for women**
- Iron, calcium and folate from your meals, with food suggestions to close the gaps.
- Cycle tracking with period prediction. The data is encrypted in the browser, so the server never sees it.
- Lighter training days when you need them, plus support for pregnancy, postpartum and menopause.

**Everywhere:** works offline, installs as an app, signs in with email or Google, and exports or deletes your
data on request.

## How it is built

| Part | Stack |
|---|---|
| Frontend | React 18, TypeScript, Vite, Tailwind CSS v4 (PWA, on Vercel) |
| Backend | FastAPI, SQLAlchemy, Alembic, NumPy (on Render) |
| Database | Postgres on Neon (SQLite locally) |
| Testing | pytest, Vitest, Playwright, GitHub Actions |

The meal parser, coach, planners and trainer are Smarty's own code, not LLM calls, so they are fast, free and
repeatable. More: [Architecture](docs/ARCHITECTURE.md).

## Tested honestly

Each model was compared with simple baselines, with the test plan written before the final run. A few results
from simulation:

- **Roadmap:** 18.4% of simulated people reached their body-fat band in 16 weeks, against 9.2% for the old coach.
- **Meal planner:** every simulated plan met its targets.
- **Meal parser:** 94% right food on test meals, against 76% for a lookup-only baseline.

Some ideas lost to simpler ones and were not shipped. All results and their limits:
[Evaluations](docs/EVALUATIONS.md).

## Run it locally

You need Python 3.11+ and Node 20+.

```bash
# Backend
cd backend
python -m venv .venv
.venv/Scripts/activate                  # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
python -m nutrition_data.build_food_db  # downloads the Indian food table
uvicorn app.main:app --reload           # http://localhost:8000 (API docs at /docs)

# Frontend, in a second terminal
cd frontend
npm install
npm run dev                             # http://localhost:5173
```

Settings come from environment variables: copy [backend/.env.example](backend/.env.example) and
[frontend/.env.example](frontend/.env.example). Without the food-table step the app still runs with a small set
of staple foods.

### Tests

```bash
cd backend && pytest && ruff check .
cd frontend && npm test && npm run e2e
```

## Project layout

```
backend/
  app/          API: routers, meal parser, coach, planners, trainer, Sakhi
  migrations/   database migrations
  eval/         evaluation scripts, protocols and results
  tests/
frontend/
  src/          pages, components, Sakhi, offline queue and API client
  e2e/          browser tests
docs/           architecture and evaluation summaries
```

## Limitations

- No real users yet, so every accuracy number comes from a simulator or the developer's own meals.
- Household portions vary, so the grams Smarty suggests are estimates for you to correct.
- Some Indian food table values (mostly fried foods) look too high; Smarty flags them instead of hiding them.
- The trainer can't see form or injury. Check with a professional if you have a medical condition.

## Food data and licence

Indian foods come from the [Indian Nutrient Databank](https://github.com/lindsayjaacks/Indian-Nutrient-Databank-INDB-),
which is downloaded at setup and **not redistributed** here. Staple foods come from USDA FoodData Central (public
domain). Code is under the [MIT licence](LICENSE).

The first version of this project is on the
[`archive/v1`](https://github.com/AadityaUniyal/Fitness_Smarty/tree/archive/v1) branch.
