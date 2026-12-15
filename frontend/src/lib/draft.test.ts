import { describe, expect, it } from 'vitest';
import { food, parsed } from '@/test/fixtures';
import {
  confidenceWarning,
  draftFromParsed,
  draftTotals,
  emptyDraft,
  itemNutrients,
  problemWith,
  toLogItem,
  withFood,
  withGrams,
} from './draft';

describe('meal draft', () => {
  it('scales nutrients from per-100 g values', () => {
    const item = draftFromParsed(parsed());
    expect(itemNutrients(item).kcal).toBeCloseTo(160);
    expect(itemNutrients(withGrams(item, 120)).kcal).toBeCloseTo(240);
  });

  it('drops the parser notes once the user sets the amount', () => {
    expect(withGrams(draftFromParsed(parsed()), 50).notes).toEqual([]);
  });

  it('starts a picked food at one standard serving and trusts it', () => {
    const picked = withFood(draftFromParsed(parsed({ confidence: 'low' })), food({ code: 'T2', serving_g: 150, serving_unit: 'katori' }));
    expect(picked.grams).toBe(150);
    expect(picked.portion).toBe('1 katori');
    expect(picked.confidence).toBe('high');
    expect(confidenceWarning(picked)).toBeNull();
  });

  it('blocks saving unmatched items until a food is chosen or entered', () => {
    const unmatched = draftFromParsed(parsed({ text: 'momos', food: null, confidence: 'none' }));
    expect(problemWith(unmatched)).toMatch(/momos/);

    const custom = { ...unmatched, custom: { name: 'Momos', kcal: '', protein_g: '' } };
    expect(problemWith(custom)).toMatch(/calories/);

    const ready = { ...unmatched, custom: { name: 'Momos', kcal: '280', protein_g: '' } };
    expect(problemWith(ready)).toBeNull();
    expect(toLogItem(ready)).toEqual({
      grams: 80,
      portion_text: 'momos',
      custom_name: 'Momos',
      custom_kcal: 280,
      custom_protein_g: 0,
    });
  });

  it('sends catalog foods as a code and grams, never client-side nutrients', () => {
    expect(toLogItem(draftFromParsed(parsed()))).toEqual({ food_code: 'T1', grams: 80, portion_text: '2 roti' });
  });

  it('asks for a food before an amount for unmatched items', () => {
    const unmatched = draftFromParsed(parsed({ text: 'momos', food: null, confidence: 'none', grams: 0 }));
    expect(unmatched.grams).toBe(100);
    expect(problemWith({ ...unmatched, grams: 0 })).toMatch(/Choose a food/);
  });

  it('rejects a zero amount', () => {
    expect(problemWith(withGrams(draftFromParsed(parsed()), 0))).toMatch(/grams/);
  });

  it('totals only resolved items', () => {
    const totals = draftTotals([draftFromParsed(parsed()), emptyDraft('chai')]);
    expect(totals.kcal).toBeCloseTo(160);
  });

  it('warns more strongly as confidence drops', () => {
    expect(confidenceWarning(draftFromParsed(parsed({ confidence: 'high' })))).toBeNull();
    expect(confidenceWarning(draftFromParsed(parsed({ confidence: 'medium' })))).toMatch(/^Check/);
    expect(confidenceWarning(draftFromParsed(parsed({ confidence: 'low' })))).toMatch(/^Please check this one/);
  });
});
