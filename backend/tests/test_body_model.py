"""Body model (app/coach/body.py): energy accounting, the Navy formula and the filter on known worlds."""

from datetime import date, timedelta

import numpy as np
import pytest

from app.coach.body import (
    RHO_FAT,
    RHO_LEAN,
    BodyFilter,
    deurenberg_body_fat,
    estimate_body,
    formula_tdee,
    lean_cap_per_day,
    navy_body_fat,
    partition,
)
from app.coach.profile import Profile

PROFILE = Profile(sex="male", age=24, height_cm=176, weight_kg=78, activity="moderate")
START = date(2026, 1, 5)


@pytest.mark.parametrize("energy", [-900.0, -300.0, 0.0, 250.0, 700.0])
@pytest.mark.parametrize("training", [0.0, 0.5, 1.0])
@pytest.mark.parametrize("fm", [6.0, 15.0, 35.0])
def test_partition_conserves_energy(energy, training, fm):
    new_fm, new_ffm = partition(np.array(fm), np.array(60.0), np.array(energy), training, 0.7, 0.033, days=7)
    stored = (new_fm - fm) * RHO_FAT + (new_ffm - 60.0) * RHO_LEAN
    assert stored == pytest.approx(energy * 7, abs=1e-6)


def test_leaner_people_lose_more_lean_in_a_deficit():
    lean_share = []
    for fm in (8.0, 30.0):
        new_fm, new_ffm = partition(np.array(fm), np.array(60.0), np.array(-500.0), 0.0, 0.5, 0.03, days=30)
        lean_share.append((new_ffm - 60.0) / ((new_fm - fm) + (new_ffm - 60.0)))
    assert lean_share[0] > lean_share[1] > 0


def test_training_protects_lean_mass_in_a_deficit_and_respects_the_cap():
    _, untrained = partition(np.array(15.0), np.array(60.0), np.array(-500.0), 0.0, 0.8, 0.033, days=30)
    _, trained = partition(np.array(15.0), np.array(60.0), np.array(-500.0), 1.0, 0.8, 0.033, days=30)
    assert trained > untrained
    _, surplus = partition(np.array(15.0), np.array(60.0), np.array(1500.0), 1.0, 1.0, 0.033, days=30)
    assert surplus - 60.0 <= 0.033 * 30 + 1e-9


def test_navy_formula_gives_sensible_values_and_refuses_bad_input():
    man = navy_body_fat("male", 178, waist_cm=85, neck_cm=38)
    assert man == pytest.approx(0.164, abs=0.01)
    woman = navy_body_fat("female", 163, waist_cm=74, neck_cm=32, hip_cm=98)
    assert 0.20 < woman < 0.32
    assert navy_body_fat("male", 178, waist_cm=35, neck_cm=38) is None
    assert navy_body_fat("female", 163, waist_cm=74, neck_cm=32) is None


def test_deurenberg_matches_the_published_equation():
    bmi = 78 / 1.76**2
    expected = (1.2 * bmi + 0.23 * 24 - 10.8 - 5.4) / 100
    assert deurenberg_body_fat("male", 24, 176, 78) == pytest.approx(expected)


def _world(days, offset, eat, true_bf=0.20, seed=0, training=0.0, theta=0.5, experience="beginner"):
    """Noise-light simulated person who obeys the model, with a hidden offset in real expenditure."""
    rng = np.random.default_rng(seed)
    fm, ffm = true_bf * 78.0, (1 - true_bf) * 78.0
    intakes, weights, truth = {}, {}, []
    for t in range(days):
        day = START + timedelta(days=t)
        energy = eat - (formula_tdee(PROFILE, fm + ffm) + offset)
        fm, ffm = (float(v) for v in partition(fm, ffm, energy, training, theta, lean_cap_per_day(experience)))
        intakes[day] = eat
        weights[day] = round(fm + ffm + rng.normal(0, 0.3), 1)
        truth.append((fm, ffm))
    return intakes, weights, truth


def test_filter_learns_a_hidden_expenditure_offset():
    tdee = float(formula_tdee(PROFILE, 78.0))
    intakes, weights, _ = _world(56, offset=-250.0, eat=tdee - 400)
    est = estimate_body(PROFILE, START, 78.0, START + timedelta(days=55), intakes, weights)
    assert est.b == pytest.approx(-250.0, abs=120)
    assert est.b_sd < 200


def test_tape_measurements_pull_body_fat_towards_the_truth():
    tdee = float(formula_tdee(PROFILE, 78.0))
    intakes, weights, truth = _world(56, offset=0.0, eat=tdee, true_bf=0.12)
    readings = {START + timedelta(days=t): 0.12 for t in range(0, 56, 7)}
    end = START + timedelta(days=55)
    without = estimate_body(PROFILE, START, 78.0, end, intakes, weights)
    with_tape = estimate_body(PROFILE, START, 78.0, end, intakes, weights, body_fat_readings=readings)
    true_bf = truth[-1][0] / sum(truth[-1])
    assert abs(with_tape.body_fat - true_bf) < abs(without.body_fat - true_bf)
    assert with_tape.body_fat_sd < without.body_fat_sd


def test_filter_survives_missing_logs_and_weigh_ins():
    f = BodyFilter(PROFILE, START, 78.0)
    for t in range(60):
        f.advance(intake=2400.0 if t % 3 == 0 else None, weight=78.0 if t % 7 == 0 else None, training=0.5)
    est = f.estimate()
    assert np.all(np.linalg.eigvalsh(np.array(est.cov)) > -1e-6)
    assert 60 < est.weight < 95
    assert est.logged_days == 20 and est.weigh_ins == 9
