"""Evaluate the Hinglish meal parser against hand-labelled examples, for each food scorer.

Run from backend/ after building the food table:

    python -m eval.run_parser_eval                      # both scorers, dev + test, writes results/
    python -m eval.run_parser_eval --splits dev         # dev only, prints, writes nothing

parser_eval.jsonl has a "dev" split (used while tuning matching rules and the ranker threshold)
and a "test" split that was written before tuning and is reported separately, so the headline
number is not tuned on. Labels list every food code a nutritionist would accept; an empty list
means "this food is not in the database and the parser should say so instead of guessing".

Scorers: "handtuned" (alias -> exact name -> WRatio with penalties) and "ranker" (the learned
logistic-regression ranker in app/nutrition/ranker.py). Both use the same trigram-index candidate
generation. The one the app ships is catalog.DEFAULT_SCORER.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.config import get_settings
from app.nutrition.catalog import DEFAULT_SCORER, Catalog, _load_aliases, _load_foods
from app.nutrition.parser import _tokenize, parse_meal, read_quantity

HERE = Path(__file__).resolve().parent
CASES = HERE / "parser_eval.jsonl"
RESULTS = HERE / "results"
SCORERS = ("handtuned", "ranker")


def load_cases(split: str) -> list[dict]:
    cases = [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [c for c in cases if c["split"] == split]


def make_catalog(scorer: str, **kwargs) -> Catalog:
    return Catalog(_load_foods(get_settings().foods_path), _load_aliases(), scorer=scorer, **kwargs)


def item_texts(split: str, catalog: Catalog) -> list[tuple[str, list[str]]]:
    """(food words as the parser passes them to Catalog.match, accepted codes) per labelled item.

    Items are aligned by position, as in evaluate(); cases the parser splits wrongly are skipped."""
    out = []
    for case in load_cases(split):
        parsed = parse_meal(case["text"], catalog)
        if len(parsed) != len(case["items"]):
            continue
        for got, exp in zip(parsed, case["items"], strict=True):
            out.append((" ".join(read_quantity(_tokenize(got.text))[1]), exp["codes"]))
    return out


def evaluate(split: str, catalog: Catalog) -> dict:
    cases = load_cases(split)
    stats = {
        "cases": len(cases),
        "items": 0,
        "segmentation_ok": 0,
        "food_ok": 0,
        "top3_ok": 0,
        "qty_ok": 0,
        "absent_items": 0,
        "absent_flagged": 0,
        "false_unmatched": 0,
    }
    failures = []
    for case in cases:
        parsed = parse_meal(case["text"], catalog)
        expected = case["items"]
        stats["items"] += len(expected)
        if len(parsed) == len(expected):
            stats["segmentation_ok"] += 1
        for i, exp in enumerate(expected):
            got = parsed[i] if i < len(parsed) else None
            got_code = got.food.code if got and got.food else None
            alt_codes = {got_code} | {m.food.code for m in (got.alternatives if got else [])}
            if exp["codes"]:
                food_ok = got_code in exp["codes"]
                stats["top3_ok"] += bool(alt_codes & set(exp["codes"]))
                stats["false_unmatched"] += got is not None and got_code is None
            else:
                food_ok = got is not None and got_code is None
                stats["absent_items"] += 1
                stats["absent_flagged"] += food_ok
                stats["top3_ok"] += food_ok
            qty_ok = got is not None and abs(got.quantity - exp["qty"]) < 1e-6 and got.unit == exp["unit"]
            stats["food_ok"] += food_ok
            stats["qty_ok"] += qty_ok
            if not (food_ok and qty_ok):
                failures.append(
                    {
                        "text": case["text"],
                        "item": i,
                        "expected": exp,
                        "got": None
                        if got is None
                        else {
                            "code": got_code,
                            "name": got.food.name if got.food else None,
                            "qty": got.quantity,
                            "unit": got.unit,
                            "score": got.match_score,
                        },
                    }
                )
    n = max(stats["items"], 1)
    stats["food_accuracy"] = round(stats["food_ok"] / n, 3)
    stats["top3_accuracy"] = round(stats["top3_ok"] / n, 3)
    stats["quantity_accuracy"] = round(stats["qty_ok"] / n, 3)
    stats["segmentation_accuracy"] = round(stats["segmentation_ok"] / max(stats["cases"], 1), 3)
    stats["failures"] = failures
    return stats


ROWS = [
    ("Cases (meal descriptions)", "cases"),
    ("Food items", "items"),
    ("Items split correctly", "segmentation_accuracy"),
    ("Food matched (top-1)", "food_accuracy"),
    ("Correct food in top 3", "top3_accuracy"),
    ("Quantity + unit read correctly", "quantity_accuracy"),
    ("Missing foods reported as not found", "absent"),
    ("Known foods wrongly reported missing", "false_unmatched"),
]


def _cell(r: dict, key: str) -> str:
    if key == "absent":
        return f"{r['absent_flagged']}/{r['absent_items']}"
    counts = {
        "segmentation_accuracy": ("segmentation_ok", "cases"),
        "food_accuracy": ("food_ok", "items"),
        "top3_accuracy": ("top3_ok", "items"),
        "quantity_accuracy": ("qty_ok", "items"),
    }
    if key in counts:
        num, den = counts[key]
        return f"{r[key]:.0%} ({r[num]}/{r[den]})"
    return str(r[key])


def _table(results: dict[str, dict[str, dict]]) -> str:
    cols = [(s, sp) for sp in ("dev", "test") for s in results if sp in results[s]]
    header = " | ".join(f"{sp.capitalize()}: {s}{' (shipped)' if s == DEFAULT_SCORER else ''}" for s, sp in cols)
    lines = [f"| Metric | {header} |", "|---" * (len(cols) + 1) + "|"]
    for label, key in ROWS:
        lines.append(f"| {label} | " + " | ".join(_cell(results[s][sp], key) for s, sp in cols) + " |")
    return "\n".join(lines)


def _failure_lines(failures: list[dict]) -> list[str]:
    return [
        f"- `{f['text']}` item {f['item']}: expected {f['expected']['codes'] or 'not found'} "
        f"(qty {f['expected']['qty']} {f['expected']['unit']}), got {f['got']}"
        for f in failures
    ] or ["- none"]


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--splits", default="dev,test")
    ap.add_argument("--scorers", default=",".join(SCORERS))
    args = ap.parse_args(argv)
    splits = args.splits.split(",")
    scorers = args.scorers.split(",")
    results: dict[str, dict[str, dict]] = {}
    for scorer in scorers:
        catalog = make_catalog(scorer)
        results[scorer] = {split: evaluate(split, catalog) for split in splits}
    print(_table(results))
    for scorer in scorers:
        for split in splits:
            print(f"\n{scorer} / {split} failures:")
            print("\n".join(_failure_lines(results[scorer][split]["failures"])))
    if "test" not in splits or set(scorers) != set(SCORERS):
        print("\n(partial run: results/ not written)")
        return
    RESULTS.mkdir(exist_ok=True)
    out = {"shipped_scorer": DEFAULT_SCORER, **results}
    (RESULTS / "parser_eval.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    md = [
        "# Meal parser evaluation",
        "",
        "Generated by `python -m eval.run_parser_eval`. Both scorers use the same trigram-index",
        "candidate generation (`app/nutrition/index.py`); they differ only in how candidates are ranked",
        f"and when a food is reported as not found. The app ships **{DEFAULT_SCORER}** (see",
        "`ranker_training.md`: the ranker met its own pre-registered criteria but did not beat the hand-tuned",
        "scorer on the held-out TEST meals below, so it is not shipped).",
        "",
        "These 80 meals are human-written (40 dev, 40 test); nothing here is synthetic. The ranker's",
        "not-found threshold was chosen on dev only. With 40-50 items per split, one item is 2 points,",
        "so differences of a few points between scorers are within noise.",
        "",
        _table(results),
        "",
    ]
    for scorer in scorers:
        md += [f"## Test-set failures: {scorer}", "", *_failure_lines(results[scorer]["test"]["failures"]), ""]
    (RESULTS / "parser_eval.md").write_text("\n".join(md), encoding="utf-8")


if __name__ == "__main__":
    main()
