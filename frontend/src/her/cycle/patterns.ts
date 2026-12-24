import { addDaysIso, daysBetween } from './predict';
import { ASSUMED_PERIOD_DAYS } from './today';
import { SYMPTOMS, type DayLog, type Period, type Symptom } from './vault';

/**
 * Patterns in a person's own check-ins, grouped by where each day fell in her cycle. Three plain groups, no claims
 * about hormone phases: period days, the week before a period (known only once that period has come), and the days in
 * between. Nothing is said until there is enough data, and every statement carries its counts.
 */
export type Group = 'period' | 'week_before' | 'between';

export const GROUP_LABELS: Record<Group, string> = {
  period: 'on your period',
  week_before: 'in the week before your period',
  between: 'between periods',
};

/** Before any pattern is shown: check-ins across at least this many cycles... */
export const MIN_CYCLES = 2;
/** ...and at least this many check-ins in each group compared. */
export const MIN_DAYS_PER_GROUP = 3;
/** Energy averages must differ by at least this much (on the 1-5 scale) to be called a pattern. */
export const MIN_ENERGY_GAP = 0.8;
/** A symptom is reported for a group when it was logged on at least this share of that group's check-ins. */
export const MIN_SYMPTOM_SHARE = 0.5;

export interface EnergyByGroup {
  group: Group;
  average: number;
  days: number;
}

export interface Patterns {
  loggedDays: number;
  cycles: number;
  ready: boolean;
  energy: EnergyByGroup[];
  insights: string[];
}

/** Which group a day falls in, or null if it comes before the first logged period. */
export function groupOf(day: string, periods: Period[]): { group: Group; start: string } | null {
  const starts = periods.map((p) => p.start).sort();
  const index = starts.filter((s) => s <= day).length - 1;
  if (index < 0) return null;
  const period = periods.find((p) => p.start === starts[index])!;
  const end = period.end ?? addDaysIso(period.start, ASSUMED_PERIOD_DAYS - 1);
  if (day <= end) return { group: 'period', start: period.start };
  const next = starts[index + 1];
  if (next && daysBetween(day, next) <= 7) return { group: 'week_before', start: period.start };
  return { group: 'between', start: period.start };
}

const round1 = (n: number) => Math.round(n * 10) / 10;

export function findPatterns(periods: Period[], days: Record<string, DayLog>): Patterns {
  const placed = Object.entries(days)
    .map(([day, log]) => ({ day, log, at: groupOf(day, periods) }))
    .filter((x): x is { day: string; log: DayLog; at: { group: Group; start: string } } => x.at !== null);
  const cycles = new Set(placed.map((x) => x.at.start)).size;
  const ready = cycles >= MIN_CYCLES;

  const groups: Group[] = ['period', 'week_before', 'between'];
  const energy: EnergyByGroup[] = [];
  for (const group of groups) {
    const values = placed.filter((x) => x.at.group === group && x.log.energy).map((x) => x.log.energy!);
    if (values.length) {
      energy.push({ group, average: round1(values.reduce((a, b) => a + b, 0) / values.length), days: values.length });
    }
  }

  const insights: string[] = [];
  if (ready) {
    const enough = energy.filter((e) => e.days >= MIN_DAYS_PER_GROUP);
    const low = [...enough].sort((a, b) => a.average - b.average)[0];
    const high = [...enough].sort((a, b) => b.average - a.average)[0];
    if (low && high && high.average - low.average >= MIN_ENERGY_GAP) {
      insights.push(
        `Your energy is usually lower ${GROUP_LABELS[low.group]} (${low.average} out of 5 over ${low.days} check-ins) ` +
          `than ${GROUP_LABELS[high.group]} (${high.average} over ${high.days}).`,
      );
    }
    for (const group of groups) {
      const logged = placed.filter((x) => x.at.group === group);
      if (logged.length < MIN_DAYS_PER_GROUP) continue;
      for (const symptom of Object.keys(SYMPTOMS) as Symptom[]) {
        const hits = logged.filter((x) => x.log.symptoms?.includes(symptom)).length;
        const spread = new Set(logged.filter((x) => x.log.symptoms?.includes(symptom)).map((x) => x.at.start)).size;
        if (hits / logged.length >= MIN_SYMPTOM_SHARE && spread >= MIN_CYCLES) {
          insights.push(
            `${SYMPTOMS[symptom]} ${GROUP_LABELS[group]}: logged on ${hits} of your ${logged.length} check-ins there.`,
          );
        }
      }
    }
  }
  return { loggedDays: placed.length, cycles, ready, energy, insights };
}
