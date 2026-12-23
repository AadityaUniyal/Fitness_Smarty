import { describe, expect, it } from 'vitest';
import { cycleToday } from './today';

describe('cycleToday', () => {
  it('is null before any period is logged', () => {
    expect(cycleToday([], '2026-12-24')).toBeNull();
    expect(cycleToday([{ start: '2026-12-30', end: null }], '2026-12-24')).toBeNull();
  });

  it('counts the cycle day from the last start and uses the logged end', () => {
    const periods = [
      { start: '2026-11-01', end: '2026-11-04' },
      { start: '2026-11-29', end: '2026-12-02' },
    ];
    expect(cycleToday(periods, '2026-12-01')).toMatchObject({ day: 3, onPeriod: true, periodDay: 3 });
    expect(cycleToday(periods, '2026-12-03')).toMatchObject({ day: 5, onPeriod: false, periodDay: null });
  });

  it('assumes a typical length while the end is not logged yet', () => {
    const periods = [{ start: '2026-12-20', end: null }];
    expect(cycleToday(periods, '2026-12-24')).toMatchObject({ day: 5, onPeriod: true });
    expect(cycleToday(periods, '2026-12-25')).toMatchObject({ day: 6, onPeriod: false });
  });

  it('flags when the next period is likely within a few days', () => {
    const periods = [
      { start: '2026-09-06', end: '2026-09-10' },
      { start: '2026-10-04', end: '2026-10-08' },
      { start: '2026-11-01', end: '2026-11-05' },
      { start: '2026-11-29', end: '2026-12-03' },
    ];
    expect(cycleToday(periods, '2026-12-10')?.dueSoon).toBe(false);
    expect(cycleToday(periods, '2026-12-25')?.dueSoon).toBe(true);
  });
});
