"""How sure we are of one logged entry's calories, as a relative standard deviation.

Two independent sources of error are combined in quadrature:

  portion  - how the amount was given:
               grams or ml typed           10%  (usually eyeballed, sometimes weighed)
               a count ("2 roti")          15%  (sizes vary)
               a household unit (katori)   25%  (vessel sizes vary a lot)
               vague or nothing ("some")   35%
  food     - how the food was picked:
               chosen by the user          5%   (search, plan, repeat, or a corrected parse)
               parser suggestion accepted  10%
               custom food, own calories   15%
             plus 25% when the catalog row has data-quality flags.

These numbers are assumptions, not measurements. They are only used to say how much the body model
should trust one day's intake relative to another, and to show a range next to the total.
"""

from __future__ import annotations

import math

from app.nutrition.parser import _tokenize, read_quantity
from app.nutrition.portions import MASS_UNITS

PORTION_SD = {"mass": 0.10, "count": 0.15, "household": 0.25, "vague": 0.35}
FOOD_SD = {"chosen": 0.05, "parsed": 0.10, "custom": 0.15}
QUALITY_FLAG_SD = 0.25


def portion_kind(portion_text: str) -> str:
    q, _ = read_quantity(_tokenize(portion_text.lower()))
    if q.unit in MASS_UNITS:
        return "mass"
    if q.vague or not q.explicit:
        return "vague"
    if q.unit in (None, "piece", "serving"):
        return "count"
    return "household"


def entry_rel_sd(portion_text: str, food_kind: str, flagged: bool = False) -> float:
    parts = [PORTION_SD[portion_kind(portion_text)], FOOD_SD[food_kind]]
    if flagged:
        parts.append(QUALITY_FLAG_SD)
    return round(math.sqrt(sum(p * p for p in parts)), 3)


def food_kind(food_code: str | None, suggested_code: str | None = None, parsed: bool = False) -> str:
    """'custom' with no catalog code; 'parsed' when the parser's own suggestion was kept; else 'chosen'."""
    if food_code is None:
        return "custom"
    return "parsed" if parsed and suggested_code == food_code else "chosen"


def kcal_sd(kcal: float, portion_text: str, source: str | None, food_code: str | None) -> float:
    """Absolute standard deviation in kcal for one stored entry. Rows saved before sources were recorded
    count as chosen by the user."""
    from app.nutrition.catalog import get_catalog

    food = get_catalog().get(food_code) if food_code else None
    kind = source if source in FOOD_SD else ("custom" if food_code is None else "chosen")
    return round(kcal * entry_rel_sd(portion_text, kind, bool(food and food.quality_flags)), 1)
