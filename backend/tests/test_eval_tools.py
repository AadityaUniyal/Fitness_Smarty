"""Evaluation tooling: statistics, the author split, the label export rules and the feedback analysis."""

from types import SimpleNamespace

import pytest

from eval.export_feedback import analyse
from eval.export_labels import build
from eval.stats import (
    author_split,
    cluster_bootstrap_diff,
    discordant,
    mcnemar_exact,
    mcnemar_sample_size,
    wilson,
)


def test_wilson_interval_stays_inside_0_1_and_matches_known_value():
    lo, hi = wilson(46, 49)
    assert lo == pytest.approx(0.8348, abs=1e-3) and hi == pytest.approx(0.9790, abs=1e-3)
    assert wilson(10, 10)[1] == pytest.approx(1.0) and wilson(0, 10)[0] == pytest.approx(0.0, abs=1e-12)
    assert wilson(0, 0) == (0.0, 1.0)


def test_mcnemar_exact_uses_only_discordant_items():
    assert mcnemar_exact(0, 5) == pytest.approx(2 * 0.5**5)
    assert mcnemar_exact(3, 1) == pytest.approx(0.625)
    assert mcnemar_exact(0, 0) == 1.0
    assert discordant([True, True, False, False], [True, False, True, False]) == (1, 1)
    with pytest.raises(ValueError):
        discordant([True], [True, False])


def test_sample_size_matches_hand_calculation_and_grows_as_gain_shrinks():
    # psi = 0.07, delta = 0.03: (1.96*sqrt(.07) + 0.8416*sqrt(.0691))^2 / .0009 = 608.1
    assert mcnemar_sample_size(0.05, 0.02) == 609
    assert mcnemar_sample_size(0.04, 0.02) > mcnemar_sample_size(0.05, 0.02)
    with pytest.raises(ValueError):
        mcnemar_sample_size(0.02, 0.02)


def test_cluster_bootstrap_is_seeded_and_brackets_the_difference():
    clusters = [([True], [True]), ([False], [True]), ([True, True], [True, False])] * 10
    a = cluster_bootstrap_diff(clusters, reps=2000, seed=1)
    assert a == cluster_bootstrap_diff(clusters, reps=2000, seed=1)
    diff, lo, hi = a
    assert diff == pytest.approx(0.0) and lo <= diff <= hi


def test_author_split_is_fixed_by_the_code_number_and_balanced():
    splits = [author_split(f"C{i:02d}") for i in range(1, 11)]
    assert splits.count("test") == 6 and splits.count("dev") == 4
    assert author_split("C02") == author_split("C07") == "dev"
    with pytest.raises(ValueError):
        author_split("Priya")


def _meal(id_, author, text, codes):
    items = [{"said": text, "codes": codes, "qty": 1, "unit": None}]
    return SimpleNamespace(id=id_, author=author, text=text, items=items)


def test_export_splits_by_author_and_drops_test_copies_of_dev_texts():
    rows = [
        (_meal(1, "C01", "Dal chawal", ["D1"]), 7),  # test author
        (_meal(2, "C02", "dal   chawal", ["D1"]), 7),  # dev author, same text
        (_meal(3, "C03", "poha", ["P1"]), 7),  # test
        (_meal(4, "C03", "maggi", ["M1"]), 7),  # test, but in the original dev set
        (_meal(5, "C03", "poha", ["P2"]), 9),  # second labeller of C03's poha: disagrees
    ]
    cases, summary = build(rows, original_dev={"maggi"})
    assert [(c["split"], c["author"], c["text"]) for c in cases] == [
        ("dev", "C02", "dal   chawal"),
        ("test", "C03", "poha"),
    ]
    assert cases[1]["items"][0]["codes"] == ["P1"]  # first labeller's labels kept
    assert summary["test_dropped_as_dev_duplicates"] == 2
    assert summary["double_labelled"] == {"agree": 0, "disagree": 1}


def test_feedback_analysis_separates_kept_changed_and_portion_error():
    keys = ("user", "suggested_code", "candidates", "chosen_code", "parsed_grams", "final_grams")
    rows = [
        dict(zip(keys, r, strict=True))
        for r in [
            ("U1", "A", ["A", "B"], "A", 100, 100),  # kept, amount unchanged
            ("U1", "A", ["A", "B"], "B", 100, 80),  # food changed to the 2nd suggestion
            ("U2", None, [], "C", 0, 50),  # not found, then searched
            ("U2", "A", ["A"], "A", 100, 200),  # kept, amount doubled
            ("U2", "A", ["A"], None, 100, 40),  # replaced by a custom food
        ]
    ]
    a = analyse(rows)
    assert (a["kept"], a["changed"], a["not_found_then_picked"], a["custom"]) == (2, 1, 1, 1)
    assert a["outside_list"] == 1
    assert a["mrr"] == pytest.approx((1 + 0.5 + 0 + 1) / 4)
    assert a["portion_items"] == 2 and a["portion_edited"] == 1 and a["portion_within_20pct"] == 1
    assert a["kept_rate_by_user"] == {"U1": 0.5, "U2": 0.5}
    assert analyse([]) == {"items": 0, "users": 0}
