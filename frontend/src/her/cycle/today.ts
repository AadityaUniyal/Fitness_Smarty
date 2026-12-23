import { addDaysIso, daysBetween, predictNextPeriod } from './predict';
import type { Period } from './vault';

/** When no end date is logged, a period still in progress is assumed to last this many days (a typical length). */
export const ASSUMED_PERIOD_DAYS = 5;

export interface CycleToday {
  /** Day of the current cycle, counting the last period's first day as day 1. */
  day: number;
  /** Today falls inside a logged period (or within the assumed length of one with no end date yet). */
  onPeriod: boolean;
  /** Day of the period, when onPeriod. */
  periodDay: number | null;
  /** The next period is likely within the next 3 days (or already inside its likely range). */
  dueSoon: boolean;
}

/**
 * Where today sits in the cycle, from the logged periods alone. Worked out in the browser: the dates come from the
 * encrypted vault and never reach the server.
 */
export function cycleToday(periods: Period[], today: string): CycleToday | null {
  const past = periods.filter((p) => p.start <= today).sort((a, b) => a.start.localeCompare(b.start));
  const last = past.at(-1);
  if (!last) return null;
  const day = daysBetween(last.start, today) + 1;
  const end = last.end ?? addDaysIso(last.start, ASSUMED_PERIOD_DAYS - 1);
  const onPeriod = today <= end;
  const next = predictNextPeriod(past.map((p) => p.start));
  const dueSoon = !onPeriod && next !== null && today >= addDaysIso(next.p50.from, -3);
  return { day, onPeriod, periodDay: onPeriod ? day : null, dueSoon };
}
