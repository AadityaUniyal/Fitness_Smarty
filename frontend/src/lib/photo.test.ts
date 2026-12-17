import { describe, expect, it } from 'vitest';
import { fitWithin, MAX_PHOTO_SIDE } from './photo';

describe('fitWithin', () => {
  it('shrinks the long side to the limit and keeps the shape', () => {
    expect(fitWithin(4032, 3024)).toEqual({ width: MAX_PHOTO_SIDE, height: 768 });
    expect(fitWithin(3000, 4000)).toEqual({ width: 768, height: MAX_PHOTO_SIDE });
  });

  it('never enlarges a small photo', () => {
    expect(fitWithin(640, 480)).toEqual({ width: 640, height: 480 });
  });
});
