import { describe, expect, it } from 'vitest';
import { birthYearError, latestAdultBirthYear } from './age';

describe('birthYearError', () => {
  const dec2026 = new Date(2026, 11, 31);
  it('accepts adults only, using a 19-year gap so nobody under 18 gets in', () => {
    expect(latestAdultBirthYear(dec2026)).toBe(2007);
    expect(birthYearError(2007, dec2026)).toBeNull();
    expect(birthYearError(1920, dec2026)).toBeNull();
    expect(birthYearError(2008, dec2026)).toBe('Smarty is for adults: born in 2007 or earlier.');
  });
  it('rejects years that are not plausible', () => {
    expect(birthYearError(1919, dec2026)).toBe('Enter a year between 1920 and 2007.');
    expect(birthYearError(Number.NaN, dec2026)).toBe('Enter a year between 1920 and 2007.');
  });
});
