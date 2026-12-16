"""Train and evaluate the Stage-2 IPS food re-ranker on parser_eval.jsonl (dev -> test).

    python -m eval.train_ranker
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from app.config import get_settings
from app.nutrition.catalog import Catalog, _load_aliases, _load_foods, normalize
from app.nutrition.parser import _tokenize, parse_meal, read_quantity
from app.nutrition.ranker import RankExample, extract_features, fit_ips_ranker

HERE = Path(__file__).resolve().parent
CASES = HERE / "parser_eval.jsonl"
RESULTS = HERE / "results"


def _load_split(split: str) -> list[dict]:
    cases = [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [c for c in cases if c["split"] == split]


def _build_examples(split: str, catalog: Catalog) -> list[RankExample]:
    examples: list[RankExample] = []
    for case in _load_split(split):
        parsed = parse_meal(case["text"], catalog)
        if len(parsed) != len(case["items"]):
            continue
        for got, exp in zip(parsed, case["items"], strict=True):
            accepted = set(exp["codes"])
            if not accepted:
                continue
            q = normalize(" ".join(read_quantity(_tokenize(got.text))[1]))
            if not q:
                continue
            cands = catalog.search(q, limit=10)
            alias_code = catalog.aliases.get(q)
            for pos, m in enumerate(cands):
                feats = extract_features(
                    q,
                    normalize(m.food.name),
                    trigram_score=min(1.0, m.score / 100.0),
                    alias_hit=(alias_code == m.food.code),
                )
                label = 1.0 if m.food.code in accepted else 0.0
                examples.append(RankExample(features=feats, label=label, position=pos))
    return examples


def _eval_split(split: str, catalog: Catalog, ranker) -> dict:
    top1_base = 0
    top1_rank = 0
    rec5_rank = 0
    mrr_base = 0.0
    mrr_rank = 0.0
    total = 0
    latencies: list[float] = []

    for case in _load_split(split):
        parsed = parse_meal(case["text"], catalog)
        if len(parsed) != len(case["items"]):
            continue
        for got, exp in zip(parsed, case["items"], strict=True):
            accepted = set(exp["codes"])
            if not accepted:
                continue
            q = normalize(" ".join(read_quantity(_tokenize(got.text))[1]))
            if not q:
                continue
            total += 1
            t0 = time.perf_counter()
            cands = catalog.search(q, limit=10)
            alias_code = catalog.aliases.get(q)
            scored = []
            for m in cands:
                feats = extract_features(
                    q,
                    normalize(m.food.name),
                    trigram_score=min(1.0, m.score / 100.0),
                    alias_hit=(alias_code == m.food.code),
                )
                scored.append((ranker.score(feats), m.food.code))
            scored.sort(key=lambda x: x[0], reverse=True)
            latencies.append((time.perf_counter() - t0) * 1000.0)

            base_codes = [m.food.code for m in cands]
            rank_codes = [c for _, c in scored]
            if base_codes and base_codes[0] in accepted:
                top1_base += 1
            if rank_codes and rank_codes[0] in accepted:
                top1_rank += 1
            if any(c in accepted for c in rank_codes[:5]):
                rec5_rank += 1
            for idx, c in enumerate(base_codes, start=1):
                if c in accepted:
                    mrr_base += 1.0 / idx
                    break
            for idx, c in enumerate(rank_codes, start=1):
                if c in accepted:
                    mrr_rank += 1.0 / idx
                    break

    latencies.sort()
    p95 = latencies[int(0.95 * len(latencies))] if latencies else 0.0
    return {
        "items": total,
        "baseline_top1": round(top1_base / max(1, total), 4),
        "ranker_top1": round(top1_rank / max(1, total), 4),
        "baseline_mrr": round(mrr_base / max(1, total), 4),
        "ranker_mrr": round(mrr_rank / max(1, total), 4),
        "ranker_recall5": round(rec5_rank / max(1, total), 4),
        "p95_ms": round(p95, 2),
    }


def main() -> None:
    catalog = Catalog(_load_foods(get_settings().foods_path), _load_aliases())
    train_ex = _build_examples("dev", catalog)
    ranker = fit_ips_ranker(train_ex)
    res = {
        "train_examples": len(train_ex),
        "weights": dict(zip(["trigram", "wratio", "overlap", "prefix", "alias", "freq"], ranker.weights, strict=True)),
        "bias": ranker.bias,
        "dev": _eval_split("dev", catalog, ranker),
        "test": _eval_split("test", catalog, ranker),
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "ranker_eval.json").write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
