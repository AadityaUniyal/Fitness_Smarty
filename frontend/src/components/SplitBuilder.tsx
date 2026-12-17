import { ArrowDown, ArrowUp, Plus, X } from 'lucide-react';
import { useEffect, type ReactNode } from 'react';
import { Input, Spinner, cx } from '@/components/ui';
import { api } from '@/lib/api';
import type { CustomDay, Equipment, ExerciseInfo } from '@/lib/types';
import { useAsync } from '@/lib/useAsync';

export const MAX_EXERCISES = 10;
// Mirrors backend EQUIPMENT_INCLUDES: a gym has dumbbells and floor space too.
const KIT: Record<Equipment, Equipment[]> = {
  none: ['none'],
  dumbbells: ['none', 'dumbbells'],
  gym: ['none', 'dumbbells', 'gym'],
};
const MUSCLE_ORDER = ['chest', 'back', 'shoulders', 'biceps', 'triceps', 'quads', 'hamstrings', 'glutes', 'calves', 'core'];
const KIT_WORD: Record<Equipment, string> = { none: 'no equipment', dumbbells: 'dumbbells', gym: 'a gym' };

// Starting points so nobody faces six empty days. Names only; the user picks the exercises.
const NAME_IDEAS: Record<number, string[]> = {
  2: ['Upper', 'Lower'],
  3: ['Push', 'Pull', 'Legs'],
  4: ['Upper', 'Lower', 'Push', 'Pull'],
  5: ['Chest', 'Back', 'Legs', 'Shoulders', 'Arms'],
  6: ['Push', 'Pull', 'Legs', 'Push', 'Pull', 'Legs'],
};

export const fitsKit = (ex: ExerciseInfo | undefined, kit: Equipment) => !!ex && KIT[kit].includes(ex.equipment);

/** The days of a custom split, resized to `days`, keeping what the user already built. */
export function resizeDays(list: CustomDay[], days: number): CustomDay[] {
  return Array.from({ length: days }, (_, i) => list[i] ?? { name: NAME_IDEAS[days]?.[i] ?? '', exercises: [] });
}

/** Build your own split: name each day and pick its exercises, in order, from the library (filtered to your kit). */
export function SplitBuilder({
  value,
  equipment,
  onChange,
}: {
  value: CustomDay[];
  equipment: Equipment;
  onChange: (days: CustomDay[]) => void;
}) {
  const library = useAsync(api.exerciseLibrary);
  // After a change of kit, drop the exercises the new kit can't do (the server would refuse them).
  useEffect(() => {
    if (!library.data) return;
    const byKey = new Map(library.data.map((e) => [e.key, e]));
    const kept = value.map((d) => ({ ...d, exercises: d.exercises.filter((k) => fitsKit(byKey.get(k), equipment)) }));
    if (kept.some((d, i) => d.exercises.length !== value[i].exercises.length)) onChange(kept);
  }, [library.data, equipment, value, onChange]);
  if (!library.data) return library.error ? <p className="text-sm text-tomato">{library.error}</p> : <Spinner />;
  const byKey = new Map(library.data.map((e) => [e.key, e]));
  const usable = library.data.filter((e) => fitsKit(e, equipment));
  const groups = MUSCLE_ORDER.map((m) => ({ m, items: usable.filter((e) => e.primary === m) })).filter(
    (g) => g.items.length,
  );

  const update = (i: number, day: CustomDay) => onChange(value.map((d, j) => (j === i ? day : d)));
  const move = (i: number, from: number, to: number) => {
    const ex = [...value[i].exercises];
    [ex[from], ex[to]] = [ex[to], ex[from]];
    update(i, { ...value[i], exercises: ex });
  };

  return (
    <div className="space-y-4">
      <p className="text-sm text-muted">
        Showing the {usable.length} exercises that work with {KIT_WORD[equipment]}. Smarty still sets the sets, reps,
        rest and next weight for each one from your goal.
      </p>
      <div className="grid gap-4 lg:grid-cols-2">
        {value.map((day, i) => {
          const muscles = [...new Set(day.exercises.map((k) => byKey.get(k)?.primary).filter(Boolean))];
          return (
            <fieldset
              key={i}
              className="animate-pop-in rounded-2xl border border-line bg-surface p-4"
              style={{ animationDelay: `${i * 60}ms` }}
            >
              <legend className="sr-only">Day {i + 1}</legend>
              <div className="flex items-center gap-3">
                <span className="font-display flex size-10 shrink-0 items-center justify-center rounded-xl bg-lime text-xl text-night">
                  {i + 1}
                </span>
                <Input
                  aria-label={`Day ${i + 1} name`}
                  placeholder={`Day ${i + 1}`}
                  maxLength={30}
                  value={day.name}
                  onChange={(e) => update(i, { ...day, name: e.target.value })}
                />
              </div>
              {muscles.length > 0 && (
                <p className="mt-2 text-xs font-bold tracking-wide text-muted capitalize">{muscles.join(' · ')}</p>
              )}
              <ol className="mt-3 space-y-1.5">
                {day.exercises.map((key, j) => (
                  <li
                    key={key}
                    className="flex items-center gap-2 rounded-xl border border-line bg-bg/60 py-1.5 pr-1.5 pl-3 text-[15px]"
                  >
                    <span className="w-5 text-xs font-extrabold text-muted tabular-nums">{j + 1}</span>
                    <span className="flex-1 truncate font-semibold">{byKey.get(key)?.name ?? key}</span>
                    <IconButton label="Move up" disabled={j === 0} onClick={() => move(i, j, j - 1)}>
                      <ArrowUp className="size-4" aria-hidden />
                    </IconButton>
                    <IconButton
                      label="Move down"
                      disabled={j === day.exercises.length - 1}
                      onClick={() => move(i, j, j + 1)}
                    >
                      <ArrowDown className="size-4" aria-hidden />
                    </IconButton>
                    <IconButton
                      label={`Remove ${byKey.get(key)?.name ?? key}`}
                      onClick={() => update(i, { ...day, exercises: day.exercises.filter((k) => k !== key) })}
                    >
                      <X className="size-4" aria-hidden />
                    </IconButton>
                  </li>
                ))}
              </ol>
              {day.exercises.length < MAX_EXERCISES ? (
                <label className="mt-2 flex items-center gap-2 rounded-xl border border-dashed border-fg/20 px-3 py-1 text-sm font-bold text-muted focus-within:border-lime hover:border-lime/60">
                  <Plus className="size-4 shrink-0" aria-hidden />
                  <select
                    aria-label={`Add an exercise to day ${i + 1}`}
                    className="w-full cursor-pointer bg-transparent py-1.5 outline-none"
                    value=""
                    onChange={(e) => e.target.value && update(i, { ...day, exercises: [...day.exercises, e.target.value] })}
                  >
                    <option value="">Add an exercise</option>
                    {groups.map((g) => (
                      <optgroup key={g.m} label={g.m[0].toUpperCase() + g.m.slice(1)}>
                        {g.items
                          .filter((e) => !day.exercises.includes(e.key))
                          .map((e) => (
                            <option key={e.key} value={e.key}>
                              {e.name}
                            </option>
                          ))}
                      </optgroup>
                    ))}
                  </select>
                </label>
              ) : (
                <p className="mt-2 text-sm text-muted">{MAX_EXERCISES} exercises is the most for one day.</p>
              )}
              {day.exercises.length === 0 && (
                <p className="mt-2 text-sm font-semibold text-sun">Add at least one exercise.</p>
              )}
            </fieldset>
          );
        })}
      </div>
    </div>
  );
}

function IconButton({
  label,
  disabled,
  onClick,
  children,
}: {
  label: string;
  disabled?: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      disabled={disabled}
      onClick={onClick}
      className={cx('rounded-lg p-1.5 text-muted hover:bg-fg/10 hover:text-fg disabled:opacity-30 disabled:hover:bg-transparent')}
    >
      {children}
    </button>
  );
}
