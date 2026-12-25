# How Smarty works

A short tour of the system. Code paths are given so you can read further.

## The pieces

```
Browser (React PWA)  ──HTTPS──>  FastAPI  ──SQL──>  Postgres
  offline queue                   models,           (SQLite locally)
  service worker                  planners
  Sakhi vault (encrypted)
```

| Part | Stack | Hosted on (free tiers) |
|---|---|---|
| Frontend | React 18, TypeScript, Vite, Tailwind CSS v4, Recharts | Vercel |
| API | FastAPI, SQLAlchemy 2, Alembic, NumPy | Render |
| Database | Postgres | Neon |

## Main parts

**Meal parser** (`backend/app/nutrition/`). Turns "2 roti aur ek katori dal" into foods and grams. It splits the
text, reads Hindi and English numbers and household units, finds candidates with a trigram index, and matches
by alias, exact name, then fuzzy score. No LLM, so it is fast, free and repeatable.

**Optional AI help** (`backend/app/ai/`). Only when the user asks: Groq rewrites a meal the parser can't read,
and Gemini names the foods in a photo. Smarty's own parser and food table still supply the grams and nutrients.

**Adaptive coach** (`backend/app/coach/`). Starts from a standard formula, then each week compares the weight
trend with logged intake to estimate what the person actually burns, and sets a safe calorie and protein target.

**Body model and roadmap** (`backend/app/coach/body.py`, `roadmap.py`). A Kalman filter tracks fat and lean mass
from weigh-ins and logs. A planner turns the chosen look into phases (lean out, build, maintain) and re-plans
every week.

**Meal planner** (`backend/app/planner/`). Builds a day of meals for the targets with NumPy search, prefers
foods the person already eats, learns from swaps, and has a mess mode for hostel menus.

**Trainer** (`backend/app/training/`). Builds a weekly program from a 67-exercise library for the person's aim,
days, time and kit, sets the next load from reps in reserve, forecasts strength, and learns from ratings.

**Sakhi** (`backend/app/her/`, `frontend/src/her/`). A section for adult women: iron, calcium and folate from
meals with food suggestions, and cycle tracking. Cycle data is encrypted in the browser, so the server only ever
stores ciphertext.

## Reliability and privacy

- **Offline first:** meals and sets are queued on the device and sent once, with an idempotency key, so a retry
  never logs twice. A service worker lets the app open without a network.
- **Security:** JWT sign-in with revocation, bcrypt passwords, shared rate limits, a strict Content Security
  Policy with Trusted Types, and a dependency audit in CI.
- **Migrations** run at start-up under a lock, and a test fails if the models drift from them.
- **Tests:** backend unit and API tests (pytest), frontend tests (Vitest) and end-to-end browser tests
  (Playwright) run on every push.

## Evaluations

Every model was tested against simple baselines in simulation, with the test plan written before the run.
Summary: [EVALUATIONS.md](EVALUATIONS.md).
