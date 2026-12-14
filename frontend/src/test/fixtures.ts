import type { Food, ParsedItem } from '@/lib/types';

// Made-up values for tests; not taken from INDB or USDA.
export function food(overrides: Partial<Food> = {}): Food {
  return {
    code: 'T1',
    name: 'Test roti',
    kcal_100g: 200,
    protein_100g: 8,
    carbs_100g: 40,
    fat_100g: 2,
    serving_unit: 'roti',
    serving_g: 40,
    source: 'asc_manual',
    quality_flags: [],
    quality_notes: [],
    ...overrides,
  };
}

export function parsed(overrides: Partial<ParsedItem> = {}): ParsedItem {
  return {
    text: '2 roti',
    quantity: 2,
    unit: null,
    food: food(),
    grams: 80,
    nutrients: { kcal: 160, protein_g: 6.4, carbs_g: 32, fat_g: 1.6 },
    confidence: 'high',
    notes: ['2 x standard roti (40 g)'],
    alternatives: [],
    ...overrides,
  };
}
