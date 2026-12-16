import { describe, expect, it } from 'vitest';
import { cycleAdjustedTrend, lutealBump } from './weightTrend';

describe('cycleAdjustedTrend', () => {
  it('smooths pre-period water spikes without changing stable baseline', () => {
    // 60 days, stable 65.0 kg with +1.0 kg late-luteal water bump before days 28 and 56
    const periods = ['2026-01-01', '2026-01-29', '2026-02-26'];
    const weights: { measured_on: string; weight_kg: number }[] = [];
    const start = Date.UTC(2026, 0, 1);
    for (let d = 0; d < 60; d++) {
      const iso = new Date(start + d * 86_400_000).toISOString().slice(0, 10);
      const dayInCycle = d % 28;
      const water = 1.0 * lutealBump(dayInCycle, 28);
      weights.push({ measured_on: iso, weight_kg: Number((65 + water).toFixed(2)) });
    }
    const res = cycleAdjustedTrend(weights, periods, 28);
    expect(res.estimated_water_kg).toBeGreaterThan(0.5);
    const maxRaw = Math.max(...res.points.map((p) => p.raw_trend_kg));
    const maxAdj = Math.max(...res.points.map((p) => p.adjusted_trend_kg));
    expect(maxAdj).toBeLessThan(maxRaw);
  });

  it('keeps adjusted trend equal to raw trend when there are no period dates', () => {
    const weights = [
      { measured_on: '2026-01-01', weight_kg: 65 },
      { measured_on: '2026-01-02', weight_kg: 65.3 },
      { measured_on: '2026-01-03', weight_kg: 65.1 },
    ];
    const res = cycleAdjustedTrend(weights, []);
    expect(res.estimated_water_kg).toBe(0);
    expect(res.points[2].adjusted_trend_kg).toBe(res.points[2].raw_trend_kg);
  });
});
