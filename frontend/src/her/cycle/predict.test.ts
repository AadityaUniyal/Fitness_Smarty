import { describe, expect, it } from 'vitest';
import {
  baselineLast,
  baselineMean3,
  cycleLengths,
  forecastLength,
  posteriorPredictive,
  predictNextPeriod,
  PRIOR,
  studentTCdf,
  studentTQuantile,
} from './predict';

describe('Student-t', () => {
  // Reference values from scipy.stats.t (SciPy 1.16.1).
  it.each([
    [0.9, 4, 1.5332062740589432],
    [0.75, 4, 0.740697084128259],
    [0.9, 10, 1.3721836411102863],
    [0.75, 1, 1.0],
    [0.9, 25, 1.3163450726738704],
    [0.75, 2.5, 0.7850136829923011],
  ])('quantile %f with %f dof', (p, dof, expected) => {
    expect(studentTQuantile(p, dof)).toBeCloseTo(expected, 8);
    expect(studentTQuantile(1 - p, dof)).toBeCloseTo(-expected, 8);
  });

  it('cdf', () => {
    expect(studentTCdf(-1.7, 3.3)).toBeCloseTo(0.08966163945354022, 9);
  });
});

describe('posterior predictive', () => {
  it('matches brute-force numerical integration over (μ, σ²)', () => {
    // Reference: the same prior and likelihood integrated on a 1501 x 8000 grid with SciPy.
    const p = posteriorPredictive([27, 31, 26, 30, 29]);
    expect(p.mean).toBeCloseTo(28.7095, 2);
    const cdf = (q: number) => studentTCdf((q - p.mean) / p.scale, p.dof);
    expect(cdf(25)).toBeCloseTo(0.0505, 2);
    expect(cdf(30)).toBeCloseTo(0.7323, 2);
    expect(cdf(35)).toBeCloseTo(0.9929, 2);
  });

  it('is the prior with no cycles and narrows as cycles are logged', () => {
    const none = forecastLength([]);
    expect(none.mean).toBeCloseTo(PRIOR.mu0, 6);
    const regular = forecastLength(Array(12).fill(26));
    expect(regular.mean).toBeGreaterThan(26);
    expect(regular.mean).toBeLessThan(26.3); // the prior's pull fades
    const width = (f: ReturnType<typeof forecastLength>) => f.p80.high - f.p80.low;
    expect(width(regular)).toBeLessThan(width(none) / 2);
    expect(regular.p50.high - regular.p50.low).toBeLessThan(width(regular));
  });

  it('skips cycles that look like a missed or extra log, and uses only the last 12', () => {
    const f = forecastLength([28, 29, 57, 28, 9, 30]);
    expect(f.excluded).toEqual([57, 9]);
    expect(f.used).toBe(4);
    expect(forecastLength(Array(20).fill(30)).used).toBe(12);
  });
});

describe('dates and baselines', () => {
  it('turns period starts into cycle lengths, across month and year ends', () => {
    expect(cycleLengths(['2026-12-28', '2026-11-30', '2027-01-25'])).toEqual([28, 28]);
    expect(cycleLengths(['2028-02-01', '2028-03-01'])).toEqual([29]); // leap year
  });

  it('predicts a date and says whose pattern it is based on', () => {
    expect(predictNextPeriod([])).toBeNull();
    const first = predictNextPeriod(['2026-12-01'])!;
    expect(first.basis).toBe('population');
    expect(first.likely).toBe('2026-12-30'); // 29.3 days, rounded
    const own = predictNextPeriod(['2026-09-01', '2026-09-27', '2026-10-23', '2026-11-18'])!;
    expect(own.basis).toBe('personal');
    expect(own.p80.from <= own.likely && own.likely <= own.p80.to).toBe(true);
  });

  it('baselines', () => {
    expect(baselineLast([27, 31])).toBe(31);
    expect(baselineMean3([20, 27, 30, 33])).toBe(30);
    expect(baselineMean3([])).toBe(28);
  });
});
