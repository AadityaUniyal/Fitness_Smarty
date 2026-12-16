import type { PendingMeal } from './outbox';
import type { LogEntry, Meal, PlanItem } from './types';

const FRACTIONS: Record<number, string> = { 0.5: '½', 1: '1', 1.5: '1½', 2: '2' };

/** "2 roti" at level 1, "1½ × 2 roti" at level 1.5. */
export function portionText(item: Pick<PlanItem, 'portion' | 'level'>): string {
  if (item.level === 1) return item.portion;
  return `${FRACTIONS[item.level] ?? item.level} × ${item.portion}`;
}

/** A planned meal counts as logged when every planned food appears at that meal, on the server or in the queue. */
export function mealLogged(meal: Meal, items: PlanItem[], entries: LogEntry[], pending: PendingMeal[]): boolean {
  const planned = items.filter((i) => i.meal === meal).map((i) => i.code);
  if (planned.length === 0) return false;
  const seen = new Set<string>();
  for (const e of entries) if (e.meal === meal && e.food_code) seen.add(e.food_code);
  for (const p of pending) {
    if (p.body.meal !== meal) continue;
    for (const i of p.body.items) if (i.food_code) seen.add(i.food_code);
  }
  return planned.every((code) => seen.has(code));
}
