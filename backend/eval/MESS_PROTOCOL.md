# Mess mode: evaluation protocol

Written 17 December 2026, before mess mode was built and before any result. Smarty's first target user is a
hostel or college student who eats in a mess. They can't choose dishes, only which of the served dishes to take
and how much. Mess mode plans the day from what the mess served and, when that can't reach the protein target,
suggests a few add-ons the student can keep in their room or buy nearby.

## What mess mode does

- The student ticks the dishes served at breakfast, lunch and dinner (any food in the food table). Each gets a
  household portion: the planner's portion if the dish is on its everyday list, otherwise a katori (150 g) for
  curries, dals and sides, a plate (200 g) for one-pot dishes, and the food table's serving for breads and
  everything else. Dishes with a data-quality flag are left out, and the plan says which.
- Served dishes count as familiar (no penalty), since the student has no other choice. The repeat-from-
  yesterday penalty is off, since the mess decides repeats.
- Add-ons: curd, milk, banana, peanuts, moong sprouts, hung curd (nonfat), and boiled eggs for non-vegetarians.
  They carry the usual penalty for a food the person hasn't logged (2 points each), so the planner uses one only
  when it improves the day by more than that. The snack is planned from add-ons only.
- Same objective, meal rules and planner as the everyday planner (app/planner/optimise.py), including at most
  three foods per meal and exactly one staple or one-pot dish at breakfast, lunch and dinner. So a plan never
  has both roti and rice at one meal, though many students eat both. This is a known simplification.

## Simulated students

Calorie target 1,400–3,200 kcal, weight 45–110 kg, sex 50/50, height as in planner version 2, 60% vegetarian;
targets from the coach's version 2 rules (protein from the BMI-25 reference weight). These ranges are the
planner's, not measured for students.

Each person gets one day's mess menu, drawn from dishes common in North Indian hostel messes. This is an
assumption, not a survey of real menus.
- Breakfast: one of poha, upma, plain paratha, aloo paratha, bread, idli (with sambar); plus chai, and with
  probability 0.5 each milk, curd and banana. Non-vegetarians get boiled eggs or egg bhurji with probability 0.4.
- Lunch and dinner: roti; rice (probability 0.8, else jeera rice); one dal or legume curry (moong, mixed,
  masoor, rajma, chole, kala chana, sambar); one vegetable (aloo gobi, bhindi, aloo sabzi, matar); a paneer dish
  with probability 0.2; curd or raita with probability 0.5; salad with probability 0.3. Non-vegetarians get
  chicken or egg curry at dinner with probability 0.3.

Development: seeds 0–199. Fresh: seeds 30,000–30,999, run once.

## Methods compared

- **Scaled thali** (baseline): every dish served at breakfast, lunch and dinner at one portion, all scaled by one
  factor (clipped to 0.5–2) so the day's calories match the target; no snack. This is "eat a normal plate of
  everything, just more or less of it".
- **Menu only**: the planner with served dishes at breakfast, lunch and dinner, and add-ons at the snack only.
- **Menu + add-ons** (what ships): add-ons also allowed at breakfast, lunch and dinner where the meal rules allow.

Success as in the planner protocol: kcal within 5%, protein at least 90%, fat at most 115% of target.
Reported: success overall and by diet; protein as a share of target; add-ons per day; planner time.

## Ship rule (fresh split)

1. Menu + add-ons beats the scaled thali by at least 10 points, with the lower end of the 95% paired bootstrap
   CI above 0. If not, mess mode does not ship.
2. Menu + add-ons beats menu only with the lower end of the 95% CI above 0. If not, add-ons are allowed at the
   snack only.
3. The planner's p95 time for menu + add-ons is at most 500 ms.

Whatever the result, it is reported as measured, including if mess mode fails.

## Deviation 1 (17 December 2026, after the first fresh run)

**What happened.** The first fresh run (seeds 30,000–30,999, commit `5f3cad0`) passed every rule: menu + add-ons
96.6%, scaled thali 1.5%, add-ons at the snack only 75.0%. Its report is kept as
[results/mess_eval_run1.md](results/mess_eval_run1.md). But a plan made in the app for a 173 g protein target
put curd at three meals (825 g) and hung curd at two (600 g), about 1.4 kg in a day. The success measure only
checks calories, protein and fat, so it counted plans no student would eat. Add-ons could repeat across meals
and go up to two portions each.

**Change.** Each add-on is offered at one meal only, with a cap, so none can appear twice in a day: milk at
breakfast (up to 1½ glasses), boiled eggs at breakfast (up to 3 eggs, non-vegetarians), curd at lunch (one
katori), and banana (up to 2), peanuts, moong sprouts and hung curd (one katori each) at the snack. The snack
still takes at most two foods. "Add-ons at the snack only" keeps only the snack ones.

**Re-run.** Development seeds 0–199 again, then new fresh seeds 31,000–31,999, run once, with the same three
ship rules. Both fresh results are reported. The first run's numbers are not the result for the shipped rule.
