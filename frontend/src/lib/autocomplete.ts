// Autocomplete for the meal box: suggest foods for the item currently being typed.
//
// "2 roti, ek katori da" → the active item is "ek katori da"; its lead-in ("ek katori") is kept as the
// amount and "da" is what we search for. Picking a suggestion adds that food straight to the meal, sized
// from the lead-in, and removes the item from the text, so the rest of the sentence can still be parsed.

// Item separators the parser also splits on.
const SEPARATOR = /(,|\+|\bplus\b|\baur\b|\band\b|\bthen\b|\bphir\b)/gi;

const NUMBER_WORDS: Record<string, number> = {
  ek: 1, one: 1, a: 1, an: 1,
  do: 2, two: 2,
  teen: 3, three: 3,
  char: 4, chaar: 4, four: 4,
  paanch: 5, panch: 5, five: 5,
  aadha: 0.5, adha: 0.5, half: 0.5,
  dedh: 1.5, dhai: 2.5, dhaai: 2.5,
};

const UNITS = new Set([
  'katori', 'katoris', 'bowl', 'bowls', 'plate', 'plates', 'glass', 'glasses', 'cup', 'cups', 'piece', 'pieces',
  'slice', 'slices', 'chammach', 'tbsp', 'tsp', 'handful', 'small', 'medium', 'large', 'big', 'chota', 'bada',
]);

export interface ActiveItem {
  /** Index in the full text where the active item starts. */
  start: number;
  /** Number of servings read from the lead-in, if any. */
  count: number | null;
  /** The words to search for. */
  query: string;
}

/** The item at the end of the text, split into its amount and the food words being typed. */
export function activeItem(text: string): ActiveItem {
  let start = 0;
  for (const m of text.matchAll(SEPARATOR)) start = m.index! + m[0].length;
  const raw = text.slice(start);
  const lead = raw.length - raw.trimStart().length;
  const words = raw.trimStart().split(/\s+/).filter(Boolean);

  let count: number | null = null;
  let i = 0;
  if (words.length > 1) {
    const first = words[0].toLowerCase();
    const n = /^\d+(\.\d+)?$/.test(first) ? Number(first) : NUMBER_WORDS[first];
    if (n !== undefined && n > 0) {
      count = n;
      i = 1;
    }
  }
  while (i < words.length - 1 && UNITS.has(words[i].toLowerCase())) i += 1;
  return { start: start + lead, count, query: words.slice(i).join(' ') };
}

/** The text with the active item removed, tidied so the next item can be typed. */
export function withoutActiveItem(text: string): string {
  const { start } = activeItem(text);
  return text
    .slice(0, start)
    .replace(/\s*(,|\+|\bplus\b|\baur\b|\band\b|\bthen\b|\bphir\b)\s*$/i, '')
    .trimEnd();
}
