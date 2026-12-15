// The meal being reviewed on the Log page before it is saved: parsed items the user can correct.
import type { Confidence, Food, LogItemIn, MatchFeedbackIn, Nutrients, ParsedItem } from './types';

export interface CustomFood {
  name: string;
  kcal: string;
  protein_g: string;
}

export interface DraftItem {
  key: string;
  text: string;
  food: Food | null;
  grams: number;
  portion: string;
  confidence: Confidence | 'none';
  notes: string[];
  alternatives: Food[];
  custom: CustomFood | null;
  /** For items read from a typed meal: the parser's suggestion, kept through every edit and sent on save. */
  origin: MatchFeedbackIn | null;
}

let nextKey = 0;
const newKey = () => `item-${++nextKey}`;

export function draftFromParsed(item: ParsedItem): DraftItem {
  return {
    key: newKey(),
    text: item.text,
    food: item.food,
    // Unmatched items come back with 0 g; 100 g is a placeholder weight if the user enters the food themselves.
    grams: Math.round(item.grams) || 100,
    portion: item.text,
    confidence: item.confidence,
    notes: item.notes,
    alternatives: item.alternatives,
    custom: null,
    origin: {
      said: item.text.slice(0, 200),
      suggested_code: item.food?.code ?? null,
      candidates: [item.food, ...item.alternatives].flatMap((f) => (f ? [f.code] : [])).slice(0, 10),
      parsed_grams: Math.max(0, Math.min(5000, item.grams)),
    },
  };
}

export function emptyDraft(text = ''): DraftItem {
  return {
    key: newKey(),
    text,
    food: null,
    grams: 100,
    portion: '',
    confidence: 'none',
    notes: [],
    alternatives: [],
    custom: null,
    origin: null,
  };
}

/** The user picked a food themselves, so the match is no longer in doubt; start from one standard serving. */
export function withFood(item: DraftItem, food: Food): DraftItem {
  const grams = Math.round(food.serving_g ?? 100);
  return {
    ...item,
    food,
    grams,
    portion: food.serving_unit ? `1 ${food.serving_unit}` : `${grams} g`,
    confidence: 'high',
    notes: [],
    custom: null,
  };
}

/** The notes explain how the parser chose the amount, so they no longer apply once the user sets it. */
export function withGrams(item: DraftItem, grams: number): DraftItem {
  return { ...item, grams, portion: `${grams} g`, notes: [] };
}

const toNumber = (s: string) => {
  const n = Number(s);
  return Number.isFinite(n) && s.trim() !== '' ? n : NaN;
};

export function itemNutrients(item: DraftItem): Nutrients {
  if (item.food) {
    const f = item.grams / 100;
    return {
      kcal: item.food.kcal_100g * f,
      protein_g: item.food.protein_100g * f,
      carbs_g: item.food.carbs_100g * f,
      fat_g: item.food.fat_100g * f,
    };
  }
  if (item.custom) {
    const kcalValue = toNumber(item.custom.kcal);
    const protein = toNumber(item.custom.protein_g);
    return {
      kcal: Number.isNaN(kcalValue) ? 0 : kcalValue,
      protein_g: Number.isNaN(protein) ? 0 : protein,
      carbs_g: 0,
      fat_g: 0,
    };
  }
  return { kcal: 0, protein_g: 0, carbs_g: 0, fat_g: 0 };
}

export function draftTotals(items: DraftItem[]): Nutrients {
  return items.reduce<Nutrients>(
    (t, item) => {
      const n = itemNutrients(item);
      return {
        kcal: t.kcal + n.kcal,
        protein_g: t.protein_g + n.protein_g,
        carbs_g: t.carbs_g + n.carbs_g,
        fat_g: t.fat_g + n.fat_g,
      };
    },
    { kcal: 0, protein_g: 0, carbs_g: 0, fat_g: 0 },
  );
}

/** Why an item can't be saved yet, or null when it's ready. */
export function problemWith(item: DraftItem): string | null {
  if (!item.food && !item.custom) return `Choose a food for "${item.text || 'this item'}", or enter it yourself.`;
  if (!(item.grams > 0)) return 'Enter an amount in grams.';
  if (item.food) return null;
  if (!item.custom) return null;
  if (!item.custom.name.trim()) return 'Give your food a name.';
  const kcalValue = toNumber(item.custom.kcal);
  if (Number.isNaN(kcalValue) || kcalValue < 0) return 'Enter the calories for this food.';
  const protein = item.custom.protein_g.trim() === '' ? 0 : toNumber(item.custom.protein_g);
  if (Number.isNaN(protein) || protein < 0) return 'Protein must be a number.';
  return null;
}

export function toLogItem(item: DraftItem): LogItemIn {
  const portion_text = (item.portion || `${item.grams} g`).slice(0, 100);
  const feedback = item.origin ? { feedback: item.origin } : {};
  if (item.food) return { food_code: item.food.code, grams: item.grams, portion_text, ...feedback };
  const custom = item.custom!;
  const protein = custom.protein_g.trim() === '' ? 0 : Number(custom.protein_g);
  return {
    ...feedback,
    grams: item.grams,
    portion_text,
    custom_name: custom.name.trim(),
    custom_kcal: Number(custom.kcal),
    custom_protein_g: protein,
  };
}

/** Plain-English warning for how sure the parser was, or null when it's confident. */
export function confidenceWarning(item: DraftItem): string | null {
  if (item.custom) return null;
  switch (item.confidence) {
    case 'medium':
      return 'Check this: the food or the amount was a guess.';
    case 'low':
      return 'Please check this one: the match, the amount or the food’s data may be off.';
    case 'none':
      return null;
    default:
      return null;
  }
}
