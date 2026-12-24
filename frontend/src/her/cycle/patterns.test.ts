import { describe, expect, it } from 'vitest';
import { addDaysIso } from './predict';
import { findPatterns, groupOf } from './patterns';
import type { DayLog, Period } from './vault';

const periods: Period[] = [
  { start: '2026-09-01', end: '2026-09-05' },
  { start: '2026-09-29', end: '2026-10-03' },
  { start: '2026-10-27', end: null },
];

describe('groupOf', () => {
  it('places days on the period, in the week before the next one, or between', () => {
    expect(groupOf('2026-08-20', periods)).toBeNull();
    expect(groupOf('2026-09-03', periods)).toEqual({ group: 'period', start: '2026-09-01' });
    expect(groupOf('2026-09-12', periods)).toEqual({ group: 'between', start: '2026-09-01' });
    expect(groupOf('2026-09-24', periods)).toEqual({ group: 'week_before', start: '2026-09-01' });
    // No end logged: a typical length is assumed; the current cycle has no "week before" yet.
    expect(groupOf('2026-10-31', periods)?.group).toBe('period');
    expect(groupOf('2026-11-20', periods)?.group).toBe('between');
  });
});

/** Check-ins with low energy and cramps on period days, good energy between, across two cycles. */
function logs(): Record<string, DayLog> {
  const out: Record<string, DayLog> = {};
  for (const start of ['2026-09-01', '2026-09-29']) {
    for (let i = 0; i < 3; i++) out[addDaysIso(start, i)] = { energy: 2, symptoms: ['cramps'] };
    for (let i = 8; i < 11; i++) out[addDaysIso(start, i)] = { energy: 4 };
  }
  return out;
}

describe('findPatterns', () => {
  it('says nothing until check-ins span two cycles', () => {
    const one = Object.fromEntries(Object.entries(logs()).filter(([d]) => d < '2026-09-29'));
    const p = findPatterns(periods, one);
    expect(p).toMatchObject({ cycles: 1, ready: false, insights: [] });
    expect(p.energy.find((e) => e.group === 'period')).toEqual({ group: 'period', average: 2, days: 3 });
  });

  it('reports a clear energy gap and a recurring symptom, with counts', () => {
    const p = findPatterns(periods, logs());
    expect(p.ready).toBe(true);
    expect(p.insights).toContain(
      'Your energy is usually lower on your period (2 out of 5 over 6 check-ins) than between periods (4 over 6).',
    );
    expect(p.insights).toContain('Cramps on your period: logged on 6 of your 6 check-ins there.');
  });

  it('stays quiet about small differences', () => {
    // Same energy everywhere, no symptoms: nothing worth saying.
    const flat = Object.fromEntries(Object.keys(logs()).map((d) => [d, { energy: 3 } as DayLog]));
    expect(findPatterns(periods, flat).insights).toEqual([]);
  });
});
