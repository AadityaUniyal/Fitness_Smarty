"""Build the app's food table from the Indian Nutrient Databank (INDB).

Run from backend/:  python -m nutrition_data.build_food_db

Source: Vijayakumar A. et al., "Indian Nutrient Databank (INDB): a comprehensive open-access
resource for Indian food composition", Current Developments in Nutrition (2024), with data
published at https://github.com/lindsayjaacks/Indian-Nutrient-Databank-INDB-
INDB derives nutrients for 1,014 Indian recipes from ICMR-NIN's Indian Food Composition Tables
2017 (plus UK/US tables for missing ingredients). The spreadsheet is downloaded at build time and
is not redistributed in this repository.

The script does NOT change any nutrient value. It only adds quality flags, because some INDB
rows are clearly not "as eaten" (see QUALITY RULES below). The app shows these flags to the user.
"""

from __future__ import annotations

import json
import math
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = HERE / "cache" / "INDB.xlsx"
OUTPUT = HERE / "generated" / "foods.json"
SOURCE_URL = "https://raw.githubusercontent.com/lindsayjaacks/Indian-Nutrient-Databank-INDB-/main/INDB.xlsx"

# QUALITY RULES — thresholds chosen after inspecting the distribution of all 1,014 rows.
# Atwater check: energy should be close to 4*carbs + 4*protein + 9*fat. Median ratio in INDB
# is 1.00 (IQR 0.99-1.02); beyond +/-15% the row's energy or macros are inconsistent (mostly soups).
ATWATER_TOLERANCE = 0.15
# Deep-fried recipes appear to count all frying oil, not just what is absorbed
# (e.g. one poori ~920 kcal). Very energy-dense rows dominated by fat are flagged.
OIL_KCAL_100G = 450
OIL_FAT_ENERGY_SHARE = 0.55
# A single serving outside these bounds is almost certainly a whole-recipe yield.
SERVING_G_RANGE = (5, 700)
SERVING_KCAL_MAX = 1200

FLAG_TEXT = {
    "frying_oil_overcounted": "Probably counts all frying oil, so calories are likely overstated.",
    "energy_mismatch": "Calories don't match the protein, carbs and fat listed.",
    "implausible_serving": "Serving size looks like a whole recipe, not one portion.",
    "large_serving": "One serving is over 1,200 kcal; check the portion.",
    "no_serving": "No standard serving size; log it in grams.",
}


def _num(value) -> float | None:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else f


def _rounded(value, digits: int) -> float | None:
    f = _num(value)
    return None if f is None else round(f, digits)


def quality_flags(
    kcal: float, protein: float, carbs: float, fat: float, serving_g: float | None, serving_kcal: float | None
) -> list[str]:
    flags = []
    if kcal > OIL_KCAL_100G and (9 * fat) / kcal > OIL_FAT_ENERGY_SHARE:
        flags.append("frying_oil_overcounted")
    if abs((4 * carbs + 4 * protein + 9 * fat) / kcal - 1) > ATWATER_TOLERANCE:
        flags.append("energy_mismatch")
    if serving_g is None:
        flags.append("no_serving")
    elif not SERVING_G_RANGE[0] <= serving_g <= SERVING_G_RANGE[1]:
        flags.append("implausible_serving")
    if serving_kcal is not None and serving_kcal > SERVING_KCAL_MAX:
        flags.append("large_serving")
    return flags


def build_rows(df) -> list[dict]:
    rows = []
    for r in df.itertuples(index=False):
        kcal = _num(r.energy_kcal)
        if not kcal or kcal <= 0:
            continue
        protein, carbs, fat = (_num(r.protein_g) or 0.0, _num(r.carb_g) or 0.0, _num(r.fat_g) or 0.0)
        serving_kcal = _num(r.unit_serving_energy_kcal)
        unit = r.servings_unit if isinstance(r.servings_unit, str) and r.servings_unit.strip() else None
        serving_g = serving_kcal / kcal * 100 if serving_kcal and unit else None
        rows.append(
            {
                "code": r.food_code,
                "name": " ".join(str(r.food_name).split()),
                "kcal_100g": round(kcal, 1),
                "protein_100g": round(protein, 2),
                "carbs_100g": round(carbs, 2),
                "fat_100g": round(fat, 2),
                "fibre_100g": round(_num(r.fibre_g) or 0.0, 2),
                # Micronutrients for the women's section. INDB's folate_ug and vitb9_ug columns are identical.
                "iron_mg_100g": _rounded(r.iron_mg, 2),
                "calcium_mg_100g": _rounded(r.calcium_mg, 1),
                "folate_ug_100g": _rounded(r.folate_ug, 1),
                "serving_unit": unit.strip().lower() if unit else None,
                "serving_g": round(serving_g, 1) if serving_g else None,
                "source": r.primarysource,
                "quality_flags": quality_flags(kcal, protein, carbs, fat, serving_g, serving_kcal),
            }
        )
    return rows


def main() -> int:
    try:
        import pandas as pd
    except ImportError:
        print("pandas and openpyxl are needed: pip install -r requirements-dev.txt")
        return 1
    if not CACHE.exists():
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        print(f"Downloading INDB from {SOURCE_URL}")
        urllib.request.urlretrieve(SOURCE_URL, CACHE)
    rows = build_rows(pd.read_excel(CACHE))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps({"source": SOURCE_URL, "flag_text": FLAG_TEXT, "foods": rows}, indent=1))
    flagged = sum(1 for r in rows if r["quality_flags"])
    print(f"Wrote {len(rows)} foods to {OUTPUT.relative_to(HERE.parent)} ({flagged} with quality flags)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
