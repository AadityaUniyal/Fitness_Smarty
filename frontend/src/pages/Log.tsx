import { Camera, Pencil, Plus, Search, Sparkles, Trash2, WifiOff } from 'lucide-react';
import { useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { DraftRow } from '@/components/DraftRow';
import {
  Badge,
  Button,
  Card,
  ErrorState,
  InlineError,
  Input,
  Segmented,
  Spinner,
  cx,
  inputClass,
} from '@/components/ui';
import { api, messageOf } from '@/lib/api';
import { activeItem, withoutActiveItem } from '@/lib/autocomplete';
import { addDays, defaultMeal, localToday, relativeDay } from '@/lib/dates';
import {
  draftFromParsed,
  draftTotals,
  emptyDraft,
  problemWith,
  toLogItem,
  withFood,
  withGrams,
  type DraftItem,
} from '@/lib/draft';
import { MEAL_LABELS, MEALS, giveOrTake, kcal, num, sourceLabel } from '@/lib/format';
import { outbox } from '@/lib/outbox';
import { shrinkPhoto } from '@/lib/photo';
import { rankRecents, recentFoods, rememberFoods } from '@/lib/recents';
import { useOnline, usePendingMeals, useReloadOnSync } from '@/lib/sync';
import type { Day, Food, LogEntry, Meal } from '@/lib/types';
import { useAsync } from '@/lib/useAsync';

const EXAMPLES = ['2 roti, ek katori dal aur thoda chawal', 'poha with curd and chai', 'do paratha aur dahi', '1 plate rajma chawal'];

const isMeal = (m: string | null): m is Meal => m !== null && (MEALS as string[]).includes(m);

export function LogPage() {
  const today = localToday();
  const [params] = useSearchParams();
  const [date, setDate] = useState(today);
  const [meal, setMeal] = useState<Meal>(() => (isMeal(params.get('meal')) ? (params.get('meal') as Meal) : defaultMeal()));
  const day = useAsync(() => api.day(date), [date]);
  useReloadOnSync(day.reload);

  return (
    <div>
      <header className="mb-6">
        <h1 className="font-display text-5xl sm:text-6xl">Bolo, kya khaaya?</h1>
        <p className="mt-1 text-[15px] text-muted">Type a meal the way you’d say it, check what Smarty found, add it.</p>
      </header>
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-5">
        <div className="lg:col-span-3">
          <Composer
            date={date}
            today={today}
            meal={meal}
            onDate={setDate}
            onMeal={setMeal}
            initialText={params.get('q') ?? ''}
          />
        </div>
        <div className="lg:col-span-2">
          <DayLog date={date} today={today} day={day.data} error={day.error} onRetry={day.reload} onChanged={day.reload} />
        </div>
      </div>
    </div>
  );
}

/** Suggestions for the item being typed, fetched as you type (debounced, latest request wins). */
function useSuggestions(text: string, enabled: boolean) {
  const [foods, setFoods] = useState<Food[]>([]);
  const query = activeItem(text).query.trim();
  useEffect(() => {
    if (!enabled || query.length < 2) {
      setFoods([]);
      return;
    }
    let current = true;
    const timer = setTimeout(() => {
      api.searchFoods(query, 6).then(
        (found) => current && setFoods(found),
        () => current && setFoods([]),
      );
    }, 180);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [query, enabled]);
  return foods;
}

interface ComposerProps {
  date: string;
  today: string;
  meal: Meal;
  onDate: (date: string) => void;
  onMeal: (meal: Meal) => void;
  initialText: string;
}

function Composer({ date, today, meal, onDate, onMeal, initialText }: ComposerProps) {
  const online = useOnline();
  const listId = useId();
  const [text, setText] = useState(initialText);
  const [items, setItems] = useState<DraftItem[]>([]);
  const [parsing, setParsing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [recents, setRecents] = useState(() => rankRecents(recentFoods()).slice(0, 8));
  const [open, setOpen] = useState(false);
  const [highlight, setHighlight] = useState(-1);
  // After a read the parser couldn't fully match: the text and the drafts an AI read would replace.
  const [aiOffer, setAiOffer] = useState<{ said: string; keys: string[]; missing: number } | null>(null);
  const [asking, setAsking] = useState(false);
  const [photoAvailable, setPhotoAvailable] = useState(false);
  const [photo, setPhoto] = useState<string | null>(null); // preview URL while a photo is being read
  const photoInput = useRef<HTMLInputElement>(null);
  const suggestions = useSuggestions(text, online && open);
  const showList = open && suggestions.length > 0;
  const started = useRef(false);

  // Arriving from Today with a meal already typed: read it straight away.
  useEffect(() => {
    if (initialText && !started.current) {
      started.current = true;
      void read(initialText);
    }
    // Runs once for the text the page was opened with.
  }, []);

  useEffect(() => {
    let current = true;
    api.authFeatures().then(
      (f) => current && setPhotoAvailable(Boolean(f.meal_photo)),
      () => undefined,
    );
    return () => {
      current = false;
    };
  }, []);

  async function readPhoto(file: File | undefined) {
    if (!file || photo || !online) return;
    const preview = URL.createObjectURL(file);
    setPhoto(preview);
    setError(null);
    setNotice(null);
    setAiOffer(null);
    try {
      const { data, mimeType } = await shrinkPhoto(file);
      const parsed = await api.parseMealPhoto(data, mimeType);
      if (parsed.items.length === 0) {
        setError('No food found in that photo. Try one taken from above, closer to the plate, or type the meal.');
        return;
      }
      setItems((list) => [...list, ...parsed.items.map(draftFromParsed)]);
      const count = parsed.items.length === 1 ? '1 food' : `${parsed.items.length} foods`;
      setNotice(`Found ${count} in your photo. Check the amounts, then add them.`);
    } catch (err) {
      setError(messageOf(err));
    } finally {
      URL.revokeObjectURL(preview);
      setPhoto(null);
      if (photoInput.current) photoInput.current.value = '';
    }
  }

  async function read(input: string) {
    const said = input.trim();
    if (!said || parsing || !online) return;
    setParsing(true);
    setOpen(false);
    setError(null);
    setNotice(null);
    setAiOffer(null);
    try {
      const parsed = await api.parseMeal(said);
      const drafts = parsed.items.map(draftFromParsed);
      const missing = parsed.items.filter((i) => !i.food).length;
      if (parsed.ai_available && (missing > 0 || drafts.length === 0)) {
        setAiOffer({ said, keys: drafts.map((d) => d.key), missing });
      }
      if (parsed.items.length === 0) {
        setError('No foods found in that. Separate foods with commas, like “2 roti, dal, salad”, or search the database.');
        return;
      }
      setItems((list) => [...list, ...drafts]);
      setText('');
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setParsing(false);
    }
  }

  async function askAI() {
    if (!aiOffer || asking) return;
    setAsking(true);
    setError(null);
    try {
      const parsed = await api.parseMealWithAI(aiOffer.said);
      if (parsed.items.length === 0) {
        setError('The AI found no foods in that either. Try searching the database.');
        return;
      }
      const replaced = new Set(aiOffer.keys);
      setItems((list) => [...list.filter((i) => !replaced.has(i.key)), ...parsed.items.map(draftFromParsed)]);
      setText('');
      setAiOffer(null);
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setAsking(false);
    }
  }

  function pick(food: Food) {
    const { count } = activeItem(text);
    let item = withFood(emptyDraft(), food);
    if (count !== null) {
      const grams = Math.round(count * (food.serving_g ?? 100));
      item = { ...withGrams(item, grams), portion: food.serving_unit ? `${count} ${food.serving_unit}` : `${grams} g` };
    }
    setItems((list) => [...list, item]);
    setText(withoutActiveItem(text));
    setOpen(false);
    setHighlight(-1);
    setNotice(null);
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (showList && e.key === 'ArrowDown') {
      e.preventDefault();
      setHighlight((h) => (h + 1) % suggestions.length);
    } else if (showList && e.key === 'ArrowUp') {
      e.preventDefault();
      setHighlight((h) => (h <= 0 ? suggestions.length - 1 : h - 1));
    } else if (e.key === 'Escape') {
      setOpen(false);
    } else if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      if (showList && highlight >= 0) pick(suggestions[highlight]);
      else void read(text);
    }
  }

  function addRecent(index: number) {
    const r = recents[index];
    setNotice(null);
    setItems((list) => [...list, { ...withGrams(withFood(emptyDraft(), r.food), r.grams), portion: r.portion }]);
  }

  const problem = items.map(problemWith).find(Boolean) ?? null;
  const totals = draftTotals(items);

  async function save() {
    if (!items.length || problem) return;
    setSaving(true);
    setError(null);
    try {
      const where = `${MEAL_LABELS[meal].toLowerCase()}, ${relativeDay(date, today).toLowerCase()}`;
      // A synced meal reloads the day through the outbox's "synced" event.
      const result = await outbox.submit({ eaten_on: date, meal, items: items.map(toLogItem) }, MEAL_LABELS[meal], totals);
      rememberFoods(items.flatMap((i) => (i.food ? [{ food: i.food, grams: i.grams, portion: i.portion }] : [])));
      setRecents(rankRecents(recentFoods()).slice(0, 8));
      const count = items.length === 1 ? '1 item' : `${items.length} items`;
      setNotice(
        result === 'synced'
          ? `Added ${count} to ${where}.`
          : `Saved ${count} for ${where} on this device. It will sync when you’re back online.`,
      );
      setItems([]);
      setText('');
      setAiOffer(null);
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setSaving(false);
    }
  }

  const update = (key: string, next: DraftItem) => setItems((list) => list.map((i) => (i.key === key ? next : i)));
  const remove = (key: string) => setItems((list) => list.filter((i) => i.key !== key));

  return (
    <Card>
      <form
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          void read(text);
        }}
        className="space-y-3"
      >
        <div className="flex items-end gap-3">
          <label htmlFor="meal-text" className="mb-1 block text-lg font-extrabold">
            {parsing ? 'Reading your meal…' : items.length ? 'Anything else?' : 'What did you eat?'}
          </label>
        </div>

        <div className="relative">
          <textarea
            id="meal-text"
            rows={2}
            maxLength={500}
            role="combobox"
            aria-expanded={showList}
            aria-controls={listId}
            aria-autocomplete="list"
            aria-activedescendant={showList && highlight >= 0 ? `${listId}-${highlight}` : undefined}
            className={`${inputClass} w-full resize-y text-lg`}
            placeholder={items.length ? 'Add more, like “ek glass lassi”' : '2 roti, ek katori dal aur thoda chawal'}
            value={text}
            onChange={(e) => {
              setText(e.target.value);
              setOpen(true);
              setHighlight(-1);
            }}
            onBlur={() => setTimeout(() => setOpen(false), 150)}
            onKeyDown={onKeyDown}
          />
          {/* In the page flow, not floating: a floating list covered the meal, date and Find foods controls, so a
              click meant for Find foods picked a suggestion instead. */}
          {showList && (
            <ul
              id={listId}
              role="listbox"
              aria-label="Matching foods"
              className="mt-1 overflow-hidden rounded-xl border border-line bg-surface shadow-lift"
            >
              {suggestions.map((food, i) => (
                <li
                  key={food.code}
                  id={`${listId}-${i}`}
                  role="option"
                  aria-selected={i === highlight}
                  onMouseDown={(e) => {
                    e.preventDefault();
                    pick(food);
                  }}
                  onMouseEnter={() => setHighlight(i)}
                  className={cx(
                    'flex cursor-pointer items-center justify-between gap-3 px-3 py-2',
                    i === highlight ? 'bg-lime-soft' : '',
                  )}
                >
                  <span className="min-w-0 truncate font-semibold">{food.name}</span>
                  <span className="shrink-0 text-sm text-muted">
                    {num(food.kcal_100g)} kcal/100 g · {sourceLabel(food.source)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <Segmented
            label="Meal"
            size="sm"
            value={meal}
            onChange={onMeal}
            options={MEALS.map((m) => ({ value: m, label: MEAL_LABELS[m] }))}
          />
          <label htmlFor="log-date" className="sr-only">
            Day
          </label>
          <input
            id="log-date"
            type="date"
            className={`${inputClass} w-auto py-1 text-sm font-semibold`}
            value={date}
            min={addDays(today, -60)}
            max={today}
            onChange={(e) => e.target.value && onDate(e.target.value)}
          />
        </div>

        {!online && (
          <p className="flex items-center gap-2 rounded-xl border border-line bg-blue-soft px-3 py-2 text-sm font-semibold">
            <WifiOff className="size-4 shrink-0" aria-hidden />
            Reading meals and searching foods need a connection. You can still add your usuals or enter a food
            yourself, and it will sync later.
          </p>
        )}

        <div className="flex flex-wrap items-center gap-2">
          <Button type="submit" loading={parsing} disabled={!text.trim() || !online}>
            {items.length ? 'Add these' : 'Find foods'}
          </Button>
          {photoAvailable && online && (
            <>
              <input
                ref={photoInput}
                type="file"
                accept="image/*"
                className="sr-only"
                id="meal-photo"
                aria-label="Meal photo"
                tabIndex={-1}
                onChange={(e) => void readPhoto(e.target.files?.[0])}
              />
              <Button variant="ghost" loading={photo !== null} onClick={() => photoInput.current?.click()}>
                <Camera className="size-4" aria-hidden /> {photo ? 'Looking at your photo…' : 'Snap your plate'}
              </Button>
            </>
          )}
          <Button variant="ghost" onClick={() => setItems((list) => [...list, emptyDraft()])}>
            {online ? (
              <>
                <Search className="size-4" aria-hidden /> Search the database
              </>
            ) : (
              'Enter a food myself'
            )}
          </Button>
        </div>

        {photo && (
          <div className="animate-pop-in flex items-center gap-3 rounded-xl border border-line bg-surface p-2">
            <img src={photo} alt="Your meal photo" className="size-16 shrink-0 rounded-lg object-cover" />
            <p className="text-sm font-semibold">
              Naming the foods on your plate… <span className="text-muted">this takes a few seconds.</span>
            </p>
          </div>
        )}
        {photoAvailable && online && !photo && items.length === 0 && (
          <p className="text-xs text-muted">
            Photos go to Google Gemini, an AI service, only to name the foods; Smarty doesn’t keep them. Amounts and
            nutrients come from Smarty’s database. <Link to="/privacy" className="font-semibold underline">Privacy</Link>
          </p>
        )}

        {recents.length > 0 && (
          <div>
            <p className="text-sm font-bold text-muted">Your usuals</p>
            <div className="mt-1.5 flex flex-wrap gap-2">
              {recents.map((r, i) => (
                <button
                  key={r.food.code}
                  type="button"
                  onClick={() => addRecent(i)}
                  className="flex items-center gap-1 rounded-full border border-line bg-lime-soft px-3 py-1 text-sm font-semibold transition-transform hover:-translate-y-0.5"
                >
                  <Plus className="size-3.5" strokeWidth={3} aria-hidden />
                  {r.food.name} <span className="text-muted">· {r.portion}</span>
                </button>
              ))}
            </div>
          </div>
        )}

        {items.length === 0 && !text && online && (
          <div>
            <p className="text-sm font-bold text-muted">Or try one of these</p>
            <div className="mt-1.5 flex flex-wrap gap-2">
              {EXAMPLES.map((example) => (
                <button
                  key={example}
                  type="button"
                  onClick={() => void read(example)}
                  className="rounded-full border border-line bg-surface px-3 py-1 text-sm font-semibold transition-transform hover:-translate-y-0.5 hover:bg-pink-soft"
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
        {aiOffer && online && (
          <div className="animate-pop-in rounded-xl border border-line bg-blue-soft px-3 py-2.5 text-sm">
            <p className="font-bold">
              {aiOffer.missing === 0 || aiOffer.keys.length === 0
                ? 'Smarty couldn’t read that meal.'
                : `Smarty couldn’t find ${aiOffer.missing === 1 ? 'one of these foods' : `${aiOffer.missing} of these foods`}.`}{' '}
              Ask AI to read it again?
            </p>
            <p className="mt-0.5 text-muted">
              Only the text you typed is sent to an AI service (Groq, or Google Gemini if Groq is busy). Foods and
              amounts still come from Smarty’s database, and you check them before saving. <Link to="/privacy" className="font-semibold underline">Privacy</Link>
            </p>
            <div className="mt-2 flex flex-wrap gap-2">
              <Button size="sm" loading={asking} onClick={() => void askAI()}>
                <Sparkles className="size-4" aria-hidden /> Ask AI
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setAiOffer(null)}>
                No thanks
              </Button>
            </div>
          </div>
        )}
        {notice && (
          <p role="status" className="animate-pop-in rounded-xl border border-line bg-lime px-3 py-2 text-sm font-bold text-night">
            {notice}
          </p>
        )}
      </div>

      {items.length > 0 && (
        <div className="mt-5 border-t-2 border-dashed border-line/30 pt-5">
          <ul className="space-y-3">
            {items.map((item, i) => (
              <DraftRow
                key={item.key}
                item={item}
                delayMs={Math.min(i, 5) * 70}
                onChange={(next) => update(item.key, next)}
                onRemove={() => remove(item.key)}
              />
            ))}
          </ul>

          <div className="mt-5 rounded-2xl border border-line bg-sun-soft p-4 shadow-lift">
            <div className="flex items-baseline justify-between">
              <p className="font-extrabold">Total</p>
              <p className="text-2xl font-extrabold tabular-nums">{kcal(totals.kcal)}</p>
            </div>
            <p className="mt-1 text-sm font-semibold">
              Protein {num(totals.protein_g)} g · Carbs {num(totals.carbs_g)} g · Fat {num(totals.fat_g)} g
            </p>
            {problem && <p className="mt-3 text-sm font-semibold">{problem}</p>}
            <div className="mt-4 flex flex-wrap gap-2">
              <Button onClick={save} loading={saving} disabled={Boolean(problem)}>
                Add to {MEAL_LABELS[meal].toLowerCase()}
                {date !== today && `, ${relativeDay(date, today).toLowerCase()}`}
              </Button>
              <Button variant="ghost" onClick={() => setItems([])}>
                Clear
              </Button>
            </div>
          </div>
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
  const waiting = usePendingMeals().filter((p) => p.body.eaten_on === date);
  if (!day) {
    if (error) return <ErrorState message={error} onRetry={onRetry} />;
    return (
      <Card title={title}>
        <Spinner />
      </Card>
    );
  }
  return (
    <Card
      title={title}
      tone="cream"
      action={<p className="rounded-full border border-line bg-surface px-3 py-0.5 font-extrabold tabular-nums">{kcal(day.totals.kcal)}</p>}
    >
      {error && (
        <div className="mb-3">
          <InlineError message={`Couldn’t refresh this day. ${error}`} />
        </div>
      )}
      {waiting.length > 0 && (
        <div className="mb-4 space-y-1.5">
          {waiting.map((p) => (
            <p key={p.client_id} className="flex items-center justify-between gap-2 text-sm">
              <span className="font-semibold">
                {p.label}: {p.body.items.length === 1 ? '1 item' : `${p.body.items.length} items`}
              </span>
              <Badge tone="blue">Waiting to sync</Badge>
            </p>
          ))}
        </div>
      )}
      {day.entries.length === 0 ? (
        <p className="text-[15px] text-muted">Nothing logged for this day yet.</p>
      ) : (
        <div className="space-y-5">
          {MEALS.filter((m) => day.entries.some((e) => e.meal === m)).map((m) => (
            <section key={m}>
              <h3 className="text-sm font-extrabold tracking-wide uppercase">{MEAL_LABELS[m]}</h3>
              <ul className="mt-1 divide-y-2 divide-dashed divide-fg/15">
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
          <p className="text-[15px] font-semibold">{entry.name}</p>
          <p className="text-sm text-muted">
            {entry.portion_text && entry.portion_text !== `${entry.grams} g` ? `${entry.portion_text} · ` : ''}
            {num(entry.grams)} g
          </p>
        </div>
        <p className="shrink-0 text-right font-bold tabular-nums">
          {num(entry.kcal)}
          {giveOrTake(entry.kcal_sd) > 0 && (
            <span className="block text-xs font-medium text-muted" title="Estimated range (80%)">
              ±{num(giveOrTake(entry.kcal_sd))}
            </span>
          )}
        </p>
        <div className="-mr-2 flex shrink-0">
          <button
            type="button"
            onClick={() => setEditing((v) => !v)}
            aria-label={`Change amount of ${entry.name}`}
            className="rounded-lg p-1.5 text-muted hover:bg-fg/5 hover:text-fg"
          >
            <Pencil className="size-4" aria-hidden />
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => void run(() => api.deleteEntry(entry.id))}
            aria-label={`Delete ${entry.name}`}
            className="rounded-lg p-1.5 text-muted hover:bg-tomato-soft hover:text-fg"
          >
            <Trash2 className="size-4" aria-hidden />
          </button>
        </div>
      </div>
      {editing && (
        <form onSubmit={saveGrams} className="mt-2 flex items-center gap-2">
          <label htmlFor={`entry-${entry.id}`} className="text-sm font-bold">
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
          <span className="text-sm">g</span>
          <Button type="submit" size="sm" loading={busy}>
            Save
          </Button>
        </form>
      )}
      {error && (
        <div className="mt-2">
          <InlineError message={error} />
        </div>
      )}
    </li>
  );
}
