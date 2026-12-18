# Pilot study protocol: Smarty v3 with real users

Draft 2, 18 December 2026. It replaces the mess-mode draft of 17 December and follows `docs/ROADMAP_DESIGN.md`
7.5. **Not started.** There is no ethics approval yet, no participant and no result. Every Smarty number so far
comes from simulations or the developer's own meals; this would be the first test with real people.

**This is a pilot, not proof.** It has 10 to 20 people, no control group and 4 weeks of use. It can show whether
people stay inside the roadmap the app gives them, whether they keep logging, and where the app breaks. It cannot
show that Smarty changes anyone's weight, body composition, strength or health, and the write-up must not claim
that. With 20 people, an observed 70% has a 95% confidence interval of about 46% to 88%; with 10 people, about 35%
to 93%.

**Pre-registration.** This file is committed before anyone is recruited. The version on `main` on the day the first
participant gives consent is the frozen protocol; its commit hash goes in section 11. Any later change is listed
under Deviations with the date and the reason, and none may be made after looking at the primary outcomes.

---

## 1. Ethics approval comes first

* The owner must get approval from the university's ethics or review process **before recruiting or enrolling
  anyone**. That includes putting up a notice.
* This document does not know the name of that body, its forms or its process. The owner must confirm them with
  the project supervisor or the department, and follow what they say. If they decide no formal review is needed,
  get that in writing and record it the same way.
* Things to ask the reviewers: whether a faculty supervisor must be named; the format they want for the
  information sheet and consent form; how long data must be kept or must not be kept; whether recruiting fellow
  students is allowed; whether they must be told about safety events.
* If the reviewers ask for changes, this protocol changes first (with a Deviations entry if it is already frozen),
  and only then does recruiting start.

**Approval record** (empty until approval exists):

| Field | Value |
|---|---|
| Reviewing body | *to be confirmed* |
| Reference number | — |
| Date approved | — |
| Conditions | — |

---

## 2. Questions

**Primary**, each with a bar fixed now:

1. **On the roadmap:** what share of participants are within their roadmap band at week 4? Bar: **70%**.
2. **Still logging:** what share log food on at least 4 days in week 4? Bar: **60%**.

These bars are the developer's choices for a first product test (`ROADMAP_DESIGN.md` 7.5), not published standards.

**Secondary:**

3. Where do people drop off? (setup, first log, week-1 return, week-4 return)
4. How closely do people follow the meal plans they make? (plan adherence)
5. How does logging change from week 1 to week 4?
6. Is the app easy to use? (System Usability Scale)
7. What is confusing, wrong or missing? (survey and optional interview)
8. For people who eat in a hostel mess: did they buy or eat the suggested add-ons? (kept from draft 1)
9. Did anything unsafe happen? (section 8)

---

## 3. Design and timeline

One group, no control, 4 weeks of use. The roadmap design allows 3 to 4 weeks, but both bars are measured in week
4, so the study runs the full 4 weeks.

| When | What happens |
|---|---|
| Setup window (up to 7 days after consent) | Account, onboarding, pick a look and a timeline. Optional waist and neck. Baseline survey. |
| Study day 1 | The first Monday after the participant finishes setup. Roadmap weeks start on Mondays, so study weeks line up with them. |
| Study weeks 1 to 4 (days 1 to 28) | Use the app as they like. Asked to log food on most days and weigh in at least once a week. Skipping is fine; it is part of what is measured. |
| Days 29 to 35 | End survey (System Usability Scale and short questions) and an optional 15-minute interview. |
| Day 36 or later | Data export for analysis. The week of delay lets offline queues reach the server. |

If someone has not finished setup 7 days after consent, their study day 1 is the first Monday after that, for
counting only. They stay in every denominator, and their data from then on is used like anyone else's.

Recruit in one or two waves, so that most people's study weeks overlap and the weekly safety check stays simple.

---

## 4. Recruitment and eligibility

* **Who:** 10 to 20 adults (18+) who want an app to plan their training and diet. Students who eat in a hostel
  mess are welcome but not required.
* **How:** an open notice (poster, a post in a group). No personal asks by the developer, because classmates may
  find it hard to say no to a friend. Nobody's grades, marks or standing depend on taking part, and there is no
  payment.
* **Numbers:** enrolment stops at 20. If fewer than 10 enrol within 3 weeks of the notice, the pilot still runs,
  and the report says how many took part.
* **Must have:** their own phone or computer with a current browser; access to a working scale at least once a
  week, ideally the same one each time; willing to log food on most days for 4 weeks.
* **Cannot take part** (the notice says so, a yes/no checklist asks before consent, and the consent form repeats
  it):
  * under 18;
  * pregnant or breastfeeding;
  * a current or past eating disorder;
  * a medical condition where a doctor or dietitian sets or supervises their diet, for example diabetes treated
    with medicine or kidney disease;
  * *proposed, to confirm with the reviewers:* underweight at the start (BMI below 18.5).
* The checklist keeps only the outcome (eligible or not), never the answers.

---

## 5. Consent and withdrawal

* People get the information sheet and consent form (section 12) and at least 24 hours to decide.
* Consent is written, on paper or a form the reviewers accept. The signed forms are kept apart from the study
  data.
* **Withdrawal:** anyone can stop at any time, without a reason and without any effect on them. "Delete account"
  in the app removes their data at once. They can also ask for their survey answers and interview notes to be
  deleted.
* After a withdrawal the team keeps only the fact that one participant stopped, as a count in the participant flow.
  Nothing about the person is kept. The consent form says this.
* If someone becomes ineligible during the study (for example, becomes pregnant), they stop taking part. They may
  keep their account for their own use, outside the study.

---

## 6. Data handling

* **What is collected:** what the app stores for any user (meals, weights, profile, goal and roadmap decisions,
  plans, workouts, settings), the product events in section 7 (dates only), survey answers, and interview notes
  for those who take part.
* **What the team sees:** the owner, and the supervisor if the reviewers require one, can see the study accounts'
  data in the database. They cannot see Sakhi cycle data, which is encrypted on the participant's device with a
  passphrase the server never receives, or passwords, which are stored only as hashes.
* **During the study,** the owner looks only at the weekly safety summary in section 8. The primary outcomes are
  not computed until the export after day 35.
* **Where data lives:** Neon (database, Singapore), Render (API server, Singapore) and Vercel (website), as the
  app's Privacy page says. The optional "Ask AI" and photo features send the meal text or photo to Groq (USA) or
  Google Gemini, only when the participant presses those buttons; the information sheet says so, and nobody has to
  use them.
* **Sign-in on the device:** the sign-in token is kept in the browser's local storage (`docs/TOKEN_STORAGE.md`).
  Participants are asked to use their own device and to sign out on any shared one.
* **In-app export and delete:** Me → Your data → Download my data gives a participant everything as a JSON file.
  Delete account removes the account and everything linked to it at once; the database host keeps a rolling restore
  history of about 6 hours, so a copy can remain that long.
* **Analysis copy:** an export of the study accounts only, made by the owner, with emails removed and each person
  given a code (P01, P02, ...). The key linking codes to emails is kept in a separate file and deleted when the
  study ends. The copy stays on the owner's own machine, on an encrypted disk if possible.
* **No sharing:** data is never shared with, sold to or shown to anyone outside the study team. Reports show only
  group numbers. Quotes are used only with permission and without names.
* **Deletion:** all study data, and the study accounts unless a participant wants to keep theirs, is deleted
  within three months of the study ending, or on the schedule the reviewers set, if that differs.

---

## 7. What is measured

All definitions are fixed now. "Enrolled" means: gave consent and was found eligible. **Every enrolled person is in
every primary denominator**, including people who never finish setup, stop early or withdraw.

| Measure | Exact definition | Source |
|---|---|---|
| **Within roadmap band at week 4** (primary 1) | See 7.1. | app |
| **Logging day** | A day (the participant's date, `eaten_on`) with at least one food entry that the server saved no later than 48 hours after that day ended, in Indian time. The 48 hours allow for offline queues. | app |
| **Still logging in week 4** (primary 2) | At least 4 logging days among study days 22 to 28. | app |
| Logging days per week | Logging days in each study week, 0 to 7. | app |
| Plan adherence | For each day with a saved meal plan: the share of planned calories whose food was logged that day, each food counted up to its planned amount (the app's own `day_adherence`, 0 to 1). Per participant: the mean over their planned days in days 1 to 28. | app |
| Plan use | Days per week with a saved meal plan. | app |
| Weigh-in days | Days per week with a weight entry. | app |
| Look changes | Number of times the participant changed their look or timeline during days 1 to 28. | app |
| Product events | `setup_finished`, `first_log`, `week1_return`, `week4_return`: one date per person each, recorded by the app's product events (Phase 5). The owner copies their exact definitions from the code into section 11 before enrolment, and they are not changed during the study. | app |
| Usability | System Usability Scale, 0 to 100. | end survey |
| Add-ons (mess eaters only) | "Did you buy or eat the suggested add-ons?" never / sometimes / mostly. | end survey |
| Problems | What was confusing, wrong or missing. | survey, interview notes |
| Safety events | Section 8. | app, participant reports |

### 7.1 Within the roadmap band at week 4

* **Reference roadmap:** the roadmap decision the app stored for the week starting on study day 1 (`plan_decisions`,
  `week_start` = study day 1). The owner saves a copy of it during week 1, because changing the look later replaces
  stored decisions. If none was stored for that week, the earliest decision during the study is used, with its week
  numbers shifted to match. The reference does not change if the participant later changes their look; look
  changes are reported.
* **Band:** the roadmap's path gives an 80% weight range for each week (`weight_lo` to `weight_hi`; week 0 is study
  day 1). Week-4 weigh-ins (days 22 to 28) sit about 3.5 weeks after day 1, so the band is the average of the week-3
  and week-4 ranges: low = (`weight_lo`₃ + `weight_lo`₄) / 2, high = (`weight_hi`₃ + `weight_hi`₄) / 2.
* **Observed weight:** the mean of all weigh-ins on days 22 to 28.
* **Within band:** a reference roadmap exists, there is at least one weigh-in on days 22 to 28, and the observed
  weight is between low and high, inclusive. Anyone else counts as not within band.
* The app's chart shows body fat, but body fat is not measured directly. Weight is, so weight is the primary
  measure. For people who enter waist and neck at setup and in week 4, the same check on the body-fat range is
  reported as a secondary result.
* **How to read it:** the band is the model's own 80% range. Missing it can mean the person did not follow the plan,
  or that the model's range is wrong. This pilot cannot tell those apart, and the report must say so.

---

## 8. Safety and stopping rules

**Weekly safety check** (each Monday during the study, by the owner), for each participant:

1. Any week where the stored target was below the app's calorie floor or above its rate caps, or a fat-loss phase
   ran while a pregnancy or breastfeeding setting was on. This should be impossible; the app enforces it and tests
   it.
2. Weight falling faster than 1% of body weight a week, on the trend, for two weeks in a row.
3. Logged intake below the app's calorie floor on 4 or more logged days in a week.

For 2 or 3, the owner sends a short, neutral, pre-written message. It suggests pausing, says the participant may
stop at any time, and points to a doctor or the university's health or counselling service (its name to be
confirmed). The team gives no diet or medical advice.

**Reported events:** if a participant reports feeling faint or unwell, an injury, or worrying thoughts about food or
their body, they are advised to stop and to seek help as above. Every such report is recorded as a safety event.

**The whole study pauses** (no new enrolment, and participants are asked to stop following plans) if:

* a serious harm happens that could plausibly be linked to using Smarty;
* check 1 finds a real breach of a safety rule by the app;
* a data breach affects study accounts, including a leaked sign-in token or database credential;
* the reviewing body asks.

It resumes only after the cause is fixed, the fix is recorded under Deviations, and the reviewers are told if they
require it.

**No other early stopping.** The study does not stop early because results look good or bad, and the primary
outcomes are not computed before the export after day 35.

---

## 9. Pre-registered analysis

* **Primary:** for each primary outcome, the count, the denominator (all enrolled), the share, and a 95%
  Clopper–Pearson (exact binomial) confidence interval. A bar is **met** if the observed share is at or above it.
  The report also says whether the interval's lower end clears the bar; with this sample size it almost certainly
  will not, which is why this is a pilot.
* **Dropouts:** everyone enrolled counts. Missing data means "not met". No imputation.
* **Sensitivity (reported, never used to judge a bar):** the same shares among people who reached study week 4 with
  the needed data (complete cases), with that denominator stated; logging days with no 48-hour limit.
* **Secondary:**
  * Funnel: for each product event, how many enrolled people reached it, and when, as a count and a share of all
    enrolled.
  * Plan adherence: median and interquartile range of the per-participant means, among people with at least one
    planned day. How many had none is reported next to it.
  * Logging days, plan use and weigh-in days: median and interquartile range for each study week.
  * Body-fat band check, System Usability Scale and add-ons: median and interquartile range, or counts, each with its
    own denominator.
  * Interview notes: grouped into themes by hand.
* **The analysis script** is written and run on demo accounts before the real export exists, and committed with the
  results.
* With 10 to 20 people every interval is wide. No significance tests are run against a control, because there is
  none.

---

## 10. What gets reported

A results file, `backend/eval/results/pilot_study.md`, committed as soon as the analysis is done, whatever it shows:

* the participant flow: notice responses, screened, eligible, consented, finished setup, active in week 1, active in
  week 4, withdrew, lost;
* both primary outcomes with counts, denominators, intervals and met or not met;
* every secondary outcome listed above, with its denominator;
* every safety event, or a plain statement that there were none;
* every deviation from this protocol;
* the limits: small and self-selected sample, no control group, 4 weeks, self-reported food, scale noise, and the
  band outcome mixing adherence with model accuracy.

Results that miss a bar are reported as prominently as results that meet one. Missing a bar is a finding: it says
what to fix first. Nothing is left out because it looks bad, and no result is described as proof that Smarty works.

---

## 11. Frozen details (filled in before the first consent)

| Item | Value |
|---|---|
| Protocol commit hash on `main` | — |
| Product event definitions, copied from the code | — |
| App version (`/health` commit) at study start | — |
| Weekly re-plan job on (`JOB_TOKEN` set) | — |
| Name of the university health or counselling service | — |

## Deviations

None yet.

---

## 12. Consent form (template)

To be adapted to the format the reviewers require.

> **Smarty pilot study**
>
> You're invited to try Smarty, a student project app that plans your training and meals around a goal you pick,
> for four weeks. Taking part is voluntary and has no effect on your grades or anything else. There is no payment.
>
> **What you'd do:** set up the app, then use it on most days to log your food, and weigh yourself at least once a
> week. At the end, answer a short survey (about 10 minutes) and, if you want, a 15-minute interview.
>
> **What is collected:** what the app stores for any user (your meals, weight, profile, goal and plans), the dates
> of a few app milestones (such as finishing setup and your first log), your survey answers, and interview notes if
> you take part. Your email is removed before analysis and replaced by a code. Cycle data in Sakhi stays encrypted
> on your device; the team cannot read it.
>
> **Who sees it:** only the student running the study [and their supervisor, if required]. Each week the student
> checks a short safety summary of study accounts (for example, very fast weight loss) and may send you a short
> message if something looks worrying. Results are reported only as group numbers, without names. Nothing is
> shared with anyone else.
>
> **Where it is stored:** on the app's hosting services (Neon and Render in Singapore, Vercel for the website). If
> you use "Ask AI" or the photo feature, your meal text or photo is sent to Groq or Google Gemini; you don't have to
> use them.
>
> **Please don't take part** if you are under 18, pregnant or breastfeeding, have or had an eating disorder, or
> have a condition where a doctor or dietitian sets your diet. The app gives general targets, not medical advice.
> If you feel unwell, stop and see a doctor.
>
> **Stopping:** you can stop any time without saying why. Deleting your account in the app removes your data at
> once (the host keeps a backup for about 6 hours). You can also ask the student to delete your survey answers and
> interview notes. If you stop, the study keeps only the fact that one person stopped, nothing about you. Everything
> else is deleted within three months of the study ending.
>
> **This is a small pilot.** Its results will not prove that the app works, and will be reported that way,
> including anything that goes badly.
>
> **Questions or concerns:** [student's university email]; [supervisor or ethics contact, as required].
>
> I have read this, I am 18 or older, none of the "please don't take part" points apply to me, and I agree to take
> part: ____________  Date: ________
