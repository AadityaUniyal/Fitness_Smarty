"""Thompson-sampling exercise recommender (Beta-Bernoulli arm per user, slot, exercise).

Success is a session rated 'good'; 'disliked' and 'skipped' are failures. 'pain' never feeds
the model — it adds the exercise to the user's `avoid` list immediately.
"""

from __future__ import annotations

import hashlib
import random
import time
from collections import defaultdict
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import ExerciseFeedback

from .exercises import Exercise

PRIOR_CAP = 3.0
MIN_POP_RATINGS = 10
CACHE_TTL_S = 600.0

_pop_cache: tuple[float, dict[str, tuple[int, int]]] | None = None


def invalidate_population_cache() -> None:
    global _pop_cache
    _pop_cache = None


def week_rng(user_id: int, today: date) -> random.Random:
    """Deterministic RNG keyed on (user_id, ISO year, ISO week) so a week's plan stays stable."""
    iso_year, iso_week, _ = today.isocalendar()
    seed = hashlib.sha256(f"{user_id}:{iso_year}-W{iso_week}".encode()).digest()
    return random.Random(int.from_bytes(seed[:8], "big"))


def _population_counts(db: Session) -> dict[str, tuple[int, int]]:
    """Return {exercise_key: (good_count, fail_count)} across all users, cached for 10 minutes."""
    global _pop_cache
    now = time.monotonic()
    if _pop_cache is not None and (now - _pop_cache[0]) < CACHE_TTL_S:
        return _pop_cache[1]

    rows = db.execute(
        select(ExerciseFeedback.exercise_key, ExerciseFeedback.rating, func.count())
        .where(ExerciseFeedback.rating.in_(("good", "disliked", "skipped")))
        .group_by(ExerciseFeedback.exercise_key, ExerciseFeedback.rating)
    ).all()
    counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for key, rating, n in rows:
        if rating == "good":
            counts[key][0] += int(n)
        else:
            counts[key][1] += int(n)
    result = {k: (v[0], v[1]) for k, v in counts.items()}
    _pop_cache = (now, result)
    return result


def prior_for(exercise_key: str, pop_counts: dict[str, tuple[int, int]] | None = None) -> tuple[float, float]:
    """Beta(alpha, beta) prior from anonymised population counts, capped at PRIOR_CAP pseudo-observations."""
    if not pop_counts:
        return (1.0, 1.0)
    good, fail = pop_counts.get(exercise_key, (0, 0))
    total = good + fail
    if total < MIN_POP_RATINGS:
        return (1.0, 1.0)
    weight = min(PRIOR_CAP, float(total))
    rate = good / total
    return (1.0 + weight * rate, 1.0 + weight * (1.0 - rate))


def posterior(
    db: Session | None,
    user_id: int,
    slot: str,
    user_counts: dict[str, tuple[int, int]] | None = None,
    pop_counts: dict[str, tuple[int, int]] | None = None,
) -> dict[str, tuple[float, float]]:
    """Compute Beta(alpha, beta) parameters per exercise_key for (user, slot).

    Pass `user_counts` and `pop_counts` directly in offline evaluations without a database.
    """
    if user_counts is None:
        if db is None:
            raise ValueError("Either db or user_counts must be provided")
        rows = db.execute(
            select(ExerciseFeedback.exercise_key, ExerciseFeedback.rating, func.count())
            .where(
                ExerciseFeedback.user_id == user_id,
                ExerciseFeedback.slot == slot,
                ExerciseFeedback.rating.in_(("good", "disliked", "skipped")),
            )
            .group_by(ExerciseFeedback.exercise_key, ExerciseFeedback.rating)
        ).all()
        counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for key, rating, n in rows:
            if rating == "good":
                counts[key][0] += int(n)
            else:
                counts[key][1] += int(n)
        user_counts = {k: (v[0], v[1]) for k, v in counts.items()}

    if pop_counts is None and db is not None:
        pop_counts = _population_counts(db)

    keys = set(user_counts) | set(pop_counts or {})
    out: dict[str, tuple[float, float]] = {}
    for key in keys:
        a0, b0 = prior_for(key, pop_counts)
        good, fail = user_counts.get(key, (0, 0))
        out[key] = (a0 + good, b0 + fail)
    return out


def choose(
    candidates: list[Exercise],
    posteriors: dict[str, tuple[float, float]],
    rng: random.Random,
    pop_counts: dict[str, tuple[int, int]] | None = None,
) -> Exercise:
    """Sample one exercise from `candidates` using Thompson sampling."""
    if len(candidates) == 1:
        return candidates[0]
    best = candidates[0]
    best_draw = -1.0
    for ex in candidates:
        alpha, beta = posteriors.get(ex.key) or prior_for(ex.key, pop_counts)
        draw = rng.betavariate(alpha, beta)
        if draw > best_draw:
            best_draw = draw
            best = ex
    return best
