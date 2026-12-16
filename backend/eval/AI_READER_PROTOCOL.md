# Evaluation protocol: the AI meal reader

Written 17 December 2026, before the AI reader was run on any test meal. The git history of this file is the
record of what was decided in advance. Any later change goes under **Deviations** at the end, with a date and a
reason; nothing above that heading is edited after results exist.

## What is being tested

When the parser can't find a food, the Log page offers "Ask AI". That sends the meal text, and nothing else, to
Groq (model `openai/gpt-oss-20b`), which rewrites it as a plain list of items such as `2 piece roti` or
`1 katori dal (lentil curry)`. Each rewritten item then goes through Smarty's own parser and food catalog. **The AI
never supplies a food code, grams or nutrients**: foods come from the catalog and grams from the portion rules,
exactly as for typed text. The user reviews every item before anything is logged.

So the question is not "is an LLM a better nutritionist" but: **does the rewrite help the catalog find the right
food, without inventing foods the catalog doesn't have?**

## Data

The existing 80 developer-written meals in `parser_eval.jsonl` (40 dev, 40 test; 99 food items, 7 of them foods
that aren't in the catalog). This is the only labelled set available. Its limits are known (one writer; the
parser was tuned on the dev half), so the results below are a sanity check, not proof that the reader generalises.
No meal is written or edited for this evaluation.

## Procedure

- The prompt, model, temperature (0) and the code in `app/ai/` are frozen at the commit that adds this file.
  The script records the commit and refuses to run with uncommitted changes in `app/`.
- **One run**, `python -m eval.run_ai_reader_eval`, over all 80 meals. No prompt change after seeing any output.
  If a request fails (network, rate limit), it is retried up to 3 times; a meal that still fails counts as wrong
  for every item, and failures are reported.
- Scoring uses the same rules as `run_parser_eval.py`: an item is right if the top food is one of its accepted
  codes; a missing-food item is right if the reader reports it as not found.

## Measures

1. **Top-1 accuracy, all 92 catalog items**, AI reader vs the parser alone, with a Wilson 95% CI.
2. **Rescues:** items the parser gets wrong or misses that the AI reader gets right (and the reverse).
3. **Invented matches:** of the 7 missing-food items, how many the AI reader maps to some catalog food.
4. **Latency:** p50 and p95 of the Groq request, end to end from this laptop.

## Ship rule (decided now)

The reader ships, behind its button, only if all of these hold:

1. Top-1 accuracy on the 92 catalog items is **at least 85%**. (It is only offered after the parser fails, so it
   doesn't need to beat the parser, but a reader much worse than the parser on easy meals can't be trusted on
   hard ones.)
2. Invented matches: **at most 2 of 7**.
3. Request p95 **at most 4 s**.

If it fails, the button is hidden (the code stays, switched off) and the result is reported as it is.

## What this cannot show

How the reader does on meals the parser fails on in real use: there are only 3 such items in this set. That needs
contributed meals (see `PROTOCOL.md`).

## Deviations

None yet.
