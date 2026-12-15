"""Parse a meal written the way people in India actually type it.

    "2 roti, 1 katori dal aur thoda chawal"
    "ek glass doodh"   "dedh plate poha"   "200g paneer curry"   "chai x2"

Pipeline per item: split the text into items -> read quantity, size and unit -> match the rest
against the food catalog -> convert to grams -> nutrients. Every guess is surfaced in `notes`
and lowers `confidence`, so the UI can ask the user to check instead of silently inventing data.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from fractions import Fraction

from app.nutrition.catalog import MATCH_THRESHOLD, Catalog, FoodRecord, Match, normalize
from app.nutrition.portions import resolve_grams

SPLIT_RE = re.compile(r"\s*(?:,|;|\+|&|\n|\band\b|\baur\b|\bor\b|\bthen\b|\bplus\b)\s*", re.IGNORECASE)

NUMBER_WORDS = {
    "a": 1,
    "an": 1,
    "one": 1,
    "ek": 1,
    "two": 2,
    "do": 2,
    "three": 3,
    "teen": 3,
    "tin": 3,
    "four": 4,
    "char": 4,
    "chaar": 4,
    "five": 5,
    "panch": 5,
    "paanch": 5,
    "six": 6,
    "chhe": 6,
    "che": 6,
    "seven": 7,
    "saat": 7,
    "eight": 8,
    "aath": 8,
    "nine": 9,
    "nau": 9,
    "ten": 10,
    "das": 10,
    "half": 0.5,
    "aadha": 0.5,
    "aadhi": 0.5,
    "adha": 0.5,
    "adhi": 0.5,
    "dedh": 1.5,
    "dhedh": 1.5,
    "dhai": 2.5,
    "dhaai": 2.5,
    "dhaee": 2.5,
    "sawa": 1.25,
    "double": 2,
    "quarter": 0.25,
}
VAGUE_WORDS = {
    "thoda": 0.5,
    "thodi": 0.5,
    "thode": 0.5,
    "little": 0.5,
    "some": 1.0,
    "zyada": 1.5,
    "jyada": 1.5,
    "extra": 1.5,
    "bahut": 1.5,
    "lot": 1.5,
}
SIZE_WORDS = {
    "small": "small",
    "chhota": "small",
    "chhoti": "small",
    "choti": "small",
    "chota": "small",
    "medium": "medium",
    "big": "large",
    "large": "large",
    "bada": "large",
    "badi": "large",
    "bara": "large",
    "bari": "large",
    "full": "large",
}

# Spoken unit -> canonical unit understood by portions.py
UNIT_WORDS = {
    "g": "g",
    "gm": "g",
    "gms": "g",
    "gram": "g",
    "grams": "g",
    "gr": "g",
    "kg": "kg",
    "ml": "ml",
    "l": "l",
    "ltr": "l",
    "litre": "l",
    "liter": "l",
    "katori": "katori",
    "katora": "katori",
    "kator": "katori",
    "katoris": "katori",
    "katoriyan": "katori",
    "bowl": "bowl",
    "bowls": "bowl",
    "plate": "plate",
    "plates": "plate",
    "plateful": "plate",
    "thali": "plate",
    "glass": "glass",
    "glasses": "glass",
    "gilas": "glass",
    "cup": "cup",
    "cups": "cup",
    "mug": "cup",
    "piece": "piece",
    "pieces": "piece",
    "pc": "piece",
    "pcs": "piece",
    "nos": "piece",
    "no": "piece",
    "slice": "slice",
    "slices": "slice",
    "tbsp": "tbsp",
    "tablespoon": "tbsp",
    "tablespoons": "tbsp",
    "chammach": "tbsp",
    "chamach": "tbsp",
    "chamcha": "tbsp",
    "spoon": "tbsp",
    "spoons": "tbsp",
    "tsp": "tsp",
    "teaspoon": "tsp",
    "teaspoons": "tsp",
    "handful": "handful",
    "mutthi": "handful",
    "serving": "serving",
    "servings": "serving",
    "portion": "serving",
}
FILLER_WORDS = {"of", "ka", "ki", "ke", "wala", "wali", "some", "with", "x"}
NUM_RE = re.compile(r"^(\d*\.\d+|\d+(?:\.\d+)?|\d+/\d+|\d*[½¼¾])$")  # ".5", "1.5", "1/2", "2½"
GLUED_RE = re.compile(r"^(\d+(?:\.\d+)?)([a-z]+)$")  # "200g", "2pc", "2x"
TIMES_RE = re.compile(r"^x(\d+(?:\.\d+)?)$")  # "x2"
UNICODE_FRACTIONS = {"½": 0.5, "¼": 0.25, "¾": 0.75}
WITH_RE = re.compile(r"\s+(?:with|ke saath|ke sath|saath|sath)\s+", re.IGNORECASE)
KEEP_WHOLE_SCORE = 95.0

# Everyday combos that are really two dishes. Quantity applies as servings of each part.
COMBOS = {
    "rajma chawal": ["rajma", "chawal"],
    "dal chawal": ["dal", "chawal"],
    "chole chawal": ["chole", "chawal"],
    "kadhi chawal": ["kadhi", "chawal"],
    "sambar chawal": ["sambar", "chawal"],
    "sambar rice": ["sambar", "rice"],
    "chole bhature": ["chole", "bhatura"],
    "chole bhatura": ["chole", "bhatura"],
    "idli sambar": ["idli", "sambar"],
    "dosa sambar": ["dosa", "sambar"],
    "dal roti": ["dal", "roti"],
    "roti dal": ["roti", "dal"],
    "puri sabzi": ["poori", "aloo sabzi"],
    "poori sabzi": ["poori", "aloo sabzi"],
    "puri bhaji": ["poori", "aloo sabzi"],
    "chai biscuit": ["chai", "marie biscuit"],
    "bread butter": ["bread", "butter"],
    "bread omelette": ["bread", "omelette"],
}
# Combo parts eaten by the piece. A bare count on a combo with one of these ("3 idli sambar",
# "2 chole bhature") counts that part only; the other part is one serving. "2 plate ..." still means
# two servings of every part.
PIECE_PARTS = {"idli", "dosa", "bhatura", "roti", "poori", "bread"}


@dataclass
class ParsedItem:
    text: str
    quantity: float
    unit: str | None
    size: str | None
    food: FoodRecord | None
    match_score: float
    grams: float
    nutrients: dict[str, float]
    confidence: str
    notes: list[str] = field(default_factory=list)
    alternatives: list[Match] = field(default_factory=list)


def split_items(text: str) -> list[str]:
    return [part.strip() for part in SPLIT_RE.split(text) if part and part.strip()]


def _to_number(token: str) -> float | None:
    if not NUM_RE.match(token):
        return None
    try:
        if token[-1] in UNICODE_FRACTIONS:
            return float(token[:-1] or 0) + UNICODE_FRACTIONS[token[-1]]
        value = float(Fraction(token))
    except (ZeroDivisionError, OverflowError):  # "1/0", or hundreds of digits
        return None
    return value if math.isfinite(value) else None


def _tokenize(text: str) -> list[str]:
    tokens = []
    for raw in re.findall(r"[\w½¼¾/.]+", text.lower()):
        glued = GLUED_RE.match(raw)
        times = TIMES_RE.match(raw)
        if times:
            tokens += ["x", times.group(1)]
        elif glued and glued.group(2) in UNIT_WORDS:
            tokens += [glued.group(1), glued.group(2)]
        elif glued and glued.group(2) == "x":
            tokens += [glued.group(1), "x"]
        else:
            # Drop sentence dots ("roti."), but keep the point of a leading decimal (".5" is half, not 5).
            token = raw.rstrip(".")
            tokens.append(token if NUM_RE.match(token) else token.lstrip("."))
    return [t for t in tokens if t]


@dataclass
class _Quantity:
    value: float = 1.0
    explicit: bool = False
    vague: bool = False
    unit: str | None = None
    size: str | None = None


def read_quantity(tokens: list[str], keep: frozenset[str] = frozenset()) -> tuple[_Quantity, list[str]]:
    """Pull quantity/size/unit words out of an item, wherever they appear; return the leftover food words.

    Words in `keep` are left in the food words even if they are normally filler.
    """
    q = _Quantity()
    rest: list[str] = []
    multiplier = 1.0
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        num = _to_number(tok)
        if num is not None and not q.explicit:
            q.value, q.explicit = num, True
        elif tok == "x" and i + 1 < len(tokens) and _to_number(tokens[i + 1]) is not None:
            multiplier = _to_number(tokens[i + 1]) or 1.0
            i += 1
        elif tok in NUMBER_WORDS and not q.explicit and (tok not in {"a", "an", "do"} or i == 0):
            q.value, q.explicit = float(NUMBER_WORDS[tok]), True
        elif tok in VAGUE_WORDS and not q.explicit:
            q.value, q.vague = VAGUE_WORDS[tok], True
        elif tok in SIZE_WORDS and q.size is None:
            q.size = SIZE_WORDS[tok]
        elif tok in UNIT_WORDS and q.unit is None and (q.explicit or q.vague or i == 0 or tok not in {"no", "l"}):
            q.unit = UNIT_WORDS[tok]
        elif tok in FILLER_WORDS and tok not in keep:
            pass
        else:
            rest.append(tok)
        i += 1
    if multiplier != 1.0:
        q.value *= multiplier
        q.explicit = True
    return q, rest


def parse_item(text: str, catalog: Catalog) -> ParsedItem:
    # An item still containing "with" was kept whole by _expand because the full name (with "with")
    # matched a dish such as "Poha with curd"; match that same string rather than "poha curd".
    keep = frozenset({"with"}) if WITH_RE.search(text) else frozenset()
    quantity, food_words = read_quantity(_tokenize(text), keep=keep)
    food_text = " ".join(food_words)
    matches = catalog.match(food_text, limit=4) if food_text else []
    notes: list[str] = []

    if not matches or matches[0].score < MATCH_THRESHOLD:
        return ParsedItem(
            text=text,
            quantity=quantity.value,
            unit=quantity.unit,
            size=quantity.size,
            food=None,
            match_score=matches[0].score if matches else 0.0,
            grams=0.0,
            nutrients={"kcal": 0.0, "protein_g": 0.0, "carbs_g": 0.0, "fat_g": 0.0},
            confidence="none",
            notes=[f'Could not find "{food_text or text}" in the food database.'],
            alternatives=matches[:3],
        )

    best = matches[0]
    portion = resolve_grams(best.food, quantity.value, quantity.unit, quantity.size)
    notes.append(portion.basis)
    if not quantity.explicit and not quantity.vague:
        notes.append("No amount given, so 1 serving was assumed.")
    if quantity.vague:
        notes.append("Vague amount, estimated as a fraction of a serving.")
    if normalize(food_text) != best.matched_on:
        notes.append(f'Matched "{food_text}" to {best.food.name}.')

    confidence = "high"
    if best.score < 90 or portion.is_guess or quantity.vague:
        confidence = "medium"
    if best.score < 80 or best.food.quality_flags or (portion.is_guess and quantity.vague):
        confidence = "low"

    return ParsedItem(
        text=text,
        quantity=quantity.value,
        unit=quantity.unit,
        size=quantity.size,
        food=best.food,
        match_score=best.score,
        grams=portion.grams,
        nutrients=best.food.nutrients_for(portion.grams),
        confidence=confidence,
        notes=notes,
        alternatives=matches[1:4],
    )


def _expand(item: str, catalog: Catalog) -> list[str]:
    """Split 'X with Y' and known combos ('rajma chawal') into separate items."""
    quantity, food_words = read_quantity(_tokenize(item))
    if WITH_RE.search(item):
        _, words_with = read_quantity(_tokenize(item), keep=frozenset({"with"}))
        whole = catalog.match(" ".join(words_with), limit=1)
        if not (whole and whole[0].score >= KEEP_WHOLE_SCORE):  # e.g. "poha with curd" is one INDB dish
            return [part for chunk in WITH_RE.split(item) for part in _expand(chunk, catalog)]
    food_text = normalize(" ".join(food_words))
    if food_text in COMBOS:
        parts = COMBOS[food_text]
        pieces = [part for part in parts if part in PIECE_PARTS]
        if quantity.explicit and quantity.unit in (None, "piece") and len(pieces) == 1:
            return [f"{quantity.value:g} {part}" if part in pieces else part for part in parts]
        servings = f"{quantity.value:g} " if quantity.explicit or quantity.vague else ""
        return [f"{servings}{part}" for part in parts]
    return [item]


def parse_meal(text: str, catalog: Catalog) -> list[ParsedItem]:
    items = [part for item in split_items(text) for part in _expand(item, catalog)]
    return [parse_item(item, catalog) for item in items]
