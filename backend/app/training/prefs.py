"""How likely a user is to keep each exercise, from what they logged and how they rated it.

eval/EXERCISE_PREF_PROTOCOL.md tested ordering each program slot's options by this score (greedy, the posterior
mean of a Beta(1, 1) prior) against the fixed library order; it kept 1.1 points more planned exercises in weeks 5 to
8 (95% CI +0.9 to +1.4) without changing the plan more often (eval/results/exercise_pref_heldout.md).

One "kept" per day an exercise was logged without a "disliked" or "skipped" rating that day; one "turned down" per
such rating. "good" adds nothing beyond the logging it comes with, and "pain" leaves the exercise out altogether, as
before (app.routers.training.feedback). Only days before today count, so today's session stays as planned while the
user logs and rates it, and a change shows from tomorrow.
"""

from __future__ import annotations

from collections import Counter
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ExerciseFeedback, WorkoutSet

TURNED_DOWN = {"disliked", "skipped"}


def keep_scores(db: Session, user_id: int, today: date) -> dict[str, float]:
    """Exercise key -> posterior mean chance of keeping it, for exercises with any signal (others count as 0.5)."""
    negative = {
        (key, day)
        for key, day, rating in db.execute(
            select(ExerciseFeedback.exercise_key, ExerciseFeedback.rated_on, ExerciseFeedback.rating).where(
                ExerciseFeedback.user_id == user_id, ExerciseFeedback.rated_on < today
            )
        )
        if rating in TURNED_DOWN
    }
    logged = {
        (key, day)
        for key, day in db.execute(
            select(WorkoutSet.exercise_key, WorkoutSet.performed_on)
            .where(WorkoutSet.user_id == user_id, WorkoutSet.performed_on < today)
            .distinct()
        )
    }
    kept = Counter(key for key, day in logged if (key, day) not in negative)
    turned_down = Counter(key for key, _ in negative)
    return {key: (1 + kept[key]) / (2 + kept[key] + turned_down[key]) for key in kept.keys() | turned_down.keys()}
