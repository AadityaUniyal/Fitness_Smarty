"""Evaluate the "Ask AI" meal reader, following eval/AI_READER_PROTOCOL.md (one run, frozen prompt).

Needs GROQ_API_KEY in the environment or backend/.env, and the built food table. Run from backend/:

    python -m eval.run_ai_reader_eval

Each meal is sent to Groq once (up to 3 retries if the request fails), the rewritten items go through Smarty's
parser, and both readers are scored with run_parser_eval's rules. Writes results/ai_reader_eval.json and .md.
"""

from __future__ import annotations

import json
import statistics
import subprocess
import sys
import time
from datetime import UTC, datetime

from app.ai import meal_reader
from app.config import get_settings
from app.nutrition.catalog import Catalog
from app.nutrition.parser import ParsedItem
from eval.run_parser_eval import RESULTS, _code_version, evaluate, load_cases, make_catalog
from eval.stats import wilson

SPLITS = ("dev", "test")
PAUSE_SECONDS = 6.5  # Groq's free tier allows about 10 requests a minute
SHIP = {"min_top1": 0.85, "max_invented": 2, "max_p95_s": 4.0}


class Reader:
    """Calls the AI reader once per meal and remembers the answer, so scoring never calls Groq twice."""

    def __init__(self) -> None:
        self.latencies: list[float] = []
        self.failures: list[str] = []
        self.rewrites: dict[str, list[str]] = {}

    def __call__(self, text: str, catalog: Catalog) -> list[ParsedItem]:
        for attempt in range(4):
            time.sleep(PAUSE_SECONDS)
            t0 = time.perf_counter()
            try:
                items = meal_reader.read_meal(text, catalog)
            except meal_reader.AIUnavailable as err:
                print(f"  attempt {attempt + 1} failed for {text!r}: {err}", file=sys.stderr)
                time.sleep(10 * (attempt + 1))
                continue
            self.latencies.append(time.perf_counter() - t0)
            self.rewrites[text] = [i.notes[0] for i in items]
            return items
        self.failures.append(text)
        return []


def _items(stats_by_split: dict[str, dict]) -> list[tuple[str, int, bool, bool]]:
    """(split, case index, has accepted codes, right) per item, in order."""
    out = []
    for split in SPLITS:
        expected = [item for case in load_cases(split) for item in case["items"]]
        for (ci, right, _), exp in zip(stats_by_split[split]["outcomes"], expected, strict=True):
            out.append((split, ci, bool(exp["codes"]), right))
    return out


def main() -> None:
    if not meal_reader.is_configured():
        sys.exit("Set GROQ_API_KEY (environment or backend/.env) first.")
    version = _code_version()
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "app"], capture_output=True, text=True).stdout
    if dirty.strip():
        sys.exit("app/ has uncommitted changes; the protocol needs the reader frozen at a commit.")

    catalog = make_catalog()
    reader = Reader()
    parser = {s: evaluate(s, catalog) for s in SPLITS}
    ai = {}
    for split in SPLITS:
        print(f"Reading the {split} meals with the AI...", file=sys.stderr)
        ai[split] = evaluate(split, catalog, parse=reader)

    p_items, a_items = _items(parser), _items(ai)
    known = [(p, a) for p, a in zip(p_items, a_items, strict=True) if p[2]]
    absent = [(p, a) for p, a in zip(p_items, a_items, strict=True) if not p[2]]
    n = len(known)
    ai_right = sum(a[3] for _, a in known)
    parser_right = sum(p[3] for p, _ in known)
    rescued = sum(a[3] and not p[3] for p, a in known)
    lost = sum(p[3] and not a[3] for p, a in known)
    invented = sum(not a[3] for _, a in absent)
    lat = sorted(reader.latencies)
    p95 = lat[min(len(lat) - 1, int(round(0.95 * (len(lat) - 1))))] if lat else float("nan")

    result = {
        "generated": datetime.now(UTC).isoformat(timespec="seconds"),
        "code_version": version,
        "model": get_settings().groq_model,
        "meals": sum(len(load_cases(s)) for s in SPLITS),
        "catalog_items": n,
        "top1": {
            "ai_reader": round(ai_right / n, 3),
            "ai_reader_ci": [round(x, 3) for x in wilson(ai_right, n)],
            "parser": round(parser_right / n, 3),
            "parser_ci": [round(x, 3) for x in wilson(parser_right, n)],
        },
        "rescued_by_ai": rescued,
        "lost_by_ai": lost,
        "absent_items": len(absent),
        "invented_matches": invented,
        "latency_s": {
            "p50": round(statistics.median(lat), 2) if lat else None,
            "p95": round(p95, 2) if lat else None,
            "max": round(lat[-1], 2) if lat else None,
        },
        "failed_meals": reader.failures,
        "per_split": {
            s: {"ai_food_accuracy": ai[s]["food_accuracy"], "parser_food_accuracy": parser[s]["food_accuracy"]}
            for s in SPLITS
        },
        "ai_failures": {s: ai[s]["failures"] for s in SPLITS},
        "rewrites": reader.rewrites,
    }
    checks = {
        "top1_at_least_85": result["top1"]["ai_reader"] >= SHIP["min_top1"],
        "invented_at_most_2": invented <= SHIP["max_invented"],
        "p95_at_most_4s": bool(lat) and p95 <= SHIP["max_p95_s"],
    }
    result["ship_rule"] = {"checks": checks, "ships": all(checks.values())}

    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "ai_reader_eval.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", "utf-8")
    t = result["top1"]
    md = [
        "# AI meal reader evaluation",
        "",
        f"Generated by `python -m eval.run_ai_reader_eval` at {result['generated']}, code {version}, model "
        f"`{result['model']}`. Protocol: [AI_READER_PROTOCOL.md](../AI_READER_PROTOCOL.md). One run.",
        "",
        "| Measure | AI reader | Parser alone |",
        "|---|---|---|",
        f"| Top-1 food, {n} catalog items | {t['ai_reader']:.0%} ({t['ai_reader_ci'][0]:.0%} to "
        f"{t['ai_reader_ci'][1]:.0%}) | {t['parser']:.0%} ({t['parser_ci'][0]:.0%} to {t['parser_ci'][1]:.0%}) |",
        f"| Missing foods mapped to some catalog food (invented) | {invented} of {len(absent)} | "
        f"{sum(not p[3] for p, _ in absent)} of {len(absent)} |",
        "",
        f"Items the AI reader got right and the parser missed: {rescued}. The reverse: {lost}.",
        f"Groq request latency from the developer's laptop: p50 {result['latency_s']['p50']} s, "
        f"p95 {result['latency_s']['p95']} s, max {result['latency_s']['max']} s.",
        f"Meals that failed after retries: {len(reader.failures)}.",
        "",
        "## Ship rule",
        "",
        *[f"- {name}: {'pass' if ok else 'FAIL'}" for name, ok in checks.items()],
        "",
        f"**{'Ships' if result['ship_rule']['ships'] else 'Does not ship'}.**",
        "",
        "The 80 meals were written by the developer, so this is a sanity check, not evidence about other people's "
        "meals (see the protocol).",
    ]
    (RESULTS / "ai_reader_eval.md").write_text("\n".join(md) + "\n", "utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
