# Evaluation protocol: food matching on contributed meals

Written 15 December 2026, before any contributed meal was collected. The git history of this file is the
record of what was decided in advance. Any later change goes under **Deviations** at the end, with a date
and a reason; nothing above that heading is edited after data arrives.

## Why

The 80-meal set in `parser_eval.jsonl` was written by the developer, who also tuned the matcher on its dev
half. It has two limits:

1. **One writer.** It measures how well Smarty reads one person's style, not other people's.
2. **Too small to compare matchers.** Its test half has 49 items. The shipped matcher gets 46 right (94%,
   95% CI 83% to 98%), and `results/power.md` shows that 49 items can only confirm a gain of 17 points or
   more. That is more than the 6 points of headroom left, so no new matcher could ever be shown to be better
   on it. The learned ranker's result there (2 items lost, 0 gained, McNemar p = 0.5) is inconclusive for
   the same reason.

## Questions

- **Q1 (descriptive).** How accurately does the shipped matcher pick foods in meals written by people other
  than the developer?
- **Q2 (comparative).** Does a candidate matcher pick the right food more often than the shipped one? The
  planned candidates are a ranker retrained on real data, and hybrid retrieval (trigram index plus
  multilingual sentence embeddings). Each is compared under the same rules.

## Data

- **Contributors** get codes C01, C02, ... in the order they agree to take part, before writing anything.
  Names are never stored. Each writes 30 to 60 meals the way they would type them into a food app, in any
  mix of Hindi and English (see `docs/CONTRIBUTING_DATA.md`).
- **Blind labelling.** Meals are labelled on the app's Label page, which never requests or shows the
  parser's answer. For each food the labeller records every catalog food a nutritionist would accept, or
  "not in the database", plus the amount and unit as written. The labeller searches the catalog to find
  foods; that search ranks by name similarity, a known small source of anchoring, which is noted here
  rather than removed.
- **Agreement.** About 10% of meals, spread across authors, are labelled a second time by a different
  person. The export reports how often the two sets of accepted foods agree. If agreement is below 90%,
  the labelling guide is revised and that is recorded as a deviation.

## Splits

- **By author, not by meal.** A writer's style is shared across their meals, so splitting meals at random
  would let dev tuning learn the test writers. The split is fixed by the code number (`eval/stats.py`,
  `author_split`): remainder 0, 1 or 3 when divided by 5 is TEST and 2 or 4 is DEV. That gives 60% TEST,
  and no author ever changes split.
- **No duplicate texts.** A TEST meal whose normalised text occurs in any DEV data (collected DEV or the
  original `parser_eval.jsonl` dev split) is dropped from TEST (`eval/export_labels.py`).
- **Minimum size.** Results are reported only with at least 2 authors in each split. Q2 is reported as
  *confirmatory* only with at least 400 TEST items (enough for a 3-point gain at a 1% loss rate,
  `results/power.md`). Below that it is reported as *exploratory*, with the same tables.

## Use of each split

- **DEV** is for everything that involves looking at results: tuning rules and thresholds, choosing models
  and features, and error analysis.
- **TEST** is run once per candidate. Before that run, the candidate's code and settings are committed, and
  the commit hash is written in the results file. Each further TEST run is reported with a count of how
  many TEST runs came before it.
- **Implicit feedback** (corrections captured while logging, `match_feedback`) is never used as a test set,
  because people mostly accept the first suggestion (position bias). It may be used for training, and it
  is analysed descriptively in `results/feedback_report.md`.

## Measures

- **Primary:** top-1 food accuracy on TEST items. An item counts as right if the chosen food is one of the
  accepted foods, or, for a food not in the database, if the matcher reports it as not found. Items are
  aligned by position within a meal, as in `run_parser_eval.py`.
- **Secondary (reported, not used for the decision):**
  - top-3 accuracy
  - missing foods reported as not found
  - known foods wrongly reported missing
  - quantity and unit read correctly
  - top-1 macro-averaged by author
  - matching latency

## Analysis

- Accuracy is reported with a 95% Wilson interval.
- **Q2** has one pre-specified comparison per candidate against the shipped matcher on the same TEST items:
  - an exact McNemar test on the items where the two matchers disagree, two-sided, α = 0.05;
  - the accuracy difference, with a 95% bootstrap interval that resamples whole meals (10,000 resamples,
    seed 0), because items in one meal are not independent.
- Secondary measures carry no significance tests.

## Ship rule (Q2)

A candidate replaces the shipped matcher only if all four hold:

1. TEST top-1 is higher, with McNemar p < 0.05;
2. on DEV, top-1, top-3 and "missing foods reported as not found" are no worse;
3. no TEST author's top-1 drops by more than 10 points, so the matcher does not trade one writer for another;
4. median `Catalog.match` latency is at most twice the shipped matcher's.

The result is reported whichever way it goes, including the TEST tables of rejected candidates.

## Deviations

None yet.
