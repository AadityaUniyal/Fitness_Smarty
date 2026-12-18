import dataclasses
from datetime import date

import pytest

from app.nutrition.uncertainty import entry_rel_sd, food_kind, kcal_sd, portion_kind


@pytest.mark.parametrize(
    "text, kind",
    [
        ("100 g", "mass"),
        ("250 ml", "mass"),
        ("2 roti", "count"),
        ("1 serving", "count"),
        ("1 katori dal", "household"),
        ("half plate", "household"),
        ("some rice", "vague"),
        ("rice", "vague"),
    ],
)
def test_portion_kind(text, kind):
    assert portion_kind(text) == kind


def test_vaguer_entries_are_less_certain():
    assert entry_rel_sd("100 g", "chosen") < entry_rel_sd("2 roti", "chosen") < entry_rel_sd("1 katori", "chosen")
    assert entry_rel_sd("1 katori", "chosen") < entry_rel_sd("some", "chosen")
    assert entry_rel_sd("2 roti", "chosen") < entry_rel_sd("2 roti", "parsed") < entry_rel_sd("2 roti", "custom")
    assert entry_rel_sd("2 roti", "chosen", flagged=True) > entry_rel_sd("2 roti", "chosen")


def test_food_kind():
    assert food_kind(None) == "custom"
    assert food_kind("A1", "A1", parsed=True) == "parsed"
    assert food_kind("A1", "B2", parsed=True) == "chosen"  # the user corrected the parser
    assert food_kind("A1") == "chosen"


def test_flagged_catalog_rows_and_old_rows(monkeypatch):
    from app.nutrition import catalog

    real = catalog.get_catalog()
    milk = real.get("USDA171265")
    flagged = dataclasses.replace(milk, code="FLAG1", quality_flags=("energy_mismatch",))

    class _Catalog:
        def get(self, code):
            return flagged if code == "FLAG1" else real.get(code)

    monkeypatch.setattr(catalog, "get_catalog", lambda: _Catalog())
    assert kcal_sd(100, "100 g", None, "FLAG1") > kcal_sd(100, "100 g", None, "USDA171265")
    assert kcal_sd(100, "100 g", None, None) == kcal_sd(100, "100 g", "custom", None)


def test_api_reports_entry_and_day_ranges(client, onboarded):
    today = date.today().isoformat()
    items = [
        {"food_code": "USDA171265", "grams": 150, "portion_text": "150 ml"},
        {"grams": 70, "custom_name": "Maggi", "custom_kcal": 310, "portion_text": "1 packet"},
    ]
    saved = client.post("/api/log", headers=onboarded, json={"eaten_on": today, "meal": "snack", "items": items})
    assert saved.status_code == 201, saved.text
    tea, maggi = saved.json()
    assert tea["kcal_sd"] == pytest.approx(tea["kcal"] * entry_rel_sd("150 ml", "chosen"), abs=0.1)
    assert maggi["kcal_sd"] == pytest.approx(310 * entry_rel_sd("1 packet", "custom"), abs=0.1)

    day = client.get(f"/api/log/day?date={today}", headers=onboarded).json()
    assert day["kcal_sd"] == pytest.approx((tea["kcal_sd"] ** 2 + maggi["kcal_sd"] ** 2) ** 0.5, abs=0.2)

    edited = client.patch(f"/api/log/{maggi['id']}", headers=onboarded, json={"grams": 70, "portion_text": "70 g"})
    assert edited.json()["kcal_sd"] < maggi["kcal_sd"]  # weighing it narrows the range
