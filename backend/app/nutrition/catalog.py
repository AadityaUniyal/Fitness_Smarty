"""In-memory food catalog and name matching.

Foods come from two sources (see nutrition_data/):
  * INDB recipes (generated/foods.json, built by build_food_db.py)
  * USDA staples (staples.json, committed)
plus hand-written colloquial aliases (aliases.csv), e.g. "chawal" -> boiled rice.

Matching is deterministic and two-stage:
  1. Candidate generation: a character-trigram inverted index (index.py) picks the CANDIDATES_K
     most similar foods (plus the alias target), instead of scoring all 1,000+ foods.
  2. Scoring: exact alias -> exact name -> fuzzy (rapidfuzz WRatio) with penalties for extra / missing
     words and for foods carrying data-quality flags. Every match can be explained.
Behaviour is pinned by eval/parser_eval.jsonl and tests/test_parser.py, tests/test_search.py.
"""

from __future__ import annotations

import csv
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from rapidfuzz import fuzz, process

from app.config import get_settings
from app.nutrition.index import TrigramIndex

DATA_DIR = Path(__file__).resolve().parents[2] / "nutrition_data"
MATCH_THRESHOLD = 78.0
# Name of the scoring rules, stored with each match correction (MatchFeedback.scorer) so feedback can be
# tied to the matcher version that produced it.
SCORER = "handtuned"
# Candidate foods taken from the trigram index before scoring (recall checked in eval/bench_search.py).
CANDIDATES_K = 30
# Words people add that don't change which dish it is ("aloo gobi sabzi" -> "aloo gobi").
GENERIC_WORDS = {"sabzi", "sabji", "subzi", "bhaji", "curry", "ki", "ka", "ke", "wala", "wali", "homemade", "ghar"}
# Hindi plural endings, tried only when a word is unknown to the catalog.
HINDI_PLURALS = [("iyan", "i"), ("iya", "i"), ("e", "a"), ("on", "a"), ("en", "a")]
FLAGGED_PENALTY = 6.0
EXTRA_WORD_PENALTY = 2.5  # candidate has words the user didn't type ("dal" vs "mixed dal")
MISSING_WORD_PENALTY = 8.0  # user typed a word the candidate lacks ("green tea" vs "green chutney")


@dataclass(frozen=True)
class FoodRecord:
    code: str
    name: str
    kcal_100g: float
    protein_100g: float
    carbs_100g: float
    fat_100g: float
    fibre_100g: float
    serving_unit: str | None
    serving_g: float | None
    source: str
    quality_flags: tuple[str, ...] = field(default=())
    # Per 100 g; None when unknown (custom foods, and iron and calcium in US-enriched staples).
    iron_mg_100g: float | None = None
    calcium_mg_100g: float | None = None
    folate_ug_100g: float | None = None

    def nutrients_for(self, grams: float) -> dict[str, float]:
        f = grams / 100
        return {
            "kcal": round(self.kcal_100g * f, 1),
            "protein_g": round(self.protein_100g * f, 1),
            "carbs_g": round(self.carbs_100g * f, 1),
            "fat_g": round(self.fat_100g * f, 1),
        }

    def micronutrients_for(self, grams: float) -> dict[str, float | None]:
        """Iron (mg), calcium (mg) and folate (µg) in ``grams`` of this food; None where unknown."""
        f = grams / 100

        def scaled(per_100g: float | None) -> float | None:
            return None if per_100g is None else per_100g * f

        return {
            "iron_mg": scaled(self.iron_mg_100g),
            "calcium_mg": scaled(self.calcium_mg_100g),
            "folate_ug": scaled(self.folate_ug_100g),
        }


@dataclass(frozen=True)
class Match:
    food: FoodRecord
    score: float
    matched_on: str


_FOLDS = [("aa", "a"), ("ee", "i"), ("oo", "u"), ("ii", "i")]


def normalize(text: str) -> str:
    """Lower-case, strip punctuation and fold common Hinglish spelling variants (chaawal -> chawal)."""
    text = text.lower().replace("&", " and ")
    text = re.sub(r"[^a-z0-9/ ]+", " ", text)
    words = []
    for w in text.split():
        for a, b in _FOLDS:
            w = w.replace(a, b)
        if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        words.append(w)
    return " ".join(words)


def name_variants(name: str) -> list[str]:
    """Searchable names from an INDB name like 'Semolina upma (Suji/Rava upma)'.

    Gives: 'semolina upma', 'suji upma', 'rava upma'. Slash parts with one word are expanded
    using the neighbouring multi-word part, so 'Plain parantha/paratha' also yields 'plain paratha'.
    """
    groups = [name.split("(")[0]] + re.findall(r"\(([^)]*)\)", name)
    out: list[str] = []
    for group in groups:
        parts = [p.strip() for p in group.split("/") if p.strip()]
        first, last = (parts[0].split(), parts[-1].split()) if parts else ([], [])
        for i, part in enumerate(parts):
            words = part.split()
            if len(words) == 1 and len(parts) > 1:
                if i > 0 and len(first) > 1:
                    words = first[:-1] + words
                elif i < len(parts) - 1 and len(last) > 1:
                    words = words + last[1:]
            variant = normalize(" ".join(words))
            if variant and variant not in out:
                out.append(variant)
    return out


class Catalog:
    """Foods + aliases with two-stage lookup: trigram index -> candidate foods -> scorer.

    use_index=False scores every name (the pre-index behaviour); kept for benchmarks and checks.
    """

    def __init__(
        self,
        foods: list[FoodRecord],
        aliases: dict[str, str],
        use_index: bool = True,
    ):
        self.foods = {f.code: f for f in foods}
        self.aliases = {normalize(a): code for a, code in aliases.items() if code in self.foods}
        self._names: list[str] = []
        self._codes: list[str] = []
        for f in foods:
            for variant in name_variants(f.name):
                self._names.append(variant)
                self._codes.append(f.code)
        self._vocab = {w for name in [*self._names, *self.aliases] for w in name.split()}
        self._name_ids: dict[str, list[int]] = defaultdict(list)
        for i, code in enumerate(self._codes):
            self._name_ids[code].append(i)
        # Index documents: name variants first (doc id == name id), then aliases.
        docs = list(zip(self._names, self._codes, strict=True)) + list(self.aliases.items())
        self.index = TrigramIndex(docs)
        self._doc_ids: dict[str, list[int]] = defaultdict(list)
        for i, code in enumerate(self.index.keys):
            self._doc_ids[code].append(i)
        self._alias_doc = {text: len(self._names) + j for j, text in enumerate(self.aliases)}
        self.scorer = SCORER
        self.use_index = use_index

    def get(self, code: str) -> FoodRecord | None:
        return self.foods.get(code)

    def _fold_plurals(self, q: str) -> str:
        """Map Hindi plural forms to words the catalog knows: parathe -> paratha, rotiyan -> roti."""
        words = []
        for w in q.split():
            if w not in self._vocab:
                for suffix, repl in HINDI_PLURALS:
                    if w.endswith(suffix) and (w[: -len(suffix)] + repl) in self._vocab:
                        w = w[: -len(suffix)] + repl
                        break
            words.append(w)
        return " ".join(dict.fromkeys(words))  # also drops repeated words ("egg bhurji egg")

    def prepare(self, query: str) -> str:
        """The query string the scorer sees: normalised, plurals folded."""
        return self._fold_plurals(normalize(query))

    def _alias_for(self, q: str) -> str | None:
        if q in self.aliases:
            return self.aliases[q]
        core = " ".join(w for w in q.split() if w not in GENERIC_WORDS)
        return self.aliases.get(core)

    def candidates(self, q: str, prefix: bool = False) -> list[tuple[str, float, int]]:
        """Candidate foods as (code, trigram BM25 score, best-matching document id).

        The alias target is always included (with its alias as the document)."""
        found = self.index.candidates(q, k=CANDIDATES_K, prefix=prefix)
        alias_code = self._alias_for(q)
        if alias_code and all(code != alias_code for code, _, _ in found):
            alias_text = q if q in self.aliases else " ".join(w for w in q.split() if w not in GENERIC_WORDS)
            found.append((alias_code, 0.0, self._alias_doc[alias_text]))
        return found

    def match(self, query: str, limit: int = 5) -> list[Match]:
        """Ranked candidate foods for a free-text food name."""
        return self._match(query, limit, prefix=False)

    def search(self, query: str, limit: int = 20) -> list[Match]:
        """Search-as-you-type: the last word may be a prefix ("pan" -> paneer dishes)."""
        return [m for m in self._match(query, limit, prefix=True) if m.score >= MATCH_THRESHOLD - 15]

    def _match(self, query: str, limit: int, prefix: bool) -> list[Match]:
        q = self.prepare(query)
        if not q:
            return []
        score = self._score
        if not prefix:
            return score(q, limit)
        # A half-typed word can sit mid-way through a spelling fold: "pane" is the start of "paneer",
        # which normalises to "panir". Score the folded reading too and keep each food's best match.
        best: dict[str, Match] = {}
        for variant in _prefix_variants(q):
            for m in score(variant, limit, prefix=True):
                if m.food.code not in best or best[m.food.code].score < m.score:
                    best[m.food.code] = m
        return sorted(best.values(), key=lambda m: (-m.score, len(m.food.name), m.food.code))[:limit]

    def _score(self, q: str, limit: int, prefix: bool = False) -> list[Match]:
        results: dict[str, Match] = {}
        alias_code = self._alias_for(q)
        if alias_code:
            results[alias_code] = Match(self.foods[alias_code], 100.0, q)
        if self.use_index:
            codes = [code for code, _, _ in self.candidates(q, prefix)]
            choices = {i: self._names[i] for code in codes for i in self._name_ids[code]}
            if prefix:  # typeahead also scores aliases, so "chol" finds chole via its alias "chole"
                n = len(self._names)
                for code in codes:
                    choices.update({i: self.index.texts[i] for i in self._doc_ids[code] if i >= n})
        else:
            choices = dict(enumerate(self._names))
        q_words = set(q.split())
        last = q.split()[-1]
        for name, raw, idx in process.extract(q, choices, scorer=fuzz.WRatio, limit=40):
            food = self.foods[self.index.keys[idx]]
            name_words = set(name.split())
            extra = len(name_words - q_words)
            missing_words = q_words - name_words
            if prefix and last in missing_words and any(w.startswith(last) for w in name_words):
                missing_words = missing_words - {last}
            score = raw - EXTRA_WORD_PENALTY * extra - MISSING_WORD_PENALTY * len(missing_words)
            # Cap fuzzy/name matches below 100 so a hand-written alias always wins a tie.
            score = 99.0 if name == q else min(score, 97.0)
            if food.quality_flags:
                score -= FLAGGED_PENALTY
            if food.code not in results or results[food.code].score < score:
                results[food.code] = Match(food, round(score, 1), name)
        ranked = sorted(results.values(), key=lambda m: (-m.score, len(m.food.name), m.food.code))
        return ranked[:limit]


def _prefix_variants(q: str) -> list[str]:
    """q plus, if its last word ends in e/o, the reading where that letter starts an ee/oo fold."""
    head, _, last = q.rpartition(" ")
    out = [q]
    if len(last) >= 3 and last[-1] in "eo" and last[-2] != last[-1]:
        out.append(f"{head} {last[:-1]}{'i' if last[-1] == 'e' else 'u'}".strip())
    return out


def _load_foods(foods_path: Path) -> list[FoodRecord]:
    records: list[dict] = []
    if foods_path.exists():
        records += json.loads(foods_path.read_text(encoding="utf-8"))["foods"]
    records += json.loads((DATA_DIR / "staples.json").read_text(encoding="utf-8"))
    fields = FoodRecord.__dataclass_fields__
    return [
        FoodRecord(
            **{k: v for k, v in r.items() if k in fields and k != "quality_flags"},
            quality_flags=tuple(r.get("quality_flags", ())),
        )
        for r in records
    ]


def _load_aliases() -> dict[str, str]:
    aliases: dict[str, str] = {}
    with (DATA_DIR / "aliases.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            aliases[row["alias"]] = row["code"]
    for staple in json.loads((DATA_DIR / "staples.json").read_text(encoding="utf-8")):
        for alias in staple["aliases"]:
            aliases.setdefault(alias, staple["code"])
    return aliases


@lru_cache
def get_catalog() -> Catalog:
    return Catalog(_load_foods(get_settings().foods_path), _load_aliases())


@lru_cache
def flag_descriptions() -> dict[str, str]:
    """Read once: it is called for every food in every response."""
    path = get_settings().foods_path
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8")).get("flag_text", {})
    return {}
