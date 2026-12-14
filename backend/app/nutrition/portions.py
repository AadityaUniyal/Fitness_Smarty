"""Turn a quantity + household unit into grams for a given food.

Rule order (first that applies wins):
  1. Mass/volume units (g, kg, ml, l) are used as given; ml is treated as grams (density ~1).
  2. No unit, a generic count unit ("piece"), or a unit in the same family as the food's own
     standard serving (e.g. "katori" for a dish served in a katori) -> quantity x serving grams.
     Standard servings come from the data sources (INDB recipe servings, USDA portions).
  3. Any other household unit -> quantity x HOUSEHOLD_GRAMS[unit].
  4. Nothing known -> 100 g, flagged as a low-confidence guess.

HOUSEHOLD_GRAMS are rough everyday sizes, not measurements; they are the main assumption in
this module and are listed in the README so users can judge them.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.nutrition.catalog import FoodRecord

MASS_UNITS = {"g": 1.0, "kg": 1000.0, "ml": 1.0, "l": 1000.0}

# Canonical unit -> family. Units in one family are interchangeable with the food's serving.
UNIT_FAMILY = {
    "katori": "katori",
    "small bowl": "katori",
    "bowl": "bowl",
    "curry bowl": "bowl",
    "soup bowl": "bowl",
    "plate": "plate",
    "small plate": "plate",
    "dish": "plate",
    "shallow dish": "plate",
    "glass": "glass",
    "tall glass": "glass",
    "juice glass": "glass",
    "cup": "cup",
    "tea cup": "cup",
    "tbsp": "tbsp",
    "tablespoon": "tbsp",
    "tsp": "tsp",
    "teaspoon": "tsp",
    "handful": "handful",
    "slice": "slice",
}

HOUSEHOLD_GRAMS = {
    "katori": 150.0,  # standard steel katori, ~150 ml
    "bowl": 250.0,
    "plate": 250.0,  # a plate of rice/pulao
    "glass": 250.0,
    "cup": 150.0,  # tea cup
    "tbsp": 15.0,
    "tsp": 5.0,
    "handful": 30.0,
    "slice": 30.0,
}

COUNT_UNITS = {"piece", "serving"}
SIZE_FACTORS = {"small": 0.7, "medium": 1.0, "large": 1.4}
DEFAULT_GRAMS = 100.0


@dataclass(frozen=True)
class Portion:
    grams: float
    basis: str  # human-readable explanation of how grams were derived
    is_guess: bool


def resolve_grams(food: FoodRecord, quantity: float, unit: str | None, size: str | None = None) -> Portion:
    factor = SIZE_FACTORS.get(size or "medium", 1.0)
    size_note = f" ({size})" if size and size != "medium" else ""

    if unit in MASS_UNITS:
        grams = quantity * MASS_UNITS[unit]
        return Portion(round(grams, 1), f"{_fmt(quantity)} {unit} as entered", False)

    serving_family = UNIT_FAMILY.get(food.serving_unit or "")
    same_family = unit is not None and UNIT_FAMILY.get(unit) is not None and UNIT_FAMILY.get(unit) == serving_family
    uses_serving = unit is None or unit in COUNT_UNITS or unit == food.serving_unit or same_family

    if uses_serving and food.serving_g:
        grams = quantity * food.serving_g * factor
        return Portion(
            round(grams, 1), f"{_fmt(quantity)} x standard {food.serving_unit} ({food.serving_g:g} g){size_note}", False
        )

    family = UNIT_FAMILY.get(unit or "")
    if family in HOUSEHOLD_GRAMS:
        grams = quantity * HOUSEHOLD_GRAMS[family] * factor
        return Portion(
            round(grams, 1), f"{_fmt(quantity)} x {family} (~{HOUSEHOLD_GRAMS[family]:g} g each){size_note}", True
        )

    grams = quantity * DEFAULT_GRAMS * factor
    return Portion(round(grams, 1), f"No standard portion known; assumed {_fmt(quantity)} x 100 g", True)


def _fmt(x: float) -> str:
    return f"{x:g}"
