"""Build a weekly strength program from a person's goal, experience, days per week, session length and kit.

Evidence it leans on, and where it is only a default:
* Beginners: 2-3 total-body sessions a week (ACSM position stand "Progression models in resistance training for
  healthy adults", Med Sci Sports Exerc 2009;41:687-708).
* Weekly sets per muscle: more sets give more growth, with the evidence resolving the dose-response only up to
  about 10 sets per muscle per week (Schoenfeld, Ogborn and Krieger, J Sports Sci, meta-analysis of 15 studies).
  The builder reports each muscle's weekly sets so the user can see where they stand; it doesn't promise a number.
* Rep ranges, effort (reps in reserve, RIR: Zourdos et al. 2016 scale) and rest times are common coaching
  defaults chosen for this app, not findings of a particular study.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Literal

from .exercises import BY_KEY, Equipment, Exercise, Pattern, candidates

Goal = Literal["muscle", "strength", "fat_loss", "fitness"]
Experience = Literal["beginner", "intermediate", "advanced"]

LEVEL = {"beginner": 1, "intermediate": 2, "advanced": 3}


@dataclass(frozen=True)
class Scheme:
    reps_low: int
    reps_high: int
    rir: int  # target reps in reserve on working sets
    rest_s: int


SCHEMES: dict[Goal, Scheme] = {
    "strength": Scheme(4, 6, 2, 180),
    "muscle": Scheme(8, 12, 2, 90),
    "fat_loss": Scheme(10, 15, 2, 60),
    "fitness": Scheme(8, 12, 3, 75),
}
SETS = {"beginner": 2, "intermediate": 3, "advanced": 4}
WORK_SECONDS_PER_SET = 45
SETUP_SECONDS_PER_EXERCISE = 90

# Session templates: slots in priority order. When time is short the last slots are dropped first.
TEMPLATES: dict[str, tuple[Pattern, ...]] = {
    "full_a": ("squat", "h_push", "h_pull", "hinge", "v_push", "core", "biceps", "calves"),
    "full_b": ("hinge", "v_pull", "single_leg", "h_push", "side_delt", "triceps", "core"),
    "full_c": ("single_leg", "h_pull", "v_push", "squat", "rear_delt", "biceps", "core"),
    "upper": ("h_push", "h_pull", "v_push", "v_pull", "side_delt", "biceps", "triceps"),
    "lower": ("squat", "hinge", "single_leg", "hamstring_iso", "calves", "core"),
    "push": ("h_push", "v_push", "chest_iso", "side_delt", "triceps"),
    "pull": ("v_pull", "h_pull", "rear_delt", "biceps", "core"),
    "legs": ("squat", "hinge", "single_leg", "hamstring_iso", "calves"),
}
SPLITS: dict[int, tuple[str, ...]] = {
    2: ("full_a", "full_b"),
    3: ("full_a", "full_b", "full_c"),
    4: ("upper", "lower", "upper", "lower"),
    5: ("push", "pull", "legs", "upper", "lower"),
    6: ("push", "pull", "legs", "push", "pull", "legs"),
}
SESSION_NAMES = {
    "full_a": "Full body A",
    "full_b": "Full body B",
    "full_c": "Full body C",
    "upper": "Upper body",
    "lower": "Lower body",
    "push": "Push",
    "pull": "Pull",
    "legs": "Legs",
}


@dataclass
class PlannedExercise:
    exercise: Exercise
    sets: int
    reps_low: int
    reps_high: int
    rir: int
    rest_s: int


@dataclass
class Session:
    day: int  # 1-based position in the week
    template: str
    name: str
    exercises: list[PlannedExercise]
    minutes: int


@dataclass
class Program:
    sessions: list[Session]
    weekly_sets: dict[str, float]  # per muscle; secondary muscles count half a set
    notes: list[str] = field(default_factory=list)


def _minutes(exercises: list[PlannedExercise]) -> int:
    seconds = sum(SETUP_SECONDS_PER_EXERCISE + p.sets * (WORK_SECONDS_PER_SET + p.rest_s) for p in exercises)
    return round(seconds / 60)


def build_program(
    goal: Goal,
    experience: Experience,
    days: int,
    session_minutes: int,
    equipment: Equipment,
    avoid: set[str] | None = None,
    swaps: dict[str, str] | None = None,
) -> Program:
    """`swaps` maps a slot ("full_a:squat") to an exercise key the user (or the recommender) chose for it."""
    if days not in SPLITS:
        raise ValueError("days must be between 2 and 6")
    avoid = avoid or set()
    swaps = swaps or {}
    scheme = SCHEMES[goal]
    sets = SETS[experience]
    sessions: list[Session] = []
    for day, template in enumerate(SPLITS[days], start=1):
        chosen: list[PlannedExercise] = []
        used: set[str] = set()
        for pattern in TEMPLATES[template]:
            options = [e for e in candidates(pattern, equipment, LEVEL[experience], avoid) if e.key not in used]
            if not options:
                continue
            swap = swaps.get(f"{template}:{pattern}")
            pick = BY_KEY[swap] if swap in {e.key for e in options} else options[0]
            used.add(pick.key)
            # Accessories (single-joint work) get one set fewer than the main lifts, never below 2.
            main = pattern in {"squat", "hinge", "single_leg", "h_push", "v_push", "h_pull", "v_pull"}
            chosen.append(
                PlannedExercise(
                    pick,
                    sets if main else max(2, sets - 1),
                    scheme.reps_low,
                    scheme.reps_high,
                    scheme.rir + (1 if experience == "beginner" else 0),
                    scheme.rest_s,
                )
            )
            if _minutes(chosen) > session_minutes:
                chosen.pop()
                break
        sessions.append(Session(day, template, SESSION_NAMES[template], chosen, _minutes(chosen)))

    weekly: dict[str, float] = defaultdict(float)
    for s in sessions:
        for p in s.exercises:
            weekly[p.exercise.primary] += p.sets
            for m in p.exercise.secondary:
                weekly[m] += p.sets / 2
    notes = []
    low = sorted(m for m in ("chest", "back", "quads", "hamstrings", "glutes", "shoulders") if weekly.get(m, 0) < 6)
    if low:
        notes.append(
            "Fewer than 6 weekly sets for " + ", ".join(low) + ". More sessions or longer ones would add volume; "
            "research on muscle growth finds more weekly sets help, up to at least about 10 per muscle."
        )
    if experience == "beginner":
        notes.append("Beginners keep one extra rep in reserve while learning technique.")
    return Program(sessions, dict(weekly), notes)
