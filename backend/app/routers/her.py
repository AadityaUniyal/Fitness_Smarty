from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import get_db
from app.her import life_stage as stages
from app.her.service import eligibility, meal_patterns, nutrient_summary
from app.her.suggest import suggestions
from app.models import HerVault, User
from app.routers.dates import client_today
from app.schemas import (
    HerClearedIn,
    HerLifeStageIn,
    HerLifeStageOut,
    HerMealPatternsOut,
    HerNutrientsOut,
    HerStatusOut,
    HerSuggestionsOut,
    HerVaultIn,
    HerVaultOut,
)
from app.services.coach_service import reset_current_target

router = APIRouter(prefix="/api/her", tags=["her"])


@router.get("/status", response_model=HerStatusOut)
def her_status(today: date = Depends(client_today), user: User = Depends(get_current_user)):
    """Whether this user can open the women's section, and why not if she can't."""
    ok, reason = eligibility(user, today)
    stage = stages.current(user, today) if ok else None
    return HerStatusOut(eligible=ok, reason=reason, life_stage=_stage_out(stage, user))


def _stage_out(stage: stages.LifeStage | None, user: User) -> HerLifeStageOut | None:
    if stage is None:
        return None
    return HerLifeStageOut(
        kind=stage.kind,
        on=stage.on,
        active=stage.active,
        label=stage.label,
        energy_kcal=stage.energy_kcal,
        protein_g=stage.protein_g,
        note=stage.note,
        week=stage.week,
        trimester=stage.trimester,
        months=stage.months,
        cleared_on=user.life_stage_cleared_on if stage.kind in stages.BIRTH_KINDS else None,
    )


@router.put("/life-stage", response_model=HerStatusOut)
def set_life_stage(
    body: HerLifeStageIn,
    today: date = Depends(client_today),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Set or clear the life stage: pregnancy (due date), after birth with or without breastfeeding (birth date),
    perimenopause or after menopause (no date). Recomputes this week's calorie target."""
    ok, reason = eligibility(user, today)
    if not ok:
        raise HTTPException(403, reason)
    if body.stage is None:
        kind, on = None, None
    else:
        error = stages.validate(body.stage, body.on, today)
        if error:
            raise HTTPException(422, error)
        kind, on = body.stage, None if body.stage in stages.DATELESS_KINDS else body.on
    # Clearance after birth belongs to that birth: keep it when only breastfeeding changes, drop it otherwise.
    same_birth = kind in stages.BIRTH_KINDS and user.life_stage in stages.BIRTH_KINDS and on == user.life_stage_date
    if not same_birth:
        user.life_stage_cleared_on = None
    user.life_stage, user.life_stage_date = kind, on
    db.commit()
    reset_current_target(db, user, today)
    return HerStatusOut(eligible=True, reason=None, life_stage=_stage_out(stages.current(user, today), user))


@router.put("/life-stage/cleared", response_model=HerStatusOut)
def set_cleared(
    body: HerClearedIn,
    today: date = Depends(client_today),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """After birth: the day a doctor or midwife cleared exercise (null to undo). Training eases for 6 weeks after."""
    _eligible(user, today)
    stage = stages.current(user, today)
    if not (stage and stage.kind in stages.BIRTH_KINDS and stage.on):
        raise HTTPException(409, "Set your baby's birth date first.")
    if body.on is not None and not (stage.on <= body.on <= today):
        raise HTTPException(422, "Pick a day between the birth and today.")
    user.life_stage_cleared_on = body.on
    db.commit()
    return HerStatusOut(eligible=True, reason=None, life_stage=_stage_out(stage, user))


@router.get("/nutrients", response_model=HerNutrientsOut)
def nutrients(
    days: int = Query(7, ge=1, le=90),
    today: date = Depends(client_today),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ok, reason = eligibility(user, today)
    if not ok:
        raise HTTPException(403, reason)
    return nutrient_summary(db, user, today, days)


@router.get("/suggestions", response_model=HerSuggestionsOut)
def suggest(
    days: int = Query(7, ge=3, le=30),
    budget: int = Query(250, ge=100, le=500, description="Most calories the suggestions may add per day"),
    veg: bool = Query(True, description="Only vegetarian foods"),
    today: date = Depends(client_today),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """A few everyday foods that would close this period's iron, calcium and folate gaps within the budget."""
    ok, reason = eligibility(user, today)
    if not ok:
        raise HTTPException(403, reason)
    stage = stages.diet_stage(user, today)
    if stage and stage.active:
        # The gaps are measured against requirements for women who are not pregnant or breastfeeding.
        return HerSuggestionsOut(
            status="life_stage",
            days=days,
            logged_days=0,
            budget_kcal=budget,
            method="greedy",
            gaps=[],
            items=[],
            added_kcal=0,
        )
    return suggestions(db, user, today, days, budget, veg)


def _eligible(user: User, today: date) -> None:
    ok, reason = eligibility(user, today)
    if not ok:
        raise HTTPException(403, reason)


@router.get("/vault", response_model=HerVaultOut, responses={404: {"description": "No vault yet"}})
def get_vault(
    today: date = Depends(client_today), user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """The encrypted vault, exactly as the browser saved it. The server can't decrypt it."""
    _eligible(user, today)
    vault = db.get(HerVault, user.id)
    if vault is None:
        raise HTTPException(404, "No vault yet")
    return vault


@router.put("/vault", response_model=HerVaultOut, responses={409: {"description": "A newer version was saved"}})
def put_vault(
    body: HerVaultIn,
    today: date = Depends(client_today),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Save the encrypted vault if `base_version` is still the stored version (compare-and-swap)."""
    _eligible(user, today)
    vault = db.get(HerVault, user.id)
    current = vault.version if vault else None
    if body.base_version != current:
        raise HTTPException(409, {"message": "The vault changed since you opened it", "version": current})
    fields = body.model_dump(exclude={"base_version"})
    if vault is None:
        vault = HerVault(user_id=user.id, version=1, **fields)
        db.add(vault)
    else:
        for name, value in fields.items():
            setattr(vault, name, value)
        vault.version += 1
    db.commit()
    db.refresh(vault)
    return vault


@router.delete("/vault", status_code=status.HTTP_204_NO_CONTENT)
def delete_vault(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Delete the vault, for example after a forgotten passphrase. Allowed even when no longer eligible."""
    vault = db.get(HerVault, user.id)
    if vault is not None:
        db.delete(vault)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/meals", response_model=HerMealPatternsOut)
def meals(
    days: int = Query(7, ge=1, le=30),
    today: date = Depends(client_today),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Meal regularity, protein and fibre by meal: a description of one's own patterns, with no targets."""
    _eligible(user, today)
    return meal_patterns(db, user, today, days)
