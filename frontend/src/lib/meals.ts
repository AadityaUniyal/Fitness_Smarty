import type { Mood } from '@/components/Mascot';
import type { LogEntry, LogItemIn, Target, TodayView } from './types';

/** Turn logged entries back into log items, to repeat a meal on another day. */
export function repeatItems(entries: LogEntry[]): LogItemIn[] {
  return entries.map((e) =>
    e.food_code
      ? { food_code: e.food_code, grams: e.grams, portion_text: e.portion_text }
      : {
          grams: e.grams,
          portion_text: e.portion_text,
          custom_name: e.name,
          custom_kcal: e.kcal,
          custom_protein_g: e.protein_g,
          custom_carbs_g: e.carbs_g,
          custom_fat_g: e.fat_g,
        },
  );
}

/** Dabbu's mood on the Today screen, from what has been logged so far. */
export function todayMood(view: TodayView): { mood: Mood; line: string } {
  const { kcal, protein_g } = view.day.totals;
  const { calories, protein_g: proteinGoal } = view.target;
  if (view.day.entries.length === 0) return { mood: 'sleepy', line: 'Nothing in the dabba yet. What did you eat?' };
  if (kcal > calories * 1.05) return { mood: 'worried', line: 'Over today’s target. One day won’t undo a week, though.' };
  if (protein_g >= proteinGoal) return { mood: 'cheering', line: 'Protein goal hit. Shabaash!' };
  return { mood: 'happy', line: 'On track. Keep logging as you go.' };
}

/** Last week's target, when this week's was set within the past three days (the "check-in" moment). */
export function freshCheckIn(history: Target[], today: string): { current: Target; previous: Target } | null {
  if (history.length < 2) return null;
  const current = history[history.length - 1];
  const previous = history[history.length - 2];
  const days = (Date.parse(today) - Date.parse(current.week_start)) / 86_400_000;
  return days >= 0 && days < 3 ? { current, previous } : null;
}
