"""In-memory food catalog and name matching.

Foods come from two sources (see nutrition_data/):
  * INDB recipes (generated/foods.json, built by build_food_db.py)
  * USDA staples (staples.json, committed)
plus hand-written colloquial aliases (aliases.csv), e.g. "chawal" -> boiled rice.

Matching is deterministic: exact alias -> exact name -> fuzzy (rapidfuzz) with penalties for
extra words and for foods carrying data-quality flags. No ML model, so every match can be
explained and the behaviour is pinned by eval/parser_eval.jsonl.
"""

from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from rapidfuzz import fuzz, process

from app.config import get_settings

DATA_DIR = Path(__file__).resolve().parents[2] / "nutrition_data"
MATCH_THRESHOLD = 78.0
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

    def nutrients_for(self, grams: float) -> dict[str, float]:
        f = grams / 100
        return {
            "kcal": round(self.kcal_100g * f, 1),
            "protein_g": round(self.protein_100g * f, 1),
            "carbs_g": round(self.carbs_100g * f, 1),
            "fat_g": round(self.fat_100g * f, 1),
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
    def __init__(self, foods: list[FoodRecord], aliases: dict[str, str]):
        self.foods = {f.code: f for f in foods}
        self.aliases = {normalize(a): code for a, code in aliases.items() if code in self.foods}
        self._names: list[str] = []
        self._codes: list[str] = []
        for f in foods:
            for variant in name_variants(f.name):
                self._names.append(variant)
                self._codes.append(f.code)
        self._vocab = {w for name in [*self._names, *self.aliases] for w in name.split()}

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

    def _alias_for(self, q: str) -> str | None:
        if q in self.aliases:
            return self.aliases[q]
        core = " ".join(w for w in q.split() if w not in GENERIC_WORDS)
        return self.aliases.get(core)

    def match(self, query: str, limit: int = 5) -> list[Match]:
        """Ranked candidate foods for a free-text food name."""
        q = self._fold_plurals(normalize(query))
        if not q:
            return []
        results: dict[str, Match] = {}
        alias_code = self._alias_for(q)
        if alias_code:
            results[alias_code] = Match(self.foods[alias_code], 100.0, q)
        q_words = set(q.split())
        for name, raw, idx in process.extract(q, self._names, scorer=fuzz.WRatio, limit=40):
            food = self.foods[self._codes[idx]]
            extra = len(set(name.split()) - q_words)
            missing = len(q_words - set(name.split()))
            score = raw - EXTRA_WORD_PENALTY * extra - MISSING_WORD_PENALTY * missing
            # Cap fuzzy/name matches below 100 so a hand-written alias always wins a tie.
            score = 99.0 if name == q else min(score, 97.0)
            if food.quality_flags:
                score -= FLAGGED_PENALTY
            if food.code not in results or results[food.code].score < score:
                results[food.code] = Match(food, round(score, 1), name)
        ranked = sorted(results.values(), key=lambda m: (-m.score, len(m.food.name)))
        return ranked[:limit]

    def search(self, query: str, limit: int = 20) -> list[Match]:
        return [m for m in self.match(query, limit=limit) if m.score >= MATCH_THRESHOLD - 15]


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


def flag_descriptions() -> dict[str, str]:
    path = get_settings().foods_path
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8")).get("flag_text", {})
    return {}
