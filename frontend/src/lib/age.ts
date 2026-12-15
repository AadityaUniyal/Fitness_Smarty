/**
 * Smarty is for adults (18+); mirrors backend/app/age.py, which enforces it.
 * Only the birth year is stored, and someone born in `year - 18` may still be 17, so the rule is a 19-year gap:
 * everyone let in is 18 on every day of the current year.
 */
export const MIN_YEAR_GAP = 19;

export const latestAdultBirthYear = (today = new Date()) => today.getFullYear() - MIN_YEAR_GAP;

/** The form error for a birth year outside 1920 to the latest adult year, or null when it's fine. */
export function birthYearError(year: number, today = new Date()): string | null {
  const latest = latestAdultBirthYear(today);
  if (!Number.isInteger(year) || year < 1920) return `Enter a year between 1920 and ${latest}.`;
  if (year > latest) return `Smarty is for adults: born in ${latest} or earlier.`;
  return null;
}
