import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { ConfidenceBadge } from '@/components/coach';
import { Button, ButtonLink, Card, EmptyState, ErrorState, InlineError, Input, PageHeader, ProgressBar, Spinner } from '@/components/ui';
import { api, messageOf } from '@/lib/api';
import { useUser } from '@/lib/auth';
import { formatLong, formatShort } from '@/lib/dates';
import { MEAL_LABELS, MEALS, kcal, kg, num } from '@/lib/format';
import type { TodayView } from '@/lib/types';
import { useAsync } from '@/lib/useAsync';

export function TodayPage() {
  const user = useUser();
  const { data, error, loading, reload } = useAsync(api.today);

  if (!data) {
    if (error) return <ErrorState message={error} onRetry={reload} />;
    return <Spinner />;
  }

  return (
    <div aria-busy={loading}>
      <PageHeader
        title={`Hi, ${user.name.split(' ')[0]}`}
        subtitle={formatLong(data.date)}
        action={
<ButtonLink to="/log">Log food</ButtonLink>
        }
      />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-5">
        <div className="space-y-4 lg:col-span-3">
          <CaloriesCard data={data} />
          <MealsCard data={data} />
        </div>
        <div className="space-y-4 lg:col-span-2">
          <WeightCard data={data} onSaved={reload} />
          <TargetCard data={data} />
        </div>
      </div>
    </div>
  );
}

function CaloriesCard({ data }: { data: TodayView }) {
  const { target, day } = data;
  const left = target.calories - day.totals.kcal;
  const macros = [
    { label: 'Protein', eaten: day.totals.protein_g, goal: target.protein_g },
    { label: 'Carbs', eaten: day.totals.carbs_g, goal: target.carbs_g },
    { label: 'Fat', eaten: day.totals.fat_g, goal: target.fat_g },
  ];
  return (
    <Card>
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <p className="text-sm font-medium text-stone-600">Eaten today</p>
          <p className="mt-1 text-3xl font-semibold tabular-nums">
            {num(day.totals.kcal)} <span className="text-lg font-normal text-stone-500">of {kcal(target.calories)}</span>
          </p>
        </div>
        <p className={`text-[15px] font-medium ${left >= 0 ? 'text-teal-700' : 'text-amber-800'}`}>
          {left >= 0 ? `${kcal(left)} left` : `${kcal(-left)} over`}
        </p>
      </div>
      <div className="mt-4">
        <ProgressBar value={day.totals.kcal} max={target.calories} label="Calories eaten against today's target" />
      </div>
      <dl className="mt-5 grid grid-cols-3 gap-4">
        {macros.map((m) => (
          <div key={m.label}>
            <dt className="text-sm text-stone-600">{m.label}</dt>
            <dd className="mt-0.5 text-[15px] font-medium tabular-nums">
              {num(m.eaten)} / {num(m.goal)} g
            </dd>
            <div className="mt-1.5">
              <ProgressBar value={m.eaten} max={m.goal} label={`${m.label} eaten against target`} />
            </div>
          </div>
        ))}
      </dl>
    </Card>
  );
}

function MealsCard({ data }: { data: TodayView }) {
  const entries = data.day.entries;
  if (entries.length === 0) {
    return (
      <Card title="Meals">
        <EmptyState
          title="Nothing logged yet today"
          body="Type what you ate the way you'd say it, like “2 roti, dal aur sabzi”."
          action={
            <ButtonLink to="/log" variant="secondary">
              Log your first meal
            </ButtonLink>
          }
        />
      </Card>
    );
  }
  return (
    <Card
      title="Meals"
      action={
        <Link to="/log" className="text-sm font-medium text-teal-700 hover:underline">
          Edit
        </Link>
      }
    >
      <ul className="divide-y divide-stone-100">
        {MEALS.map((meal) => {
          const items = entries.filter((e) => e.meal === meal);
          const total = items.reduce((s, e) => s + e.kcal, 0);
          return (
            <li key={meal} className="flex items-start justify-between gap-4 py-3 first:pt-0 last:pb-0">
              <div className="min-w-0">
                <p className="font-medium">{MEAL_LABELS[meal]}</p>
                <p className="truncate text-sm text-stone-600">
                  {items.length ? items.map((e) => e.name).join(', ') : 'Nothing logged'}
                </p>
              </div>
              <p className="shrink-0 text-[15px] tabular-nums text-stone-800">{items.length ? kcal(total) : '–'}</p>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}

function WeightCard({ data, onSaved }: { data: TodayView; onSaved: () => void }) {
  const weighedToday = data.latest_weight?.measured_on === data.date;
  const [value, setValue] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const w = Number(value);
    if (!(w >= 30 && w <= 300)) {
      setError('Enter your weight in kilograms (30 to 300).');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.saveWeight(data.date, w);
      setValue('');
      onSaved();
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="Weight">
      <dl className="grid grid-cols-2 gap-4">
        <div>
          <dt className="text-sm text-stone-600">Last weigh-in</dt>
          <dd className="mt-0.5 text-xl font-semibold tabular-nums">
            {data.latest_weight ? kg(data.latest_weight.weight_kg) : '–'}
          </dd>
          {data.latest_weight && (
            <dd className="text-sm text-stone-500">
              {weighedToday ? 'Today' : formatShort(data.latest_weight.measured_on)}
            </dd>
          )}
        </div>
        <div>
          <dt className="text-sm text-stone-600">Trend</dt>
          <dd className="mt-0.5 text-xl font-semibold tabular-nums">{data.trend_kg ? kg(data.trend_kg) : '–'}</dd>
          <dd className="text-sm text-stone-500">Smoothed daily ups and downs</dd>
        </div>
      </dl>
      <form onSubmit={submit} className="mt-5 space-y-2">
        <label htmlFor="today-weight" className="block text-sm font-medium text-stone-800">
          {weighedToday ? 'Update today’s weight' : 'Today’s weight'}
        </label>
        <div className="flex gap-2">
          <Input
            id="today-weight"
            inputMode="decimal"
            placeholder="kg"
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
          <Button type="submit" variant="secondary" loading={busy}>
            Save
          </Button>
        </div>
        <InlineError message={error} />
        <p className="text-sm text-stone-500">Weigh in first thing in the morning, most days. Daily jumps are normal.</p>
      </form>
    </Card>
  );
}

function TargetCard({ data }: { data: TodayView }) {
  const t = data.target;
  return (
    <Card
      title="This week’s target"
      action={
        <Link to="/coach" className="text-sm font-medium text-teal-700 hover:underline">
          How it’s set
        </Link>
      }
    >
      <p className="text-2xl font-semibold tabular-nums">{kcal(t.calories)}</p>
      <p className="mt-1 text-sm text-stone-600">
        Protein {t.protein_g} g · Carbs {t.carbs_g} g · Fat {t.fat_g} g
      </p>
      <div className="mt-3 flex items-center gap-2">
        <ConfidenceBadge confidence={t.confidence} />
        <span className="text-sm text-stone-600">
          Estimated burn {num(t.tdee)} ± {num(t.tdee_sd)} kcal a day
        </span>
      </div>
    </Card>
  );
}
