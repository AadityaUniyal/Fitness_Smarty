"""Build a weekly strength program from a person's goal, experience, days per week, session length and kit.

Evidence it leans on, and where it is only a default:
* Beginners: 2-3 total-body sessions a week (ACSM position stand "Progression models in resistance training for
  healthy adults", Med Sci Sports Exerc 2009;41:687-708).
* Weekly sets per muscle: more sets give more growth, with the evidence resolving the dose-response only up to
  about 10 sets per muscle per week (Schoenfeld, Ogborn and Krieger, J Sports Sci, meta-analysis of 15 studies).
  The builder reports each muscle's weekly sets so the user can see where they stand; it doesn't promise a number.
* Training a muscle once or twice a week: when weekly sets are matched, studies find similar growth
  (Schoenfeld, Grgic and Krieger, J Sports Sci 2019, meta-analysis), so body-part ("bro") splits are offered,
  with a note to keep weekly sets up.
* Rep ranges, effort (reps in reserve, RIR: Zourdos et al. 2016 scale) and rest times are common coaching
  defaults chosen for this app, not findings of a particular study.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Literal

from .exercises import BY_KEY, EQUIPMENT_INCLUDES, Equipment, Exercise, Pattern, candidates

Goal = Literal["muscle", "strength", "fat_loss", "fitness"]
SplitStyle = Literal["auto", "full_body", "upper_lower", "ppl", "bro", "custom"]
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
    # Body-part days: a pattern listed twice gets a second, different exercise.
    "chest": ("h_push", "h_push", "chest_iso", "h_push", "chest_iso", "triceps"),
    "back": ("v_pull", "h_pull", "h_pull", "v_pull", "rear_delt", "biceps"),
    "shoulders": ("v_push", "side_delt", "rear_delt", "v_push", "side_delt", "core"),
    "arms": ("biceps", "triceps", "biceps", "triceps", "biceps", "triceps"),
    "legs_full": ("squat", "hinge", "single_leg", "squat", "hamstring_iso", "calves", "core"),
    "chest_triceps": ("h_push", "h_push", "chest_iso", "triceps", "triceps"),
    "back_biceps": ("v_pull", "h_pull", "h_pull", "biceps", "biceps"),
    "shoulders_arms": ("v_push", "side_delt", "rear_delt", "biceps", "triceps", "core"),
}
SPLITS: dict[int, tuple[str, ...]] = {
    2: ("full_a", "full_b"),
    3: ("full_a", "full_b", "full_c"),
    4: ("upper", "lower", "upper", "lower"),
    5: ("push", "pull", "legs", "upper", "lower"),
    6: ("push", "pull", "legs", "push", "pull", "legs"),
}
# Which sessions each split style uses for each number of days. "auto" picks by days, as before.
SPLIT_STYLES: dict[str, dict[int, tuple[str, ...]]] = {
    "auto": SPLITS,
    "full_body": {
        2: ("full_a", "full_b"),
        3: ("full_a", "full_b", "full_c"),
        4: ("full_a", "full_b", "full_c", "full_a"),
    },
    "upper_lower": {
        2: ("upper", "lower"),
        3: ("upper", "lower", "upper"),
        4: ("upper", "lower", "upper", "lower"),
        6: ("upper", "lower", "upper", "lower", "upper", "lower"),
    },
    "ppl": {3: ("push", "pull", "legs"), 6: ("push", "pull", "legs", "push", "pull", "legs")},
    "bro": {
        4: ("chest_triceps", "back_biceps", "legs_full", "shoulders_arms"),
        5: ("chest", "back", "legs_full", "shoulders", "arms"),
    },
}
SPLIT_LABELS = {
    "auto": "Smarty picks",
    "full_body": "Full body",
    "upper_lower": "Upper / lower",
    "ppl": "Push / pull / legs",
    "bro": "Body part (bro split)",
    "custom": "Your own split",
}
CUSTOM_DAYS = (2, 3, 4, 5, 6)
CUSTOM_MAX_EXERCISES = 10
CUSTOM_NAME_MAX = 30
# Training weekdays (0 = Monday) when the user hasn't picked any: spread out, weekends free where possible.
DEFAULT_WEEKDAYS: dict[int, tuple[int, ...]] = {
    2: (0, 3),
    3: (0, 2, 4),
    4: (0, 1, 3, 4),
    5: (0, 1, 2, 3, 4),
    6: (0, 1, 2, 3, 4, 5),
}


def split_days(style: str) -> list[int]:
    """The days-per-week a split style supports."""
    if style == "custom":
        return list(CUSTOM_DAYS)
    return sorted(SPLIT_STYLES[style])


def weekdays_for(days: int, chosen: list[int] | None) -> list[int]:
    """The user's training weekdays if they fit the number of days, otherwise the default spread."""
    if chosen and len(set(chosen)) == days and all(0 <= d <= 6 for d in chosen):
        return sorted(set(chosen))
    return list(DEFAULT_WEEKDAYS[days])


SESSION_NAMES = {
    "full_a": "Full body A",
    "full_b": "Full body B",
    "full_c": "Full body C",
    "upper": "Upper body",
    "lower": "Lower body",
    "push": "Push",
    "pull": "Pull",
    "legs": "Legs",
    "chest": "Chest",
    "back": "Back",
    "shoulders": "Shoulders",
    "arms": "Arms",
    "legs_full": "Legs",
    "chest_triceps": "Chest and triceps",
    "back_biceps": "Back and biceps",
    "shoulders_arms": "Shoulders and arms",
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
    slots: list[str] = field(default_factory=list)  # each exercise's slot key, for swaps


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
    split: str = "auto",
    pref: dict[str, float] | None = None,
) -> Program:
    """`swaps` maps a slot ("full_a:squat", or "chest:2:h_push" for a pattern's second exercise in a session) to
    an exercise key the user chose for it. `split` is a key of SPLIT_STYLES; it must support `days`. `pref` orders
    each unswapped slot's options by what the user keeps (see `candidates`)."""
    if days not in SPLITS:
        raise ValueError("days must be between 2 and 6")
    if days not in SPLIT_STYLES.get(split, {}):
        raise ValueError(f"The {SPLIT_LABELS.get(split, split)} split doesn't come in {days} days a week")
    if split == "bro" and equipment == "none":
        raise ValueError(
            "A body-part split needs dumbbells or a gym: without them there are too few exercises per muscle"
        )
    avoid = avoid or set()
    swaps = swaps or {}
    scheme = SCHEMES[goal]
    sets = SETS[experience]
    sessions: list[Session] = []
    for day, template in enumerate(SPLIT_STYLES[split][days], start=1):
        chosen: list[PlannedExercise] = []
        slots: list[str] = []
        used: set[str] = set()
        seen: dict[str, int] = defaultdict(int)
        for pattern in TEMPLATES[template]:
            seen[pattern] += 1
            slot = f"{template}:{pattern}" if seen[pattern] == 1 else f"{template}:{seen[pattern]}:{pattern}"
            options = [e for e in candidates(pattern, equipment, LEVEL[experience], avoid, pref) if e.key not in used]
            if not options:
                continue
            swap = swaps.get(slot)
            pick = BY_KEY[swap] if swap in {e.key for e in options} else options[0]
            used.add(pick.key)
            chosen.append(_planned(pick, pattern in MAIN_PATTERNS, sets, scheme, experience))
            slots.append(slot)
            if _minutes(chosen) > session_minutes:
                chosen.pop()
                slots.pop()
                break
        sessions.append(Session(day, template, SESSION_NAMES[template], chosen, _minutes(chosen), slots))

    return _finish(sessions, split, experience)


def _planned(ex: Exercise, pattern_is_main: bool, sets: int, scheme: Scheme, experience: str) -> PlannedExercise:
    # Accessories (single-joint work) get one set fewer than the main lifts, never below 2.
    return PlannedExercise(
        ex,
        sets if pattern_is_main else max(2, sets - 1),
        scheme.reps_low,
        scheme.reps_high,
        scheme.rir + (1 if experience == "beginner" else 0),
        scheme.rest_s,
    )


MAIN_PATTERNS = {"squat", "hinge", "single_leg", "h_push", "v_push", "h_pull", "v_pull"}


def build_custom(
    goal: Goal,
    experience: Experience,
    days: list[dict],
    session_minutes: int,
    equipment: Equipment,
    avoid: set[str] | None = None,
    swaps: dict[str, str] | None = None,
) -> Program:
    """The user's own split: `days` is a list of {"name", "exercises": [keys]} in order.

    The user picks the exercises; Smarty sets sets, reps, effort and rest from the goal and experience, as for
    its own splits. An exercise the user has since marked as painful, or one their current kit can't do, is left
    out with a note. Sessions aren't trimmed to the time; a note says when one runs long.
    """
    avoid = avoid or set()
    swaps = swaps or {}
    kit = EQUIPMENT_INCLUDES[equipment]
    scheme = SCHEMES[goal]
    sets = SETS[experience]
    sessions: list[Session] = []
    dropped: list[str] = []
    long_days: list[str] = []
    for day, spec in enumerate(days, start=1):
        template = f"custom{day}"
        chosen: list[PlannedExercise] = []
        slots: list[str] = []
        used: set[str] = set()
        for i, key in enumerate(spec.get("exercises", []), start=1):
            ex = BY_KEY.get(key)
            if ex is None:
                continue
            slot = f"{template}:{i}:{ex.pattern}"
            swap = BY_KEY.get(swaps.get(slot, ""))
            if swap is not None and swap.pattern == ex.pattern and swap.equipment in kit and swap.key not in avoid:
                ex = swap
            if ex.key in used:
                continue
            if ex.key in avoid or ex.equipment not in kit:
                dropped.append(ex.name)
                continue
            used.add(ex.key)
            chosen.append(_planned(ex, ex.pattern in MAIN_PATTERNS, sets, scheme, experience))
            slots.append(slot)
        name = (spec.get("name") or "").strip() or f"Day {day}"
        minutes = _minutes(chosen)
        if minutes > session_minutes + 10:
            long_days.append(f"{name} (about {minutes} min)")
        sessions.append(Session(day, template, name, chosen, minutes, slots))
    program = _finish(sessions, "custom", experience)
    if dropped:
        program.notes.insert(
            0,
            "Left out because you marked it as painful or your kit can't do it: "
            + ", ".join(sorted(set(dropped)))
            + ". Edit your split to pick a replacement.",
        )
    if long_days:
        program.notes.insert(0, f"Longer than your {session_minutes} min: " + ", ".join(long_days) + ".")
    return program


def _finish(sessions: list[Session], split: str, experience: str) -> Program:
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
    if split == "bro":
        notes.append(
            "A body-part split trains each muscle once a week. Studies that match weekly sets find this builds "
            "about as much muscle as twice a week, so the sets per muscle below are what matter."
        )
    if experience == "beginner":
        notes.append("Beginners keep one extra rep in reserve while learning technique.")
    return Program(sessions, dict(weekly), notes)
