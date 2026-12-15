"""Smarty and Sakhi are for adults (18+).

Only the birth year is stored, and in a given year someone born in ``year - 18`` may still be 17. So the rule is a
19-year gap in calendar years: everyone let in is at least 18 on every day of the current year. Some people who
have just turned 18 have to wait until January; that is the price of never letting in a 17-year-old.
"""

from datetime import date

MIN_YEAR_GAP = 19


def latest_adult_birth_year(today: date) -> int:
    return today.year - MIN_YEAR_GAP


def is_adult(birth_year: int, today: date) -> bool:
    return birth_year <= latest_adult_birth_year(today)
