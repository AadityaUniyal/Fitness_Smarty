"""Build staples.json (milk, curd, fruit, eggs, nuts...) from USDA FoodData Central SR Legacy.

INDB only covers cooked recipes, so raw staples come from USDA SR Legacy (April 2018 release),
which is public-domain US government data. staples.csv maps Hindi/English names to USDA foods
and picks one USDA household portion per food; every number in the output comes from USDA.

Maintainers run this once (output is committed):
    python -m nutrition_data.build_staples path/to/FoodData_Central_sr_legacy_food_csv_2018-04
Download: https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_sr_legacy_food_csv_2018-04.zip
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = HERE / "staples.csv"
OUTPUT = HERE / "staples.json"
# FoodData Central nutrient ids.
NUTRIENTS = {
    "1008": "kcal_100g",
    "1003": "protein_100g",
    "1005": "carbs_100g",
    "1004": "fat_100g",
    "1079": "fibre_100g",
    "1089": "iron_mg_100g",
    "1087": "calcium_mg_100g",
    # Food folate, not "Folate, total": total includes folic acid that US flour is enriched with, which Indian
    # products usually aren't, and INDB (built on Indian food composition tables) reports natural folate.
    "1187": "folate_ug_100g",
    "1186": "folic_acid_100g",
}


def _read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def build(sr_dir: Path) -> list[dict]:
    spec = _read(SPEC)
    wanted = {row["fdc_id"] for row in spec}
    descriptions = {f["fdc_id"]: f["description"] for f in _read(sr_dir / "food.csv") if f["fdc_id"] in wanted}

    nutrients: dict[str, dict[str, float]] = {i: {} for i in wanted}
    with (sr_dir / "food_nutrient.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["fdc_id"] in wanted and row["nutrient_id"] in NUTRIENTS:
                nutrients[row["fdc_id"]][NUTRIENTS[row["nutrient_id"]]] = float(row["amount"])

    units = {u["id"]: u["name"] for u in _read(sr_dir / "measure_unit.csv")}
    portions: dict[str, dict[str, float]] = {}
    for p in _read(sr_dir / "food_portion.csv"):
        if p["fdc_id"] in wanted:
            label = f"{p['amount']} {p['modifier'] or units.get(p['measure_unit_id'], '')}".strip()
            portions.setdefault(p["fdc_id"], {})[label] = float(p["gram_weight"])

    staples = []
    for row in spec:
        fdc = row["fdc_id"]
        grams = portions.get(fdc, {}).get(row["usda_portion"])
        if fdc not in descriptions or grams is None:
            available = sorted(portions.get(fdc, {}))
            raise SystemExit(
                f"{row['name']} ({fdc}): portion {row['usda_portion']!r} not found. Available: {available}"
            )
        n = nutrients[fdc]
        # Added folic acid marks a US-enriched product (white bread, Marie biscuit). Its iron and calcium include
        # enrichment that can't be separated out, so they are left unknown rather than credited to an Indian loaf.
        enriched = n.get("folic_acid_100g", 0.0) > 0
        staples.append(
            {
                "code": f"USDA{fdc}",
                "name": row["name"],
                "aliases": row["aliases"].split("|"),
                "kcal_100g": n["kcal_100g"],
                "protein_100g": n.get("protein_100g", 0.0),
                "carbs_100g": n.get("carbs_100g", 0.0),
                "fat_100g": n.get("fat_100g", 0.0),
                "fibre_100g": n.get("fibre_100g", 0.0),
                "iron_mg_100g": None if enriched else n.get("iron_mg_100g"),
                "calcium_mg_100g": None if enriched else n.get("calcium_mg_100g"),
                "folate_ug_100g": n.get("folate_ug_100g"),
                "serving_unit": row["serving_unit"],
                "serving_g": round(grams / float(row["per"]), 1),
                "source": "usda_sr_legacy",
                "source_description": descriptions[fdc],
                "quality_flags": [],
            }
        )
    return staples


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 1
    staples = build(Path(sys.argv[1]))
    OUTPUT.write_text(json.dumps(staples, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {len(staples)} staples to {OUTPUT.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
