"""Blind labelling of contributed meal descriptions, the source of the held-out test set.

A labeller imports meals written by contributors (each under a pseudonymous author code), then labels
each one by picking the foods and amounts themselves. The parser's answer is never sent here, so the
labels can't anchor on it. eval/export_labels.py turns finished labels into an eval file.
"""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import get_db
from app.models import LabelledMeal, User
from app.nutrition.catalog import get_catalog
from app.schemas import LabelImportIn, LabelImportOut, LabelIn, LabelledMealOut

router = APIRouter(prefix="/api/labels", tags=["labelling"])


def labeller(user: User = Depends(get_current_user)) -> User:
    if user.is_demo:
        raise HTTPException(403, "Labels need a real account: demo accounts are deleted after 24 hours.")
    return user


def _own(db: Session, user: User, meal_id: int) -> LabelledMeal:
    meal = db.get(LabelledMeal, meal_id)
    if meal is None or meal.labeller_id != user.id:
        raise HTTPException(404, "Meal not found")
    return meal


@router.get("", response_model=list[LabelledMealOut])
def list_meals(
    status_: str | None = Query(None, alias="status", pattern="^(todo|done|skipped)$"),
    user: User = Depends(labeller),
    db: Session = Depends(get_db),
):
    query = select(LabelledMeal).where(LabelledMeal.labeller_id == user.id)
    if status_:
        query = query.where(LabelledMeal.status == status_)
    return db.scalars(query.order_by(LabelledMeal.id)).all()


@router.post("/import", response_model=LabelImportOut, status_code=status.HTTP_201_CREATED)
def import_meals(body: LabelImportIn, user: User = Depends(labeller), db: Session = Depends(get_db)):
    """Queue meal descriptions by one author. Blank lines and meals already queued are skipped."""
    existing = set(
        db.scalars(
            select(LabelledMeal.text).where(LabelledMeal.labeller_id == user.id, LabelledMeal.author == body.author)
        )
    )
    added = skipped = 0
    for raw in body.texts:
        text = " ".join(raw.split())[:500]
        if not text or text in existing:
            skipped += 1
            continue
        existing.add(text)
        db.add(LabelledMeal(labeller_id=user.id, author=body.author, text=text, status="todo"))
        added += 1
    db.commit()
    return LabelImportOut(added=added, skipped=skipped)


@router.put("/{meal_id}", response_model=LabelledMealOut)
def save_labels(meal_id: int, body: LabelIn, user: User = Depends(labeller), db: Session = Depends(get_db)):
    catalog = get_catalog()
    for item in body.items:
        unknown = [c for c in item.codes if catalog.get(c) is None]
        if unknown:
            raise HTTPException(422, f"Unknown food code {unknown[0]}")
    meal = _own(db, user, meal_id)
    meal.items = [item.model_dump() for item in body.items]
    meal.status = "done"
    meal.labelled_at = datetime.now(UTC)
    db.commit()
    return meal


@router.post("/{meal_id}/skip", response_model=LabelledMealOut)
def skip(meal_id: int, user: User = Depends(labeller), db: Session = Depends(get_db)):
    """For a text that can't be labelled (not a meal, unreadable). Skipped meals are counted, not used."""
    meal = _own(db, user, meal_id)
    meal.status, meal.items, meal.labelled_at = "skipped", None, datetime.now(UTC)
    db.commit()
    return meal


@router.delete("/{meal_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(meal_id: int, user: User = Depends(labeller), db: Session = Depends(get_db)):
    db.delete(_own(db, user, meal_id))
    db.commit()
