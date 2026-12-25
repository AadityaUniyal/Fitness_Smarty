# Evaluations

How each model was tested, in one page. Every test compares against simple baselines, and the plan (data split,
metric and the rule for shipping) was written down before the final run. Each row links to the full report.

**Read these with care:** all results come from simulations or from meals written by the developer. Smarty has
no real users yet, so none of this is measured on real people.

## Results at a glance

| Feature | Result | Decision |
|---|---|---|
| Meal parser | 94% right food on 49 test items; an alias-only baseline gets 76% | Ships; test set is small and one person's style ([report](../backend/eval/results/parser_eval.md)) |
| Food search index | 7.9× faster at p50, same answers on 250/250 queries | Ships ([report](../backend/eval/results/search_bench.md)) |
| Roadmap (look → phases) | 18.4% of people in their body-fat band at 16 weeks vs 9.2% for the old coach | Ships; low in absolute terms ([report](../backend/eval/results/roadmap_eval_heldout.md)) |
| Adaptive coach | Misses the goal rate by 0.205 kg/week vs 0.444 for a fixed formula | Ships; a simpler weight-only controller did better ([report](../backend/eval/results/coach_eval.md)) |
| Weight forecast | 80% range held 83% of later weigh-ins; beats both baselines | Ships ([report](../backend/eval/results/forecast_eval.md)) |
| Plateau check | Caught 30% of stalls within 3 weeks vs 26% for a fixed rule, at ~10% false alarms | Ships, narrowly ([report](../backend/eval/results/plateau_eval_heldout.md)) |
| Weighting intake by its range | No effect on body-fat error | Not used ([report](../backend/eval/results/intake_eval_heldout.md)) |
| Daily meal planner | 100% of plans meet targets (v2); close to an exact solver at a fraction of the time | Ships ([report](../backend/eval/results/planner_v2_eval.md)) |
| Mess mode | 52% of students meet targets vs 2% for a scaled plate | Ships; protein often short ([report](../backend/eval/results/mess_eval.md)) |
| Weekly planner | 54% "good weeks" vs 0%, but slightly fewer days on target | Did not ship: failed its own rule ([report](../backend/eval/results/week_eval_heldout.md)) |
| Learning from swaps | 74.4% of planned dishes kept vs 65.5% with no learning | Ships ([report](../backend/eval/results/swap_eval_heldout.md)) |
| Learning from exercise ratings | 76.0% of planned exercises kept vs 74.8% | Ships; small gain ([report](../backend/eval/results/exercise_pref_heldout.md)) |
| Next-load rule | A Kalman tracker won 4 of 5 scenarios but failed one | Simpler rule ships ([report](../backend/eval/results/strength_eval.md)) |
| Performance forecast | About 20% lower error than the old tracker, with honest ranges | Forecast ships; fatigue readout failed ([report](../backend/eval/results/performance_eval.md)) |
| Sakhi food suggestions | Greedy within 0.7 points of an exact solver | Simpler greedy ships ([report](../backend/eval/results/suggestion_eval.md)) |
| Sakhi period prediction | Lower error than every baseline; 80% ranges held 80–87% | Ships ([report](../frontend/eval/results/cycle_eval.md)) |
| API load (live, free tier) | p50 124 ms with 1 user, about 11–14 requests/s at most | Fine for a pilot ([report](../backend/eval/results/load_live-2026-12-19.md)) |

## How the tests are run

- **Fresh data for the final run.** Settings are tuned on development seeds or meals, then the held-out set is
  run once.
- **Baselines next to every number**, including simple ones that sometimes win.
- **Paired statistics:** bootstrap confidence intervals and McNemar tests on the same simulated people.
- **Rules first:** each protocol in [`backend/eval/`](../backend/eval/) states the ship rule before the run, and
  records any change made afterwards.

Each run is reproducible from a seed, for example:

```bash
cd backend
python -m eval.run_coach_eval
python -m eval.run_planner_v2_eval --set fresh
```

## Biggest gaps

1. No real users or meals from other people yet, so every number is from a simulator or the developer.
2. The food table is thin on high-protein vegetarian dishes.
3. The Ask AI and photo features have not been evaluated.
