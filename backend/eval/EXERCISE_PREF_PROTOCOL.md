# Protocol: does learning from exercise ratings make programs people keep?

Written and committed before the simulation was run. Results go to `eval/results/exercise_pref_*.md` and `.json`,
whatever they show.

## The question

Today the trainer fills each program slot with the first exercise that the user's kit and experience allow, in a
fixed library order (`app/training/exercises.candidates`). Two things change that order: a swap (the user picks an
exercise for one slot, and it stays) and a "pain" rating (the exercise is left out). The other ratings, "good",
"disliked" and "skipped", are stored but never read. The question is whether ranking each slot's options by what
the user has kept and turned down makes programs whose exercises they keep, without the plan changing so often that
progression suffers. A new exercise starts its load progression from nothing, so changes have a cost.

## Simulated people

Seeds: development 34000–34099 (only for debugging the script: there is nothing to tune), held-out 35000–35399 (run
once). Each person draws, from their own random stream:

- goal uniform from muscle, strength, fat_loss, fitness; experience uniform from beginner, intermediate, advanced;
  days uniform from 2 to 6; kit gym (50%), dumbbells (30%) or none (20%); 75-minute sessions; split "auto".
- A hidden chance of keeping each exercise when it is planned: `logit(p) = 0.8 + N(0, 1.2²)`, drawn per person and
  exercise. It has nothing to do with the library order: the library order is the developer's choice, not a
  measure of what people like.

For 8 weeks the real `build_program` makes the week. Each planned item (a slot in a session) gets one decision:

1. **Kept** with probability `p`: the person logs it.
2. Otherwise **turned down**. Then, from separate draws:
   - with probability `s = 0.3` they **swap**: they pick, from the slot's other options (not already in that
     session), the one with the highest hidden `p`, and the swap stays from the next week, as it does in the app;
     choosing the best option is generous to swapping, so this favours today's app;
   - otherwise, with probability `r = 0.5`, they **rate it** "disliked" or "skipped";
   - otherwise they do something else and leave no rating.

Every draw is keyed by (seed, week, session, slot, exercise), so all methods face the same people, the same hidden
likes and the same decision for the same exercise in the same place (paired comparison).

## What the learner sees

Only what the app records, per exercise: kept (logged) adds 1 to `α`; a "disliked" or "skipped" rating adds 1 to
`β`. A swap is stored in the app only as the slot's current choice, with no history, so it adds nothing to `β`, and
an unrated turn-down adds nothing either. In the app the same mapping reads `exercise_feedback` and `workout_sets`:
one `α` per day an exercise was logged without a negative rating that day, one `β` per "disliked" or "skipped"
rating; "pain" keeps leaving the exercise out, as now.

## Methods

Swapped slots stay as the user chose in every method; the methods differ only in how an unswapped slot's options are
ordered.

| Name | Order of a slot's options |
|---|---|
| N, today | The fixed library order. Ratings are not read. |
| G, greedy | Posterior mean `(1 + α) / (2 + α + β)`, highest first; ties keep the library order. |
| T, Thompson sampling | A draw from Beta(1 + α, 1 + β), once per exercise per week, highest first; ties keep the library order. |

There are no settings to tune.

## Metrics (held-out)

1. **Main: share of planned items kept in weeks 5 to 8.**
2. **Guard: plan changes.** Share of slots, in weeks 5 to 8, whose exercise differs from the same slot the week
   before (a swap counts as a change too).
3. Kept share by week; both metrics by kit (gym, dumbbells, none). Bodyweight programs have one option in most
   slots, so little change is expected there.
4. Sensitivity, reported but not part of the decision: the main metric and the guard with `r = 0.2` and `r = 1.0`.

Statistics: paired bootstrap 95% intervals, people resampled, 10,000 draws, seed 0.

## Decision rule

A learner qualifies if, on the held-out seeds, against N:

1. its main metric minus N's has a 95% interval above zero, and
2. its plan-change share minus N's has a 95% interval whose upper end is at most +5 percentage points.

If only one qualifies, it ships. If both qualify: T ships only if T minus G in the main metric has a 95% interval
above zero; otherwise G ships, because G gives the same plan every time the page loads, while T would need its weekly
draws stored to avoid that. If neither qualifies, the order stays fixed, ratings keep being stored but not used, and
the result is published as it is.

## Limits stated in advance

The hidden likes, the swap rate and the rating rate are assumptions, not measurements; nobody has measured how
often Smarty users rate exercises. The simulation says whether the method helps under these assumptions, not by how
much it helps real people. Every person rates honestly and the same way every week; real liking changes with
practice and progress.
