# Smarty v3 design: one goal, a body model, and a roadmap that re-plans itself

Status: **draft for review**, 18 December 2026. Nothing in this document is built yet. Every number marked
*app default* is a choice to be tested, not a clinical rule. Every source listed must be read and checked before
the code that relies on it is merged.

---

## 1. The problem this solves

Smarty today has strong parts that do not add up to a coach:

* **Two goals that can disagree.** `users.goal_kind` (lose / maintain / gain) drives calories;
  `training_profiles.goal` (muscle / strength / fat_loss / fitness) drives the program. They meet only through an
  opt-in "Match my eating goal" checkbox.
* **No destination and no timeline.** There is no target, no deadline and no "you are in week 3 of 20".
* **Only scale weight is modelled.** "Muscular" or "slim" are about fat and muscle, not kilograms.
* **Protein is 1.6 g/kg for everyone** whatever the goal; training does not change the food.
* **The models are separate.** The calorie estimator (`coach/expenditure.py`), weight forecast
  (`coach/forecast.py`), strength filter (`training/strength.py`) and performance model (`training/performance.py`)
  never inform each other.
* **The navigation hides the diet plan on phones,** and the Today screen is a food diary, not a dashboard.

**Who it is for:** anyone who wants an app to be their trainer and diet coach. Hostel features (mess menu) stay
as an extra.

**What the user does:** picks a *look* and a timeline. Smarty decides the phases, food, training and checkpoints,
and re-plans every week from what actually happened, with a reason for every change.

---

## 2. Product structure

### 2.1 Tabs

| Tab | Route | Holds |
|---|---|---|
| **Home** | `/` | Roadmap card (phase, week N of M, on track or not), today's workout with Start, calories and protein left, one next action, Sakhi card when relevant |
| **Eat** | `/eat` | Today's food log, the meal plan, mess menu (today's `/plan` and the diary part of Today) |
| **Train** | `/train` | This week's program, live workout mode (Phase 2), History |
| **Progress** | `/progress` | Weight and body-composition trend against the roadmap band, strength trend, adherence, weekly check-ins and their reasons (today's Coach) |
| **Me** | `/me` | Goal and roadmap settings, profile, Sakhi entry, privacy, account |

Phone bar: Home, Eat, **Log** (centre button, food or a set), Train, Progress. Me opens from the avatar in the
header. Old routes (`/coach`, `/plan`, `/log`) redirect so links keep working.

**Sakhi** (adult women only, `her/eligibility.ts`): no sixth phone tab. It gets a Home card, an entry on Me and its
own desktop nav item. Its data stays in the separate vault. Two opt-in links to the roadmap: pregnancy or
breastfeeding blocks every fat-loss phase, and the shared "water retention week" flag stops a scale jump in that
week from being read as fat gain or a plateau.

### 2.2 Onboarding

1. About you: sex, birth year, height, weight, activity (as now).
2. **Where you are now:** a body-type question with plain descriptions (not photos of real people), plus
   optional waist and neck in cm. Neck and waist give a Navy-formula body-fat estimate (section 4.4).
3. **The look you want:** Muscular, Fit / athletic, Slim / toned, Strong, Healthy (section 3).
4. **When:** a deadline, or "whenever is realistic". If the deadline is not reachable within the safety limits,
   Smarty says so and offers the earliest realistic date. It never stretches the limits to meet a date.
5. Training setup: experience, days and weekdays, minutes, kit, split (as now; the goal field is now derived).
6. The roadmap is shown before the first day: phases on a timeline, the first week's targets and why.

---

## 3. The goal: a look, turned into a target

A look becomes a target body-fat band plus a lean-mass direction. The bands below are *app defaults* chosen as
common coaching ranges for a visible result. They are not health thresholds and will be shown as ranges.

| Look | Target body fat (men / women) | Lean mass | Training goal | Protein (g per kg reference weight) |
|---|---|---|---|---|
| Muscular | 12–16% / 20–25% | Up as much as realistic | `muscle` | 1.8 |
| Fit / athletic | 11–15% / 19–24% | Keep or up | `muscle` with cardio | 1.8 (2.0 in a deficit) |
| Slim / toned | 13–18% / 21–27% | Keep | `fat_loss` | 2.0 |
| Strong | no target band, keep near current | Up | `strength` | 1.8 |
| Healthy | keep within ±1 kg of start | Keep | `fitness` | 1.6 |

Protein levels follow published ranges: a meta-analysis found extra protein stopped adding to lean-mass gains at
about 1.6 g/kg with an upper interval near 2.2 g/kg (Morton et al. 2018), and reviews of lean, resistance-trained
people in a calorie deficit suggest higher intakes protect lean mass (Helms et al. 2014; ISSN position stand,
Jäger et al. 2017). The existing cap of 35% of calories from protein stays.

**Phase rules from the start point.** The planner (section 5) chooses the order and length of phases, but only
from sequences that make sense for the look and start point:

| Look | Start above band | Start inside band | Start below band |
|---|---|---|---|
| Muscular | lean out → build | build (with short lean-outs if fat drifts above band) | build |
| Fit / athletic | lean out → recomp or build | recomp or build | build |
| Slim / toned | lean out (with diet breaks) | maintain | maintain |
| Strong | strength blocks at maintenance or a small surplus | same | same |
| Healthy | maintain | maintain | maintain |

Phase types and their calorie rules:

| Phase | Weekly weight change | Notes |
|---|---|---|
| `lean_out` | −0.5% to −1.0% of body weight | existing 1%/week cap; a diet-break week at maintenance after every 8–12 weeks (*app default*) |
| `build` | +0.10% to +0.25% | slow gain to limit fat gained; existing 0.5% cap |
| `recomp` | 0 ± 0.1% | only offered to beginners or people returning to training, where lean gain at maintenance is plausible |
| `maintain` | 0 | |
| `diet_break` | 0 | one week, inside long lean-outs |

**Safety rules (hard constraints, tested):** existing calorie floor (max of 1200 women / 1500 men and 75% of
estimated expenditure), existing rate caps, no `lean_out` during pregnancy or breastfeeding, no target below the
lowest band edge, and users under 18 cannot use Smarty at all (as now).

---

## 4. The body model (state estimation)

### 4.1 State

For each user, a daily state vector

```
x = [ FM,  FFM,  b ]
```

* `FM`: fat mass, kg
* `FFM`: fat-free mass, kg
* `b`: energy-balance offset, kcal/day: the gap between the formula's expenditure and the person's real
  expenditure **plus** their typical logging error

**Identifiability:** from weight alone, real expenditure and under-reporting cannot be told apart. Both only show up
as "eats X by the log, weight moves as if the balance were Y". So the model estimates their combined effect `b`. It
does not claim to know either part separately. This is a deliberate design choice and the doc and UI will say so.
The simulator already samples both separately (`Physiology.under_report`, `bmr_multiplier`), so the evaluation
checks that this choice works.

### 4.2 How the body changes (process model)

Energy balance on day t:

```
E_t = I_t − (TDEE_formula(FM_t, FFM_t, activity) + b_t)
```

where `I_t` is logged intake (missing days are handled as in `coach/expenditure.py`), and the formula is the
existing Mifflin-St Jeor prior from `coach/profile.py`, recomputed from the current weight.

The energy is split between fat and lean tissue with Forbes' rule, as written by Hall:

```
p(FM) = C / (C + FM)            share of the weight change that is lean tissue, C ≈ 10.4 kg
ΔFFM  = p · E / (p·ρ_L + (1−p)·ρ_F)
ΔFM   = (1−p) · E / (p·ρ_L + (1−p)·ρ_F)
```

with ρ_F ≈ 9,440 kcal/kg for fat and ρ_L ≈ 1,816 kcal/kg for lean tissue (Hall 2007, 2008; Forbes 2000). Leaner people
lose more lean tissue in a deficit and gain more lean tissue in a surplus, which is exactly why "muscular" and
"slim" need different phase orders.

**Training modifies the split.** Without resistance training, Forbes' rule applies as is. With logged training,
the lean share is shifted:

```
p' = clip( p + θ_train · T_t · s(E) ,  p_min, p_max )
```

* `T_t` ∈ [0, 1]: training stimulus from the last 7 days, from logged hard sets per muscle relative to the
  program's target (already computed by the trainer)
* `s(E)`: +1 in a surplus, and in a deficit it reduces lean loss rather than creating lean gain
* `θ_train`: **an uncertain parameter**, not a known constant. It gets a prior, and the evaluation reports how much
  the results change across its range (section 7.3).

A cap on the monthly lean gain by experience (beginner > intermediate > advanced) stops the model from predicting
unrealistic muscle gain. These caps are *app defaults*, labelled as assumptions.

### 4.3 What is observed (measurement model)

| Observation | Model | Noise |
|---|---|---|
| Scale weight, any day | `w = FM + FFM + water_t` | `water_t` is AR(1), as in the existing trend and forecast code; the late-luteal flag widens the noise that week |
| Waist and neck (optional, weekly) | Navy formula body-fat % = FM / (FM + FFM) | standard deviation ≈ 3.5 percentage points (*app default*, to be checked against published validation studies) |
| Strength trend (optional) | weak evidence that FFM is rising | experimental, off by default; only turned on if the evaluation shows it helps |

### 4.4 Body-fat estimate from a tape measure

US Navy circumference equations (Hodgdon and Beckett 1984): men use waist and neck, women use waist, neck and hip.
The estimate is only as good as the measuring, so it enters the filter with a wide noise and the UI shows a range,
never a single percentage.

### 4.5 Filter

The model is nonlinear (Forbes' split depends on FM), so an **unscented Kalman filter** (Julier and Uhlmann 2004)
runs over days. It is plain numpy and costs microseconds per day per user. It returns the mean and covariance
of `[FM, FFM, b]`.

The existing estimators stay as fallbacks. The new filter replaces them in the weekly target only after it beats
them in the evaluation (section 7). If it does not, the result is reported and the old method stays.

### 4.6 Cold start

With no logs, `b` starts at 0 with the uncertainty the current prior uses, and FM/FFM start from the body-type
answer or Navy estimate. Early ranges are wide and the UI says "Smarty is still learning your body". The first
real update needs about 2 weeks of weigh-ins and logs, as the current coach does.

---

## 5. The roadmap (model predictive control)

### 5.1 The idea

Each week:

1. Take the current state estimate (mean and covariance) from the filter.
2. Consider candidate plans: a phase sequence allowed for this look and start point (section 3), phase lengths in
   whole weeks, and a weekly rate inside each phase's band.
3. Simulate each plan forward to the deadline with the body model, for the mean and for sigma points of the state
   uncertainty and of `θ_train`.
4. Score each plan (section 5.2) and pick the best one.
5. Use **only the first week** of the winning plan, then repeat next week with the new data.

Step 5 is the receding-horizon principle of model predictive control (Rawlings, Mayne and Diehl 2017). It is what
makes the roadmap correct itself: bad weeks, holidays and logging gaps are absorbed by the next re-plan instead of
breaking a fixed plan.

### 5.2 Score

```
J = w_T · d(final state, target band)²            how far from the look at the deadline
  + w_R · risk(final state)                       spread across sigma points (prefer plans that are robust)
  + w_D · Σ deficit_size²                          harder diets are less likely to be followed
  + w_S · Σ (rate_k − rate_{k−1})²                 no jumpy targets week to week
```

subject to the hard safety rules of section 3. `d` is zero inside the band. The weights are *app defaults*, fixed
in the evaluation protocol before the evaluation is run.

### 5.3 Search

The search space is small: at most 3 phases, lengths in weeks, and 3–5 rates per phase. Grid search over phase
structure, with numpy simulating all candidates at once, gives an exact answer within the grid in well under a
second per user (budget: under 200 ms on the free Render instance, measured in the evaluation). No external
solver is needed. If the grid ever gets too slow, the fallback is coordinate descent over rates with the phase
structure fixed.

### 5.4 Deadline not reachable

If no plan reaches the band within the safety rules, the planner returns:

* the plan that gets closest
* the earliest date at which the band is reachable

The UI offers both. It never relaxes the safety rules.

### 5.5 What the user sees

* Home: "Lean out · week 3 of 8 · on track", the band and the expected range at the next checkpoint.
* Progress: the roadmap as bands over time, the real trend on top, and each re-plan's reason, for example:
  *"Your trend is 0.2 kg/week above plan, so −150 kcal. Protein stays at 150 g."*
* A notice when the phase changes, with the reason.

### 5.6 How the roadmap drives the rest of Smarty

* **Calories and macros:** each week's target comes from the active phase and rate, through the existing
  `compute_target` path, so caps, floors and macro rules stay in one place.
* **Training goal:** set from the phase and look (table in section 3). The user's split, weekdays, kit and custom
  days stay theirs; only the goal-dependent rep ranges, sets and rest change.
* **Legacy fields:** `users.goal_kind`, `goal_rate_kg_per_week` and `training_profiles.goal` are written from the
  active phase, so every existing screen and test keeps working during the move. While a roadmap is active, Me
  shows this week's pace in place of the goal fields, and the profile save ignores a goal if one is sent: the pace
  can pass the 1 kg a week allowed for a pace picked by hand, because the roadmap caps loss at 1% of body weight.

---

## 6. Platform design

### 6.1 Free-tier limits, checked 18 December 2026

| Service | Limit that matters | Design response |
|---|---|---|
| Render free web service | Spins down after 15 minutes without inbound traffic, takes up to a minute to wake, may restart at any time, local disk is lost on spin-down, 750 free instance hours per workspace per month | No in-process scheduler. All state in Postgres. Scheduled work is triggered from outside (6.3). Wake banner stays. |
| Neon free | Scales to zero after 5 minutes idle (fixed on free). Current FAQ lists 100 CU-hours per project per month and 1 GB storage per project; older pages say 0.5 GB, so design for **0.5 GB** | Production database is 10 MB today (8 accounts, all demo). Decision records are compact (6.4). Expired demo accounts are deleted by the weekly job. |
| Vercel Hobby | Non-commercial personal use only; going over included usage can pause the project and Hobby cannot buy more | Fits an education project. Static SPA only, no Vercel functions needed. |
| GitHub Actions | Free for public repositories. Scheduled workflows are switched off after 60 days without repository activity, and GitHub notes they can be delayed under load | The app must stay correct with no scheduler at all (6.3). |

These limits change. The runbook will carry the date they were last checked.

### 6.2 Load budget

* Each scheduled wake keeps Render up about 15 minutes and Neon about 5 minutes.
* Weekly re-plan job: 1 wake a week.
* Reminders (Phase 2): 3 fixed slots a day (morning, lunch, evening IST), so about 3 wakes a day ≈ 23 Render
  hours and about 8 Neon compute hours a month at the minimum size, well inside both limits even with normal
  user traffic on top.

### 6.3 Scheduled jobs on infrastructure that sleeps

* GitHub Actions cron calls `POST /api/jobs/{name}` with a shared secret header (`JOB_TOKEN`, stored as a
  Render env var and a GitHub secret by the owner; never in the repo or chat).
* Jobs: `weekly-replan` (Mondays 00:30 IST), `reminders` (Phase 2), `cleanup` (expired demo accounts, old
  rate-limit rows).
* **Idempotent:** a `job_runs` table keyed by (job, period) records status and attempts. Re-running a finished
  period does nothing. A job processes users in batches and can resume after a restart.
* **Correct without the scheduler:** the weekly target is still computed lazily on first request of the week, as
  `target_for_week` does today. The scheduler only does it early, sends notices, and cleans up. If GitHub switches
  the cron off after 60 quiet days, the app keeps working and only the notices stop. The runbook says how to switch
  it back on.

### 6.4 Decision records

Table `plan_decisions`: user, week start, model version, compact inputs (state mean and covariance, last-week
summary, phase), outputs (plan, week target), and the reason lines. About 1–2 KB per user per week, so 1,000 active
users for a year stays near 100 MB. This gives:

* "why did my target change" for any past week
* exact replay of a past decision with a given model version
* evaluation on real data later, without guessing what the app did

### 6.5 Data model changes

| Migration | Change |
|---|---|
| 0018 | `goals`: user, look, start date, start weight, start body-fat estimate, target band, optional target weight, deadline, status (one active; old ones kept for history) |
| 0018 | `body_measurements`: user, date, waist, neck, hip (all optional) |
| 0019 | `roadmaps`: user, goal, created week, phases (JSON), model version; `plan_decisions` as above |
| 0019 | `job_runs`: job, period, status, attempts, started, finished |
| 0020 | Google sign-in: `users.google_sub` (unique, nullable); `password_hash` becomes nullable; `users.email_verified_at` |
| 0021 | Phase 2: `push_subscriptions` |

Existing users get a goal built from their current `goal_kind` and training goal, so nobody is forced through
onboarding again. They are offered the look picker once.

### 6.6 Google sign-in

* Frontend: Google Identity Services button on the sign-in and register pages. It returns a Google ID token.
* Backend: `POST /api/auth/google` verifies the token with Google's `google-auth` library against `GOOGLE_CLIENT_ID`
  (signature, audience, issuer, expiry), requires `email_verified`, then signs the user in with the usual Smarty JWT.
* **Linking to an existing email account, safely.** Smarty does not verify emails at registration today. So
  someone could register `victim@gmail.com` with a password before the real owner ever signs in with Google
  (account pre-hijacking). Rule: when a verified Google sign-in matches an account whose email was never verified,
  the password is removed and every session is revoked (`revoke_sessions`). The Google owner then owns the account;
  they can set a password later through reset. When the email was already verified, the accounts are simply linked.
* Rate limited like login. Demo accounts cannot be linked.
* Owner setup (free, no billing): create an OAuth client ID of type "Web application" in Google Cloud Console with
  authorized JavaScript origins `https://smartyfit.vercel.app` and `http://localhost:5173`. The client ID is
  public and goes in `GOOGLE_CLIENT_ID` (Render) only; the frontend reads it from `/api/auth/features`, so there is
  one place to set it. There is no client secret in this flow.
* The button hides when the client ID is not set, as the AI features do today.

**Considered and deferred:** moving the token from localStorage to an httpOnly cookie. The frontend
(`vercel.app`) and API (`onrender.com`) are different sites, so a cookie would be third-party and browsers
increasingly block those. It would need the API proxied through the frontend's own domain. That is a bigger change
with its own latency and timeout costs, so it goes to the hardening phase and gets its own write-up.

### 6.7 Reminders with web push (Phase 2)

* VAPID keys generated by the owner locally; the private key is a Render env var.
* `pywebpush` sends from the `reminders` job.
* Timing: each user's usual logging and training hours, learned from their own history and rounded to the three
  daily slots. Quiet hours, at most two a day, and every reminder type can be switched off.
* Works in Android Chrome and desktop browsers. On iPhone it only works after Smarty is added to the home screen.

---

## 7. Evaluation (written before the code runs)

The same discipline as the existing protocols in `backend/eval/`: the protocol is committed before the run, and
results are reported as they come out, including losses.

### 7.1 Simulator changes

`coach/simulate.py` gets a hidden true FM/FFM split that the model does **not** share:

* Forbes' `C` sampled per user from a range around 10.4 kg, not fixed.
* Training effect `θ_true` sampled per user, independent of the model's prior.
* Adherence, logging error, missed weigh-ins and water noise as already simulated.
* Simulated waist/neck readings from the true body fat plus measurement error, for the users who "measure".

### 7.2 Methods compared

| Method | What it is |
|---|---|
| B0 fixed plan | The look's default rate held constant to the deadline, no re-planning |
| B1 current coach | Today's adaptive weekly target with the matching `goal_kind`, no body model |
| B2 weight-only MPC | Re-planning on scale weight only, no fat/lean split |
| **Smarty v3** | Body model + MPC roadmap |

### 7.3 Metrics

* Share of simulated users inside their target band at the deadline (main metric).
* Distance outside the band at the deadline, for those who miss.
* Error of the lean-mass and fat-mass estimates at 4, 8 and 12 weeks.
* Calibration: how often the true value falls inside the shown 80% range (should be close to 80%).
* Safety: number of weeks below the calorie floor or above the rate caps (must be zero for every method).
* Planner run time per user on hardware comparable to the free Render instance.
* Sensitivity: all metrics repeated with `θ_train` and `C` pushed to the ends of their ranges.

### 7.4 What counts as success

Smarty v3 replaces the current weekly target only if it beats B1 on the main metric with a 95% confidence interval
that excludes zero, keeps calibration between 70% and 90%, and has zero safety violations. Otherwise the result is
written up and the current coach stays.

### 7.5 Real users (Phase 5)

Run the existing `docs/STUDY_PROTOCOL.md`, updated for v3, with 10–20 people for 3–4 weeks. Default success bar:
70% within their roadmap band at week 4, and 60% still logging at least 4 days a week by week 4. With that sample
size this is a pilot, not proof, and it will be reported as one.

---

## 8. Phases and deliverables

Each step is its own commit, tested, pushed, and checked on the live site.

**Phase 1: goal, body model and roadmap**

| Step | Deliverable | Done when |
|---|---|---|
| 1a | This document | Owner has reviewed it |
| 1b | `eval/ROADMAP_PROTOCOL.md`, simulator with hidden FM/FFM | Protocol committed before any results |
| 1c | `coach/body.py` (process and measurement model, UKF) with tests | Unit and property tests pass (mass conservation, energy accounting, covariance stays positive) |
| 1d | `coach/roadmap.py` (phase rules, MPC search) with tests | Property tests: phases add up to the timeline, no plan breaks a safety rule, unreachable deadlines return the earliest date |
| 1e | Evaluation run and results file | Results committed as they come out |
| 1f | Migrations 0018–0019, goal and roadmap API, decision records, `weekly-replan` and `cleanup` jobs | API tests; job is idempotent; works with the scheduler off |
| 1g | Frontend: look picker in onboarding and Me, new tabs, Home dashboard, Progress with roadmap bands | Component tests, e2e for onboarding → roadmap → Home; checked on desktop and phone width |
| 1h | Google sign-in (independent; can go any time after 1a) | Tests for token checks and the pre-hijack rule; works on the live site once the owner adds the client ID |

**Phase 2: diet and training adjust each other**

* Live workout mode: auto-advance, rest timer from the goal, screen kept on, offline, next set's load adjusted from
  the strength filter during the session, summary at the end.
* Training-day and rest-day calories (carbs move, weekly total unchanged).
* Plateau detection on the weight trend and lighter-week suggestions from the performance model's misses, both
  with change-point tests rather than fixed rules.
* Web push reminders.

**Phase 3: uncertainty end to end**

* Each food entry carries a range (parser and portion uncertainty, photo-reader confidence).
* The filter weights uncertain intake less; every number on screen carries an honest range.
* Offline queue moves to IndexedDB and covers workout sets; clear rules for edits made on two devices.

**Phase 4: weekly meal plan**

* A week-level optimiser with variety, the mess menu and a budget in rupees.
* Preference learning from accepted and swapped meals (Thompson sampling).

**Phase 5: real users and hardening**

* User study (7.5).
* Request IDs and structured logs, uptime check, load test with published p95 numbers.
* Privacy-respecting product events (setup finished, first log, week-1 and week-4 return) for a funnel view.
* Token storage write-up (6.6).

**What the owner needs to do (no secrets in chat or in the repo):**

1. Phase 1f: add `JOB_TOKEN` to Render and to GitHub Actions secrets (the same random value).
2. Phase 1h: create the Google OAuth client ID and add it to Vercel and Render.
3. Phase 2: generate VAPID keys and add them to Render.

---

### 8.1 What was built differently from this plan (Phase 1)

* **No `roadmaps` table.** The roadmap is recomputed from the goal and the body estimate when it is asked for
  (about 11 ms), and each week's decision is stored in `plan_decisions`. A second copy of the plan would only go
  stale.
* **Existing users are not moved over automatically.** Someone without a goal keeps the earlier coach until they
  pick a look (Home and Me ask them to). New users pick a look straight after onboarding.
* **Protein** is at least 2.0 g/kg in every lean-out phase, whatever the look, besides the per-look values in 3.
* **Google sign-in** reads the client id from the API rather than a Vercel variable, and a Google-only account
  can set a password from Me without a reset email (the Google sign-in already proved the address).
* **Results** are in `backend/eval/results/roadmap_eval_heldout.md`: v3 put 18.4% of 500 held-out simulated people in
  their band at week 16, against 9.2% for the current coach (difference +9.2 points, 95% CI +6.6 to +11.8), with 79%
  calibration and no unsafe weeks, so all three parts of the protocol's decision rule hold. The absolute share is low
  because most simulated people start far from their band and 16 weeks is short. The weight-only re-planner (aims
  at a target weight from the band, without the body-composition model) reached 15.4%, so most of the gain comes
  from aiming at the band and re-planning; the extra 3 points from the body model were not tested for significance.

### 8.2 What was built differently from this plan (Phase 2)

* **Live workout mode adjusts loads with the RIR rule, not the strength filter.** The Kalman prescriptions failed
  the pre-registered robustness check when people misjudge reps in reserve (`eval/results/strength_eval.md`), so
  the next set's load follows the same rule as between sessions: about 2.5% per rep of reserve away from the target,
  never more than 10% from the plan within a session.
* **Plateau detection is for weight only.** Lighter-week suggestions would build on the same signals as the
  fatigue readout, which failed its own test, so they wait for a better simulator. The weight detector shipped by
  its protocol's rule, narrowly: `eval/results/plateau_eval_heldout.md`.
* **Reminder times are the three fixed slots, not learned per person.** Instead of learning each person's hours,
  a reminder is only sent for a habit the person already shows (weigh-ins on 3 of the last 14 days, logging on 3 of
  the last 7, a session in the last 14) and only while it is still undone. Learning hours would need log
  timestamps for weigh-ins, which Smarty doesn't store.

### 8.3 What was built differently from this plan (Phase 3)

* **Entries carry a range; the filter does not use it.** Each saved entry gets a calorie spread from how its amount
  and food were given (`app/nutrition/uncertainty.py`; the numbers are stated assumptions). The pre-registered test
  (`eval/INTAKE_UNCERTAINTY_PROTOCOL.md`, errors deliberately heavy-tailed and miscalibrated so the test is not
  circular) found no difference in body-fat error when the filter weights each day by its entries' spread
  (held-out +0.000 points, 95% CI −0.002 to +0.003): in the simulator, weigh-ins and tape readings carry the
  estimate, not the day's intake spread. So the filter keeps its flat 10%. The protocol's rule would also have
  moved the flat spread to 20%; that was not applied, for reasons recorded under its Deviations.
* **"Every number on screen carries a range" is partial.** Logged calories (the day and each entry), the roadmap
  bands, the forecast and the body-fat estimate show ranges; targets and macro totals do not, since they are
  choices, not measurements.
* **Photo-reader confidence is not used yet.** The photo path has no accuracy test, so it gets no special spread;
  photo items count like any other parsed item.
* **Entry edits are not queued offline**; only meal adds and workout sets are. Edits and deletes need a connection,
  and their conflict rules are in `docs/RUNBOOK.md` ("Offline saves and two devices").

### 8.4 What was built differently from this plan (Phase 4)

* **The week-level optimiser was built and tested, and does not ship.** It plans the seven days together with a
  variety cost and a rupee budget (`app/planner/week.py`). On 500 held-out simulated people it raised "good weeks"
  from 0% to 54%, but cost 0.24 days on target a week (95% CI −0.32 to −0.17), and the pre-registered margin was
  −0.3 (`eval/WEEK_PLAN_PROTOCOL.md`, `eval/results/week_eval_heldout.md`). So the week view is seven daily
  plans, each avoiding the day before, with estimated costs and no budget box, as the protocol said for this case.
* **Prices are the developer's estimates** per portion (`app/planner/prices.py`), not a survey of shops or messes.
* **The mess week is planned but not evaluated:** each day uses the menu remembered for its weekday.
* **Preference learning ships as greedy, not Thompson sampling.** On 300 held-out simulated people over 8 weeks,
  greedy kept 74.4% of planned dishes in weeks 5–8, Thompson 72.5% and no learning 65.5%; greedy beat Thompson by
  +1.9 points (95% CI +1.5 to +2.3) with no change in days on target, and the protocol says greedy ships in that case
  (`eval/results/swap_eval_heldout.md`). It applies to the daily plans and the week view. The penalty was centred,
  `w_pref × (0.5 − θ)`, a deviation recorded before any part B run.

### 8.5 What was built differently from this plan (Phase 5)

* **The load test is small on purpose:** at most 10 requests at once and about 2 minutes (`eval/load_test.py`), so
  it can't hurt the free service. The live run (19 December 2026, `eval/results/load_live-2026-12-19.md`) gave p95
  208 ms with one request at a time and 1.56 s with ten, 0 errors in 120, topping out near 11–14 requests a second
  on 0.1 CPU.
* **Uptime check every 3 hours, not continuous.** Each check can wake the free Render instance (about 16 minutes)
  and Neon; every 3 hours costs at most about 65 of 750 Render hours a month. A failed run emails the owner only if
  GitHub Actions notifications are on.
* **Product events are dated rows,** one per person and event (`product_events`), with no time of day or content.
  Returns come from `users.last_seen_on`, written at most once a day in the auth check. "Setup finished" is the
  first complete profile, not picking a look, because the look is optional (8.1). Days are IST. No backfill.
  The funnel is a JSON endpoint behind `JOB_TOKEN`, not a page.
* **Token storage stays in localStorage for the pilot** (`docs/TOKEN_STORAGE.md`). Three server-side gaps were
  closed first instead: a 10-minute recent sign-in for deletion, a first password on a Google-only account and
  "sign out everywhere"; server-side sign-out through a revoked-session table; and 3-day tokens renewed up to 7 days
  after sign-in. The httpOnly cookie through a Vercel proxy is planned before opening beyond the pilot.
* **The other three hardening items were built too (19 December 2026):** Trusted Types in report-only mode, with
  one policy for the service-worker URL, not enforced until the signed-in pages and Google sign-in are checked; a
  dependency audit in CI (`npm audit` on production packages, `pip-audit`) that runs weekly as well; and a question
  at sign-out when meals, workout sets or activity are still waiting to be sent.
* **The study runs 4 weeks, not 3–4,** because both bars are measured in week 4, and "within the roadmap band" is
  defined on weight (`docs/STUDY_PROTOCOL.md`). It needs the university's ethics approval first and has not started.

## 9. Risks

| Risk | Effect | Mitigation |
|---|---|---|
| Body fat cannot be measured well at home | Wide lean/fat ranges | Show ranges, never a single percentage; waist and neck optional but encouraged |
| `θ_train` and lean-gain caps are uncertain | Over- or under-promised muscle | Treated as parameters with priors; sensitivity analysis; caps labelled as assumptions |
| The simulator shares the designer's beliefs | Evaluation flatters the model | Hidden truth sampled differently from the model's assumptions; real-user pilot |
| Free tiers change | Jobs or storage stop working | Correct without the scheduler; storage budget at 0.5 GB; runbook records last check date |
| Scope | Nothing finished well | One phase at a time; each step shipped and checked before the next |
| Medical misuse | Harm | Safety rules as hard constraints with tests; no lean-out in pregnancy or breastfeeding; not for under-18s; not medical advice |

---

## 10. Sources to read before the code that uses them

* Hall KD et al. Quantification of the effect of energy imbalance on bodyweight. *Lancet* 2011;378:826–837.
* Hall KD. Body fat and fat-free mass inter-relationships: Forbes's theory revisited. *Br J Nutr*
  2007;97:1059–1063.
* Hall KD. What is the required energy deficit per unit weight loss? *Int J Obes* 2008;32:573–576.
* Forbes GB. Body fat content influences the body composition response to nutrition and exercise. *Ann N Y Acad
  Sci* 2000;904:359–365.
* Morton RW et al. A systematic review, meta-analysis and meta-regression of the effect of protein
  supplementation on resistance training-induced gains in muscle mass and strength. *Br J Sports Med*
  2018;52:376–384.
* Helms ER, Zinn C, Rowlands DS, Brown SR. A systematic review of dietary protein during caloric restriction in
  resistance trained lean athletes. *Int J Sport Nutr Exerc Metab* 2014;24:127–138.
* Jäger R et al. International Society of Sports Nutrition position stand: protein and exercise. *J Int Soc Sports
  Nutr* 2017;14:20.
* Hodgdon JA, Beckett MB. Prediction of percent body fat for U.S. Navy men (and women) from body circumferences
  and height. Naval Health Research Center reports 84-11 and 84-29, 1984.
* Julier SJ, Uhlmann JK. Unscented filtering and nonlinear estimation. *Proc IEEE* 2004;92:401–422.
* Rawlings JB, Mayne DQ, Diehl M. *Model Predictive Control: Theory, Computation, and Design*, 2nd ed. Nob Hill,
  2017.
* Already used in the code: Mifflin-St Jeor (1990), ACSM resistance-training position stand (2009), Schoenfeld et
  al. weekly volume (2017), Compendium of Physical Activities.

Free-tier pages checked on 18 December 2026: Render "Deploy for Free" (render.com/docs/free), Neon free plan
FAQ (neon.com/faqs/free-plan-limits-and-quotas), Vercel fair use guidelines (vercel.com/docs/limits/fair-use-guidelines),
GitHub "Disabling and enabling a workflow" (docs.github.com).
