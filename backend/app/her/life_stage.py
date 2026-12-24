"""Life stages: pregnancy, after birth, perimenopause and after menopause, and what each changes in Smarty.

Pregnancy and breastfeeding add energy and protein from ICMR-NIN 2020 and switch off weight goals. The other
stages leave eating targets alone: after birth without breastfeeding there is no ICMR-NIN addition, and the
2020 brief note lists no separate values for women after menopause. What they change is training (see
``return_to_training``) and, in the browser, the Cycle page.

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

StageKind = Literal["pregnant", "breastfeeding", "postpartum", "perimenopause", "postmenopause"]
DIET_KINDS = ("pregnant", "breastfeeding")  # stages that change calorie and protein targets
BIRTH_KINDS = ("breastfeeding", "postpartum")  # stages dated by the baby's birth
DATELESS_KINDS = ("perimenopause", "postmenopause")

PREGNANCY_DAYS = 280
LATEST_DUE = 42 * 7  # a due date further away than this is a typo
OVERDUE_GRACE = 21  # a due date this far in the past means the stage needs updating
BREASTFEEDING_DAYS = 365  # ICMR-NIN gives additions for the first 12 months
AFTER_BIRTH_DAYS = 365  # the "after birth" stage, for training, also covers the first year

PREGNANCY_ENERGY = 350
PREGNANCY_PROTEIN = {1: 0.0, 2: 9.5, 3: 22.0}
BREASTFEEDING_ENERGY = {"0-6": 600, "6-12": 520}
BREASTFEEDING_PROTEIN = {"0-6": 16.9, "6-12": 13.2}
PROTEIN_RDA_G_PER_KG = 0.83


@dataclass(frozen=True)
class LifeStage:
    kind: StageKind
    on: date | None  # due date when pregnant; baby's birth date after birth; none around menopause
    active: bool
    label: str  # e.g. "Week 22, 2nd trimester" or "4 months after birth"
    energy_kcal: int
    protein_g: float
    note: str | None  # why it is not active, if it isn't
    week: int | None = None
    trimester: int | None = None
    months: int | None = None


def validate(kind: StageKind, on: date | None, today: date) -> str | None:
    """An error message for a missing or impossible date, or None."""
    if kind in DATELESS_KINDS:
        return None
    if on is None:
        return "Pick the due date." if kind == "pregnant" else "Pick your baby's birth date."
    if kind == "pregnant":
        if on < today - timedelta(days=OVERDUE_GRACE):
            return "That due date is more than three weeks ago. If your baby has arrived, choose breastfeeding or none."
        if on > today + timedelta(days=LATEST_DUE):
            return "A due date is at most 42 weeks away."
    else:
        if on > today:
            return "The birth date can't be in the future."
        if on < today - timedelta(days=BREASTFEEDING_DAYS):
            return (
                "Smarty's breastfeeding additions cover the first 12 months after birth."
                if kind == "breastfeeding"
                else "Smarty's after-birth support covers the first 12 months."
            )
    return None


def describe(kind: StageKind, on: date | None, today: date) -> LifeStage:
    if kind == "perimenopause":
        return LifeStage(kind, None, True, "Perimenopause", 0, 0.0, None)
    if kind == "postmenopause":
        return LifeStage(kind, None, True, "After menopause", 0, 0.0, None)
    assert on is not None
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
    label = "Under a month after birth" if months == 0 else f"{months} month{'s' if months > 1 else ''} after birth"
    if kind == "postpartum":
        if days > AFTER_BIRTH_DAYS or days < 0:
            return LifeStage(kind, on, False, "After birth", 0, 0.0, "This stage covers the first 12 months.")
        return LifeStage(kind, on, True, label, 0, 0.0, None, months=months)
    if days > BREASTFEEDING_DAYS or days < 0:
        return LifeStage(kind, on, False, "Breastfeeding", 0, 0.0, "These additions cover the first 12 months.")
    band = "0-6" if months < 6 else "6-12"
    return LifeStage(
        kind, on, True, label, BREASTFEEDING_ENERGY[band], BREASTFEEDING_PROTEIN[band], None, months=months
    )


def current(user, today: date) -> LifeStage | None:
    """The user's life stage as of `today`, if she has set one (active or needing an update)."""
    if user.sex != "female" or not user.life_stage:
        return None
    if user.life_stage not in DATELESS_KINDS and user.life_stage_date is None:
        return None
    return describe(user.life_stage, user.life_stage_date, today)


def diet_stage(user, today: date) -> LifeStage | None:
    """The life stage if it is one that changes eating targets (pregnancy or breastfeeding), else None."""
    stage = current(user, today)
    return stage if stage and stage.kind in DIET_KINDS else None


# ── Training after birth ────────────────────────────────────────────────────────────────────────────────
# NHS ("Keeping fit and healthy with a baby"): after a straightforward birth, gentle exercise (walking, gentle
# stretches, pelvic floor exercises) as soon as you feel up to it; get advice at the 6-week postnatal check before
# high-impact exercise; after a caesarean or complicated birth recovery takes longer, so talk to your midwife,
# health visitor or GP before anything strenuous. Goom, Donnelly & Brockwell (2019), "Returning to running
# postnatal": wait at least 12 weeks before planning a return to running.
# Smarty's own choice, not from those sources: until cleared and for 6 weeks after, plan 2 more reps in reserve and
# one set fewer, and start an exercise last done before the birth at about 70% of that weight. Sets logged after
# the birth count as usual, so the load rule climbs back from what you can do now.
EASING_DAYS = 42
RUNNING_AFTER_DAYS = 84
FIRST_LOAD_AFTER_BIRTH = 0.7


@dataclass(frozen=True)
class Return:
    birth: date
    cleared_on: date | None
    phase: Literal["recovery", "rebuild", "done"]  # waiting for the check / easing back in / back to normal
    week: int | None  # week of the 6-week rebuild
    weeks_since_birth: int
    running_from: date

    @property
    def easing(self) -> bool:
        return self.phase != "done"


def return_to_training(user, today: date) -> Return | None:
    """Where the user is in getting back to training after birth, or None outside the first year after it."""
    stage = current(user, today)
    if not (stage and stage.active and stage.kind in BIRTH_KINDS and stage.on):
        return None
    birth = stage.on
    cleared = user.life_stage_cleared_on
    if cleared is None or cleared > today:
        phase, week = "recovery", None
    elif (today - cleared).days < EASING_DAYS:
        phase, week = "rebuild", (today - cleared).days // 7 + 1
    else:
        phase, week = "done", None
    return Return(birth, cleared, phase, week, (today - birth).days // 7, birth + timedelta(days=RUNNING_AFTER_DAYS))
