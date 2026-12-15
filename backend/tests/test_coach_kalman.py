import copy
import random
from datetime import date, timedelta

import pytest

from app.coach import kalman
from app.coach.expenditure import ExpenditureEstimate, estimate_expenditure
from app.coach.kalman import estimate_expenditure_kalman
from app.coach.policies import make_adaptive_policy
from app.coach.profile import Profile, prior_tdee
from app.coach.simulate import simulate_user

MALE = Profile(sex="male", age=30, height_cm=180, weight_kg=80, activity="moderate")
FEMALE = Profile(sex="female", age=25, height_cm=165, weight_kg=60, activity="moderate")
START = date(2026, 3, 1)
DEFICIT_RATE = -500.0 / 7700.0  # kg/day for a 500 kcal/day deficit at the assumed 7,700 kcal/kg


def _history(days: int, logged: float = 2000.0, kg_per_day: float = DEFICIT_RATE, start_kg: float = 80.0):
    """Constant logged intake and perfectly linear weight; returns (intakes, weights, as_of)."""
    dates = [START + timedelta(days=i) for i in range(days)]
    intakes = {d: logged for d in dates}
    weights = {d: start_kg + kg_per_day * i for i, d in enumerate(dates)}
    return intakes, weights, dates[-1]


def test_converges_to_true_tdee_on_noise_free_data():
    # True TDEE 2,500: eating 2,000 gives exactly the weight change of a 500 kcal/day deficit.
    intakes, weights, as_of = _history(84)
    est = estimate_expenditure_kalman(MALE, intakes, weights, as_of=as_of, window_days=84)
    assert est.data_tdee == pytest.approx(2500.0, abs=2.0)
    assert est.tdee == pytest.approx(2500.0, abs=10.0)  # small pull towards the 2,759 kcal formula
    assert est.confidence == "high"
    assert est.weight_slope_kg_per_week == pytest.approx(7 * DEFICIT_RATE, abs=0.005)


def test_unlogged_days_use_mean_intake_not_zero():
    intakes, weights, as_of = _history(28)
    sparse = {d: v for i, (d, v) in enumerate(sorted(intakes.items())) if i % 3 == 0}  # 10 of 28 days
    est = estimate_expenditure_kalman(MALE, sparse, weights, as_of=as_of)
    assert est.logged_days == 10
    assert est.avg_logged_intake == pytest.approx(2000.0)
    # Treating the 18 missing days as zero would imply a burn hundreds of kcal lower.
    assert est.data_tdee == pytest.approx(2500.0, abs=5.0)


def test_missing_days_widen_uncertainty():
    intakes, weights, as_of = _history(28)
    sparse = {d: v for i, (d, v) in enumerate(sorted(intakes.items())) if i % 2 == 0}
    full = estimate_expenditure_kalman(MALE, intakes, weights, as_of=as_of)
    half = estimate_expenditure_kalman(MALE, sparse, weights, as_of=as_of)
    assert half.data_sd > full.data_sd


def test_uncertainty_shrinks_with_more_data():
    sds = []
    for days in (14, 28, 56):
        intakes, weights, as_of = _history(days)
        sds.append(estimate_expenditure_kalman(MALE, intakes, weights, as_of=as_of, window_days=days).sd)
    assert sds[0] > sds[1] > sds[2]


def test_fewer_weigh_ins_mean_wider_estimate():
    intakes, weights, as_of = _history(28)
    weekly = {d: w for i, (d, w) in enumerate(sorted(weights.items())) if i % 7 == 0}
    daily_est = estimate_expenditure_kalman(MALE, intakes, weights, as_of=as_of)
    weekly_est = estimate_expenditure_kalman(MALE, intakes, weekly, as_of=as_of)
    assert weekly_est.sd > daily_est.sd


def test_noisier_scale_means_wider_estimate():
    intakes, weights, as_of = _history(28)
    noisy = {d: w + (0.8 if i % 2 else -0.8) for i, (d, w) in enumerate(sorted(weights.items()))}
    calm = estimate_expenditure_kalman(MALE, intakes, weights, as_of=as_of)
    rough = estimate_expenditure_kalman(MALE, intakes, noisy, as_of=as_of)
    assert rough.sd > calm.sd


def test_under_reporting_absorbed_in_logged_units():
    # Maintenance at a true 2,500 kcal/day, but only 75% of food is logged.
    intakes, weights, as_of = _history(84, logged=0.75 * 2500.0, kg_per_day=0.0, start_kg=60.0)
    est = estimate_expenditure_kalman(FEMALE, intakes, weights, as_of=as_of, window_days=84)
    assert est.tdee == pytest.approx(0.75 * 2500.0, abs=15.0)


def test_no_data_returns_formula_prior():
    est = estimate_expenditure_kalman(MALE, {}, {}, as_of=START)
    mean, _ = prior_tdee(MALE)
    assert est.tdee == pytest.approx(mean)
    assert est.data_tdee is None and est.data_sd is None
    assert est.confidence == "low"
    assert any("formula" in line for line in est.explanation)


@pytest.mark.parametrize(
    "trim",
    [
        lambda i, w: (i, dict(list(sorted(w.items()))[:3])),  # only 3 weigh-ins
        lambda i, w: (i, {d: v for d, v in w.items() if d < START + timedelta(days=9)}),  # span < 10 days
        lambda i, w: (dict(list(sorted(i.items()))[:6]), w),  # only 6 logged days
    ],
)
def test_formula_only_when_data_insufficient(trim):
    intakes, weights, as_of = _history(28)
    intakes, weights = trim(intakes, weights)
    est = estimate_expenditure_kalman(MALE, intakes, weights, as_of=as_of)
    ols = estimate_expenditure(MALE, intakes, weights, as_of=as_of)
    assert est.data_tdee is None
    assert est.confidence == "low"
    assert est.tdee == pytest.approx(prior_tdee(MALE)[0])
    assert est.explanation == ols.explanation  # same minimum-data rules and wording as the regression


def test_data_outside_window_is_ignored():
    intakes, weights, as_of = _history(28)
    old = {d - timedelta(days=100): v for d, v in intakes.items()}
    est = estimate_expenditure_kalman(MALE, old, weights, as_of=as_of)
    assert est.logged_days == 0 and est.data_tdee is None


def test_deterministic():
    rng = random.Random(3)
    intakes, weights, as_of = _history(28)
    intakes = {d: v * (1 + 0.1 * rng.gauss(0, 1)) for d, v in intakes.items()}
    weights = {d: round(w + 0.5 * rng.gauss(0, 1), 1) for d, w in weights.items()}
    a = estimate_expenditure_kalman(MALE, intakes, weights, as_of=as_of)
    b = estimate_expenditure_kalman(MALE, dict(reversed(list(intakes.items()))), weights, as_of=as_of)
    assert a == b


def test_same_interface_and_plain_english_explanation():
    intakes, weights, as_of = _history(28)
    est = estimate_expenditure_kalman(MALE, intakes, weights, as_of=as_of)
    assert isinstance(est, ExpenditureEstimate)
    text = " ".join(est.explanation)
    assert 2 <= len(est.explanation) <= 4
    assert "fell 0.45 kg/week" in text and "2,000 kcal" in text and "28 logged days" in text
    assert "kalman" not in text.lower() and "posterior" not in text.lower()
    # The explanation's arithmetic adds up: intake - weight change in kcal = data estimate.
    implied = est.avg_logged_intake - est.weight_slope_kg_per_week / 7 * 7700
    assert implied == pytest.approx(est.data_tdee)


def test_specialised_predict_matches_full_matrix_product():
    rng = random.Random(1)
    a = [[rng.gauss(0, 1) for _ in range(5)] for _ in range(5)]
    p = [[sum(a[i][m] * a[j][m] for m in range(5)) for j in range(5)] for i in range(5)]
    x = [80.0, 2500.0, 0.1, 0.05, -0.02]
    u, du_db, intake_var, kcal_per_kg, water_var = 2100.0, 2000.0, 40000.0, 7700.0, 0.1
    scale = (1 + x[3]) / kcal_per_kg
    f = [[1.0 if i == j else 0.0 for j in range(5)] for i in range(5)]
    f[0] = [1.0, -scale, 0.0, (u - x[1]) / kcal_per_kg, scale * du_db]
    f[2][2] = kalman.WATER_PHI
    fp = [[sum(f[i][m] * p[m][j] for m in range(5)) for j in range(5)] for i in range(5)]
    expected = [[sum(fp[i][m] * f[j][m] for m in range(5)) for j in range(5)] for i in range(5)]
    expected[0][0] += intake_var * scale**2 + kalman.TISSUE_STEP_SD_KG**2
    expected[1][1] += kalman.TDEE_STEP_SD**2
    expected[2][2] += water_var

    got = copy.deepcopy(p)
    kalman._predict(list(x), got, u, du_db, intake_var, kcal_per_kg, water_var)
    for i in range(5):
        for j in range(5):
            assert got[i][j] == pytest.approx(expected[i][j], abs=1e-12)


def test_adaptive_policy_accepts_kalman_estimator():
    policy = make_adaptive_policy(estimator=estimate_expenditure_kalman)
    a = simulate_user(11, 6, policy, start=START)
    b = simulate_user(11, 6, policy, start=START)
    assert [t.calories for t in a.targets] == [t.calories for t in b.targets]
    assert any("from your food logs and weigh-ins" in t.reasons[0] for t in a.targets)
