"""Daily micronutrient references for adult Indian women.

Source: ICMR-NIN, "A Brief Note on Nutrient Requirements for Indians, the Recommended Dietary Allowances (RDA)
and the Estimated Average Requirements (EAR), ICMR-NIN, 2020", Table 4 (Females), page 6,
https://www.nin.res.in/rdabook/brief_note.pdf

The note recommends the EAR "for population requirement/ adequacy estimations, menu or diet planning for
individuals"; the RDA (about the 97.5th percentile of requirements) is shown as the upper reference. The note
gives no pregnancy or lactation values for these nutrients, so none are used here.

INDB reports food folate in µg; without fortified foods that equals µg DFE, the unit of the reference.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Reference:
    key: str
    label: str
    unit: str
    ear: float
    rda: float


ADULT_WOMEN = (
    Reference("iron_mg", "Iron", "mg", ear=15, rda=29),
    Reference("calcium_mg", "Calcium", "mg", ear=800, rda=1000),
    Reference("folate_ug", "Folate", "µg", ear=180, rda=220),
)
SOURCE = "ICMR-NIN 2020, Table 4 (Females)"
