import math
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import events
from app.auth import get_current_user
from app.db import get_db
from app.models import LogBatch, LogEntry, MatchFeedback, User
from app.nutrition.catalog import get_catalog
from app.nutrition.uncertainty import food_kind
from app.routers.dates import client_today
from app.schemas import DailyTotal, DayOut, LogEntryOut, LogIn, LogItemIn, LogUpdateIn
from app.versions import is_stale, recorded

router = APIRouter(prefix="/api/log", tags=["food log"])


def _entry_from_item(user: User, eaten_on: date, meal: str, item: LogItemIn) -> LogEntry:
    """Nutrients are always computed on the server from the catalog, never trusted from the client."""
    if item.food_code:
        food = get_catalog().get(item.food_code)
        if food is None:
            raise HTTPException(422, f"Unknown food code {item.food_code}")
        n = food.nutrients_for(item.grams)
        fb = item.feedback
        return LogEntry(
            user_id=user.id,
            eaten_on=eaten_on,
            meal=meal,
            food_code=food.code,
            name=food.name,
            portion_text=item.portion_text or f"{item.grams:g} g",
            grams=item.grams,
            kcal=n["kcal"],
            protein_g=n["protein_g"],
            carbs_g=n["carbs_g"],
            fat_g=n["fat_g"],
            source=food_kind(food.code, fb.suggested_code if fb else None, parsed=fb is not None),
        )
    if not item.custom_name or item.custom_kcal is None:
        raise HTTPException(422, "A custom food needs a name and calories")
    return LogEntry(
        user_id=user.id,
        eaten_on=eaten_on,
        meal=meal,
        food_code=None,
        name=item.custom_name,
        portion_text=item.portion_text or f"{item.grams:g} g",
        grams=item.grams,
        kcal=item.custom_kcal,
        protein_g=item.custom_protein_g or 0.0,
        carbs_g=item.custom_carbs_g or 0.0,
        fat_g=item.custom_fat_g or 0.0,
        source="custom",
    )


def _feedback_rows(user: User, items: list[LogItemIn], entries: list[LogEntry]) -> list[MatchFeedback]:
    """One row per saved item that came from a parsed meal: the parser's suggestion next to the user's choice.
    Demo accounts are skipped (their logs are simulated)."""
    if user.is_demo:
        return []
    scorer = get_catalog().scorer
    return [
        MatchFeedback(
            user_id=user.id,
            entry=entry,
            said=item.feedback.said,
            suggested_code=item.feedback.suggested_code,
            candidates=item.feedback.candidates,
            chosen_code=entry.food_code,
            parsed_grams=item.feedback.parsed_grams,
            final_grams=entry.grams,
            scorer=scorer,
        )
        for item, entry in zip(items, entries, strict=True)
        if item.feedback is not None
    ]


def _note_first_log(db: Session, user: User) -> None:
    """Record ``first_log`` when this person has no meal entry yet. Call it before adding the new entries; the
    event is kept with them when the caller commits. People who logged before events existed don't get one."""
    if user.is_demo:
        return
    if db.scalar(select(LogEntry.id).where(LogEntry.user_id == user.id).limit(1)) is None:
        events.record(db, user, events.FIRST_LOG)


def day_summary(db: Session, user: User, day: date) -> DayOut:
    entries = db.scalars(
        select(LogEntry).where(LogEntry.user_id == user.id, LogEntry.eaten_on == day).order_by(LogEntry.created_at)
    ).all()
    totals = {k: round(sum(getattr(e, k) for e in entries), 1) for k in ("kcal", "protein_g", "carbs_g", "fat_g")}
    sd = round(math.sqrt(sum(e.kcal_sd**2 for e in entries)), 1)
    return DayOut(date=day, entries=[LogEntryOut.model_validate(e) for e in entries], totals=totals, kcal_sd=sd)


def _batch_entries(db: Session, batch: LogBatch) -> list[LogEntry]:
    return list(db.scalars(select(LogEntry).where(LogEntry.batch_id == batch.id).order_by(LogEntry.id)))


@router.post("", response_model=list[LogEntryOut], status_code=status.HTTP_201_CREATED)
def add_entries(body: LogIn, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Log a meal. With a `client_id`, repeating the same request is safe: the first one is stored and
    later ones return it with 200 instead of logging the meal again (offline sync retries)."""
    entries = [_entry_from_item(user, body.eaten_on, body.meal, item) for item in body.items]
    feedback = _feedback_rows(user, body.items, entries)
    if body.client_id is None:
        _note_first_log(db, user)
        db.add_all([*entries, *feedback])
        db.commit()
        return entries

    existing = db.scalar(select(LogBatch).where(LogBatch.user_id == user.id, LogBatch.client_id == body.client_id))
    if existing is None:
        batch = LogBatch(user_id=user.id, client_id=body.client_id)
        db.add(batch)
        try:
            db.flush()  # the unique (user_id, client_id) constraint settles concurrent duplicates here
        except IntegrityError:
            db.rollback()
            existing = db.scalar(
                select(LogBatch).where(LogBatch.user_id == user.id, LogBatch.client_id == body.client_id)
            )
        else:
            _note_first_log(db, user)
            for entry in entries:
                entry.batch_id = batch.id
            db.add_all([*entries, *feedback])
            db.commit()
            return entries
    response.status_code = status.HTTP_200_OK
    return _batch_entries(db, existing)


@router.get("/day", response_model=DayOut)
def get_day(day: date = Query(alias="date"), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return day_summary(db, user, day)


@router.get("/summary", response_model=list[DailyTotal])
def get_summary(
    days: int = Query(30, ge=1, le=366),
    today: date = Depends(client_today),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Calorie and protein totals per logged day, oldest first. Days with nothing logged are omitted."""
    rows = db.execute(
        select(LogEntry.eaten_on, func.sum(LogEntry.kcal), func.sum(LogEntry.protein_g), func.count())
        .where(
            LogEntry.user_id == user.id, LogEntry.eaten_on > today - timedelta(days=days), LogEntry.eaten_on <= today
        )
        .group_by(LogEntry.eaten_on)
        .order_by(LogEntry.eaten_on)
    ).all()
    return [DailyTotal(date=d, kcal=round(k, 1), protein_g=round(p, 1), entries=n) for d, k, p, n in rows]


def _own_entry(db: Session, user: User, entry_id: int) -> LogEntry:
    entry = db.get(LogEntry, entry_id)
    if entry is None or entry.user_id != user.id:
        raise HTTPException(404, "Entry not found")
    return entry


@router.patch("/{entry_id}", response_model=LogEntryOut)
def update_entry(
    entry_id: int, body: LogUpdateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Change an entry's amount. An edit recorded on a device before the entry's last change gets 409 with the
    entry as stored, so a late offline edit cannot undo a newer one; an entry deleted elsewhere gets 404."""
    entry = _own_entry(db, user, entry_id)
    when = recorded(body.recorded_at)
    if is_stale(when, entry.updated_at):
        raise HTTPException(
            409,
            {
                "message": "This entry was changed more recently",
                "entry": LogEntryOut.model_validate(entry).model_dump(mode="json"),
            },
        )
    food = get_catalog().get(entry.food_code) if entry.food_code else None
    if food is not None:
        # Recompute from the catalog: rescaling rounded values drifts, and shrinking to ~0 g lost them for good.
        n = food.nutrients_for(body.grams)
        entry.kcal, entry.protein_g, entry.carbs_g, entry.fat_g = n["kcal"], n["protein_g"], n["carbs_g"], n["fat_g"]
    else:
        # Custom foods have no catalog row; scale without rounding (responses round) so a round trip is lossless.
        scale = body.grams / entry.grams
        entry.kcal, entry.protein_g = entry.kcal * scale, entry.protein_g * scale
        entry.carbs_g, entry.fat_g = entry.carbs_g * scale, entry.fat_g * scale
    entry.grams = body.grams
    entry.portion_text = body.portion_text or f"{body.grams:g} g"
    entry.updated_at = when
    db.commit()
    return entry


@router.delete("/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_entry(entry_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_own_entry(db, user, entry_id))
    db.commit()
