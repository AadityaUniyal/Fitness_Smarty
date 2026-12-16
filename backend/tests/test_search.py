"""Trigram index and search-as-you-type (fixture catalog; made-up nutrition values)."""

import pytest

from app.nutrition.catalog import MATCH_THRESHOLD, Catalog, FoodRecord, get_catalog, name_variants
from app.nutrition.index import TrigramIndex, trigrams


def food(code, name, source="fixture", flags=()):
    return FoodRecord(code, name, 100, 5, 15, 2, 1, None, None, source, flags)


FOODS = [
    food("P1", "Paneer curry"),
    food("P2", "Palak paneer"),
    food("P3", "Paneer shaslik/tikka"),
    food("C1", "Chickpeas curry (Safed channa curry)"),
    food("R1", "Boiled rice (Uble chawal)"),
    food("R2", "Chapati/Roti"),
    food("K1", "Pancake"),
    food("D1", "Washed moong dal (Dhuli moong ki dal)"),
    food("S1", "Sambar"),
    food("B1", "Okra fry (Bhindi fry)"),
]
ALIASES = {"chole": "C1", "chawal": "R1", "rice": "R1", "roti": "R2", "dal": "D1"}


@pytest.fixture
def catalog():
    return Catalog(FOODS, ALIASES)


def test_trigrams_pad_word_boundaries_and_leave_prefix_open():
    assert trigrams("dal") == ["  d", " da", "dal", "al "]
    assert trigrams("dal", prefix=True) == ["  d", " da", "dal"]
    assert trigrams("aloo gobi", prefix=True)[-1] == "obi"  # only the last word is left open


def test_every_name_and_alias_retrieves_its_own_food(catalog):
    for f in FOODS:
        for variant in name_variants(f.name):
            assert f.code in [c for c, _, _ in catalog.candidates(variant)], variant
    for alias, code in ALIASES.items():
        assert code in [c for c, _, _ in catalog.candidates(alias)], alias


def test_index_tolerates_typos_and_returns_scores_in_order():
    index = TrigramIndex([("boiled rice", "R1"), ("uble chawal", "R1"), ("chapati", "R2"), ("sambar", "S1")])
    found = index.candidates("chawl", k=2)
    assert found[0][0] == "R1"
    assert [s for _, s, _ in found] == sorted((s for _, s, _ in found), reverse=True)
    assert index.candidates("zzzz", k=5) == []


def test_index_candidates_are_deterministic():
    a = Catalog(FOODS, ALIASES)
    b = Catalog(list(FOODS), dict(ALIASES))
    for q in ["pan", "curry", "dal", "chapati roti", "x"]:
        assert a.index.candidates(q, k=5) == b.index.candidates(q, k=5) == a.index.candidates(q, k=5)


@pytest.mark.parametrize("prefix,expected", [("pan", "P"), ("pane", "P"), ("chol", "C1"), ("bhin", "B1")])
def test_search_as_you_type(catalog, prefix, expected):
    codes = [m.food.code for m in catalog.search(prefix, limit=5)]
    assert any(c.startswith(expected) for c in codes), (prefix, codes)


def test_index_does_not_change_handtuned_answers():
    # Foods sharing no trigram with the query never become candidates; they only ever scored
    # far below the search cut-off, so compare what a user could see.
    with_index = Catalog(FOODS, ALIASES, use_index=True)
    without = Catalog(FOODS, ALIASES, use_index=False)
    cut = MATCH_THRESHOLD - 15
    for q in ["paneer", "chawal", "dal", "palak panir", "safed chana", "momos", "rotis", "pankake"]:
        assert [(m.food.code, m.score) for m in with_index.match(q, 3) if m.score >= cut] == [
            (m.food.code, m.score) for m in without.match(q, 3) if m.score >= cut
        ]


def test_staples_only_catalog_still_works():
    # Tests run without the INDB table (see conftest.py): USDA staples + aliases only.
    catalog = get_catalog()
    assert catalog.match("doodh")[0].food.code == "USDA171265"
    assert catalog.search("bana")[0].food.code == "USDA173944"


def test_ips_stage2_ranker_learns_from_debiased_examples():
    from app.nutrition.ranker import RankExample, extract_features, fit_ips_ranker

    pos = extract_features("paneer", "paneer", trigram_score=0.95, alias_hit=True, user_count=3)
    neg = extract_features("paneer", "paneer tikka masala", trigram_score=0.5, alias_hit=False, user_count=0)
    weights = fit_ips_ranker(
        [RankExample(pos, 1.0, position=2), RankExample(neg, 0.0, position=0)] * 20,
        epochs=150,
    )
    assert weights.score(pos) > weights.score(neg)
