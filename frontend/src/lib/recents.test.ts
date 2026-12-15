import { describe, expect, it } from 'vitest';
import { food } from '@/test/fixtures';
import { rankRecents, recentFoods, rememberFoods, type RecentFood } from './recents';

const DAY = 24 * 3600 * 1000;

describe('recent foods', () => {
  it('counts repeat uses and keeps the latest portion', () => {
    const roti = food();
    rememberFoods([{ food: roti, grams: 80, portion: '2 roti' }], 0);
    rememberFoods([{ food: roti, grams: 120, portion: '3 roti' }], DAY);
    const [only] = recentFoods();
    expect(only).toMatchObject({ count: 2, grams: 120, portion: '3 roti' });
  });

  it('lets an old habit fade behind a recent one', () => {
    const entry = (code: string, count: number, last_used: number): RecentFood => ({
      food: food({ code }),
      grams: 100,
      portion: '100 g',
      count,
      last_used,
    });
    const now = 60 * DAY;
    // 6 uses two months ago (worth about 0.3 now) vs 2 uses yesterday (about 1.9).
    const ranked = rankRecents([entry('old', 6, 0), entry('new', 2, now - DAY)], now);
    expect(ranked.map((r) => r.food.code)).toEqual(['new', 'old']);
  });

  it('keeps at most 12 foods', () => {
    rememberFoods(
      Array.from({ length: 20 }, (_, i) => ({ food: food({ code: `F${i}` }), grams: 100, portion: '100 g' })),
    );
    expect(recentFoods()).toHaveLength(12);
  });
});
