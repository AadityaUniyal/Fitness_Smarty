import pytest

from app.coach.profile import (
    ACTIVITY_FACTORS,
    PRIOR_REL_SD,
    Profile,
    bmr_mifflin_st_jeor,
    prior_tdee,
)

MALE = Profile(sex="male", age=30, height_cm=180, weight_kg=80, activity="moderate")
FEMALE = Profile(sex="female", age=25, height_cm=165, weight_kg=60, activity="sedentary")


def test_bmr_male_known_value():
    # 10*80 + 6.25*180 - 5*30 + 5 = 800 + 1125 - 150 + 5 = 1780
    assert bmr_mifflin_st_jeor(MALE) == pytest.approx(1780.0)


def test_bmr_female_known_value():
    # 10*60 + 6.25*165 - 5*25 - 161 = 600 + 1031.25 - 125 - 161 = 1345.25
    assert bmr_mifflin_st_jeor(FEMALE) == pytest.approx(1345.25)


def test_activity_factors_are_standard():
    assert ACTIVITY_FACTORS == {
        "sedentary": 1.2,
        "light": 1.375,
        "moderate": 1.55,
        "active": 1.725,
        "very_active": 1.9,
    }


def test_prior_tdee_mean_and_sd():
    mean, sd = prior_tdee(MALE)
    # 1780 * 1.55 = 2759
    assert mean == pytest.approx(2759.0)
    assert sd == pytest.approx(PRIOR_REL_SD * 2759.0)
    assert 0.10 <= sd / mean <= 0.15
