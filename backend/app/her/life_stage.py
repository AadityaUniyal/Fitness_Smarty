"""Pregnancy and breastfeeding: extra energy and protein from ICMR-NIN 2020, and what they change in Smarty.

Source: ICMR-NIN, Nutrient Requirements for Indians 2020, brief note (nin.res.in/rdabook/brief_note.pdf).
* Table 1a (energy, kcal/day): pregnant +350; lactating 0-6 months +600, 7-12 months +520. The note lists one
  figure for the whole pregnancy and says energy need in pregnancy "should be adjusted for actual bodyweight,
  observed weight gain and activity pattern"; Smarty applies +350 for the whole pregnancy, as listed.
* Table 2a (protein, RDA g/day, added to 0.83 g per kg): pregnant 2nd trimester +9.5, 3rd trimester +22.0 (none
  listed for the 1st); lactating 0-6 months +16.9, 6-12 months +13.2.
The note gives no pregnancy or lactation values for iron, calcium or folate, so Nourish shows intake without
targets in these stages.

What changes: no weight-loss or weight-gain target is set. The adaptive expenditure estimate is not used either,
because pregnancy weight gain is not a calorie surplus and breastfeeding burns energy the formula doesn't know
about while the adaptive estimate already includes it; the target is the formula estimate plus the addition.
The weight forecast is switched off for the same reason.

Trimesters use the usual week ranges (1-13, 14-27, 28 onwards), counted back from the due date (40 weeks).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

StageKind = Literal["pregnant", "breastfeeding"]

PREGNANCY_DAYS = 280
LATEST_DUE = 42 * 7  # a due date further away than this is a typo
OVERDUE_GRACE = 21  # a due date this far in the past means the stage needs updating
BREASTFEEDING_DAYS = 365  # ICMR-NIN gives additions for the first 12 months

PREGNANCY_ENERGY = 350
PREGNANCY_PROTEIN = {1: 0.0, 2: 9.5, 3: 22.0}
BREASTFEEDING_ENERGY = {"0-6": 600, "6-12": 520}
BREASTFEEDING_PROTEIN = {"0-6": 16.9, "6-12": 13.2}
PROTEIN_RDA_G_PER_KG = 0.83


@dataclass(frozen=True)
class LifeStage:
    kind: StageKind
    on: date  # due date when pregnant; baby's birth date when breastfeeding
    active: bool
    label: str  # e.g. "Week 22, 2nd trimester" or "4 months after birth"
    energy_kcal: int
    protein_g: float
    note: str | None  # why it is not active, if it isn't
    week: int | None = None
    trimester: int | None = None
    months: int | None = None


def validate(kind: StageKind, on: date, today: date) -> str | None:
    """An error message for impossible dates, or None."""
    if kind == "pregnant":
        if on < today - timedelta(days=OVERDUE_GRACE):
            return "That due date is more than three weeks ago. If your baby has arrived, choose breastfeeding or none."
        if on > today + timedelta(days=LATEST_DUE):
            return "A due date is at most 42 weeks away."
    else:
        if on > today:
            return "The birth date can't be in the future."
        if on < today - timedelta(days=BREASTFEEDING_DAYS):
            return "Smarty's breastfeeding additions cover the first 12 months after birth."
    return None


def describe(kind: StageKind, on: date, today: date) -> LifeStage:
    if kind == "pregnant":
        days_in = PREGNANCY_DAYS - (on - today).days
        week = max(1, min(42, days_in // 7 + 1))
        trimester = 1 if week <= 13 else 2 if week <= 27 else 3
        if on < today - timedelta(days=OVERDUE_GRACE):
            return LifeStage(kind, on, False, f"Due {on:%d %b %Y}", 0, 0.0, "Your due date has passed. Update it.")
        ordinal = {1: "1st", 2: "2nd", 3: "3rd"}[trimester]
        return LifeStage(
            kind,
            on,
            True,
            f"Week {week}, {ordinal} trimester",
            PREGNANCY_ENERGY,
            PREGNANCY_PROTEIN[trimester],
            None,
            week=week,
            trimester=trimester,
        )
    days = (today - on).days
    months = max(0, days * 12 // 365)
    if days > BREASTFEEDING_DAYS or days < 0:
        return LifeStage(kind, on, False, "Breastfeeding", 0, 0.0, "These additions cover the first 12 months.")
    band = "0-6" if months < 6 else "6-12"
    label = "Under a month after birth" if months == 0 else f"{months} month{'s' if months > 1 else ''} after birth"
    return LifeStage(
        kind, on, True, label, BREASTFEEDING_ENERGY[band], BREASTFEEDING_PROTEIN[band], None, months=months
    )


def current(user, today: date) -> LifeStage | None:
    """The user's life stage as of `today`, if she has set one (active or needing an update)."""
    if user.sex != "female" or not user.life_stage or user.life_stage_date is None:
        return None
    return describe(user.life_stage, user.life_stage_date, today)
