"""Stage-2 food re-ranker with Inverse Propensity Scoring (IPS) debiasing.

Stage 1 (`app.nutrition.index.TrigramIndex`) retrieves candidate foods in sub-millisecond time.
Stage 2 extracts lexical + alias + personal-history features and scores candidates with a
regularized logistic ranker trained on blind labels and position-debiased `match_feedback`.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

from rapidfuzz import fuzz

FEATURE_NAMES = (
    "trigram_score",
    "wratio",
    "token_overlap",
    "exact_prefix",
    "alias_hit",
    "user_freq",
)


@dataclass(frozen=True)
class RankerWeights:
    weights: tuple[float, ...]
    bias: float
    model_version: str = "logreg_ips_v1"

    def score(self, feats: tuple[float, ...]) -> float:
        z = self.bias + sum(w * x for w, x in zip(self.weights, feats, strict=True))
        z = max(-30.0, min(30.0, z))
        return 1.0 / (1.0 + math.exp(-z))

    def to_json(self, path: Path) -> None:
        path.write_text(
            json.dumps(
                {"model_version": self.model_version, "bias": self.bias, "weights": list(self.weights)},
                indent=2,
            )
            + "\n"
        )

    @classmethod
    def from_json(cls, path: Path) -> RankerWeights:
        data = json.loads(path.read_text())
        return cls(
            weights=tuple(float(x) for x in data["weights"]),
            bias=float(data["bias"]),
            model_version=str(data.get("model_version", "logreg_ips_v1")),
        )


def extract_features(
    norm_query: str,
    norm_food_name: str,
    *,
    trigram_score: float = 0.0,
    alias_hit: bool = False,
    user_count: int = 0,
) -> tuple[float, ...]:
    q_tokens = set(norm_query.split())
    f_tokens = set(norm_food_name.split())
    union = q_tokens | f_tokens
    overlap = len(q_tokens & f_tokens) / len(union) if union else 0.0
    wratio = fuzz.WRatio(norm_query, norm_food_name) / 100.0 if norm_query and norm_food_name else 0.0
    prefix = 1.0 if norm_query and norm_food_name.startswith(norm_query) else 0.0
    freq = min(1.0, math.log1p(max(0, user_count)) / 5.0)
    return (
        min(1.0, max(0.0, trigram_score)),
        wratio,
        overlap,
        prefix,
        1.0 if alias_hit else 0.0,
        freq,
    )


@dataclass(frozen=True)
class RankExample:
    features: tuple[float, ...]
    label: float  # 1.0 if chosen/accepted, 0.0 otherwise
    position: int = 0  # 0-based rank shown to user; used for IPS propensity 1/(pos+1)


def ips_weight(position: int, label: float) -> float:
    """Position-bias correction: clicks at lower ranks carry higher inverse-propensity weight."""
    if label <= 0.0:
        return 1.0
    propensity = 1.0 / (1.0 + 0.5 * max(0, position))
    return min(4.0, 1.0 / propensity)


def fit_ips_ranker(
    examples: list[RankExample],
    *,
    lr: float = 0.25,
    l2: float = 0.005,
    epochs: int = 300,
) -> RankerWeights:
    """Train L2-regularized logistic re-ranker with IPS weights."""
    d = len(FEATURE_NAMES)
    w = [0.0] * d
    b = 0.0
    n = max(1, len(examples))

    for _ in range(epochs):
        grad_w = [0.0] * d
        grad_b = 0.0
        for ex in examples:
            z = max(-30.0, min(30.0, b + sum(wi * xi for wi, xi in zip(w, ex.features, strict=True))))
            pred = 1.0 / (1.0 + math.exp(-z))
            wt = ips_weight(ex.position, ex.label)
            err = wt * (pred - ex.label)
            grad_b += err
            for j in range(d):
                grad_w[j] += err * ex.features[j]
        b -= lr * (grad_b / n)
        for j in range(d):
            w[j] -= lr * ((grad_w[j] / n) + l2 * w[j])

    return RankerWeights(weights=tuple(round(x, 6) for x in w), bias=round(b, 6))
