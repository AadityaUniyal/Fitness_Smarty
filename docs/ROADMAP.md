# Smarty: what's left and how we'll build it

Written 16 Dec 2026, after Phase 5 (trainer) shipped. It covers what is still open and how each piece would
be built in the backend and the database. Nothing here is built yet. Where an item needs a decision or
permission first, that is said.

## Where things stand

| Area | Status | Backend | Tables |
|---|---|---|---|
| Food log, Hinglish parser, search | Live | `app/nutrition`, `routers/foods.py`, `routers/log.py` | `log_batches`, `log_entries`, `match_feedback` |
| Adaptive coach, weight forecast | Live | `app/coach`, `services/coach_service.py` | `weight_entries`, `weekly_targets` |
| Sakhi: nutrients, suggestions, life stage, meal patterns | Live | `app/her`, `routers/her.py` | columns on `users` |
| Sakhi Cycle (encrypted on the device) | Live | `routers/her.py` (stores ciphertext only) | `her_vaults` |
| Trainer: program, set logging, strength chart, diet link | Live | `app/training`, `routers/training.py` | `training_profiles`, `workout_sets` |
| Blind labelling for the parser test set | Live, waiting for contributors | `routers/labels.py` | `labelled_meals` |

Migrations run up to `0006_training`. Hosting is Vercel (frontend), Render free tier (API) and Neon
(Postgres). AWS is not used, and nothing below needs it.

---

## 0. Housekeeping (do first, small)

| Task | Why | How |
|---|---|---|
| Rotate the Neon `smarty_app` password and the Render `JWT_SECRET` | Both appeared in an earlier chat | New password in the Neon console, new 32+ character secret in Render's environment, redeploy. Existing logins end, which is expected. |
| Sign the `gh` CLI in | CI results for the last pushes weren't checked | `gh auth login`, then `gh run list` |
| Index and unique key on `workout_sets` | `PUT /api/training/sets` deletes by (user, exercise, day), and history reads by (user, exercise). Today only `user_id` and `performed_on` have separate indexes, and nothing stops duplicate set numbers. | Migration `0007`: index on `(user_id, exercise_key, performed_on)` and a unique constraint on `(user_id, exercise_key, performed_on, set_index)` |

---

## 1. Ask the training aim during onboarding (the original request)

**Gap:** you asked for the aim to be asked "at starting". Today onboarding has 4 steps (who, body,
activity, goal pace) and the trainer is set up separately on `/train`.

**Backend:** no new endpoint. The last onboarding step calls `PUT /api/me/profile` and then
`PUT /api/training/profile` with `sync_diet: true`. `put_profile` in `routers/training.py` already
sets `goal_kind` and the goal rate, skips that during pregnancy or breastfeeding, and resets the weekly target.

**Database:** no change. `training_profiles` already holds the aim.

**Frontend:** add a 5th step, "What are you training for?", with the same four aims plus "Just food for now",
which skips the trainer. The current pace step then defaults from the aim (muscle → gain 0.25 kg a week,
fat loss → lose 0.5, otherwise maintain), and the user can still change it.

**Done when:** a new user leaves onboarding with a calorie target and a training plan that agree. The
Onboarding tests cover both paths.

---

## 2. Learn which exercises each person sticks with (the recommender)

**Goal:** a model that learns from each person's feedback which exercise to put in each slot, and is
checked against simple baselines. It works from real feedback rather than claiming to be a large pre-trained
model, because no such dataset exists for this app.

**Model:** Thompson sampling, one Beta–Bernoulli arm per (user, slot, exercise).
- Success means the person did the exercise and rated it "good". Skipping it or rating it "didn't like" is a
  failure.
- Prior: a Beta built from everyone's anonymised counts for that exercise, capped so one person's data takes
  over after about 10 ratings. Until enough users exist, a flat Beta(1, 1).
- Safety first: rating an exercise **"pain"** never feeds the model. It adds the exercise to that user's `avoid`
  list at once and says to see a professional if the pain persists.
- Hard limits stay outside the model: kit, level, movement pattern and time budget filter the candidates
  before sampling, so the model can only choose among exercises that already fit.

**Database (migration `0008`):**

```
exercise_feedback
  id            PK
  user_id       FK users ON DELETE CASCADE, indexed
  exercise_key  varchar(40)
  slot          varchar(40)          -- "template:pattern", same key as training_profiles.swaps
  rated_on      date
  rating        varchar(12)          -- 'good' | 'disliked' | 'skipped' | 'pain'
  UNIQUE (user_id, exercise_key, rated_on)
```

Per-exercise population counts are computed with one `GROUP BY` and cached in memory for 10 minutes. At
this scale a separate counts table isn't worth keeping in sync.

**Backend:**
- `app/training/recommend.py`: `posterior(user, slot)` and `choose(candidates, rng)`. A seeded RNG keyed on
  (user, ISO week) keeps the plan the same all week, so it doesn't change every time the page reloads.
- `POST /api/training/feedback`: idempotent per (user, exercise, day). A "pain" rating also updates
  `training_profiles.avoid`.
- `program_view` uses `choose` only for slots the user hasn't swapped by hand. Manual swaps always win.
- Export (`routers/me.py`) adds `exercise_feedback`. Account deletion already cascades.

**Evaluation (`eval/run_recommender_eval.py`, same dev/fresh discipline as the other evals):**
- Simulated users with hidden preferences per exercise and a chance of dropping out that rises after
  disliked sessions.
- Compared against: the current fixed ranking, random choice among valid exercises, and epsilon-greedy.
- Metrics: sessions kept up over 12 weeks, cumulative regret, and how often a disliked exercise repeats.
- A ship rule written before the fresh run, for example: ship only if adherence beats the fixed ranking with a
  95% CI that excludes 0, and never repeats a disliked exercise more often than the fixed ranking.
- Report it either way. Simulated preferences are our assumptions, so the README must say so.

---

## 3. More of the "fitness umbrella": activity, cardio, sleep, water

**What is genuinely trackable in an app without wearables:** steps (typed in or from a phone), cardio
sessions, sleep duration and water. These are proposals. Each needs a clear use before it's built, not
just a number on a screen.

**One important design rule:** the coach already estimates what you burn from your weight trend and logged
food, so activity must **not** be added to the calorie target as well. Doing so would count the same calories
twice. Activity data is shown as trends and used for context ("your burn estimate rose in weeks you walked
more"), and the coach's numbers stay as they are.

**Database (migration `0009`):**

```
daily_metrics
  user_id     FK users ON DELETE CASCADE
  day         date
  steps       int NULL
  sleep_min   int NULL
  water_ml    int NULL
  PRIMARY KEY (user_id, day)        -- one row per day, upserted

cardio_sessions
  id          PK
  user_id     FK users ON DELETE CASCADE, indexed
  day         date
  kind        varchar(16)           -- walk, run, cycle, swim, sport, other
  minutes     int
  distance_km float NULL
  rpe         int NULL              -- effort 1-10
```

**Backend:** `routers/activity.py` with `PUT /api/activity/day` (upsert), `GET /api/activity?days=`,
`POST/DELETE /api/activity/cardio`. Validation uses sensible bounds (steps 0–100,000, sleep 0–1,440 minutes).
The trainer's weekly view adds cardio minutes next to strength sessions. Export and deletion cover both tables.

**Done when:** logging takes under 10 seconds a day, offline writes go through the existing outbox pattern,
and the coach's numbers don't change because of activity data. A test checks that last point.

---

## 4. Cycle-adjusted weight trend (Sakhi)

**Goal:** many people retain water before a period, which can look like fat gain on the scale. A trend that
expects this would stop the coach overreacting.

**The constraint that decides the design:** cycle dates are encrypted on the device, and the server can't
read them. So this runs **in the browser**:
- The browser decrypts the vault, fetches the weigh-ins it already gets (`/api/weights`) and fits a trend with
  a cycle-phase term.
- It shows an adjusted line on the Cycle page.

**Backend and database:** no change. We do not add a "phase" column, because that would leak cycle
information to the server and undo the encryption promise.

**Open question:** the weekly target is set on the server, so the coach itself can't use the adjustment
without some cycle information. Options: (a) leave the coach unchanged and show the adjusted trend only to the
user; (b) let the user opt in to send one coarse flag a week ("late luteal phase"), stated plainly as
less private. (a) is the default until someone chooses (b).

**Evaluation:** simulated weights with phase-linked water swings. Measure how many false "you're gaining"
signals the adjusted trend avoids and what it costs in detecting real change, with a ship rule set first.

---

## 5. Real data, where we can get it

| Item | What's needed | Backend and database |
|---|---|---|
| **Parser test set by other people** | Classmates write meals; 400+ test items, split by author ([PROTOCOL.md](../backend/eval/PROTOCOL.md)) | Already built: `labelled_meals`, `/api/labels`, Label page, `eval/export_labels.py`. The work is collecting meals, not code. |
| **Period predictor on real cycles** | FedCycleData (Marquette, CC BY-NC-ND 4.0, about 290 kB). **Needs your permission to download.** Non-commercial use only; must not be committed or redistributed. | None. It's read locally by a new `--real` mode of `frontend/eval/run_cycle_eval.ts`, kept in a git-ignored folder. The results report gives only summary numbers. |
| **Trainer load rule on real logs** | Your own or volunteers' logged sets, with consent | `workout_sets` already holds what's needed. An export script would replay real histories through the RIR rule and the Kalman tracker. |

---

## 6. Running it without paying

- **Render free tier:** sleeps when idle, so the first request can take up to a minute. That is already
  handled (75-second client timeout, offline cache, outbox).
- **Neon:** check current free-plan storage and compute limits in the console before adding the activity
  tables. At one row per user per day they are small, but they grow every day.
- **No AWS.** Nothing on this list needs it. If a background job is ever needed (for example weekly
  population counts for the recommender), a Render cron job or a computation at request time is enough.
- Keep all heavy work (evaluations, simulations) on the laptop. The deployed API only does fast, deterministic
  work.

---

## Suggested order

1. Housekeeping: rotate secrets, `gh` sign-in, migration `0007`.
2. Training aim in onboarding (frontend only).
3. Recommender: migration `0008`, feedback endpoint, simulation eval with a ship rule, then wire it in only
   if it passes.
4. Activity, cardio, sleep and water: migration `0009`. Decide first which of the four are worth building.
5. Cycle-adjusted trend (browser only), with the opt-in question settled first.
6. Real-data checks as data and permissions arrive.

Every phase follows the same pattern: tests and ruff clean, migration drift test passing, export and delete
covering new tables, a browser check, then commit and push both branches.
