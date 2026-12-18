import { describe, expect, it } from 'vitest';
import { giveOrTake } from './format';

describe('giveOrTake', () => {
  it('turns a standard deviation into an 80% half-width rounded to 10 kcal', () => {
    expect(giveOrTake(100)).toBe(130);
    expect(giveOrTake(3)).toBe(0);
    expect(giveOrTake(undefined)).toBe(0);
  });
});
