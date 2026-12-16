"""Replay real workout_sets histories from the database through the RIR rule and Kalman tracker.

    python -m eval.replay_strength_logs
"""

from __future__ import annotations

import json
from collections import defaultdict

from sqlalchemy import select

from app.db import SessionLocal
from app.models import WorkoutSet
from app.training.exercises import BY_KEY
from app.training.strength import SetLog, autoregulate, track_calibrated


def replay() -> dict:
    with SessionLocal() as db:
        rows = db.scalars(
            select(WorkoutSet).order_by(WorkoutSet.user_id, WorkoutSet.exercise_key, WorkoutSet.performed_on)
        ).all()

    by_user_ex: dict[tuple[int, str], list[SetLog]] = defaultdict(list)
    for r in rows:
        if r.weight_kg:
            by_user_ex[(r.user_id, r.exercise_key)].append(
                SetLog(r.performed_on, r.weight_kg, r.reps, r.rir)
            )

    trajectories = 0
    for (_, ex_key), logs in by_user_ex.items():
        if len(logs) < 2 or ex_key not in BY_KEY:
            continue
        trajectories += 1
        _ = track_calibrated(logs)
        _ = autoregulate(logs[-1].weight_kg, logs[-1].rir, 2, BY_KEY[ex_key].increment_kg)

    return {"total_sets": len(rows), "replayed_trajectories": trajectories}


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
