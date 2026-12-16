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
    return HerStatusOut(eligible=ok, reason=reason, life_stage=_stage_out(stage))


def _stage_out(stage: stages.LifeStage | None) -> HerLifeStageOut | None:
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
    )


@router.put("/life-stage", response_model=HerStatusOut)
def set_life_stage(
    body: HerLifeStageIn,
    today: date = Depends(client_today),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Set or clear pregnancy (due date) or breastfeeding (birth date). Recomputes this week's calorie target."""
    ok, reason = eligibility(user, today)
    if not ok:
        raise HTTPException(403, reason)
    if body.stage is None:
        user.life_stage, user.life_stage_date = None, None
    else:
        if body.on is None:
            raise HTTPException(
                422, "Pick the due date." if body.stage == "pregnant" else "Pick your baby's birth date."
            )
        error = stages.validate(body.stage, body.on, today)
        if error:
            raise HTTPException(422, error)
        user.life_stage, user.life_stage_date = body.stage, body.on
    db.commit()
    reset_current_target(db, user, today)
    return HerStatusOut(eligible=True, reason=None, life_stage=_stage_out(stages.current(user, today)))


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
    stage = stages.current(user, today)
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
