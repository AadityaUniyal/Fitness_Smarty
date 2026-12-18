"""Rough cost in rupees of one household portion of each plannable food, for the weekly budget.

**These are the developer's estimates, not a price survey.** They aim at the ingredient cost of cooking at home
(or buying the item loose) in a north Indian town in late 2026: dal from about ₹120/kg of dry pulse, paneer about
₹400/kg, chicken about ₹250/kg, milk about ₹60/litre, plus a little for oil, spices and fuel. Prices vary by city
and season, so the budget is a guide, not an accounting. The README lists this as an assumption; edit the table
to match local prices.

Mess dishes cost nothing here (the mess fee is already paid); add-ons a student keeps or buys use this table.
Foods a person logged that are not in the table get the default for their role, per portion.
"""

from __future__ import annotations

PRICE_PER_PORTION: dict[str, float] = {
    # Breakfast
    "BFP045": 15,  # vegetable poha, 1 plate
    "BFP043": 15,  # vegetable upma, 1 plate
    "ASC047": 15,  # meetha daliya, 1 katori
    "USDA173904": 10,  # 40 g dry oats
    "ASC144": 15,  # 2 idli
    "BFP148": 12,  # 1 dosa
    "ASC098": 15,  # 1 aloo paratha
    "USDA172688": 8,  # 2 slices brown bread
    "OSR100": 10,  # 1 besan chilla
    "ASC167": 12,  # sambar, 1 katori
    "USDA173424": 14,  # 2 boiled eggs
    "ASC059": 18,  # 2-egg bhurji
    # Staples and one-pot dishes
    "ASC096": 6,  # 2 roti
    "ASC113": 8,  # 1 katori rice
    "BFP134": 10,  # 1 katori jeera rice
    "BFP144": 18,  # 1 bowl khichdi
    "ASC115": 22,  # 1 plate veg pulao
    # Mains
    "ASC151": 15,  # moong dal
    "ASC155": 15,  # mixed dal
    "ASC157": 12,  # masoor dal
    "OSR139": 25,  # dal makhani
    "ASC165": 18,  # rajma
    "ASC162": 18,  # chole
    "ASC161": 14,  # kala chana
    "ASC163": 14,  # lobia
    "ASC164": 14,  # soyabean curry
    "BFP206": 15,  # soya chunks and peas
    "ASC215": 40,  # palak paneer
    "ASC191": 40,  # matar paneer
    "ASC381": 50,  # paneer tikka
    "ASC171": 15,  # aloo gobi
    "BFP269": 18,  # bhindi
    "ASC240": 60,  # chicken curry
    "ASC246": 60,  # fish curry
    "BFP240": 22,  # egg curry
    "USDA171477": 35,  # roasted chicken breast, 100 g
    "USDA172475": 30,  # tofu, 100 g
    "USDA174275": 6,  # soya chunks, 30 g dry
    # Sides
    "ASC273": 12,  # cucumber raita
    "USDA171284": 12,  # curd, 1 katori
    "ASC260": 10,  # salad
    "USDA170894": 20,  # hung curd, 1 katori
    # Drinks
    "USDA171265": 15,  # milk, 1 glass
    "USDA170872": 13,  # low-fat milk, 1 glass
    "ASC001": 8,  # chai
    "ASC022": 8,  # chaas
    # Fruit
    "USDA173944": 6,  # banana
    "USDA171688": 25,  # apple
    "USDA173044": 10,  # guava
    "USDA169097": 12,  # orange
    "USDA169926": 12,  # papaya, 1 cup
    # Snacks
    "USDA169957": 10,  # moong sprouts
    "ASC259": 15,  # sprouted moong salad
    "USDA173806": 5,  # peanuts, 1 handful
    "USDA170567": 12,  # 10 almonds
    "USDA170149": 30,  # makhana, 30 g
    "BFP439": 20,  # dhokla, 2 pieces
}

ROLE_DEFAULT: dict[str, float] = {
    "staple": 8,
    "onepot": 18,
    "main": 20,
    "side": 12,
    "drink": 10,
    "fruit": 12,
    "snack": 15,
}


def price_of(code: str, role: str) -> float:
    """Rupees for one planner portion of a food: the table's price, else the default for its role."""
    return float(PRICE_PER_PORTION.get(code, ROLE_DEFAULT.get(role, 15)))
