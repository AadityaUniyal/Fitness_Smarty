"""The exercise library: common strength exercises, the muscles they train and what they need.

Hand-written from standard exercise descriptions. ``pattern`` is the program slot an exercise can fill;
``level`` is the experience it suits (1 beginner, 2 intermediate, 3 advanced); ``increment_kg`` is the smallest
practical jump in load (barbells 2.5 kg, dumbbells 2 kg a hand, machines and cables one plate, 5 kg or 2.5 kg).
Bodyweight exercises have no load to prescribe; they progress by reps and then by a harder variation.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Equipment = Literal["none", "dumbbells", "gym"]
Muscle = Literal["chest", "back", "shoulders", "quads", "hamstrings", "glutes", "biceps", "triceps", "core", "calves"]
Pattern = Literal[
    "squat",
    "hinge",
    "single_leg",
    "h_push",
    "v_push",
    "h_pull",
    "v_pull",
    "chest_iso",
    "side_delt",
    "rear_delt",
    "biceps",
    "triceps",
    "hamstring_iso",
    "calves",
    "core",
]

# What each level of kit includes: a gym has dumbbells and floor space too.
EQUIPMENT_INCLUDES: dict[Equipment, set[Equipment]] = {
    "none": {"none"},
    "dumbbells": {"none", "dumbbells"},
    "gym": {"none", "dumbbells", "gym"},
}


@dataclass(frozen=True)
class Exercise:
    key: str
    name: str
    pattern: Pattern
    primary: Muscle
    secondary: tuple[Muscle, ...]
    equipment: Equipment
    level: int
    loaded: bool
    increment_kg: float = 0.0
    cue: str = ""


def _e(key, name, pattern, primary, secondary, equipment, level, loaded=True, inc=2.5, cue=""):
    return Exercise(
        key, name, pattern, primary, tuple(secondary), equipment, level, loaded, inc if loaded else 0.0, cue
    )


EXERCISES: tuple[Exercise, ...] = (
    # Squat pattern
    _e(
        "goblet_squat",
        "Goblet squat",
        "squat",
        "quads",
        ["glutes", "core"],
        "dumbbells",
        1,
        inc=2,
        cue="Hold one dumbbell at your chest; sit between your heels, chest up.",
    ),
    _e(
        "back_squat",
        "Barbell back squat",
        "squat",
        "quads",
        ["glutes", "core"],
        "gym",
        2,
        cue="Bar on the upper back, brace, hips and knees bend together, thighs to at least parallel.",
    ),
    _e(
        "leg_press",
        "Leg press",
        "squat",
        "quads",
        ["glutes"],
        "gym",
        1,
        inc=5,
        cue="Feet shoulder-width, lower until knees reach about 90 degrees, don't lock out hard.",
    ),
    _e(
        "bodyweight_squat",
        "Bodyweight squat",
        "squat",
        "quads",
        ["glutes"],
        "none",
        1,
        loaded=False,
        cue="Arms forward for balance, sit back and down, stand tall.",
    ),
    # Hinge
    _e(
        "romanian_deadlift_db",
        "Dumbbell Romanian deadlift",
        "hinge",
        "hamstrings",
        ["glutes", "back"],
        "dumbbells",
        1,
        inc=2,
        cue="Soft knees, push the hips back, dumbbells close to the legs, flat back.",
    ),
    _e(
        "romanian_deadlift",
        "Barbell Romanian deadlift",
        "hinge",
        "hamstrings",
        ["glutes", "back"],
        "gym",
        2,
        cue="Hips back until you feel the hamstrings stretch; keep the bar against your thighs.",
    ),
    _e(
        "deadlift",
        "Conventional deadlift",
        "hinge",
        "glutes",
        ["hamstrings", "back", "quads"],
        "gym",
        3,
        cue="Bar over mid-foot, brace, push the floor away, lock out with the hips.",
    ),
    _e(
        "glute_bridge",
        "Glute bridge",
        "hinge",
        "glutes",
        ["hamstrings"],
        "none",
        1,
        loaded=False,
        cue="Feet flat, drive through the heels, squeeze at the top for a second.",
    ),
    # Single leg
    _e(
        "split_squat_db",
        "Dumbbell split squat",
        "single_leg",
        "quads",
        ["glutes"],
        "dumbbells",
        1,
        inc=2,
        cue="Long stance, drop the back knee straight down, front heel stays planted.",
    ),
    _e(
        "reverse_lunge",
        "Reverse lunge",
        "single_leg",
        "quads",
        ["glutes"],
        "none",
        1,
        loaded=False,
        cue="Step back, lower the back knee towards the floor, push through the front heel.",
    ),
    _e(
        "bulgarian_split_squat",
        "Bulgarian split squat",
        "single_leg",
        "quads",
        ["glutes"],
        "dumbbells",
        2,
        inc=2,
        cue="Back foot on a bench, most weight on the front leg.",
    ),
    # Horizontal push
    _e(
        "push_up",
        "Push-up",
        "h_push",
        "chest",
        ["triceps", "shoulders"],
        "none",
        1,
        loaded=False,
        cue="Hands under the shoulders, body in one line, chest to a fist's height from the floor.",
    ),
    _e(
        "db_bench_press",
        "Dumbbell bench press",
        "h_push",
        "chest",
        ["triceps", "shoulders"],
        "dumbbells",
        1,
        inc=2,
        cue="Shoulder blades pulled back, lower to chest level, press up and slightly in.",
    ),
    _e(
        "bench_press",
        "Barbell bench press",
        "h_push",
        "chest",
        ["triceps", "shoulders"],
        "gym",
        2,
        cue="Feet planted, slight arch, bar to the lower chest, press back over the shoulders.",
    ),
    # Vertical push
    _e(
        "db_shoulder_press",
        "Seated dumbbell shoulder press",
        "v_push",
        "shoulders",
        ["triceps"],
        "dumbbells",
        1,
        inc=2,
        cue="Back supported, press overhead without flaring the ribs.",
    ),
    _e(
        "overhead_press",
        "Standing barbell overhead press",
        "v_push",
        "shoulders",
        ["triceps", "core"],
        "gym",
        2,
        cue="Squeeze glutes, press the bar in a straight line, head through at the top.",
    ),
    _e(
        "pike_push_up",
        "Pike push-up",
        "v_push",
        "shoulders",
        ["triceps"],
        "none",
        2,
        loaded=False,
        cue="Hips high, lower the top of the head towards the floor between the hands.",
    ),
    # Horizontal pull
    _e(
        "one_arm_db_row",
        "One-arm dumbbell row",
        "h_pull",
        "back",
        ["biceps"],
        "dumbbells",
        1,
        inc=2,
        cue="Hand and knee on a bench, pull the dumbbell to the hip.",
    ),
    _e(
        "seated_cable_row",
        "Seated cable row",
        "h_pull",
        "back",
        ["biceps"],
        "gym",
        1,
        inc=5,
        cue="Chest tall, pull the handle to the stomach, squeeze the shoulder blades.",
    ),
    _e(
        "barbell_row",
        "Barbell bent-over row",
        "h_pull",
        "back",
        ["biceps", "hamstrings"],
        "gym",
        2,
        cue="Hinge to about 45 degrees, pull the bar to the lower ribs.",
    ),
    _e(
        "inverted_row",
        "Inverted row (under a table or bar)",
        "h_pull",
        "back",
        ["biceps"],
        "none",
        1,
        loaded=False,
        cue="Body straight, pull the chest to the edge or bar.",
    ),
    # Vertical pull
    _e(
        "lat_pulldown",
        "Lat pulldown",
        "v_pull",
        "back",
        ["biceps"],
        "gym",
        1,
        inc=5,
        cue="Pull the bar to the upper chest, elbows down and back.",
    ),
    _e(
        "pull_up",
        "Pull-up",
        "v_pull",
        "back",
        ["biceps"],
        "gym",
        3,
        loaded=False,
        cue="From a dead hang, pull until the chin clears the bar.",
    ),
    _e(
        "db_pullover",
        "Dumbbell pullover",
        "v_pull",
        "back",
        ["chest"],
        "dumbbells",
        1,
        inc=2,
        cue="Lying on a bench, lower the dumbbell behind the head with slightly bent arms.",
    ),
    # Accessories
    _e(
        "db_fly",
        "Dumbbell fly",
        "chest_iso",
        "chest",
        [],
        "dumbbells",
        1,
        inc=2,
        cue="Slight elbow bend, open wide until a stretch, hug back up.",
    ),
    _e(
        "lateral_raise",
        "Dumbbell lateral raise",
        "side_delt",
        "shoulders",
        [],
        "dumbbells",
        1,
        inc=1,
        cue="Raise to shoulder height leading with the elbows.",
    ),
    _e(
        "face_pull",
        "Cable face pull",
        "rear_delt",
        "shoulders",
        ["back"],
        "gym",
        1,
        inc=2.5,
        cue="Rope to the face, elbows high, rotate the hands back.",
    ),
    _e(
        "reverse_fly_db",
        "Bent-over reverse fly",
        "rear_delt",
        "shoulders",
        ["back"],
        "dumbbells",
        1,
        inc=1,
        cue="Hinge forward, raise the dumbbells out to the sides.",
    ),
    _e(
        "db_curl",
        "Dumbbell curl",
        "biceps",
        "biceps",
        [],
        "dumbbells",
        1,
        inc=1,
        cue="Elbows by the sides, curl without swinging.",
    ),
    _e(
        "triceps_pushdown",
        "Cable triceps pushdown",
        "triceps",
        "triceps",
        [],
        "gym",
        1,
        inc=2.5,
        cue="Elbows pinned, push the bar or rope down to full extension.",
    ),
    _e(
        "overhead_triceps_db",
        "Overhead dumbbell triceps extension",
        "triceps",
        "triceps",
        [],
        "dumbbells",
        1,
        inc=1,
        cue="Both hands on one dumbbell, lower behind the head, extend.",
    ),
    _e(
        "bench_dip",
        "Bench dip",
        "triceps",
        "triceps",
        ["chest"],
        "none",
        1,
        loaded=False,
        cue="Hands on a bench behind you, lower until elbows reach 90 degrees.",
    ),
    _e(
        "leg_curl",
        "Machine leg curl",
        "hamstring_iso",
        "hamstrings",
        [],
        "gym",
        1,
        inc=2.5,
        cue="Curl the pad towards you, control the way back.",
    ),
    _e(
        "calf_raise",
        "Standing calf raise",
        "calves",
        "calves",
        [],
        "none",
        1,
        loaded=False,
        cue="On a step, lower the heels below the step and rise onto the toes.",
    ),
    _e(
        "plank",
        "Plank",
        "core",
        "core",
        [],
        "none",
        1,
        loaded=False,
        cue="Forearms down, body straight, squeeze glutes and brace. Count seconds instead of reps.",
    ),
    _e(
        "dead_bug",
        "Dead bug",
        "core",
        "core",
        [],
        "none",
        1,
        loaded=False,
        cue="Lower back pressed down, extend opposite arm and leg slowly.",
    ),
)

BY_KEY: dict[str, Exercise] = {e.key: e for e in EXERCISES}


def candidates(pattern: Pattern, equipment: Equipment, level: int, avoid: set[str]) -> list[Exercise]:
    """Exercises for a slot that the user's kit and experience allow, in library order (preferred first)."""
    kit = EQUIPMENT_INCLUDES[equipment]
    eligible = [
        e for e in EXERCISES if e.pattern == pattern and e.equipment in kit and e.level <= level and e.key not in avoid
    ]
    # With more kit, prefer loaded versions (they can progress by load), then the most specific equipment.
    rank = {"gym": 0, "dumbbells": 1, "none": 2}
    return sorted(eligible, key=lambda e: (not e.loaded, rank[e.equipment] if equipment != "none" else 0))
