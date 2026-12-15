"""Trigram index, search-as-you-type and the learned ranker (fixture catalog; made-up nutrition values)."""

import json
import math

import pytest

from app.nutrition.catalog import MATCH_THRESHOLD, Catalog, FoodRecord, get_catalog, name_variants, prob_to_score
from app.nutrition.index import TrigramIndex, trigrams
from app.nutrition.ranker import FEATURES, WEIGHTS_PATH, Ranker, load_ranker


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


@pytest.fixture(params=["handtuned", "ranker"])
def catalog(request):
    return Catalog(FOODS, ALIASES, scorer=request.param)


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
    a = Catalog(FOODS, ALIASES, scorer="handtuned")
    b = Catalog(list(FOODS), dict(ALIASES), scorer="handtuned")
    for q in ["pan", "curry", "dal", "chapati roti", "x"]:
        assert a.index.candidates(q, k=5) == b.index.candidates(q, k=5) == a.index.candidates(q, k=5)


@pytest.mark.parametrize("prefix,expected", [("pan", "P"), ("pane", "P"), ("chol", "C1"), ("bhin", "B1")])
def test_search_as_you_type(catalog, prefix, expected):
    codes = [m.food.code for m in catalog.search(prefix, limit=5)]
    assert any(c.startswith(expected) for c in codes), (prefix, codes)


def test_index_does_not_change_handtuned_answers():
    # Foods sharing no trigram with the query never become candidates; they only ever scored
    # far below the search cut-off, so compare what a user could see.
    with_index = Catalog(FOODS, ALIASES, scorer="handtuned", use_index=True)
    without = Catalog(FOODS, ALIASES, scorer="handtuned", use_index=False)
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


def test_weights_file_loads_and_matches_feature_list():
    raw = json.loads(WEIGHTS_PATH.read_text(encoding="utf-8"))
    assert raw["features"] == FEATURES
    assert len(raw["weights"]) == len(raw["mean"]) == len(raw["std"]) == len(FEATURES)
    ranker = load_ranker()
    assert 0 < ranker.threshold < 1


def test_ranker_inference_is_a_deterministic_dot_product():
    ranker = load_ranker()
    x = [0.5 + 0.01 * i for i in range(len(FEATURES))]
    naive = ranker.bias + sum(
        w * (v - m) / s for w, v, m, s in zip(ranker.weights, x, ranker.mean, ranker.std, strict=True)
    )
    assert ranker.logit(x) == pytest.approx(naive, abs=1e-9)
    assert ranker.prob(x) == ranker.prob(list(x)) == pytest.approx(1 / (1 + math.exp(-naive)))


def test_ranker_rejects_weights_for_other_features():
    with pytest.raises(ValueError):
        Ranker.from_dict({"features": ["x"], "mean": [0], "std": [1], "weights": [1], "bias": 0, "threshold": 0.5})


def test_ranker_ranks_aliases_and_rejects_unknown_foods():
    catalog = Catalog(FOODS, ALIASES, scorer="ranker")
    assert catalog.match("chawal")[0].food.code == "R1"
    assert catalog.match("rotiyan")[0].food.code == "R2"
    assert catalog.match("palak panir")[0].food.code == "P2"
    top = catalog.match("chocolate milkshake")
    assert not top or top[0].score < MATCH_THRESHOLD


def test_probability_maps_threshold_onto_match_threshold():
    t = 0.37
    assert prob_to_score(t, t) == MATCH_THRESHOLD
    assert prob_to_score(0.0, t) == 0 and prob_to_score(1.0, t) == 100
    scores = [prob_to_score(p / 20, t) for p in range(21)]
    assert scores == sorted(scores)
