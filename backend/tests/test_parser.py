"""Parser and portion rules, using a small fixture catalog (made-up values, not real nutrition data)."""

import pytest

from app.nutrition.catalog import Catalog, FoodRecord, name_variants, normalize
from app.nutrition.parser import parse_meal, split_items
from app.nutrition.portions import HOUSEHOLD_GRAMS, resolve_grams


def food(code, name, kcal=100.0, unit=None, grams=None, flags=()):
    return FoodRecord(
        code=code,
        name=name,
        kcal_100g=kcal,
        protein_100g=5,
        carbs_100g=15,
        fat_100g=2,
        fibre_100g=1,
        serving_unit=unit,
        serving_g=grams,
        source="fixture",
        quality_flags=flags,
    )


ROTI = food("R1", "Chapati/Roti", 200, "chapati", 40)
DAL = food("D1", "Washed moong dal (Dhuli moong ki dal)", 50, "bowl", 250)
RICE = food("C1", "Boiled rice (Uble chawal)", 120, "plate", 300)
POHA_CURD = food("P2", "Poha with curd (Poha aur dahi)", 150)
CURD = food("Y1", "Curd", 60, "bowl", 200)
FRIED = food("F1", "Poori", 700, "poori", 120, flags=("frying_oil_overcounted",))


@pytest.fixture
def catalog():
    return Catalog(
        [ROTI, DAL, RICE, POHA_CURD, CURD, FRIED],
        {"roti": "R1", "dal": "D1", "chawal": "C1", "dahi": "Y1", "curd": "Y1"},
    )


def test_normalize_folds_spelling_and_plurals():
    assert normalize("Chaawal!") == "chawal"
    assert normalize("rotis") == "roti"
    assert normalize("glass") == "glass"


def test_name_variants_expand_slashes_and_local_names():
    assert name_variants("Semolina upma (Suji/Rava upma)") == ["semolina upma", "suji upma", "rava upma"]
    assert "plain paratha" in name_variants("Plain parantha/paratha")


def test_split_on_hinglish_conjunctions():
    assert split_items("2 roti, dal aur chawal + dahi") == ["2 roti", "dal", "chawal", "dahi"]


@pytest.mark.parametrize(
    "text,qty,unit",
    [
        ("2 roti", 2, None),
        ("ek katori dal", 1, "katori"),
        ("dedh plate chawal", 1.5, "plate"),
        ("1/2 katori dal", 0.5, "katori"),
        ("roti x3", 3, None),
        ("200g dal", 200, "g"),
        ("dal 2 bowls", 2, "bowl"),
        (".5 katori dal", 0.5, "katori"),  # was read as 5: the leading point was stripped
        ("2½ roti", 2.5, None),  # was 1: the ½ glued to the 2 was ignored
        ("½ roti", 0.5, None),
        ("2 roti.", 2, None),
    ],
)
def test_quantities_and_units(catalog, text, qty, unit):
    [item] = parse_meal(text, catalog)
    assert item.quantity == pytest.approx(qty)
    assert item.unit == unit


@pytest.mark.parametrize("text", ["1/0 roti", "1" + "0" * 400 + " roti"])
def test_impossible_numbers_do_not_crash(catalog, text):
    parse_meal(text, catalog)  # raised ZeroDivisionError / OverflowError before


def test_count_uses_standard_serving(catalog):
    [item] = parse_meal("3 roti", catalog)
    assert item.grams == 120 and item.nutrients["kcal"] == 240
    assert item.confidence == "high"


def test_household_unit_not_matching_serving_uses_rough_size(catalog):
    [item] = parse_meal("1 katori dal", catalog)  # dal's own serving is a bowl, not a katori
    assert item.grams == HOUSEHOLD_GRAMS["katori"]
    assert item.confidence == "medium"


def test_vague_amount_lowers_confidence(catalog):
    [item] = parse_meal("thoda chawal", catalog)
    assert item.quantity == 0.5 and item.confidence != "high"
    assert any("Vague" in n for n in item.notes)


def test_unknown_food_is_reported_not_guessed(catalog):
    [item] = parse_meal("2 momos", catalog)
    assert item.food is None and item.confidence == "none" and item.nutrients["kcal"] == 0


def test_with_splits_two_foods_but_keeps_known_dishes(catalog):
    assert [i.food.code for i in parse_meal("2 roti with dahi", catalog)] == ["R1", "Y1"]
    assert [i.food.code for i in parse_meal("poha with curd", catalog)] == ["P2"]


def test_combo_expands_into_parts(catalog):
    items = parse_meal("2 plate dal chawal", catalog)
    assert [(i.food.code, i.quantity, i.unit) for i in items] == [("D1", 2, None), ("C1", 2, None)]


def test_bare_count_on_a_combo_counts_the_piece_part_only(catalog):
    # "3 roti dal" is three rotis and one bowl of dal, not three bowls of dal.
    items = parse_meal("3 roti dal", catalog)
    assert [(i.food.code, i.quantity) for i in items] == [("R1", 3), ("D1", 1)]
    assert items[1].grams == pytest.approx(250)
    items = parse_meal("teen dal roti", catalog)
    assert [(i.food.code, i.quantity) for i in items] == [("D1", 1), ("R1", 3)]


def test_combo_without_a_piece_part_scales_every_part(catalog):
    items = parse_meal("2 dal chawal", catalog)
    assert [(i.food.code, i.quantity) for i in items] == [("D1", 2), ("C1", 2)]


def test_flagged_food_is_low_confidence(catalog):
    [item] = parse_meal("1 poori", catalog)
    assert item.food.code == "F1" and item.confidence == "low"


def test_mass_units_are_taken_as_given():
    portion = resolve_grams(DAL, 1.5, "kg")
    assert portion.grams == 1500 and not portion.is_guess


def test_size_words_scale_portion(catalog):
    [item] = parse_meal("2 badi roti", catalog)
    assert item.grams == pytest.approx(2 * 40 * 1.4)
