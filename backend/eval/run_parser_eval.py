"""Evaluate the Hinglish meal parser against hand-labelled examples, for each food scorer.

Run from backend/ after building the food table:

    python -m eval.run_parser_eval                      # both scorers, dev + test, writes results/
    python -m eval.run_parser_eval --splits dev         # dev only, prints, writes nothing

parser_eval.jsonl has a "dev" split (used while tuning matching rules and the ranker threshold)
and a "test" split that is reported separately. Both were written by the developer, and the test meals,
aliases and parser were first committed together, so the test split is not a clean held-out set; the
alias-only baseline in the report shows how much of the score the hand-written aliases explain.
Labels list every food code a nutritionist would accept; an empty list means "this food is not in the
database and the parser should say so instead of guessing".

Scorers: "handtuned" (alias -> exact name -> WRatio with penalties) and "ranker" (the learned
logistic-regression ranker in app/nutrition/ranker.py). Both use the same trigram-index candidate
generation. The one the app ships is catalog.DEFAULT_SCORER.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from app.config import get_settings
from app.nutrition.catalog import DEFAULT_SCORER, Catalog, _load_aliases, _load_foods, normalize
from app.nutrition.parser import _tokenize, parse_meal, read_quantity
from eval.stats import cluster_bootstrap_diff, discordant, mcnemar_exact, wilson

HERE = Path(__file__).resolve().parent
CASES = HERE / "parser_eval.jsonl"
RESULTS = HERE / "results"
SCORERS = ("handtuned", "ranker")


def load_cases(split: str, path: Path = CASES) -> list[dict]:
    cases = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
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


def evaluate(split: str, catalog: Catalog, path: Path = CASES) -> dict:
    cases = load_cases(split, path)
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
    outcomes = []  # (case index, top-1 food right) per item, in order, for paired comparisons
    for ci, case in enumerate(cases):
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
            outcomes.append((ci, bool(food_ok), case.get("author")))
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
    stats["outcomes"] = outcomes
    return stats


def alias_baseline(split: str, catalog: Catalog, path: Path = CASES) -> dict:
    """What the hand-written alias table alone scores, with the same meal splitting and quantity reading.

    Each item's food words are looked up in aliases.csv and nothing else: no fuzzy matching, no food names.
    A miss counts as "not found". The gap between this and the full matcher is what the matcher adds;
    everything this baseline gets right is credited to the aliases (written by the same person as the test).
    """
    items = alias_ok = alias_hits = 0
    for case in load_cases(split, path):
        parsed = parse_meal(case["text"], catalog)
        for i, exp in enumerate(case["items"]):
            items += 1
            if i >= len(parsed):
                continue
            code = catalog._alias_for(normalize(" ".join(read_quantity(_tokenize(parsed[i].text))[1])))
            alias_hits += code is not None
            alias_ok += (code in exp["codes"]) if exp["codes"] else code is None
    return {"items": items, "alias_hits": alias_hits, "alias_only_ok": alias_ok}


def paired(a: dict, b: dict) -> dict:
    """Compare two matchers' top-1 results on the same items: McNemar exact test and a meal-level
    cluster bootstrap CI for the accuracy difference (b minus a)."""
    oa = [ok for _, ok, _ in a["outcomes"]]
    ob = [ok for _, ok, _ in b["outcomes"]]
    gained_b, gained_a = discordant(ob, oa)
    clusters: dict[int, tuple[list[bool], list[bool]]] = {}
    for (ci, x, _), (_, y, _) in zip(a["outcomes"], b["outcomes"], strict=True):
        clusters.setdefault(ci, ([], []))
        clusters[ci][0].append(x)
        clusters[ci][1].append(y)
    diff, lo, hi = cluster_bootstrap_diff(list(clusters.values()), reps=10_000, seed=0)
    return {
        "items": len(oa),
        "only_b_right": gained_b,
        "only_a_right": gained_a,
        "mcnemar_p": mcnemar_exact(gained_a, gained_b),
        "diff": diff,
        "diff_ci95": [lo, hi],
    }


ROWS = [
    ("Cases (meal descriptions)", "cases"),
    ("Food items", "items"),
    ("Items split correctly", "segmentation_accuracy"),
    ("Food matched (top-1)", "food_accuracy"),
    ("Top-1, 95% CI (Wilson)", "food_ci"),
    ("Correct food in top 3", "top3_accuracy"),
    ("Quantity + unit read correctly", "quantity_accuracy"),
    ("Missing foods reported as not found", "absent"),
    ("Known foods wrongly reported missing", "false_unmatched"),
]


def _cell(r: dict, key: str) -> str:
    if key == "absent":
        return f"{r['absent_flagged']}/{r['absent_items']}"
    if key == "food_ci":
        lo, hi = wilson(r["food_ok"], r["items"])
        return f"{lo:.0%} to {hi:.0%}"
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


def _paired_lines(results: dict[str, dict[str, dict]], split: str) -> list[str]:
    p = paired(results["handtuned"][split], results["ranker"][split])
    lo, hi = p["diff_ci95"]
    return [
        f"## Paired comparison on {split.upper()}: ranker vs hand-tuned",
        "",
        f"Same {p['items']} items scored by both. Only the ranker right: {p['only_b_right']}; only the",
        f"hand-tuned scorer right: {p['only_a_right']}. McNemar exact p = {p['mcnemar_p']:.3g}. Top-1 difference",
        f"(ranker minus hand-tuned) {p['diff']:+.1%}, 95% CI {lo:+.1%} to {hi:+.1%} (bootstrap over meals,",
        "10,000 resamples). See power.md for how many items a conclusive comparison would need.",
        "",
    ]


def _per_author_lines(results: dict[str, dict[str, dict]], split: str) -> list[str]:
    """Macro-average by author, so one prolific contributor can't dominate the headline number."""
    lines = [f"## {split.upper()} top-1 by author", "", "| Author | Items | " + " | ".join(results) + " |"]
    lines.append("|---" * (len(results) + 2) + "|")
    authors = sorted({a for _, _, a in next(iter(results.values()))[split]["outcomes"]})
    macro = {s: [] for s in results}
    for author in authors:
        cells = []
        for s in results:
            oks = [ok for _, ok, a in results[s][split]["outcomes"] if a == author]
            macro[s].append(sum(oks) / len(oks))
            cells.append(f"{sum(oks)}/{len(oks)}")
        lines.append(f"| {author} | {len(oks)} | " + " | ".join(cells) + " |")
    lines.append("| Macro average | | " + " | ".join(f"{sum(v) / len(v):.1%}" for v in macro.values()) + " |")
    return [*lines, ""]


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--splits", default="dev,test")
    ap.add_argument("--scorers", default=",".join(SCORERS))
    ap.add_argument("--data", type=Path, help="evaluate a collected set (eval/data/collected.jsonl) instead")
    args = ap.parse_args(argv)
    splits = args.splits.split(",")
    scorers = args.scorers.split(",")
    path = args.data or CASES
    results: dict[str, dict[str, dict]] = {}
    for scorer in scorers:
        catalog = make_catalog(scorer)
        results[scorer] = {split: evaluate(split, catalog, path) for split in splits}
    if args.data:
        _write_collected(results, splits, args.data)
        return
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
    md += _baseline_lines(make_catalog(DEFAULT_SCORER), splits)
    for scorer in scorers:
        md += [f"## Test-set failures: {scorer}", "", *_failure_lines(results[scorer]["test"]["failures"]), ""]
    md += _paired_lines(results, "test")
    (RESULTS / "parser_eval.md").write_text("\n".join(md), encoding="utf-8")


def _baseline_lines(catalog: Catalog, splits: list[str]) -> list[str]:
    lines = [
        "## Baseline: the alias table alone",
        "",
        "Same splitting and quantity reading; each food is looked up in `aliases.csv` only (no fuzzy matching),",
        "and a miss counts as not found. The aliases, the parser and these test meals were written by one person",
        "and first committed together, so everything this baseline gets right is credited to hand-written",
        "aliases rather than to the matcher.",
        "",
        "| Split | Items | Exact alias hits | Alias-only top-1 correct |",
        "|---|---|---|---|",
    ]
    for split in splits:
        b = alias_baseline(split, catalog)
        lo, hi = wilson(b["alias_only_ok"], b["items"])
        lines.append(
            f"| {split} | {b['items']} | {b['alias_hits']} | {b['alias_only_ok']}/{b['items']} "
            f"({b['alias_only_ok'] / b['items']:.0%}, 95% CI {lo:.0%}-{hi:.0%}) |"
        )
    return [*lines, ""]


def _shown(path: Path) -> str:
    """A path as it should appear in a committed report: relative to backend/, never a local home folder."""
    try:
        return path.resolve().relative_to(HERE.parent).as_posix()
    except ValueError:
        return path.name


def _code_version() -> str:
    """The commit the evaluated code comes from, marked dirty if there are uncommitted changes."""
    try:
        head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True)
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "app", "eval"], capture_output=True, text=True)
        return head.stdout.strip() + (" (uncommitted changes)" if dirty.stdout.strip() else "")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


TEST_RUN_LOG = RESULTS / "collected_test_runs.jsonl"


def _log_test_run(scorers: list[str], items: int, version: str) -> int:
    """Append this TEST run to the log and return how many TEST runs came before it (eval/PROTOCOL.md)."""
    previous = TEST_RUN_LOG.read_text(encoding="utf-8").splitlines() if TEST_RUN_LOG.exists() else []
    record = {
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
        "code": version,
        "scorers": scorers,
        "items": items,
    }
    RESULTS.mkdir(exist_ok=True)
    with TEST_RUN_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")
    return len([line for line in previous if line.strip()])


def _write_collected(results: dict[str, dict[str, dict]], splits: list[str], path: Path) -> None:
    """Report for the set contributed by other people (eval/PROTOCOL.md). Written to results/collected_eval.md."""
    version = _code_version()
    runs_before = None
    if "test" in splits:
        items = next(iter(results.values()))["test"]["items"]
        runs_before = _log_test_run(list(results), items, version)
    md = [
        "# Meal parser evaluation: contributed meals",
        "",
        f"Generated by `python -m eval.run_parser_eval --data {_shown(path)}`. Meals written by contributors",
        "and labelled blind (the labeller never saw the parser's answer); dev and test are split by author,",
        "following eval/PROTOCOL.md.",
        "",
        f"Code evaluated: commit {version}."
        + (
            ""
            if runs_before is None
            else f" Earlier TEST runs on this set: {runs_before} (results/collected_test_runs.jsonl)."
        ),
        "",
        _table(results),
        "",
    ]
    for split in splits:
        if set(SCORERS) <= set(results):
            md += _paired_lines(results, split)
        md += _per_author_lines(results, split)
    for scorer in results:
        for split in splits:
            failures = _failure_lines(results[scorer][split]["failures"])
            md += [f"## {split.upper()} failures: {scorer}", "", *failures, ""]
    print("\n".join(md))
    if "test" in splits:
        RESULTS.mkdir(exist_ok=True)
        (RESULTS / "collected_eval.md").write_text("\n".join(md), encoding="utf-8")


if __name__ == "__main__":
    main()
