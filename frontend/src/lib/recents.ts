// Foods this person logs often, kept on the device for one-tap adding (works offline, unlike parsing).
import type { Food } from './types';

const KEY = 'smarty.recents';
const LIMIT = 12;

export interface RecentFood {
  food: Food;
  grams: number;
  portion: string;
  count: number;
  last_used: number;
}

export function recentFoods(): RecentFood[] {
  try {
    const list = JSON.parse(localStorage.getItem(KEY) ?? '[]') as RecentFood[];
    return Array.isArray(list) ? list : [];
  } catch {
    return [];
  }
}

/**
 * Score = uses, decayed by a half-life of 14 days since the last use, so last month's habit
 * gives way to this week's without a single odd meal taking over the list.
 */
export function rankRecents(list: RecentFood[], now = Date.now()): RecentFood[] {
  const halfLifeMs = 14 * 24 * 3600 * 1000;
  const score = (r: RecentFood) => r.count * 0.5 ** ((now - r.last_used) / halfLifeMs);
  return [...list].sort((a, b) => score(b) - score(a));
}

export function rememberFoods(items: { food: Food; grams: number; portion: string }[], now = Date.now()) {
  const byCode = new Map(recentFoods().map((r) => [r.food.code, r]));
  for (const { food, grams, portion } of items) {
    const prev = byCode.get(food.code);
    byCode.set(food.code, { food, grams, portion, count: (prev?.count ?? 0) + 1, last_used: now });
  }
  const kept = rankRecents([...byCode.values()], now).slice(0, LIMIT);
  try {
    localStorage.setItem(KEY, JSON.stringify(kept));
  } catch {
    // Storage full: recents are a convenience.
  }
}

export function clearRecents() {
  localStorage.removeItem(KEY);
}
