import type { Meal } from './types';

/** Local calendar date as YYYY-MM-DD (not UTC: India is 5.5 hours ahead of it). */
export function isoDate(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function localToday(): string {
  return isoDate(new Date());
}

export function parseIso(iso: string): Date {
  const [y, m, d] = iso.split('-').map(Number);
  return new Date(y, m - 1, d);
}

export function addDays(iso: string, days: number): string {
  const d = parseIso(iso);
  d.setDate(d.getDate() + days);
  return isoDate(d);
}

/** "Sunday, 13 December" */
export function formatLong(iso: string): string {
  return parseIso(iso).toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long' });
}

/** "13 Dec" */
export function formatShort(iso: string): string {
  return parseIso(iso).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' });
}

export function relativeDay(iso: string, today = localToday()): string {
  if (iso === today) return 'Today';
  if (iso === addDays(today, -1)) return 'Yesterday';
  return formatLong(iso);
}

export function defaultMeal(now = new Date()): Meal {
  const h = now.getHours();
  if (h < 11) return 'breakfast';
  if (h < 16) return 'lunch';
  if (h < 19) return 'snack';
  return 'dinner';
}
