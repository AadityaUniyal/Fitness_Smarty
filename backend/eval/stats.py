"""Small-sample statistics for comparing food matchers on the same labelled items (standard library only).

- wilson(): confidence interval for one accuracy. Better than the normal approximation near 100%,
  where these accuracies live (46/49 would otherwise give an upper bound above 100%).
- mcnemar_exact(): two matchers scored on the *same* items. Only the discordant items (one right,
  the other wrong) carry information; under "no difference" each is a fair coin flip.
- cluster_bootstrap_diff(): CI for the accuracy difference, resampling whole meals, because items in
  one meal share a writer and a phrasing and are not independent.
- mcnemar_sample_size(): how many items a comparison needs before a given gain can be detected
  (Connor 1987, "Sample size for testing differences in proportions for the paired-sample design",
  Biometrics 43:207-211).
- author_split(): which contributors' meals are held out (see eval/PROTOCOL.md).
"""

from __future__ import annotations

import math
import random
import re
from collections.abc import Sequence
from statistics import NormalDist

_N = NormalDist()


def wilson(successes: int, n: int, confidence: float = 0.95) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    z = _N.inv_cdf(0.5 + confidence / 2)
    p = successes / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, centre - half), min(1.0, centre + half))


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact p-value. b = items only matcher A got right, c = items only matcher B got right."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2**n
    return min(1.0, 2 * tail)


def discordant(a: Sequence[bool], b: Sequence[bool]) -> tuple[int, int]:
    """(right only under A, right only under B) for paired outcomes."""
    if len(a) != len(b):
        raise ValueError("paired outcomes must have the same length")
    pairs = list(zip(a, b, strict=True))
    return sum(x and not y for x, y in pairs), sum(y and not x for x, y in pairs)


def cluster_bootstrap_diff(
    clusters: Sequence[tuple[Sequence[bool], Sequence[bool]]],
    reps: int = 10_000,
    seed: int = 0,
    confidence: float = 0.95,
) -> tuple[float, float, float]:
    """Accuracy of B minus accuracy of A, with a percentile CI from resampling clusters (meals).

    `clusters` holds, per meal, the paired outcomes of A and B on that meal's items."""
    clusters = [(list(a), list(b)) for a, b in clusters if len(a)]
    if not clusters:
        return (0.0, 0.0, 0.0)

    def diff(sample: Sequence[tuple[list[bool], list[bool]]]) -> float:
        n = sum(len(a) for a, _ in sample)
        return (sum(sum(b) for _, b in sample) - sum(sum(a) for a, _ in sample)) / n

    rng = random.Random(seed)
    k = len(clusters)
    draws = sorted(diff([clusters[rng.randrange(k)] for _ in range(k)]) for _ in range(reps))
    lo = draws[int((1 - confidence) / 2 * reps)]
    hi = draws[min(reps - 1, int((1 + confidence) / 2 * reps))]
    return (diff(clusters), lo, hi)


def mcnemar_sample_size(p_gain: float, p_loss: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Items needed to detect a net gain of p_gain - p_loss with McNemar's test (two-sided).

    p_gain: share of items the new matcher gets right and the old one wrong; p_loss: the reverse."""
    delta = p_gain - p_loss
    psi = p_gain + p_loss
    if delta <= 0:
        raise ValueError("p_gain must exceed p_loss")
    za = _N.inv_cdf(1 - alpha / 2)
    zb = _N.inv_cdf(power)
    n = (za * math.sqrt(psi) + zb * math.sqrt(psi - delta**2)) ** 2 / delta**2
    return math.ceil(n)


AUTHOR_CODE = re.compile(r"^C(\d{2,3})$")


def author_split(author: str) -> str:
    """'dev' or 'test' for a contributor code C01, C02, ... (eval/PROTOCOL.md).

    Codes are handed out in order before anyone writes a meal, and the split follows the number: of every
    five codes, numbers leaving remainder 0, 1 or 3 when divided by 5 are test (C01, C03, C05, C06...) and
    remainder 2 or 4 are dev (C02, C04, C07, C09...). That is 60/40 at
    any number of authors, and an author's split never changes as more people join, so no meal seen while
    tuning (dev) can later count as held out. A hash would be just as fixed but, with 5-10 authors, can put
    almost everyone on one side (the first eight codes all hashed to test)."""
    m = AUTHOR_CODE.match(author)
    if not m:
        raise ValueError(f"author code {author!r} is not of the form C01")
    return "dev" if int(m.group(1)) % 5 in (2, 4) else "test"
