// Blind labelling of meals written by contributors: the held-out test set for food matching.
// Smarty's own answer is never requested or shown here, so labels can't anchor on it (eval/PROTOCOL.md).
import { Plus, Trash2, X } from 'lucide-react';
import { useEffect, useId, useState, type FormEvent } from 'react';
import { FoodPicker } from '@/components/FoodPicker';
import { Badge, Button, Card, EmptyState, ErrorState, Field, InlineError, Input, PageHeader, ProgressBar, Select, Spinner, cx } from '@/components/ui';
import { api, messageOf } from '@/lib/api';
import { useUser } from '@/lib/auth';
import { LABEL_UNITS, type Food, type LabelItem, type LabelUnit, type LabelledMeal } from '@/lib/types';
import { useAsync } from '@/lib/useAsync';

const AUTHOR_RE = /^C\d{2,3}$/;

interface Row {
  key: number;
  said: string;
  foods: Food[];
  absent: boolean;
  qty: string;
  unit: LabelUnit | '';
}

let rowKey = 0;
const newRow = (): Row => ({ key: ++rowKey, said: '', foods: [], absent: false, qty: '1', unit: '' });

/** Why the labels can't be saved yet, or null. Exported for tests. */
export function rowProblem(row: Row, index: number): string | null {
  const n = index + 1;
  if (!row.absent && row.foods.length === 0) return `Item ${n}: pick a food, or mark it as not in the database.`;
  const qty = Number(row.qty);
  if (!(qty > 0 && qty <= 100)) return `Item ${n}: the amount must be a number above 0 (up to 100).`;
  return null;
}

export function toLabelItem(row: Row): LabelItem {
  return {
    said: row.said.trim(),
    codes: row.absent ? [] : row.foods.map((f) => f.code),
    qty: Number(row.qty),
    unit: row.unit || null,
  };
}

export function LabelPage() {
  const user = useUser();
  if (user.is_demo) {
    return (
      <div className="space-y-6">
        <PageHeader title="Label meals" mood="thinking" />
        <EmptyState
          title="Labels need a real account"
          body="Demo accounts are deleted after 24 hours, and the test set has to last. Create an account to label meals."
        />
      </div>
    );
  }
  return <Labeller />;
}

function Labeller() {
  const { data, error, loading, reload } = useAsync(() => api.labels(), []);
  const [editing, setEditing] = useState<LabelledMeal | null>(null);

  if (loading && !data) return <Spinner />;
  if (error && !data) return <ErrorState message={error} onRetry={reload} />;
  const meals = data ?? [];
  const todo = meals.filter((m) => m.status === 'todo');
  const finished = meals.filter((m) => m.status !== 'todo');
  const current = editing ?? todo[0] ?? null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Label meals"
        mood="thinking"
        subtitle="Build the held-out test set. You label blind: Smarty’s guess is never shown here, so the test can’t lean towards it."
      />
      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <div className="space-y-6">
          {current ? (
            <LabelCard
              key={current.id}
              meal={current}
              onDone={() => {
                setEditing(null);
                reload();
              }}
              onCancel={editing ? () => setEditing(null) : undefined}
            />
          ) : (
            <EmptyState
              title={meals.length ? 'All caught up' : 'Nothing to label yet'}
              body={meals.length ? 'Every queued meal is labelled. Add more to keep going.' : 'Paste meals from a contributor to start.'}
              mood="happy"
            />
          )}
          <Finished meals={finished} onEdit={setEditing} onChanged={reload} />
        </div>
        <div className="space-y-6">
          <Card title="Progress" tone="lime">
            <ProgressBar value={finished.length} max={Math.max(meals.length, 1)} overIsBad={false} label="Meals labelled" />
            <p className="mt-2 text-sm font-semibold">
              {finished.filter((m) => m.status === 'done').length} labelled · {todo.length} to go ·{' '}
              {finished.filter((m) => m.status === 'skipped').length} skipped
            </p>
            <p className="mt-2 text-sm text-ink-soft">
              Authors so far: {[...new Set(meals.map((m) => m.author))].sort().join(', ') || 'none'}
            </p>
          </Card>
          <ImportCard onImported={reload} />
        </div>
      </div>
    </div>
  );
}

function ImportCard({ onImported }: { onImported: () => void }) {
  const authorId = useId();
  const textId = useId();
  const [author, setAuthor] = useState('');
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const code = author.trim().toUpperCase();
    const texts = text.split('\n').map((t) => t.trim()).filter(Boolean);
    if (!AUTHOR_RE.test(code)) return setError('Use the contributor’s code, like C01. Never a name.');
    if (!texts.length) return setError('Paste at least one meal, one per line.');
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const r = await api.importLabels(code, texts.slice(0, 500));
      setResult(`Queued ${r.added} meal${r.added === 1 ? '' : 's'} from ${code}${r.skipped ? `; ${r.skipped} blank or already queued` : ''}.`);
      setText('');
      onImported();
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="Add meals" tone="blue">
      <form onSubmit={submit} className="space-y-3">
        <Field label="Contributor code" htmlFor={authorId} hint="C01, C02… in the order people joined. The number decides dev or test.">
          <Input id={authorId} value={author} maxLength={4} placeholder="C01" onChange={(e) => setAuthor(e.target.value)} />
        </Field>
        <Field label="Their meals, one per line, exactly as written" htmlFor={textId}>
          <textarea
            id={textId}
            rows={6}
            className="w-full rounded-xl border-2 border-ink bg-white px-3 py-2 text-[15px]"
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
        </Field>
        <InlineError message={error} />
        {result && (
          <p role="status" className="text-sm font-semibold">
            {result}
          </p>
        )}
        <Button type="submit" variant="secondary" loading={busy}>
          Add to queue
        </Button>
      </form>
    </Card>
  );
}

function LabelCard({ meal, onDone, onCancel }: { meal: LabelledMeal; onDone: () => void; onCancel?: () => void }) {
  const [rows, setRows] = useState<Row[]>(() => (meal.items ? [] : [newRow()]));
  const [restoring, setRestoring] = useState(Boolean(meal.items));
  const [busy, setBusy] = useState<'save' | 'skip' | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Editing a finished meal: load the foods behind its saved codes.
  useEffect(() => {
    if (!meal.items) return;
    let current = true;
    Promise.all(meal.items.map((i) => Promise.all(i.codes.map((c) => api.food(c))))).then(
      (foods) => {
        if (!current) return;
        setRows(
          meal.items!.map((item, i) => ({
            key: ++rowKey,
            said: item.said,
            foods: foods[i],
            absent: item.codes.length === 0,
            qty: String(item.qty),
            unit: item.unit ?? '',
          })),
        );
        setRestoring(false);
      },
      (err) => current && (setError(messageOf(err)), setRestoring(false)),
    );
    return () => {
      current = false;
    };
  }, [meal]);

  const update = (key: number, patch: Partial<Row>) => setRows((rs) => rs.map((r) => (r.key === key ? { ...r, ...patch } : r)));

  async function save() {
    const problem = rows.map(rowProblem).find(Boolean);
    if (problem) return setError(problem);
    setBusy('save');
    setError(null);
    try {
      await api.saveLabels(meal.id, rows.map(toLabelItem));
      onDone();
    } catch (err) {
      setError(messageOf(err));
      setBusy(null);
    }
  }

  async function skip() {
    setBusy('skip');
    try {
      await api.skipLabel(meal.id);
      onDone();
    } catch (err) {
      setError(messageOf(err));
      setBusy(null);
    }
  }

  return (
    <Card>
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone="blue">{meal.author}</Badge>
        {meal.status !== 'todo' && <Badge tone="sun">Editing</Badge>}
      </div>
      <p className="mt-3 rounded-xl border-2 border-ink bg-cream px-4 py-3 text-2xl font-extrabold">“{meal.text}”</p>
      <p className="mt-3 text-sm text-ink-soft">
        One row per food, in the order written. Add every food a nutritionist would accept (e.g. both kinds of dal for
        “dal”). A bare count like “2 roti” has no unit; “1 katori dal” has unit katori.
      </p>
      {restoring ? (
        <Spinner />
      ) : (
        <ol className="mt-4 space-y-3">
          {rows.map((row, i) => (
            <LabelRow
              key={row.key}
              row={row}
              index={i}
              onChange={(patch) => update(row.key, patch)}
              onRemove={rows.length > 1 ? () => setRows((rs) => rs.filter((r) => r.key !== row.key)) : undefined}
            />
          ))}
        </ol>
      )}
      <Button variant="ghost" size="sm" className="mt-3" onClick={() => setRows((rs) => [...rs, newRow()])}>
        <Plus className="size-4" aria-hidden /> Add a food
      </Button>
      <div className="mt-3">
        <InlineError message={error} />
      </div>
      <div className="mt-4 flex flex-wrap gap-2 border-t-2 border-dashed border-ink/20 pt-4">
        <Button onClick={save} loading={busy === 'save'} disabled={restoring || busy !== null}>
          Save labels
        </Button>
        {meal.status === 'todo' && (
          <Button variant="secondary" onClick={skip} loading={busy === 'skip'} disabled={busy !== null}>
            Not a meal, skip
          </Button>
        )}
        {onCancel && (
          <Button variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
    </Card>
  );
}

function LabelRow({ row, index, onChange, onRemove }: { row: Row; index: number; onChange: (patch: Partial<Row>) => void; onRemove?: () => void }) {
  const id = useId();
  const [picking, setPicking] = useState(row.foods.length === 0 && !row.absent);
  return (
    <li className="rounded-xl border-2 border-ink bg-white p-3">
      <div className="flex items-center justify-between gap-2">
        <p className="text-sm font-extrabold">Food {index + 1}</p>
        {onRemove && (
          <button type="button" onClick={onRemove} aria-label={`Remove food ${index + 1}`} className="rounded-lg p-1 hover:bg-tomato-soft">
            <Trash2 className="size-4" aria-hidden />
          </button>
        )}
      </div>
      <div className="mt-2 grid gap-3 sm:grid-cols-[1fr_6rem_9rem]">
        <Field label="Words for it (optional)" htmlFor={`${id}-said`}>
          <Input id={`${id}-said`} value={row.said} maxLength={200} placeholder="ek katori dal" onChange={(e) => onChange({ said: e.target.value })} />
        </Field>
        <Field label="Amount" htmlFor={`${id}-qty`}>
          <Input id={`${id}-qty`} inputMode="decimal" value={row.qty} onChange={(e) => onChange({ qty: e.target.value })} />
        </Field>
        <Field label="Unit" htmlFor={`${id}-unit`}>
          <Select id={`${id}-unit`} value={row.unit} onChange={(e) => onChange({ unit: e.target.value as LabelUnit | '' })}>
            <option value="">none (a count)</option>
            {LABEL_UNITS.map((u) => (
              <option key={u} value={u}>
                {u}
              </option>
            ))}
          </Select>
        </Field>
      </div>

      <label className="mt-3 flex items-center gap-2 text-sm font-semibold">
        <input
          type="checkbox"
          className="size-4 accent-ink"
          checked={row.absent}
          onChange={(e) => {
            onChange({ absent: e.target.checked, foods: e.target.checked ? [] : row.foods });
            setPicking(!e.target.checked && row.foods.length === 0);
          }}
        />
        Not in the food database
      </label>

      {!row.absent && (
        <div className="mt-2">
          {row.foods.length > 0 && (
            <ul className="flex flex-wrap gap-2" aria-label={`Accepted foods for food ${index + 1}`}>
              {row.foods.map((f) => (
                <li key={f.code} className="flex items-center gap-1 rounded-full border-2 border-ink bg-lime-soft py-0.5 pr-1 pl-3 text-sm font-semibold">
                  {f.name}
                  <button
                    type="button"
                    aria-label={`Remove ${f.name}`}
                    onClick={() => onChange({ foods: row.foods.filter((x) => x.code !== f.code) })}
                    className="rounded-full p-0.5 hover:bg-ink/10"
                  >
                    <X className="size-3.5" aria-hidden />
                  </button>
                </li>
              ))}
            </ul>
          )}
          {picking ? (
            <FoodPicker
              initialQuery={row.said}
              alternatives={[]}
              onPick={(food) => {
                if (!row.foods.some((f) => f.code === food.code)) onChange({ foods: [...row.foods, food] });
                setPicking(false);
              }}
              onCancel={() => setPicking(false)}
            />
          ) : (
            <button type="button" onClick={() => setPicking(true)} className={cx('mt-2 text-sm font-bold underline underline-offset-2')}>
              {row.foods.length ? 'Also acceptable: add another food' : 'Pick the food'}
            </button>
          )}
        </div>
      )}
    </li>
  );
}

function Finished({ meals, onEdit, onChanged }: { meals: LabelledMeal[]; onEdit: (m: LabelledMeal) => void; onChanged: () => void }) {
  const [error, setError] = useState<string | null>(null);
  if (!meals.length) return null;
  return (
    <Card title={`Finished (${meals.length})`}>
      <InlineError message={error} />
      <ul className="max-h-[28rem] divide-y-2 divide-dashed divide-ink/15 overflow-y-auto">
        {[...meals].reverse().map((m) => (
          <li key={m.id} className="flex items-center justify-between gap-3 py-2">
            <span className="min-w-0">
              <span className="block truncate text-[15px] font-semibold">{m.text}</span>
              <span className="text-sm text-ink-soft">
                {m.author} · {m.status === 'skipped' ? 'skipped' : `${m.items?.length ?? 0} food${m.items?.length === 1 ? '' : 's'}`}
              </span>
            </span>
            <span className="flex shrink-0 gap-1">
              <Button variant="ghost" size="sm" onClick={() => onEdit(m)}>
                Edit
              </Button>
              <button
                type="button"
                aria-label={`Delete “${m.text}”`}
                className="rounded-lg p-1.5 hover:bg-tomato-soft"
                onClick={() => api.deleteLabel(m.id).then(onChanged, (err) => setError(messageOf(err)))}
              >
                <Trash2 className="size-4" aria-hidden />
              </button>
            </span>
          </li>
        ))}
      </ul>
    </Card>
  );
}
