import { Trash2 } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Button, Card, EmptyState, ErrorState, InlineError, Input, PageHeader, Segmented, Spinner, inputClass } from '@/components/ui';
import { api, messageOf } from '@/lib/api';
import { addDays, formatShort, localToday } from '@/lib/dates';
import { kcal, kg, num, num1, signedKg } from '@/lib/format';
import type { Coach, DailyTotal, TrendPoint, Weight } from '@/lib/types';
import { useAsync } from '@/lib/useAsync';

const ACCENT = '#0f766e';
const MUTED = '#78716c';
type Range = '30' | '90' | '180';

export function ProgressPage() {
  const [range, setRange] = useState<Range>('90');
  const days = Number(range);
  const { data, error, loading, reload } = useAsync(
    () => Promise.all([api.trend(days), api.weights(days), api.summary(days), api.coach()]),
    [days],
  );

  return (
    <div>
      <PageHeader
        title="Progress"
        action={
          <Segmented
            label="Time range"
            value={range}
            onChange={setRange}
            options={[
              { value: '30', label: '30 days' },
              { value: '90', label: '90 days' },
              { value: '180', label: '6 months' },
            ]}
          />
        }
      />
      {!data ? (
        error ? (
          <ErrorState message={error} onRetry={reload} />
        ) : (
          <Spinner />
        )
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-5" aria-busy={loading}>
          <div className="space-y-4 lg:col-span-3">
            <WeightChart trend={data[0]} />
            <IntakeChart days={data[2]} coach={data[3]} />
          </div>
          <div className="lg:col-span-2">
            <WeighIns weights={data[1]} onChanged={reload} />
          </div>
        </div>
      )}
    </div>
  );
}

function WeightChart({ trend }: { trend: TrendPoint[] }) {
  if (trend.length < 2) {
    return (
      <Card title="Weight">
        <EmptyState title="Not enough weigh-ins yet" body="Weigh in a few mornings this week to see your trend." />
      </Card>
    );
  }
  const change = trend[trend.length - 1].trend_kg - trend[0].trend_kg;
  const chart = trend.map((p) => ({ ...p, label: formatShort(p.date) }));
  return (
    <Card
      title="Weight"
      action={
        <p className="text-sm text-stone-600">
          Trend <span className="font-medium text-stone-900 tabular-nums">{signedKg(change)}</span> in this period
        </p>
      }
    >
      <div className="h-64" role="img" aria-label="Daily weigh-ins as dots and the smoothed weight trend as a line">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={chart} margin={{ top: 8, right: 8, bottom: 0, left: -8 }}>
            <CartesianGrid stroke="#e7e5e4" vertical={false} />
            <XAxis dataKey="label" tick={{ fontSize: 13, fill: MUTED }} tickLine={false} axisLine={false} minTickGap={28} />
            <YAxis
              tick={{ fontSize: 13, fill: MUTED }}
              tickLine={false}
              axisLine={false}
              width={44}
              domain={[(min: number) => Math.floor(min - 1), (max: number) => Math.ceil(max + 1)]}
            />
            <Tooltip
              formatter={(value, name) => [kg(Number(value)), name]}
              contentStyle={{ borderRadius: 8, borderColor: '#d6d3d1', fontSize: 14 }}
            />
            <Line
              dataKey="weight_kg"
              name="Weigh-in"
              stroke="none"
              dot={{ r: 2.5, fill: '#a8a29e', stroke: 'none' }}
              activeDot={{ r: 4 }}
              isAnimationActive={false}
            />
            <Line dataKey="trend_kg" name="Trend" stroke={ACCENT} strokeWidth={2.5} dot={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-3 text-sm text-stone-500">
        Dots are daily weigh-ins; the line is a smoothed trend. Water and salt move the scale by a kilo or more from
        day to day, so watch the line.
      </p>
    </Card>
  );
}

function targetOn(date: string, coach: Coach): number | null {
  let target: number | null = null;
  for (const week of coach.history) if (week.week_start <= date) target = week.calories;
  return target;
}

function IntakeChart({ days, coach }: { days: DailyTotal[]; coach: Coach }) {
  if (days.length === 0) {
    return (
      <Card title="Calories logged">
        <EmptyState title="No food logged in this period" />
      </Card>
    );
  }
  const average = days.reduce((s, d) => s + d.kcal, 0) / days.length;
  const chart = days.map((d) => ({ label: formatShort(d.date), kcal: Math.round(d.kcal), target: targetOn(d.date, coach) }));
  return (
    <Card
      title="Calories logged"
      action={
        <p className="text-sm text-stone-600">
          Average <span className="font-medium text-stone-900 tabular-nums">{kcal(average)}</span> on {days.length}{' '}
          logged days
        </p>
      }
    >
      <div className="h-56" role="img" aria-label="Calories logged each day as bars, with the weekly target as a line">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={chart} margin={{ top: 8, right: 8, bottom: 0, left: -8 }}>
            <CartesianGrid stroke="#e7e5e4" vertical={false} />
            <XAxis dataKey="label" tick={{ fontSize: 13, fill: MUTED }} tickLine={false} axisLine={false} minTickGap={28} />
            <YAxis tick={{ fontSize: 13, fill: MUTED }} tickLine={false} axisLine={false} width={52} tickFormatter={(v: number) => num(v)} />
            <Tooltip
              formatter={(value, name) => [`${num(Number(value))} kcal`, name]}
              contentStyle={{ borderRadius: 8, borderColor: '#d6d3d1', fontSize: 14 }}
            />
            <Bar dataKey="kcal" name="Logged" fill="#99f6e4" radius={[3, 3, 0, 0]} />
            <Line dataKey="target" name="Target" stroke={ACCENT} strokeWidth={2} dot={false} type="stepAfter" connectNulls />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-3 text-sm text-stone-500">Days with nothing logged are left out of the chart and the average.</p>
    </Card>
  );
}

function WeighIns({ weights, onChanged }: { weights: Weight[]; onChanged: () => void }) {
  const today = localToday();
  const [date, setDate] = useState(today);
  const [value, setValue] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const w = Number(value);
    if (!(w >= 30 && w <= 300)) {
      setError('Enter a weight in kilograms (30 to 300).');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.saveWeight(date, w);
      setValue('');
      onChanged();
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: number) {
    setError(null);
    try {
      await api.deleteWeight(id);
      onChanged();
    } catch (err) {
      setError(messageOf(err));
    }
  }

  const newestFirst = [...weights].reverse();
  return (
    <Card title="Weigh-ins">
      <form onSubmit={submit} className="space-y-2">
        <div className="flex flex-wrap gap-2">
          <label htmlFor="wi-date" className="sr-only">
            Date
          </label>
          <input
            id="wi-date"
            type="date"
            className={`${inputClass} w-auto py-2`}
            value={date}
            min={addDays(today, -365)}
            max={today}
            onChange={(e) => e.target.value && setDate(e.target.value)}
          />
          <label htmlFor="wi-kg" className="sr-only">
            Weight in kilograms
          </label>
          <Input
            id="wi-kg"
            inputMode="decimal"
            placeholder="kg"
            className="w-24 flex-1"
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
          <Button type="submit" variant="secondary" loading={busy}>
            Save
          </Button>
        </div>
        <p className="text-sm text-stone-500">Saving again for the same day replaces that day’s weigh-in.</p>
        <InlineError message={error} />
      </form>
      {newestFirst.length === 0 ? (
        <p className="mt-4 text-[15px] text-stone-600">No weigh-ins in this period.</p>
      ) : (
        <ul className="mt-4 max-h-[28rem] divide-y divide-stone-100 overflow-y-auto">
          {newestFirst.map((w) => (
            <li key={w.id} className="flex items-center justify-between gap-3 py-2">
              <span className="text-[15px] text-stone-700">{formatShort(w.measured_on)}</span>
              <span className="flex items-center gap-2">
                <span className="text-[15px] font-medium tabular-nums">{num1(w.weight_kg)} kg</span>
                <button
                  type="button"
                  onClick={() => void remove(w.id)}
                  aria-label={`Delete weigh-in on ${formatShort(w.measured_on)}`}
                  className="rounded-lg p-1.5 text-stone-400 hover:bg-red-50 hover:text-red-700"
                >
                  <Trash2 className="size-4" aria-hidden />
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
