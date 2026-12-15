import { describe, expect, it } from 'vitest';
import { addDays, defaultMeal, isoDate, relativeDay } from './dates';

describe('dates', () => {
  it('formats the local calendar date, not UTC', () => {
    // 00:30 local on 1 March is still 28/29 Feb in UTC for anyone east of Greenwich.
    expect(isoDate(new Date(2026, 2, 1, 0, 30))).toBe('2026-03-01');
  });

  it('adds days across month and year ends', () => {
    expect(addDays('2026-02-28', 1)).toBe('2026-03-01');
    expect(addDays('2026-12-31', 1)).toBe('2027-01-01');
    expect(addDays('2026-03-01', -1)).toBe('2026-02-28');
  });

  it('names today and yesterday', () => {
    expect(relativeDay('2026-12-14', '2026-12-14')).toBe('Today');
    expect(relativeDay('2026-12-13', '2026-12-14')).toBe('Yesterday');
  });

  it('picks the meal from the time of day', () => {
    expect(defaultMeal(new Date(2026, 0, 1, 8))).toBe('breakfast');
    expect(defaultMeal(new Date(2026, 0, 1, 13))).toBe('lunch');
    expect(defaultMeal(new Date(2026, 0, 1, 17))).toBe('snack');
    expect(defaultMeal(new Date(2026, 0, 1, 21))).toBe('dinner');
  });
});
