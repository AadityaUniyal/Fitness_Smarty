import { describe, expect, it } from 'vitest';
import { mealLogged, portionText } from './plan';
import type { PendingMeal } from './outbox';
import type { LogEntry, PlanItem } from './types';

const item = (meal: PlanItem['meal'], code: string, level = 1): PlanItem => ({
  meal,
  code,
  name: code,
  portion: '2 roti',
  level,
  grams: 72,
  kcal: 146,
  protein_g: 4,
  carbs_g: 30,
  fat_g: 2,
  familiar: false,
});

const entry = (meal: LogEntry['meal'], food_code: string | null) => ({ meal, food_code }) as LogEntry;

describe('portionText', () => {
  it('shows the multiple only when it is not one portion', () => {
    expect(portionText({ portion: '2 roti', level: 1 })).toBe('2 roti');
    expect(portionText({ portion: '2 roti', level: 1.5 })).toBe('1½ × 2 roti');
    expect(portionText({ portion: '1 katori', level: 0.5 })).toBe('½ × 1 katori');
    expect(portionText({ portion: '1 glass', level: 2 })).toBe('2 × 1 glass');
  });
});

describe('mealLogged', () => {
  const items = [item('lunch', 'ROTI'), item('lunch', 'DAL'), item('snack', 'BANANA')];

  it('needs every planned food at that meal', () => {
    expect(mealLogged('lunch', items, [entry('lunch', 'ROTI')], [])).toBe(false);
    expect(mealLogged('lunch', items, [entry('lunch', 'ROTI'), entry('lunch', 'DAL')], [])).toBe(true);
    expect(mealLogged('lunch', items, [entry('dinner', 'ROTI'), entry('dinner', 'DAL')], [])).toBe(false);
  });

  it('counts meals still waiting in the offline queue', () => {
    const pending = [
      { body: { eaten_on: '2026-12-16', meal: 'snack', items: [{ food_code: 'BANANA', grams: 118 }] } },
    ] as PendingMeal[];
    expect(mealLogged('snack', items, [], pending)).toBe(true);
  });

  it('is false for a meal with nothing planned', () => {
    expect(mealLogged('breakfast', items, [entry('breakfast', 'ROTI')], [])).toBe(false);
  });
});
