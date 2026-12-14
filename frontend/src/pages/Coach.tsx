import { Area, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { CONFIDENCE_TEXT, ConfidenceBadge } from '@/components/coach';
import { Card, ErrorState, PageHeader, ProgressBar, Spinner } from '@/components/ui';
import { api } from '@/lib/api';
import { formatLong, formatShort } from '@/lib/dates';
import { kcal, num, signedKg } from '@/lib/format';
import type { Coach } from '@/lib/types';
import { useAsync } from '@/lib/useAsync';

// Same thresholds as backend/app/coach/expenditure.py.
const NEED_LOGGED_DAYS = 7;
const NEED_WEIGH_INS = 4;

const ACCENT = '#0f766e';
const MUTED = '#78716c';

export function CoachPage() {
  const { data, error, reload } = useAsync(api.coach);
  if (!data) return error ? <ErrorState message={error} onRetry={reload} /> : <Spinner />;
  const t = data.target;

  return (
    <div>
      <PageHeader
        title="Coach"
        subtitle={`Your target for the week of ${formatLong(t.week_start)}. It is recalculated every Monday.`}
      />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-5">
        <div className="space-y-4 lg:col-span-3">
          <Card>
            <p className="text-sm font-medium text-stone-600">Daily calorie target</p>
            <p className="mt-1 text-4xl font-semibold tabular-nums">{kcal(t.calories)}</p>
            <p className="mt-2 text-[15px] text-stone-700">
              Protein {t.protein_g} g · Carbs {t.carbs_g} g · Fat {t.fat_g} g
            </p>
            <div className="mt-4 flex flex-wrap items-center gap-2">
              <ConfidenceBadge confidence={t.confidence} />
              <p className="text-sm text-stone-600">{CONFIDENCE_TEXT[t.confidence]}</p>
            </div>
          </Card>

          <Card title="How this target was worked out">
            <ol className="list-decimal space-y-2.5 pl-5 text-[15px] leading-relaxed text-stone-800 marker:text-stone-400">
              {t.explanation.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ol>
          </Card>

          <HistoryCard data={data} />
        </div>

        <div className="space-y-4 lg:col-span-2">
          <EstimateCard data={data} />
          <DataCard data={data} />
        </div>
      </div>
    </div>
  );
}

function EstimateCard({ data }: { data: Coach }) {
  const t = data.target;
  const rows = [
    { label: 'Standard formula', value: kcal(data.formula_tdee), hint: 'From age, height, weight and activity' },
    {
      label: 'From your data',
      value: data.data_tdee ? kcal(data.data_tdee) : 'Not enough yet',
      hint: 'What you logged, corrected for how your weight changed',
    },
    { label: 'Best estimate', value: `${kcal(t.tdee)} ± ${num(t.tdee_sd)}`, hint: 'The two combined, weighted by how reliable each is' },
  ];
  return (
    <Card title="What you burn in a day">
      <dl className="space-y-4">
        {rows.map((r, i) => (
          <div key={r.label} className={i === rows.length - 1 ? 'border-t border-stone-200 pt-4' : ''}>
            <div className="flex items-baseline justify-between gap-3">
              <dt className="text-[15px] font-medium text-stone-800">{r.label}</dt>
              <dd className="text-[15px] font-semibold tabular-nums">{r.value}</dd>
            </div>
            <p className="text-sm text-stone-500">{r.hint}</p>
          </div>
        ))}
      </dl>
    </Card>
  );
}

function DataCard({ data }: { data: Coach }) {
  return (
    <Card title="Data behind this target">
      <p className="-mt-2 mb-4 text-sm text-stone-500">
        The {data.window_days} days up to the end of last week. Anything logged this week counts from next Monday.
      </p>
      <dl className="space-y-4">
        <div>
          <div className="flex justify-between text-[15px]">
            <dt className="text-stone-700">Days with food logged</dt>
            <dd className="font-medium tabular-nums">{data.logged_days}</dd>
          </div>
          <div className="mt-1.5">
            <ProgressBar value={data.logged_days} max={NEED_LOGGED_DAYS} label="Logged days against the minimum needed" overIsBad={false} />
          </div>
          {data.logged_days < NEED_LOGGED_DAYS && (
            <p className="mt-1 text-sm text-stone-500">Need at least {NEED_LOGGED_DAYS}.</p>
          )}
        </div>
        <div>
          <div className="flex justify-between text-[15px]">
            <dt className="text-stone-700">Weigh-ins</dt>
            <dd className="font-medium tabular-nums">{data.weigh_ins}</dd>
          </div>
          <div className="mt-1.5">
            <ProgressBar value={data.weigh_ins} max={NEED_WEIGH_INS} label="Weigh-ins against the minimum needed" overIsBad={false} />
          </div>
          {data.weigh_ins < NEED_WEIGH_INS && (
            <p className="mt-1 text-sm text-stone-500">Need at least {NEED_WEIGH_INS}, spread over 10 or more days.</p>
          )}
        </div>
        <div className="flex justify-between border-t border-stone-200 pt-4 text-[15px]">
          <dt className="text-stone-700">Weight trend</dt>
          <dd className="font-medium tabular-nums">
            {data.weight_slope_kg_per_week !== null ? `${signedKg(data.weight_slope_kg_per_week)} a week` : '–'}
          </dd>
        </div>
        <div className="flex justify-between text-[15px]">
          <dt className="text-stone-700">Average logged intake</dt>
          <dd className="font-medium tabular-nums">
            {data.avg_logged_intake !== null ? kcal(data.avg_logged_intake) : '–'}
          </dd>
        </div>
      </dl>
      <p className="mt-4 text-sm leading-relaxed text-stone-500">
        Days you didn’t log are left out, not counted as zero. If you often forget snacks, the coach sees a lower
        intake and a lower burn, so your target still works out.
      </p>
    </Card>
  );
}

function HistoryCard({ data }: { data: Coach }) {
  const weeks = data.history;
  if (weeks.length < 2) {
    return (
      <Card title="How your target has changed">
        <p className="text-[15px] text-stone-600">
          After a few weekly check-ins you’ll see how your target followed your real burn here.
        </p>
      </Card>
    );
  }
  const chart = weeks.map((w) => ({
    week: formatShort(w.week_start),
    target: w.calories,
    burn: Math.round(w.tdee),
    range: [Math.round(w.tdee - w.tdee_sd), Math.round(w.tdee + w.tdee_sd)],
  }));
  return (
    <Card title="How your target has changed">
      <div className="h-64" role="img" aria-label="Weekly calorie target and estimated burn, with its uncertainty range">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={chart} margin={{ top: 8, right: 8, bottom: 0, left: -8 }}>
            <CartesianGrid stroke="#e7e5e4" vertical={false} />
            <XAxis dataKey="week" tick={{ fontSize: 13, fill: MUTED }} tickLine={false} axisLine={false} />
            <YAxis
              tick={{ fontSize: 13, fill: MUTED }}
              tickLine={false}
              axisLine={false}
              width={52}
              domain={[(min: number) => Math.floor((min - 100) / 250) * 250, (max: number) => Math.ceil((max + 100) / 250) * 250]}
              tickFormatter={(v: number) => num(v)}
            />
            <Tooltip
              formatter={(value, name) =>
                Array.isArray(value)
                  ? [`${num(Number(value[0]))} to ${num(Number(value[1]))} kcal`, 'Likely range']
                  : [`${num(Number(value))} kcal`, name]
              }
              contentStyle={{ borderRadius: 8, borderColor: '#d6d3d1', fontSize: 14 }}
            />
            <Area dataKey="range" name="Likely range" fill="#ccfbf1" stroke="none" isAnimationActive={false} />
            <Line dataKey="burn" name="Estimated burn" stroke={MUTED} strokeDasharray="5 4" dot={false} strokeWidth={2} />
            <Line dataKey="target" name="Target" stroke={ACCENT} strokeWidth={2.5} dot={{ r: 3 }} type="stepAfter" />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-sm text-stone-600">
        <li className="flex items-center gap-2">
          <span className="h-0.5 w-5 bg-teal-700" aria-hidden /> Target
        </li>
        <li className="flex items-center gap-2">
          <span className="h-0 w-5 border-t-2 border-dashed border-stone-500" aria-hidden /> Estimated burn
        </li>
        <li className="flex items-center gap-2">
          <span className="h-3 w-5 rounded-sm bg-teal-100" aria-hidden /> Likely range of burn
        </li>
      </ul>

      <div className="mt-5 border-t border-stone-200 pt-4">
        <p className="text-sm font-medium text-stone-700">Past check-ins</p>
        <ul className="mt-2 divide-y divide-stone-100">
          {[...weeks].reverse().map((w) => (
            <li key={w.week_start}>
              <details className="group py-2">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-3 text-[15px]">
                  <span>Week of {formatShort(w.week_start)}</span>
                  <span className="flex items-center gap-3">
                    <span className="tabular-nums">{kcal(w.calories)}</span>
                    <ConfidenceBadge confidence={w.confidence} />
                  </span>
                </summary>
                <ol className="mt-2 list-decimal space-y-1.5 pl-5 text-sm leading-relaxed text-stone-700">
                  {w.explanation.map((line) => (
                    <li key={line}>{line}</li>
                  ))}
                </ol>
              </details>
            </li>
          ))}
        </ul>
      </div>
    </Card>
  );
}
