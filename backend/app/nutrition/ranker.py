"""Learned (query, food) ranker: pointwise logistic regression over hand-designed features.

Training lives in eval/train_ranker.py (pure Python, synthetic queries, see
eval/results/ranker_training.md). This module holds the feature definitions, shared by training
and inference so they cannot drift, and the inference code: z-score the features with the stored
mean/std, take a dot product with the learned weights, apply a sigmoid. No numpy, no sklearn.

The output is P(candidate is the food the user meant | features), as calibrated on synthetic
validation queries. Whether this model is actually used by Catalog is decided by
catalog.DEFAULT_SCORER (see the ship rule in ranker_training.md).
"""

from __future__ import annotations

import json
import math
import operator
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from rapidfuzz import fuzz, process

WEIGHTS_PATH = Path(__file__).resolve().parent / "ranker_weights.json"

FEATURES = [
    "wratio",  # rapidfuzz WRatio(query, the food's best-BM25 name or alias) / 100
    "token_set_ratio",  # / 100
    "partial_ratio",  # / 100
    "ratio",  # plain normalised Levenshtein similarity / 100
    "trigram_jaccard",  # Jaccard of boundary-padded trigram sets
    "alias_exact",  # query (or query minus generic words) is a hand-written alias of this food
    "name_exact",  # query equals the best name/alias string
    "query_word_coverage",  # share of query words found in the name
    "name_word_coverage",  # share of name words found in the query
    "query_word_coverage_fuzzy",  # share of query words with a name word at ratio >= 80
    "extra_words",  # name words the user didn't type (count, capped at 4)
    "missing_words",  # query words the name lacks (count, capped at 4)
    "prefix_match",  # every query word starts some name word (search-as-you-type)
    "first_word_match",  # first content word equal
    "length_ratio",  # shorter / longer string length
    "flagged",  # food carries a data-quality flag
    "source_usda",  # USDA staple rather than INDB recipe
    "retrieval_rel",  # trigram BM25 score / best BM25 score in this candidate set
    "wratio_gap",  # wratio minus the best wratio in this candidate set (<= 0)
]


def pair_features(
    q: str,
    q_words: list[str],
    qs: set[str],
    q_tris: set[str],
    name: str,
    name_words: list[str],
    ns: set[str],
    name_tris: set[str],
    wratio: float,
    alias_exact: bool,
    flagged: bool,
    source_usda: bool,
) -> list[float]:
    """Features that depend only on (query, one candidate name). Set-relative features are appended
    by `add_set_features`. *_words are content words (generic words removed), qs/ns their sets."""
    n_q = len(qs)
    exact = len(qs & ns)
    fuzzy_hits = exact + sum(1 for w in qs - ns if process.extractOne(w, ns, scorer=fuzz.ratio, score_cutoff=80))
    union = len(q_tris | name_tris)
    lq, ln = len(q), len(name)
    return [
        wratio / 100,
        fuzz.token_set_ratio(q, name) / 100,
        fuzz.partial_ratio(q, name) / 100,
        fuzz.ratio(q, name) / 100,
        len(q_tris & name_tris) / union if union else 0.0,
        float(alias_exact),
        float(q == name),
        exact / n_q if n_q else 0.0,
        exact / len(ns) if ns else 0.0,
        fuzzy_hits / n_q if n_q else 0.0,
        float(min(len(ns - qs), 4)),
        float(min(len(qs - ns), 4)),
        float(n_q > 0 and all(any(n.startswith(w) for n in ns) for w in qs)),
        float(bool(q_words) and bool(name_words) and q_words[0] == name_words[0]),
        min(lq, ln) / max(lq, ln, 1),
        float(flagged),
        float(source_usda),
    ]


def add_set_features(rows: list[list[float]], retrieval: list[float]) -> None:
    """Append retrieval_rel and wratio_gap, which compare a candidate with the rest of its set."""
    best_r = max(retrieval, default=0.0) or 1.0
    best_w = max((r[0] for r in rows), default=0.0)
    for row, r in zip(rows, retrieval, strict=True):
        row.append(r / best_r)
        row.append(row[0] - best_w)


def sigmoid(z: float) -> float:
    if z >= 0:
        return 1 / (1 + math.exp(-z))
    e = math.exp(z)
    return e / (1 + e)


@dataclass(frozen=True)
class Ranker:
    features: tuple[str, ...]
    mean: tuple[float, ...]
    std: tuple[float, ...]
    weights: tuple[float, ...]
    bias: float
    threshold: float  # P(correct) below which the top candidate is reported as "not found"

    def __post_init__(self) -> None:
        # Fold the z-scoring into the weights once: w.(x - m)/s + b == w'.x + b'.
        folded = [w / s for w, s in zip(self.weights, self.std, strict=True)]
        object.__setattr__(self, "_w", folded)
        object.__setattr__(self, "_b", self.bias - sum(w * m for w, m in zip(folded, self.mean, strict=True)))

    def logit(self, x: list[float]) -> float:
        return self._b + sum(map(operator.mul, self._w, x))

    def prob(self, x: list[float]) -> float:
        return sigmoid(self.logit(x))

    @classmethod
    def from_dict(cls, d: dict) -> Ranker:
        if list(d["features"]) != FEATURES:
            raise ValueError("ranker_weights.json was trained with a different feature list; retrain")
        return cls(
            features=tuple(d["features"]),
            mean=tuple(d["mean"]),
            std=tuple(s if s > 1e-9 else 1.0 for s in d["std"]),
            weights=tuple(d["weights"]),
            bias=float(d["bias"]),
            threshold=float(d["threshold"]),
        )


@lru_cache
def load_ranker(path: Path = WEIGHTS_PATH) -> Ranker:
    return Ranker.from_dict(json.loads(path.read_text(encoding="utf-8")))
