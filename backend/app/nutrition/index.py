"""Character-trigram inverted index for food-name candidate generation.

Scoring every food with rapidfuzz on every lookup costs ~10 ms (1,000+ foods, ~1,800 names). The
index narrows that to a few dozen candidate foods in well under a millisecond; the (more expensive)
scorer in catalog.py / ranker.py then only looks at those.

Design
  * Documents are already-normalised strings (food name variants and aliases), each tied to a key
    (the food code). Several documents can share a key; a key's retrieval score is the best score
    of any of its documents.
  * Each word is padded as "  word " before taking trigrams, so start-of-word trigrams ("  p",
    " pa") and end-of-word trigrams ("er ") are distinct from mid-word ones. Word boundaries
    therefore count, and a short query still has 2-3 trigrams to look up.
  * Prefix mode (search-as-you-type): the last query word is padded only at the front, so "pan"
    produces "  p", " pa", "pan" and matches the start of "paneer" without demanding a word end.
  * Weighting is BM25 over trigrams (k1=1.2, b=0.75). The per-posting weight
    idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * len / avg_len)) is precomputed at build time,
    so a lookup is just summing floats over the posting lists of the query's distinct trigrams.

Failure modes: a query that shares almost no trigrams with the right name (heavy misspelling of a
short word, e.g. "idly" vs "idli" shares only "  i", " id") can fall outside the top-K. K is set
generously and recall is measured in eval/bench_search.py and eval/train_ranker.py.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Iterable

K1 = 1.2
B = 0.75


def word_trigrams(word: str, prefix: bool = False) -> list[str]:
    """Trigrams of one word with boundary padding; prefix=True leaves the end open."""
    padded = "  " + word + ("" if prefix else " ")
    return [padded[i : i + 3] for i in range(len(padded) - 2)]


def trigrams(text: str, prefix: bool = False) -> list[str]:
    """Trigram multiset of a normalised string. With prefix=True only the last word is left open."""
    words = text.split()
    out: list[str] = []
    for i, w in enumerate(words):
        out += word_trigrams(w, prefix=prefix and i == len(words) - 1)
    return out


class TrigramIndex:
    def __init__(self, docs: Iterable[tuple[str, str]]):
        """docs: (normalised text, key) pairs."""
        self.texts: list[str] = []
        self.keys: list[str] = []
        counts: list[Counter[str]] = []
        for text, key in docs:  # empty texts are kept (no trigrams) so doc ids stay aligned with the input
            self.texts.append(text)
            self.keys.append(key)
            counts.append(Counter(trigrams(text)))
        n = len(counts)
        lengths = [sum(c.values()) for c in counts]
        avg_len = (sum(lengths) / n) if n else 1.0
        df: Counter[str] = Counter()
        for c in counts:
            df.update(c.keys())
        postings: dict[str, list[tuple[int, float]]] = defaultdict(list)
        for doc_id, c in enumerate(counts):
            norm = K1 * (1 - B + B * lengths[doc_id] / avg_len)
            for tri, tf in c.items():
                idf = math.log(1 + (n - df[tri] + 0.5) / (df[tri] + 0.5))
                postings[tri].append((doc_id, idf * tf * (K1 + 1) / (tf + norm)))
        self.postings = dict(postings)
        self.n_docs = n

    def doc_scores(self, query: str, prefix: bool = False) -> dict[int, float]:
        acc: dict[int, float] = defaultdict(float)
        # Sorted, so float sums (and therefore ties) do not depend on Python's per-process hash seed.
        for tri in sorted(set(trigrams(query, prefix=prefix))):
            for doc_id, weight in self.postings.get(tri, ()):
                acc[doc_id] += weight
        return acc

    def candidates(self, query: str, k: int = 30, prefix: bool = False) -> list[tuple[str, float, int]]:
        """Top-k keys as (key, best-document BM25 score, best document id), highest score first."""
        acc = self.doc_scores(query, prefix=prefix)
        keys = self.keys
        out: list[tuple[str, float, int]] = []
        seen: set[str] = set()
        # Stable sort on score alone: acc's insertion order is deterministic (sorted trigrams,
        # postings in doc-id order), so ties are too.
        for doc_id in sorted(acc, key=acc.__getitem__, reverse=True):
            key = keys[doc_id]
            if key not in seen:
                seen.add(key)
                out.append((key, acc[doc_id], doc_id))
                if len(out) == k:
                    break
        return out
