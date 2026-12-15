"""Foods Sakhi may suggest to close an iron, calcium or folate gap.

Searching all 1,050 catalog foods would surface fried snacks, sweets (til ladoo is iron-rich, and mostly sugar)
and recipes whose values look wrong, at serving sizes that range from a spoon to a 1 kg pot. So suggestions come
from this hand-picked list of everyday Indian foods, each with one household portion. Nutrients still come from
the food table (INDB or USDA), never from this file; a code missing from the table is skipped.

``max_portions`` caps how much of one food a suggestion can contain: one katori of a curry, but up to two glasses
of milk or two pieces of fruit. ``veg`` is False for eggs, fish and meat.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Suggestable:
    code: str
    portion: str  # how the portion is described to the user
    grams: float
    max_portions: int
    veg: bool = True


KATORI = 150.0  # the app's household katori (portions.py)

SUGGESTABLE: tuple[Suggestable, ...] = (
    # Greens
    Suggestable("ASC215", "1 katori", KATORI, 1),  # palak paneer
    Suggestable("ASC217", "1 katori", KATORI, 1),  # sarson ka saag
    Suggestable("BFP257", "1 katori", KATORI, 1),  # palak aloo
    Suggestable("ASC174", "1 katori", KATORI, 1),  # gajar methi
    Suggestable("ASC175", "1 katori", KATORI, 1),  # aloo methi
    Suggestable("BFP172", "1 katori", KATORI, 1),  # arhar dal with palak
    # Pulses
    Suggestable("ASC162", "1 katori", KATORI, 1),  # chole
    Suggestable("ASC161", "1 katori", KATORI, 1),  # kala chana curry
    Suggestable("ASC165", "1 katori", KATORI, 1),  # rajma
    Suggestable("ASC163", "1 katori", KATORI, 1),  # lobia
    Suggestable("ASC164", "1 katori", KATORI, 1),  # soyabean curry
    Suggestable("OSR143", "1 katori", KATORI, 1),  # kulthi dal
    Suggestable("ASC158", "1 katori", KATORI, 1),  # moth dal
    Suggestable("USDA169957", "1 bowl", 100.0, 2),  # moong sprouts
    Suggestable("ASC259", "1 bowl", KATORI, 1),  # sprouted moong salad
    # Breakfast and snacks
    Suggestable("OSR100", "1 chilla", 52.0, 2),  # besan chilla
    Suggestable("OSR104", "1 thepla", 36.0, 2),  # methi thepla
    Suggestable("ASC474", "2 pieces", 80.0, 1),  # dhokla
    # Dairy
    Suggestable("USDA171284", "1 katori", KATORI, 2),  # curd
    Suggestable("USDA171265", "1 glass", 250.0, 2),  # milk
    Suggestable("BFP321", "1 katori", KATORI, 1),  # palak raita
    Suggestable("ASC273", "1 katori", KATORI, 1),  # cucumber raita
    # Nuts and seeds
    Suggestable("USDA170567", "10 almonds", 12.0, 2),
    Suggestable("USDA173806", "1 handful", 30.0, 1),  # peanuts
    Suggestable("USDA170149", "1 bowl", 30.0, 1),  # makhana
    Suggestable("USDA168191", "2 dates", 16.0, 1),
    # Fruit
    Suggestable("USDA173044", "1 guava", 100.0, 2),
    Suggestable("USDA169097", "1 orange", 130.0, 2),
    Suggestable("USDA169926", "1 cup", 145.0, 1),  # papaya
    # Eggs and fish
    Suggestable("USDA173424", "1 egg", 50.0, 2, veg=False),
    Suggestable("ASC061", "1 omelette", 100.0, 1, veg=False),
    Suggestable("ASC246", "1 katori", KATORI, 1, veg=False),  # fish curry
)
