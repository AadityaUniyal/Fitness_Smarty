import { cycleLengths, daysBetween } from './predict';

/**
 * Notes when logged cycles fall outside the usual range, using FIGO's 2018 definitions for adults (Munro et al.,
 * Int J Gynecol Obstet 2018): cycles of 24 to 38 days, with the shortest and longest within about 7 to 9 days of
 * each other. These are prompts to talk to a doctor, never a diagnosis; a missed log can look like a long cycle.
 */
export const USUAL = { shortest: 24, longest: 38, maxSpread: 9 };
/** Look at the most recent cycles only. */
export const RECENT_CYCLES = 6;
/** Cycles longer than this are more likely a missed log than a cycle, so they are left out of the checks. */
export const MAX_COUNTED = 90;
/** Needed before saying anything about length or spread. */
export const MIN_CYCLES = 3;
/** No period logged for this long is mentioned on its own. */
export const LONG_GAP = 90;

export interface RegularityNote {
  kind: 'short' | 'long' | 'spread' | 'gap';
  text: string;
}

const median = (xs: number[]) => {
  const s = [...xs].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
};

export function regularityNotes(starts: string[], today: string): RegularityNote[] {
  const sorted = [...starts].sort();
  const notes: RegularityNote[] = [];
  const last = sorted.at(-1);
  if (last && daysBetween(last, today) >= LONG_GAP) {
    notes.push({
      kind: 'gap',
      text: `No period logged for ${daysBetween(last, today)} days. If that's right and you aren't pregnant, it's worth seeing a doctor.`,
    });
  }
  const lengths = cycleLengths(sorted)
    .filter((n) => n <= MAX_COUNTED)
    .slice(-RECENT_CYCLES);
  if (lengths.length < MIN_CYCLES) return notes;
  const typical = median(lengths);
  if (typical < USUAL.shortest) {
    notes.push({
      kind: 'short',
      text: `Your cycles are usually ${typical} days, shorter than the 24 to 38 days doctors treat as usual. Worth mentioning to a doctor.`,
    });
  } else if (typical > USUAL.longest) {
    notes.push({
      kind: 'long',
      text: `Your cycles are usually ${typical} days, longer than the 24 to 38 days doctors treat as usual. Long cycles are common with PCOS and thyroid conditions, among other things; worth mentioning to a doctor.`,
    });
  }
  const spread = Math.max(...lengths) - Math.min(...lengths);
  if (spread > USUAL.maxSpread) {
    notes.push({
      kind: 'spread',
      text: `Your last ${lengths.length} cycles ranged from ${Math.min(...lengths)} to ${Math.max(...lengths)} days. A spread of more than about 9 days counts as irregular; stress, illness and weight change can cause it, and so can conditions a doctor can check.`,
    });
  }
  return notes;
}
