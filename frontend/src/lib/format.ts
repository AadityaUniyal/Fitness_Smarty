import type { Activity, Meal } from './types';

const whole = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 });
const oneDecimal = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 1 });

export const num = (n: number) => whole.format(n);
export const num1 = (n: number) => oneDecimal.format(n);
export const kcal = (n: number) => `${whole.format(n)} kcal`;
export const grams = (n: number) => `${whole.format(n)} g`;
export const kg = (n: number) => `${oneDecimal.format(n)} kg`;
/** Half-width of an 80% range for a standard deviation, rounded to 10 kcal (0 when there is nothing to show). */
export const giveOrTake = (sd: number | undefined) => Math.round((1.2816 * (sd ?? 0)) / 10) * 10;

export const MEALS: Meal[] = ['breakfast', 'lunch', 'snack', 'dinner'];

export const MEAL_LABELS: Record<Meal, string> = {
  breakfast: 'Breakfast',
  lunch: 'Lunch',
  snack: 'Snacks',
  dinner: 'Dinner',
};

export const ACTIVITY_LABELS: Record<Activity, string> = {
  sedentary: 'Mostly sitting (desk job, little exercise)',
  light: 'Lightly active (walking, exercise 1 to 3 days a week)',
  moderate: 'Moderately active (exercise 3 to 5 days a week)',
  active: 'Very active (hard exercise 6 to 7 days a week)',
  very_active: 'Extremely active (physical job plus training)',
};

/** INDB rows carry their recipe source (asc_manual, bfp_manual, open_source_recipes); staples are USDA. */
export function sourceLabel(source: string): string {
  return source.startsWith('usda') ? 'USDA' : 'INDB';
}

export function signedKg(n: number): string {
  const sign = n > 0 ? '+' : n < 0 ? '−' : '';
  return `${sign}${oneDecimal.format(Math.abs(n))} kg`;
}
