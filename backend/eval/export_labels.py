"""Turn finished blind labels in the app database into an eval file, split by author (eval/PROTOCOL.md).

    python -m eval.export_labels                 # writes eval/data/collected.jsonl and prints a summary

Rules applied here, all fixed in the protocol before any data was collected:
  * Only meals labelled in real (non-demo) accounts and marked done; skipped meals are counted, not used.
  * The split comes from the contributor code (stats.author_split), never from the meal.
  * A test meal whose normalised text also occurs in dev data (collected dev meals or the original
    parser_eval.jsonl) is dropped from test: the parser is deterministic, so tuning on the dev copy would
    fix the test copy too.
  * A meal labelled by two labellers is kept once (the first labeller's labels); the second copy is
    used only to report how often the two labellers agreed.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from sqlalchemy import select

from app.db import SessionLocal
from app.models import LabelledMeal, User
from app.nutrition.catalog import normalize
from eval.stats import AUTHOR_CODE, author_split

HERE = Path(__file__).resolve().parent
OUT = HERE / "data" / "collected.jsonl"
ORIGINAL = HERE / "parser_eval.jsonl"


def _key(text: str) -> str:
    return normalize(text)


def _item(raw: dict) -> dict:
    return {"codes": list(raw["codes"]), "qty": raw["qty"], "unit": raw.get("unit"), "said": raw.get("said", "")}


def build(rows: list[tuple[LabelledMeal, int]], original_dev: set[str]) -> tuple[list[dict], dict]:
    """rows: (meal, labeller_id) for done meals of real accounts. Returns (cases, summary)."""
    by_meal: dict[tuple[str, str], list[LabelledMeal]] = defaultdict(list)
    for meal, _ in sorted(rows, key=lambda r: (r[1], r[0].id)):
        by_meal[(meal.author, _key(meal.text))].append(meal)

    agree = disagree = 0
    cases = []
    for copies in by_meal.values():
        first = copies[0]
        for other in copies[1:]:
            same = [sorted(i["codes"]) for i in first.items] == [sorted(i["codes"]) for i in other.items]
            agree, disagree = agree + same, disagree + (not same)
        cases.append(
            {
                "split": author_split(first.author),
                "author": first.author,
                "text": first.text,
                "items": [_item(i) for i in first.items],
            }
        )

    dev_texts = original_dev | {_key(c["text"]) for c in cases if c["split"] == "dev"}
    overlap = [c for c in cases if c["split"] == "test" and _key(c["text"]) in dev_texts]
    cases = [c for c in cases if not (c["split"] == "test" and _key(c["text"]) in dev_texts)]
    cases.sort(key=lambda c: (c["split"], c["author"], c["text"]))

    authors = {sp: sorted({c["author"] for c in cases if c["split"] == sp}) for sp in ("dev", "test")}
    summary = {
        "meals": Counter(c["split"] for c in cases),
        "items": Counter({sp: sum(len(c["items"]) for c in cases if c["split"] == sp) for sp in ("dev", "test")}),
        "absent_items": sum(1 for c in cases for i in c["items"] if not i["codes"]),
        "authors": authors,
        "test_dropped_as_dev_duplicates": len(overlap),
        "double_labelled": {"agree": agree, "disagree": disagree},
    }
    return cases, summary


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)

    with SessionLocal() as db:
        real = select(User.id).where(User.is_demo.is_(False))
        rows = db.execute(
            select(LabelledMeal, LabelledMeal.labeller_id).where(LabelledMeal.labeller_id.in_(real))
        ).all()
    status = Counter(m.status for m, _ in rows)
    done = [(m, lid) for m, lid in rows if m.status == "done" and m.items]
    bad = sorted({m.author for m, _ in done if not AUTHOR_CODE.match(m.author)})
    if bad:
        raise SystemExit(f"Author codes must look like C01: {bad}")

    original = [json.loads(line) for line in ORIGINAL.read_text(encoding="utf-8").splitlines() if line.strip()]
    cases, summary = build(done, {_key(c["text"]) for c in original if c["split"] == "dev"})

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cases), encoding="utf-8")
    print(f"Wrote {len(cases)} meals to {args.out}")
    print(f"Queue: {status.get('todo', 0)} to label, {status.get('done', 0)} done, {status.get('skipped', 0)} skipped")
    for sp in ("dev", "test"):
        print(
            f"{sp}: {summary['meals'][sp]} meals, {summary['items'][sp]} items, "
            f"{len(summary['authors'][sp])} authors {summary['authors'][sp]}"
        )
    print(f"Foods not in the database: {summary['absent_items']} items")
    print(f"Test meals dropped because the same text is in dev: {summary['test_dropped_as_dev_duplicates']}")
    dl = summary["double_labelled"]
    if dl["agree"] + dl["disagree"]:
        print(f"Double-labelled meals: labellers agreed on {dl['agree']} of {dl['agree'] + dl['disagree']}")
    if min(len(summary["authors"]["dev"]), len(summary["authors"]["test"])) < 2:
        print("Warning: the protocol needs at least 2 authors in each split before reporting results.")


if __name__ == "__main__":
    main()
