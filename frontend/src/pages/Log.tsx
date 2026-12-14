import { Pencil, Trash2 } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { DraftRow } from '@/components/DraftRow';
import {
  Button,
  Card,
  EmptyState,
  ErrorState,
  InlineError,
  Input,
  PageHeader,
  Segmented,
  Spinner,
  inputClass,
} from '@/components/ui';
import { api, messageOf } from '@/lib/api';
import { addDays, defaultMeal, localToday, relativeDay } from '@/lib/dates';
import { draftFromParsed, draftTotals, emptyDraft, problemWith, toLogItem, type DraftItem } from '@/lib/draft';
import { MEAL_LABELS, MEALS, kcal, num } from '@/lib/format';
import type { Day, LogEntry, Meal } from '@/lib/types';
import { useAsync } from '@/lib/useAsync';

const EXAMPLES = ['2 roti, ek katori dal aur thoda chawal', 'poha with curd and chai', '3 idli sambar', '1 plate rajma chawal'];

export function LogPage() {
  const today = localToday();
  const [date, setDate] = useState(today);
  const [meal, setMeal] = useState<Meal>(defaultMeal());
  const day = useAsync(() => api.day(date), [date]);

  return (
    <div>
      <PageHeader title="Log food" subtitle="Type a meal the way you’d say it, check what Smarty found, then add it." />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-5">
        <div className="space-y-4 lg:col-span-3">
          <Card>
            <div className="flex flex-wrap items-end gap-4">
              <div className="space-y-1.5">
                <label htmlFor="log-date" className="block text-sm font-medium text-stone-800">
                  Day
                </label>
                <input
                  id="log-date"
                  type="date"
                  className={`${inputClass} w-auto py-2`}
                  value={date}
                  min={addDays(today, -60)}
                  max={today}
                  onChange={(e) => e.target.value && setDate(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <p className="text-sm font-medium text-stone-800">Meal</p>
                <Segmented
                  label="Meal"
                  value={meal}
                  onChange={setMeal}
                  options={MEALS.map((m) => ({ value: m, label: MEAL_LABELS[m] }))}
                />
              </div>
            </div>
          </Card>
          <Composer date={date} meal={meal} onSaved={day.reload} />
        </div>
        <div className="lg:col-span-2">
          <DayLog date={date} today={today} day={day.data} error={day.error} onRetry={day.reload} onChanged={day.reload} />
        </div>
      </div>
    </div>
  );
}

function Composer({ date, meal, onSaved }: { date: string; meal: Meal; onSaved: () => void }) {
  const [text, setText] = useState('');
  const [items, setItems] = useState<DraftItem[] | null>(null);
  const [parsing, setParsing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function read(input: string) {
    const meal = input.trim();
    if (!meal) return;
    setParsing(true);
    setError(null);
    setNotice(null);
    try {
      const parsed = await api.parseMeal(meal);
      setItems(parsed.items.map(draftFromParsed));
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setParsing(false);
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    void read(text);
  }

  const problem = items?.map(problemWith).find(Boolean) ?? null;
  const totals = items ? draftTotals(items) : null;

  async function save() {
    if (!items?.length || problem) return;
    setSaving(true);
    setError(null);
    try {
      await api.addToLog({ eaten_on: date, meal, items: items.map(toLogItem) });
      const count = items.length === 1 ? '1 item' : `${items.length} items`;
      setNotice(`Added ${count} to ${MEAL_LABELS[meal].toLowerCase()}, ${relativeDay(date).toLowerCase()}.`);
      setItems(null);
      setText('');
      onSaved();
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setSaving(false);
    }
  }

  const update = (key: string, next: DraftItem) => setItems((list) => list!.map((i) => (i.key === key ? next : i)));
  const remove = (key: string) => setItems((list) => list!.filter((i) => i.key !== key));

  return (
    <Card>
      <form onSubmit={submit} className="space-y-3">
        <label htmlFor="meal-text" className="block text-sm font-medium text-stone-800">
          What did you eat?
        </label>
        <textarea
          id="meal-text"
          rows={3}
          maxLength={500}
          className={`${inputClass} w-full resize-y`}
          placeholder="2 roti, ek katori dal aur thoda chawal"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              void read(text);
            }
          }}
        />
        <div className="flex flex-wrap items-center gap-2">
          <Button type="submit" loading={parsing} disabled={!text.trim()}>
            Find foods
          </Button>
          {!items && (
            <Button variant="ghost" onClick={() => setItems([emptyDraft()])}>
              Search the database instead
            </Button>
          )}
        </div>
        {!items && !text && (
          <div>
            <p className="text-sm text-stone-500">Try one of these:</p>
            <div className="mt-1.5 flex flex-wrap gap-2">
              {EXAMPLES.map((example) => (
                <button
                  key={example}
                  type="button"
                  onClick={() => {
                    setText(example);
                    void read(example);
                  }}
                  className="rounded-full border border-stone-300 bg-white px-3 py-1 text-sm text-stone-700 hover:border-teal-600 hover:text-teal-800"
                >
                  {example}
                </button>
              ))}
            </div>
          </div>
        )}
      </form>

      <div className="mt-3 space-y-3">
        <InlineError message={error} />
        {notice && (
          <p role="status" className="rounded-lg bg-teal-50 px-3 py-2 text-sm text-teal-900">
            {notice}
          </p>
        )}
      </div>

      {items && (
        <div className="mt-5 border-t border-stone-200 pt-5">
          {items.length === 0 ? (
            <EmptyState
              title="No foods found in that"
              body="List foods separated by commas, like “2 roti, dal, salad”, or search the database."
              action={
                <Button variant="secondary" size="sm" onClick={() => setItems([emptyDraft()])}>
                  Search the database
                </Button>
              }
            />
          ) : (
            <ul className="divide-y divide-stone-100">
              {items.map((item) => (
                <DraftRow
                  key={item.key}
                  item={item}
                  onChange={(next) => update(item.key, next)}
                  onRemove={() => remove(item.key)}
                />
              ))}
            </ul>
          )}

          <button
            type="button"
            className="mt-2 text-sm font-medium text-teal-700 hover:underline"
            onClick={() => setItems((list) => [...(list ?? []), emptyDraft()])}
          >
            + Add another food
          </button>

          {totals && items.length > 0 && (
            <div className="mt-5 rounded-lg bg-stone-50 p-4">
              <div className="flex items-baseline justify-between">
                <p className="font-medium">Total</p>
                <p className="text-lg font-semibold tabular-nums">{kcal(totals.kcal)}</p>
              </div>
              <p className="mt-1 text-sm text-stone-600">
                Protein {num(totals.protein_g)} g · Carbs {num(totals.carbs_g)} g · Fat {num(totals.fat_g)} g
              </p>
              {problem && <p className="mt-3 text-sm text-amber-900">{problem}</p>}
              <div className="mt-4 flex flex-wrap gap-2">
                <Button onClick={save} loading={saving} disabled={Boolean(problem)}>
                  Add to {MEAL_LABELS[meal].toLowerCase()}
                </Button>
                <Button variant="ghost" onClick={() => setItems(null)}>
                  Discard
                </Button>
              </div>
            </div>
          )}
        </div>
      )}
    </Card>
  );
}

interface DayLogProps {
  date: string;
  today: string;
  day: Day | undefined;
  error: string | undefined;
  onRetry: () => void;
  onChanged: () => void;
}

function DayLog({ date, today, day, error, onRetry, onChanged }: DayLogProps) {
  const title = relativeDay(date, today);
  if (!day) {
    if (error) return <ErrorState message={error} onRetry={onRetry} />;
    return (
      <Card title={title}>
        <Spinner />
      </Card>
    );
  }
  return (
    <Card title={title} action={<p className="text-[15px] font-medium tabular-nums">{kcal(day.totals.kcal)}</p>}>
      {day.entries.length === 0 ? (
        <p className="text-[15px] text-stone-600">Nothing logged for this day yet.</p>
      ) : (
        <div className="space-y-5">
          {MEALS.filter((m) => day.entries.some((e) => e.meal === m)).map((m) => (
            <section key={m}>
              <h3 className="text-sm font-semibold text-stone-700">{MEAL_LABELS[m]}</h3>
              <ul className="mt-1 divide-y divide-stone-100">
                {day.entries
                  .filter((e) => e.meal === m)
                  .map((entry) => (
                    <EntryRow key={entry.id} entry={entry} onChanged={onChanged} />
                  ))}
              </ul>
            </section>
          ))}
        </div>
      )}
    </Card>
  );
}

function EntryRow({ entry, onChanged }: { entry: LogEntry; onChanged: () => void }) {
  const [editing, setEditing] = useState(false);
  const [grams, setGrams] = useState(String(entry.grams));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      setEditing(false);
      onChanged();
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  }

  function saveGrams(e: FormEvent) {
    e.preventDefault();
    const g = Math.round(Number(grams));
    if (!(g > 0 && g <= 5000)) {
      setError('Enter an amount between 1 and 5000 g.');
      return;
    }
    void run(() => api.updateEntry(entry.id, g));
  }

  return (
    <li className="py-2.5">
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1">
          <p className="text-[15px] text-stone-900">{entry.name}</p>
          <p className="text-sm text-stone-500">
            {entry.portion_text && entry.portion_text !== `${entry.grams} g` ? `${entry.portion_text} · ` : ''}
            {num(entry.grams)} g
          </p>
        </div>
        <p className="shrink-0 text-[15px] tabular-nums">{num(entry.kcal)}</p>
        <div className="-mr-2 flex shrink-0">
          <button
            type="button"
            onClick={() => setEditing((v) => !v)}
            aria-label={`Change amount of ${entry.name}`}
            className="rounded-lg p-1.5 text-stone-500 hover:bg-stone-100 hover:text-stone-800"
          >
            <Pencil className="size-4" aria-hidden />
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => void run(() => api.deleteEntry(entry.id))}
            aria-label={`Delete ${entry.name}`}
            className="rounded-lg p-1.5 text-stone-500 hover:bg-red-50 hover:text-red-700"
          >
            <Trash2 className="size-4" aria-hidden />
          </button>
        </div>
      </div>
      {editing && (
        <form onSubmit={saveGrams} className="mt-2 flex items-center gap-2">
          <label htmlFor={`entry-${entry.id}`} className="text-sm text-stone-700">
            Amount
          </label>
          <Input
            id={`entry-${entry.id}`}
            type="number"
            inputMode="decimal"
            className="w-24 py-1.5"
            value={grams}
            onChange={(e) => setGrams(e.target.value)}
          />
          <span className="text-sm text-stone-700">g</span>
          <Button type="submit" size="sm" loading={busy}>
            Save
          </Button>
        </form>
      )}
      {error && <p className="mt-1 text-sm text-red-700">{error}</p>}
    </li>
  );
}
