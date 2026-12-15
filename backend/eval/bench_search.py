"""Latency and candidate-recall benchmark for food matching, before/after the trigram index.

    python -m eval.bench_search            # needs nutrition_data/generated/foods.json (INDB)

Configurations (all built from the same foods and aliases):
  * before        hand-tuned scorer, every name scored with rapidfuzz (the pre-index code path)
  * indexed       hand-tuned scorer on the trigram-index candidates (CANDIDATES_K foods)
  * ranker        learned ranker on the same candidates (only if ranker_weights.json exists)

Timing: every query is run once per configuration as a warm-up, then ROUNDS rounds in which the
configurations are interleaved query by query, so background load on the machine hits all of them
alike. Absolute milliseconds depend heavily on the machine and its power state; compare the
configurations with each other, not with other machines.

Queries (fixed): the food texts the parser extracts from the 40 DEV meals, typeahead prefixes, and
synthetic noisy queries for validation foods from eval/train_ranker.py (seeded). No test meals.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from app.nutrition import catalog as catalog_mod
from app.nutrition.ranker import WEIGHTS_PATH
from eval import train_ranker
from eval.run_parser_eval import item_texts, make_catalog

RESULTS = Path(__file__).resolve().parent / "results"
ROUNDS = 5
N_SYNTHETIC = 200
PREFIXES = ["pan", "pane", "chol", "raj", "dal", "bhin", "idl", "pa", "kh", "alo", "chaw", "biry", "dos", "sam"]
PREFIX_EXPECT = {"pan": "paneer", "pane": "paneer", "chol": "ASC162", "raj": "ASC165", "bhin": "okra"}


def _pctl(times: list[float], q: float) -> float:
    s = sorted(times)
    return round(s[min(int(q * len(s)), len(s) - 1)], 3)


def time_interleaved(fns: dict[str, callable], queries: list[str]) -> dict[str, dict]:
    for fn in fns.values():
        for q in queries:
            fn(q)
    times: dict[str, list[float]] = {name: [] for name in fns}
    for _ in range(ROUNDS):
        for q in queries:
            for name, fn in fns.items():
                t = time.perf_counter()
                fn(q)
                times[name].append((time.perf_counter() - t) * 1000)
    return {
        name: {"p50_ms": _pctl(t, 0.5), "p95_ms": _pctl(t, 0.95), "mean_ms": round(sum(t) / len(t), 3)}
        for name, t in times.items()
    }


def main() -> None:
    before = make_catalog("handtuned", use_index=False)
    if not any(f.source != "usda_sr_legacy" for f in before.foods.values()):
        raise SystemExit("INDB foods.json not found: build it first (nutrition_data/build_food_db.py)")
    indexed = make_catalog("handtuned")
    configs = {"before": before, "indexed": indexed}
    if WEIGHTS_PATH.exists():
        configs["ranker"] = make_catalog("ranker")

    dev = item_texts("dev", before)
    train_ranker.CAT = indexed
    split_of = train_ranker.split_foods(indexed)
    synth = train_ranker.make_queries(indexed, split_of, "val", train_ranker.SEED + 2)[:N_SYNTHETIC]
    match_queries = [t for t, _ in dev] + [q.text for q in synth]
    search_queries = PREFIXES + [t for t, _ in dev]

    match_lat = time_interleaved({n: c.match for n, c in configs.items()}, match_queries)
    search_lat = time_interleaved({n: c.search for n, c in configs.items()}, search_queries)

    # Candidate recall: is an accepted food among the index candidates (what both scorers see)?
    def cand_codes(text: str) -> set[str]:
        return {code for code, _, _ in indexed.candidates(indexed.prepare(text))}

    dev_known = [(t, codes) for t, codes in dev if codes]
    dev_recall = sum(bool(cand_codes(t) & set(codes)) for t, codes in dev_known)
    present = [q for q in synth if not q.absent]
    synth_recall = sum(q.target in cand_codes(q.text) for q in present)
    recall_by_k = {}
    for k in (5, 10, 20, 30, 50):
        hits = 0
        for q in present:
            found = {c for c, _, _ in indexed.index.candidates(q.q, k=k)} | {indexed._alias_for(q.q)}
            hits += q.target in found
        recall_by_k[k] = round(hits / len(present), 4)

    # Does the index change what the hand-tuned scorer returns?
    agree = {"top1": 0, "decision": 0, "top3": 0}
    disagreements = []
    for q in match_queries:
        a, b = before.match(q, 3), indexed.match(q, 3)
        top1 = (a[0].food.code if a else None) == (b[0].food.code if b else None)
        dec = (bool(a) and a[0].score >= catalog_mod.MATCH_THRESHOLD) == (
            bool(b) and b[0].score >= catalog_mod.MATCH_THRESHOLD
        )
        agree["top1"] += top1
        agree["decision"] += dec
        agree["top3"] += [m.food.code for m in a] == [m.food.code for m in b]
        if not (top1 and dec):
            disagreements.append(
                {
                    "query": q,
                    "before": [(m.food.name, m.score) for m in a],
                    "indexed": [(m.food.name, m.score) for m in b],
                }
            )

    prefix_examples = {p: [m.food.name for m in indexed.search(p, 5)] for p in PREFIXES[:6]}
    prefix_ok = {
        p: any(want in m.food.code or want in m.food.name.lower() for m in indexed.search(p, 5))
        for p, want in PREFIX_EXPECT.items()
    }

    out = {
        "catalog": {
            "foods": len(indexed.foods),
            "index_docs": indexed.index.n_docs,
            "trigrams": len(indexed.index.postings),
        },
        "candidates_k": catalog_mod.CANDIDATES_K,
        "n_match_queries": len(match_queries),
        "n_search_queries": len(search_queries),
        "rounds": ROUNDS,
        "match_latency": match_lat,
        "search_latency": search_lat,
        "candidate_recall": {
            "dev_items": f"{dev_recall}/{len(dev_known)}",
            "synthetic_val": f"{synth_recall}/{len(present)}",
            "synthetic_val_by_k": recall_by_k,
        },
        "agreement_indexed_vs_before": {k: f"{v}/{len(match_queries)}" for k, v in agree.items()},
        "disagreements": disagreements,
        "prefix_examples": prefix_examples,
        "prefix_ok": prefix_ok,
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "search_bench.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    (RESULTS / "search_bench.md").write_text(render(out), encoding="utf-8")
    print(render(out))


def render(r: dict) -> str:
    def lat_rows(lat: dict) -> list[str]:
        base = lat["before"]["p50_ms"]
        return [
            f"| {name} | {v['p50_ms']} | {v['p95_ms']} | {v['mean_ms']} | {base / v['p50_ms']:.1f}x |"
            for name, v in lat.items()
        ]

    rec = r["candidate_recall"]
    lines = [
        "# Food search benchmark: trigram index",
        "",
        "Generated by `python -m eval.bench_search`. Absolute times depend on the machine and its power",
        "state (this laptop's speed varied by several x between runs); the configurations are interleaved",
        "query by query, so the ratios are the meaningful part.",
        "",
        f"Catalog: {r['catalog']['foods']} foods, {r['catalog']['index_docs']} indexed strings (name variants +",
        f"aliases), {r['catalog']['trigrams']} distinct trigrams. Candidates per query: top {r['candidates_k']} foods.",
        "",
        "- `before`: hand-tuned scorer, rapidfuzz over every name (the pre-index code path).",
        "- `indexed`: hand-tuned scorer over the index's candidates only.",
        "- `ranker`: learned ranker over the same candidates (see ranker_training.md).",
        "",
        f"## `Catalog.match` ({r['n_match_queries']} queries x {r['rounds']} rounds)",
        "",
        "Queries: food texts from the 40 DEV meals plus synthetic noisy queries for validation foods.",
        "",
        "| Config | p50 ms | p95 ms | mean ms | p50 speed-up vs before |",
        "|---|---|---|---|---|",
        *lat_rows(r["match_latency"]),
        "",
        f"## `Catalog.search` ({r['n_search_queries']} queries x {r['rounds']} rounds)",
        "",
        "Queries: typeahead prefixes plus the DEV food texts.",
        "",
        "| Config | p50 ms | p95 ms | mean ms | p50 speed-up vs before |",
        "|---|---|---|---|---|",
        *lat_rows(r["search_latency"]),
        "",
        "## Candidate recall",
        "",
        f"- DEV items with a known food: an accepted food is in the candidate set for {rec['dev_items']}.",
        f"- Synthetic validation queries (present foods, first {N_SYNTHETIC} queries): {rec['synthetic_val']}.",
        "- Synthetic recall by K (index top-K + alias target): "
        + ", ".join(f"K={k}: {v:.1%}" for k, v in rec["synthetic_val_by_k"].items())
        + ".",
        "",
        "## Does the index change the hand-tuned scorer's answers?",
        "",
        "Over the match queries, indexed vs before: "
        + ", ".join(f"{k} identical {v}" for k, v in r["agreement_indexed_vs_before"].items())
        + " (decision = found vs not found at score 78; top3 = same three foods in the same order).",
        "",
    ]
    for d in r["disagreements"]:
        lines.append(f"- `{d['query']}`: before {d['before'][:2]}; indexed {d['indexed'][:2]}")
    lines += ["", "## Search-as-you-type examples (indexed, hand-tuned)", ""]
    for p, names in r["prefix_examples"].items():
        lines.append(f"- `{p}`: " + "; ".join(names))
    lines += ["", "Expected food family in the top 5: " + ", ".join(f"`{p}` {ok}" for p, ok in r["prefix_ok"].items())]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
