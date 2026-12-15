# Collecting real meals for the test set

How to build the held-out test set described in [backend/eval/PROTOCOL.md](../backend/eval/PROTOCOL.md),
from recruiting contributors to the final numbers. Read the protocol first: it fixes the rules before any
data exists, and that is what makes the results believable.

## 1. Recruit and assign codes

- Ask 5 or more people. More people beats more meals per person: each new writer adds new phrasing.
  `backend/eval/results/power.md` shows how many items a conclusive comparison needs.
- Give each person a code **in the order they agree**: C01, C02, C03, ... Keep the list of who has which
  code private and offline; only codes go into the app. The number decides dev or test (C01, C03, C05,
  C06 ... are test), so codes must not be reassigned or chosen by hand.

## 2. Ask for consent

Send each contributor this, and keep their reply:

> I'm building Smarty, a student project that reads meal descriptions like "2 roti aur dal". I'd like you
> to write 30 to 60 meals the way you'd type them into a food app. They'll be stored under a code
> (not your name), used to test how well the app reads meals, and may be published in the project's
> public GitHub repository as part of the test set. Don't include anything personal. You can ask me to
> delete your meals at any time before they are published. Do you agree?

Only publish `backend/eval/data/` (it is git-ignored by default) if **every** contributor in it agreed to
publication.

## 3. What contributors write

Give them these instructions, and no examples beyond the two below: examples would teach them Smarty's
expected style.

- Write one meal per line, the way you'd type it on your phone after eating. Typos are fine.
- Use whatever mix of Hindi, English or your own language's words you normally would.
- Real meals you ate or often eat: breakfast, lunch, dinner, snacks, drinks.
- Include amounts when you would naturally ("2 roti", "ek katori dal"), and leave them out when you
  wouldn't ("chai").
- Two different examples of the format, not the content: `poha and chai`, `half plate biryani, raita`.

Collect their lines in a shared document or a plain text file, one file per contributor.

## 4. Label, blind

1. Sign in with a real account (demo accounts can't label) and open **Me → Label contributed meals**
   (`/label`).
2. Under **Add meals**, enter the contributor code and paste their lines exactly as written.
3. For each meal, add one row per food in the order written:
   - **Pick the food** by searching. If several catalog foods are equally right (two kinds of dal for
     "dal"), add each with "Also acceptable".
   - If the food is not in the catalog, tick **Not in the food database**.
   - **Amount and unit** as written: "2 roti" is amount 2 with no unit, "1 katori dal" is amount 1 with
     unit katori, and "dal" alone is amount 1 with no unit.
   - **Not a meal, skip** for lines that aren't food.
4. Don't type the meal into the Log page while labelling: that shows Smarty's answer and defeats the blind
   labelling.
5. **Agreement check.** Have a second person label about 1 in 10 meals in their own account, spread across
   contributors. The export reports how often the two agree.

## 5. Export and evaluate

From `backend/`:

```bash
python -m eval.export_labels                                  # -> eval/data/collected.jsonl + summary
python -m eval.run_parser_eval --data eval/data/collected.jsonl --splits dev   # look at DEV freely
python -m eval.run_parser_eval --data eval/data/collected.jsonl               # TEST: once per candidate
python -m eval.export_feedback                                # corrections made while logging
python -m eval.power                                          # how many items you need
```

Every TEST run is logged in `eval/results/collected_test_runs.jsonl` with the commit it evaluated. Commit
your code before a TEST run, so the commit is recorded cleanly. Don't change a matcher after seeing its TEST
result and re-run: that turns TEST into DEV. If you do it anyway, record it under Deviations in the
protocol.

## 6. Delete on request

If a contributor withdraws, delete their meals from the Label page (each finished meal has a delete
button), re-run the export, and say in the results how many were removed.
