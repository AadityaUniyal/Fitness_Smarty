import { describe, expect, it } from 'vitest';
import { freshCheckIn, repeatItems, todayStatus } from './meals';
import type { LogEntry, Target, TodayView } from './types';

const entry = (overrides: Partial<LogEntry> = {}): LogEntry => ({
  id: 1,
  eaten_on: '2026-12-13',
  meal: 'lunch',
  food_code: 'T1',
  name: 'Test roti',
  portion_text: '2 roti',
  grams: 80,
  kcal: 160,
  protein_g: 6,
  carbs_g: 32,
  fat_g: 2,
  ...overrides,
});

const target = (week_start: string, calories: number): Target => ({
  week_start,
  calories,
  protein_g: 100,
  carbs_g: 200,
  fat_g: 50,
  tdee: 2200,
  tdee_sd: 150,
  confidence: 'medium',
  explanation: [],
});

function view(kcal: number, protein_g: number, entries: LogEntry[]): TodayView {
  return {
    date: '2026-12-14',
    target: target('2026-12-14', 2000),
    day: { date: '2026-12-14', entries, totals: { kcal, protein_g, carbs_g: 0, fat_g: 0 } },
    latest_weight: null,
    trend_kg: null,
  };
}

describe('meal helpers', () => {
  it('repeats database foods by code and custom foods by their stored values', () => {
    const items = repeatItems([entry(), entry({ food_code: null, name: 'Momos', kcal: 300, protein_g: 12 })]);
    expect(items[0]).toEqual({ food_code: 'T1', grams: 80, portion_text: '2 roti' });
    expect(items[1]).toMatchObject({ custom_name: 'Momos', custom_kcal: 300, custom_protein_g: 12 });
    expect(items[1]).not.toHaveProperty('food_code');
  });

  it('sums up the day so far', () => {
    expect(todayStatus(view(0, 0, [])).status).toBe('empty');
    expect(todayStatus(view(2200, 50, [entry()])).status).toBe('over'); // over 105% of target
    expect(todayStatus(view(1500, 110, [entry()])).status).toBe('protein-met'); // protein goal met
    expect(todayStatus(view(1500, 50, [entry()])).status).toBe('on-track');
  });

  it('shows the check-in only in the first three days of a new target week', () => {
    const history = [target('2026-12-07', 2010), target('2026-12-14', 2160)];
    expect(freshCheckIn(history, '2026-12-14')?.previous.calories).toBe(2010);
    expect(freshCheckIn(history, '2026-12-16')).not.toBeNull();
    expect(freshCheckIn(history, '2026-12-17')).toBeNull();
    expect(freshCheckIn(history.slice(1), '2026-12-14')).toBeNull();
  });
});
