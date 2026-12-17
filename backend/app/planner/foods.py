"""Everyday foods the meal planner may use, each with one household portion and its place in a meal.

As with Sakhi's suggestions (app/her/foods.py), the planner does not search all 1,050 catalog foods: that
would surface sweets, fried snacks and recipes with odd serving sizes. Nutrients always come from the food
table (INDB or USDA), never from this file; a code missing from the table, or carrying a data-quality flag, is
skipped. Foods a person has logged are added to this list by app/planner/service.py.

``role`` says how a food can be combined (see ``MEAL_RULES`` in optimise.py):

- ``staple``: roti, rice, bread, idli; at lunch and dinner it comes with a ``main``.
- ``onepot``: a dish eaten on its own, such as poha, upma, khichdi or pulao.
- ``main``: dal, curry, eggs, paneer or chicken.
- ``side``: raita, curd, salad.
- ``drink``, ``fruit``, ``snack``.

``max_level`` caps the portion multiple (the planner uses 0.5, 1, 1.5 or 2 portions). ``veg`` is False for
eggs, fish and meat.
"""

from __future__ import annotations

from dataclasses import dataclass

KATORI = 150.0  # the app's household katori (app/nutrition/portions.py)

BREAKFAST, LUNCH, SNACK, DINNER = "breakfast", "lunch", "snack", "dinner"
MEALS = (BREAKFAST, LUNCH, SNACK, DINNER)
MAIN_MEALS = (LUNCH, DINNER)


@dataclass(frozen=True)
class Plannable:
    code: str
    portion: str  # how one portion is described to the user
    grams: float
    role: str
    meals: tuple[str, ...]
    max_level: float = 2.0
    veg: bool = True


PLANNABLE: tuple[Plannable, ...] = (
    # Breakfast
    Plannable("BFP045", "1 plate", KATORI, "onepot", (BREAKFAST,)),  # vegetable poha
    Plannable("BFP043", "1 plate", KATORI, "onepot", (BREAKFAST,)),  # vegetable upma
    Plannable("ASC047", "1 katori", KATORI, "onepot", (BREAKFAST,)),  # meetha daliya
    Plannable("USDA173904", "40 g dry oats", 40.0, "onepot", (BREAKFAST,)),
    Plannable("ASC144", "2 idli", 50.0, "staple", (BREAKFAST,)),
    Plannable("BFP148", "1 dosa", 36.0, "staple", (BREAKFAST,)),
    Plannable("ASC098", "1 paratha", 93.0, "staple", (BREAKFAST,), max_level=1.5),  # aloo paratha
    Plannable("USDA172688", "2 slices", 64.0, "staple", (BREAKFAST,)),  # brown bread
    Plannable("OSR100", "1 chilla", 52.0, "staple", (BREAKFAST,)),  # besan chilla
    Plannable("ASC167", "1 katori", KATORI, "main", (BREAKFAST, LUNCH, DINNER)),  # sambar
    Plannable("USDA173424", "2 eggs", 100.0, "main", (BREAKFAST, SNACK), veg=False),  # boiled egg
    Plannable("ASC059", "2-egg bhurji", 140.0, "main", (BREAKFAST,), max_level=1.5, veg=False),
    # Lunch and dinner: staples and one-pot dishes
    Plannable("ASC096", "2 roti", 72.0, "staple", MAIN_MEALS),
    Plannable("ASC113", "1 katori rice", KATORI, "staple", MAIN_MEALS),
    Plannable("BFP134", "1 katori jeera rice", KATORI, "staple", MAIN_MEALS),
    Plannable("BFP144", "1 bowl khichdi", 250.0, "onepot", MAIN_MEALS),
    Plannable("ASC115", "1 plate veg pulao", 200.0, "onepot", MAIN_MEALS),
    # Mains
    Plannable("ASC151", "1 katori", KATORI, "main", MAIN_MEALS),  # moong dal
    Plannable("ASC155", "1 katori", KATORI, "main", MAIN_MEALS),  # mixed dal
    Plannable("ASC157", "1 katori", KATORI, "main", MAIN_MEALS),  # masoor dal
    Plannable("OSR139", "1 katori", KATORI, "main", MAIN_MEALS, max_level=1.0),  # dal makhani
    Plannable("ASC165", "1 katori", KATORI, "main", MAIN_MEALS),  # rajma
    Plannable("ASC162", "1 katori", KATORI, "main", MAIN_MEALS),  # chole
    Plannable("ASC161", "1 katori", KATORI, "main", MAIN_MEALS),  # kala chana
    Plannable("ASC163", "1 katori", KATORI, "main", MAIN_MEALS),  # lobia
    Plannable("ASC164", "1 katori", KATORI, "main", MAIN_MEALS),  # soyabean curry
    Plannable("BFP206", "1 katori", KATORI, "main", MAIN_MEALS),  # soya chunks and peas
    Plannable("ASC215", "1 katori", KATORI, "main", MAIN_MEALS),  # palak paneer
    Plannable("ASC191", "1 katori", KATORI, "main", MAIN_MEALS),  # matar paneer
    Plannable("ASC381", "1 plate", KATORI, "main", MAIN_MEALS),  # paneer tikka
    Plannable("ASC171", "1 katori", KATORI, "main", MAIN_MEALS, max_level=1.0),  # aloo gobi
    Plannable("BFP269", "1 katori", KATORI, "main", MAIN_MEALS, max_level=1.0),  # bhindi
    Plannable("ASC240", "1 katori", KATORI, "main", MAIN_MEALS, veg=False),  # chicken curry
    Plannable("ASC246", "1 katori", KATORI, "main", MAIN_MEALS, veg=False),  # fish curry
    Plannable("BFP240", "1 katori", KATORI, "main", MAIN_MEALS, veg=False),  # egg curry
    Plannable("USDA171477", "100 g", 100.0, "main", MAIN_MEALS, veg=False),  # roasted chicken breast
    # Plain vegetarian protein (USDA; added 17 December 2026 because vegetarian plans fell short on protein).
    # Raw values: cooking oil isn't included, which the portion text says.
    Plannable("USDA172475", "100 g, as bhurji or curry (oil extra)", 100.0, "main", (BREAKFAST, LUNCH, DINNER)),
    Plannable("USDA174275", "30 g dry, soaked and cooked (oil extra)", 30.0, "main", MAIN_MEALS, max_level=1.5),
    # Sides
    Plannable("ASC273", "1 katori", KATORI, "side", MAIN_MEALS),  # cucumber raita
    Plannable("USDA171284", "1 katori", KATORI, "side", (BREAKFAST, LUNCH, SNACK, DINNER)),  # curd
    Plannable("ASC260", "1 bowl", 100.0, "side", MAIN_MEALS, max_level=1.0),  # salad
    Plannable("USDA170894", "1 katori", KATORI, "side", (BREAKFAST, LUNCH, SNACK, DINNER)),  # hung curd, nonfat
    # Drinks
    Plannable("USDA171265", "1 glass", 250.0, "drink", (BREAKFAST, SNACK)),  # milk
    Plannable("USDA170872", "1 glass", 250.0, "drink", (BREAKFAST, SNACK)),  # low-fat milk, like double-toned
    Plannable("ASC001", "1 cup", 150.0, "drink", (BREAKFAST, SNACK), max_level=1.0),  # chai
    Plannable("ASC022", "1 glass", 250.0, "drink", (LUNCH, SNACK), max_level=1.0),  # salted lassi / chaas
    # Fruit
    Plannable("USDA173944", "1 banana", 118.0, "fruit", (BREAKFAST, SNACK)),
    Plannable("USDA171688", "1 apple", 182.0, "fruit", (BREAKFAST, SNACK), max_level=1.0),
    Plannable("USDA173044", "1 guava", 100.0, "fruit", (SNACK,)),
    Plannable("USDA169097", "1 orange", 130.0, "fruit", (SNACK,)),
    Plannable("USDA169926", "1 cup papaya", 145.0, "fruit", (BREAKFAST, SNACK), max_level=1.0),
    # Snacks
    Plannable("USDA169957", "1 bowl", 100.0, "snack", (SNACK,)),  # moong sprouts
    Plannable("ASC259", "1 bowl", KATORI, "snack", (SNACK,), max_level=1.0),  # sprouted moong salad
    Plannable("USDA173806", "1 handful", 30.0, "snack", (SNACK,), max_level=1.0),  # peanuts
    Plannable("USDA170567", "10 almonds", 12.0, "snack", (BREAKFAST, SNACK)),
    Plannable("USDA170149", "1 bowl", 30.0, "snack", (SNACK,)),  # makhana
    Plannable("BFP439", "2 pieces", 80.0, "snack", (SNACK,)),  # dhokla
)

# Mess mode (eval/MESS_PROTOCOL.md): things a hostel student can keep in their room or buy nearby, offered next to
# what the mess served. The snack in mess mode is planned from these only.
ADDONS: tuple[Plannable, ...] = (
    # One meal each, with a cap, so no add-on appears twice in a day (eval/MESS_PROTOCOL.md, deviation 1).
    Plannable("USDA171265", "1 glass", 250.0, "drink", (BREAKFAST,), max_level=1.5),  # milk
    Plannable("USDA173424", "2 boiled eggs", 100.0, "main", (BREAKFAST,), max_level=1.5, veg=False),
    Plannable("USDA171284", "1 katori", KATORI, "side", (LUNCH,), max_level=1.0),  # curd
    Plannable("USDA173944", "1 banana", 118.0, "fruit", (SNACK,)),
    Plannable("USDA173806", "1 handful", 30.0, "snack", (SNACK,), max_level=1.0),  # peanuts
    Plannable("USDA169957", "1 bowl", 100.0, "snack", (SNACK,), max_level=1.0),  # moong sprouts
    Plannable("USDA170894", "1 katori", KATORI, "side", (SNACK,), max_level=1.0),  # hung curd, nonfat
)

# Roles for foods a person logged that are not in PLANNABLE, guessed from the catalog name. Anything else is
# treated as a ``main`` and offered only at the meals where the person ate it.
ROLE_WORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("staple", ("roti", "chapati", "phulka", "paratha", "parantha", "naan", "bread", "idli", "dosa", "puri")),
    ("onepot", ("khichdi", "khichri", "pulao", "biryani", "poha", "upma", "daliya", "fried rice", "oats")),
    ("drink", ("tea", "chai", "coffee", "milk", "lassi", "buttermilk", "juice", "shake")),
    ("side", ("raita", "curd", "yogurt", "dahi", "salad")),
    (
        "fruit",
        ("banana", "apple", "orange", "guava", "papaya", "mango", "grapes", "pear", "watermelon", "pomegranate"),
    ),
    ("snack", ("almond", "peanut", "makhana", "sprouts", "biscuit", "dhokla", "chana", "nuts")),
)


def guess_role(name: str) -> str:
    lower = name.lower()
    for role, words in ROLE_WORDS:
        if any(w in lower for w in words):
            return role
    return "main"
