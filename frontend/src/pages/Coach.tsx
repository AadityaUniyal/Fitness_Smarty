import { ChevronDown, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import {
  Area,
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { CONFIDENCE_TEXT, ConfidenceBadge } from "@/components/coach";
import { CountUp, Reveal } from "@/components/motion";
import { RoadmapPanel } from "@/components/Roadmap";
import {
  Button,
  Card,
  EmptyState,
  ErrorState,
  InlineError,
  Input,
  ProgressBar,
  Segmented,
  Spinner,
  inputClass,
} from "@/components/ui";
import { api, messageOf } from "@/lib/api";
import { addDays, formatLong, formatShort, localToday } from "@/lib/dates";
import { kcal, kg, num, num1, signedKg } from "@/lib/format";
import { useReloadOnSync } from "@/lib/sync";
import type {
  Coach,
  DailyTotal,
  Forecast,
  TrendPoint,
  Weight,
} from "@/lib/types";
import { useAsync } from "@/lib/useAsync";

// Same thresholds as backend/app/coach/expenditure.py.
const NEED_LOGGED_DAYS = 7;
const NEED_WEIGH_INS = 4;

// Chart colours for the dark theme (match index.css).
const INK = "#f3f3ef";
const SOFT = "#a3a3aa";
const PINK = "#ff4f9a";
const BLUE = "#5b84ff";
const BLUE_SOFT = "#1d2a55";
const LIME = "#d4ff3a";
const GRID = "#ffffff14";
const DOT_EDGE = "#0b0b0c";
const tooltipStyle = {
  borderRadius: 14,
  border: "1px solid rgb(255 255 255 / 0.1)",
  background: "#1c1c1f",
  color: INK,
  boxShadow: "0 18px 40px -20px rgb(0 0 0 / 0.9)",
  fontSize: 14,
};
const axisTick = { fontSize: 13, fill: SOFT, fontWeight: 600 };

type Range = "30" | "90" | "180";

type Tab = "roadmap" | "week" | "progress" | "history";
const TABS: Tab[] = ["roadmap", "week", "progress", "history"];

export function CoachPage() {
  const [params, setParams] = useSearchParams();
  const tab: Tab = TABS.find((x) => x === params.get("tab")) ?? "roadmap";
  const coach = useAsync(api.coach);
  useReloadOnSync(coach.reload);
  if (!coach.data)
    return coach.error ? (
      <ErrorState message={coach.error} onRetry={coach.reload} />
    ) : (
      <Spinner />
    );
  const data = coach.data;
  const t = data.target;

  return (
    <div className="space-y-5">
      <header className="flex items-end gap-3">
        <div className="pb-1">
          <h1 className="font-display text-5xl sm:text-6xl">Progress</h1>
          <p className="mt-1 text-[15px] text-muted">
            Week of {formatLong(t.week_start)}. Recalculated every Monday from
            your own logs and weigh-ins.
          </p>
        </div>
      </header>

      <div className="sticky top-[4.25rem] z-10 -mx-1 bg-bg/95 px-1 py-2 backdrop-blur">
        <Segmented
          label="Progress sections"
          value={tab}
          onChange={(next) =>
            setParams(next === "roadmap" ? {} : { tab: next }, {
              replace: true,
            })
          }
          options={[
            { value: "roadmap", label: "Roadmap" },
            { value: "week", label: "This week" },
            { value: "progress", label: "Progress" },
            { value: "history", label: `Check-ins (${data.history.length})` },
          ]}
        />
      </div>

      {tab === "roadmap" && <RoadmapPanel />}

      {tab === "week" && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-5">
          <div className="space-y-5 lg:col-span-3">
            <Reveal variant="scale">
              <Card tone="blue">
                <p className="text-sm font-bold">Daily calorie target</p>
                <p className="mt-1 text-5xl font-extrabold tabular-nums">
                  <CountUp value={t.calories} />{" "}
                  <span className="text-2xl">kcal</span>
                </p>
                <div className="mt-3 flex flex-wrap gap-2">
                  {[
                    ["Protein", t.protein_g],
                    ["Carbs", t.carbs_g],
                    ["Fat", t.fat_g],
                  ].map(([label, g]) => (
                    <span
                      key={label}
                      className="rounded-full border border-line bg-surface px-3 py-0.5 text-sm font-bold"
                    >
                      {label} {g} g
                    </span>
                  ))}
                </div>
                <div className="mt-4 flex flex-wrap items-center gap-2">
                  <ConfidenceBadge confidence={t.confidence} />
                  <p className="text-sm">{CONFIDENCE_TEXT[t.confidence]}</p>
                </div>
              </Card>
            </Reveal>
            <Reveal>
              <Card title="How this target was worked out">
                <ol className="space-y-3">
                  {t.explanation.map((line, i) => (
                    <li
                      key={line}
                      className="flex gap-3 text-[15px] leading-relaxed"
                    >
                      <span className="flex size-7 shrink-0 items-center justify-center rounded-full border border-line bg-sun text-sm font-extrabold text-night">
                        {i + 1}
                      </span>
                      <span className="pt-0.5">{line}</span>
                    </li>
                  ))}
                </ol>
              </Card>
            </Reveal>
          </div>
          <div className="space-y-5 lg:col-span-2">
            <Reveal delay={80}>
              <EstimateCard data={data} />
            </Reveal>
            <Reveal delay={120}>
              <DataCard data={data} />
            </Reveal>
          </div>
        </div>
      )}

      {tab === "progress" && <Progress coach={data} />}
      {tab === "history" && <HistoryCard data={data} />}
    </div>
  );
}

function EstimateCard({ data }: { data: Coach }) {
  const t = data.target;
  const rows = [
    {
      label: "Standard formula",
      value: kcal(data.formula_tdee),
      hint: "From age, height, weight and activity",
    },
    {
      label: "From your data",
      value: data.data_tdee ? kcal(data.data_tdee) : "Not enough yet",
      hint: "What you logged, corrected for how your weight changed",
    },
  ];
  return (
    <Card title="What you burn in a day" tone="lime">
      <dl className="space-y-3">
        {rows.map((r) => (
          <div key={r.label}>
            <div className="flex items-baseline justify-between gap-3">
              <dt className="font-bold">{r.label}</dt>
              <dd className="font-extrabold tabular-nums">{r.value}</dd>
            </div>
            <p className="text-sm text-muted">{r.hint}</p>
          </div>
        ))}
        <div className="rounded-xl border border-line bg-surface p-3">
          <div className="flex items-baseline justify-between gap-3">
            <dt className="font-extrabold">Best estimate</dt>
            <dd className="text-lg font-extrabold tabular-nums">
              {kcal(t.tdee)} ± {num(t.tdee_sd)}
            </dd>
          </div>
          <p className="text-sm text-muted">
            The two combined, each weighted by how reliable it is
          </p>
        </div>
      </dl>
    </Card>
  );
}

function DataCard({ data }: { data: Coach }) {
  return (
    <Card title="Data behind this target">
      <p className="-mt-2 mb-4 text-sm text-muted">
        The {data.window_days} days up to the end of last week. Anything logged
        this week counts from next Monday.
      </p>
      <dl className="space-y-4">
        {[
          {
            label: "Days with food logged",
            value: data.logged_days,
            need: NEED_LOGGED_DAYS,
            tone: "pink" as const,
            hint: `Need at least ${NEED_LOGGED_DAYS}.`,
          },
          {
            label: "Weigh-ins",
            value: data.weigh_ins,
            need: NEED_WEIGH_INS,
            tone: "blue" as const,
            hint: `Need at least ${NEED_WEIGH_INS}, spread over 10 or more days.`,
          },
        ].map((row) => (
          <div key={row.label}>
            <div className="flex justify-between text-[15px]">
              <dt className="font-bold">{row.label}</dt>
              <dd className="font-extrabold tabular-nums">{row.value}</dd>
            </div>
            <div className="mt-1.5">
              <ProgressBar
                value={row.value}
                max={row.need}
                tone={row.tone}
                overIsBad={false}
                label={`${row.label} against the minimum needed`}
              />
            </div>
            {row.value < row.need && (
              <p className="mt-1 text-sm text-muted">{row.hint}</p>
            )}
          </div>
        ))}
        <div className="flex justify-between border-t-2 border-dashed border-line/20 pt-4 text-[15px]">
          <dt className="font-bold">Weight trend</dt>
          <dd className="font-extrabold tabular-nums">
            {data.weight_slope_kg_per_week !== null
              ? `${signedKg(data.weight_slope_kg_per_week)} a week`
              : "–"}
          </dd>
        </div>
        <div className="flex justify-between text-[15px]">
          <dt className="font-bold">Average logged intake</dt>
          <dd className="font-extrabold tabular-nums">
            {data.avg_logged_intake !== null
              ? kcal(data.avg_logged_intake)
              : "–"}
          </dd>
        </div>
      </dl>
      <p className="mt-4 text-sm leading-relaxed text-muted">
        Days you didn’t log are left out, not counted as zero. If you often
        forget snacks, the coach sees a lower intake and a lower burn, so your
        target still works out.
      </p>
    </Card>
  );
}

function HistoryCard({ data }: { data: Coach }) {
  const weeks = data.history;
  if (weeks.length < 2) {
    return (
      <Card title="How your target has changed">
        <EmptyState
          title="Check-ins will show up here"
          body="After a few Mondays you’ll see how your target followed your real burn."
        />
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
      <div
        className="h-64"
        role="img"
        aria-label="Weekly calorie target and estimated burn, with its uncertainty range"
      >
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart
            data={chart}
            margin={{ top: 8, right: 8, bottom: 0, left: -8 }}
          >
            <CartesianGrid stroke={GRID} vertical={false} />
            <XAxis
              dataKey="week"
              tick={axisTick}
              tickLine={false}
              axisLine={false}
            />
            <YAxis
              tick={axisTick}
              tickLine={false}
              axisLine={false}
              width={52}
              domain={[
                (min: number) => Math.floor((min - 100) / 250) * 250,
                (max: number) => Math.ceil((max + 100) / 250) * 250,
              ]}
              tickFormatter={(v: number) => num(v)}
            />
            <Tooltip
              formatter={(value, name) =>
                Array.isArray(value)
                  ? [
                      `${num(Number(value[0]))} to ${num(Number(value[1]))} kcal`,
                      "Likely range",
                    ]
                  : [`${num(Number(value))} kcal`, name]
              }
              contentStyle={tooltipStyle}
            />
            <Area
              dataKey="range"
              name="Likely range"
              fill={BLUE_SOFT}
              stroke="none"
              isAnimationActive={false}
            />
            <Line
              dataKey="burn"
              name="Estimated burn"
              stroke={BLUE}
              strokeDasharray="6 4"
              dot={false}
              strokeWidth={2.5}
            />
            <Line
              dataKey="target"
              name="Target"
              stroke={PINK}
              strokeWidth={3.5}
              dot={{ r: 4, stroke: DOT_EDGE, strokeWidth: 2, fill: PINK }}
              type="stepAfter"
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-sm font-semibold">
        <li className="flex items-center gap-2">
          <span className="h-1 w-5 rounded bg-pink text-night" aria-hidden />{" "}
          Target
        </li>
        <li className="flex items-center gap-2">
          <span
            className="h-0 w-5 border-t-[3px] border-dashed border-blue"
            aria-hidden
          />{" "}
          Estimated burn
        </li>
        <li className="flex items-center gap-2">
          <span className="h-3 w-5 rounded-sm bg-blue-soft" aria-hidden />{" "}
          Likely range of burn
        </li>
      </ul>

      <div className="mt-5 border-t-2 border-dashed border-line/20 pt-4">
        <p className="text-sm font-extrabold">Past check-ins</p>
        <ul className="mt-2 space-y-2">
          {[...weeks].reverse().map((w) => (
            <li key={w.week_start}>
              <details className="group rounded-xl border border-line bg-raised px-3 py-2">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-3 text-[15px] font-bold">
                  <span>Week of {formatShort(w.week_start)}</span>
                  <span className="flex items-center gap-3">
                    <span className="tabular-nums">{kcal(w.calories)}</span>
                    <ConfidenceBadge confidence={w.confidence} />
                    <ChevronDown
                      className="size-4 transition-transform group-open:rotate-180"
                      aria-hidden
                    />
                  </span>
                </summary>
                <ol className="mt-2 list-decimal space-y-1.5 pl-5 text-sm leading-relaxed">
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

// ── Progress: weight and intake over time ──────────────────────────────────
function Progress({ coach }: { coach: Coach }) {
  const [range, setRange] = useState<Range>("90");
  const days = Number(range);
  const { data, error, loading, reload } = useAsync(
    () => Promise.all([api.trend(days), api.weights(days), api.summary(days)]),
    [days],
  );
  useReloadOnSync(reload);

  return (
    <section aria-label="Progress" className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <p className="text-[15px] text-muted">
          Your weight trend and what you logged.
        </p>
        <Segmented
          label="Time range"
          size="sm"
          value={range}
          onChange={setRange}
          options={[
            { value: "30", label: "30 days" },
            { value: "90", label: "90 days" },
            { value: "180", label: "6 months" },
          ]}
        />
      </div>
      {!data ? (
        error ? (
          <ErrorState message={error} onRetry={reload} />
        ) : (
          <Spinner />
        )
      ) : (
        <div
          className="grid grid-cols-1 gap-5 lg:grid-cols-5"
          aria-busy={loading}
        >
          <div className="space-y-5 lg:col-span-3">
            <WeightChart trend={data[0]} />
            <ForecastCard forecast={coach.forecast} />
            <IntakeChart days={data[2]} coach={coach} />
          </div>
          <div className="lg:col-span-2">
            <WeighIns weights={data[1]} onChanged={reload} />
          </div>
        </div>
      )}
    </section>
  );
}

function WeightChart({ trend }: { trend: TrendPoint[] }) {
  if (trend.length < 2) {
    return (
      <Card title="Weight">
        <EmptyState
          title="Not enough weigh-ins yet"
          body="Weigh in a few mornings this week to see your trend."
        />
      </Card>
    );
  }
  const change = trend[trend.length - 1].trend_kg - trend[0].trend_kg;
  const chart = trend.map((p) => ({ ...p, label: formatShort(p.date) }));
  return (
    <Card
      title="Weight"
      action={
        <p className="rounded-full border border-line bg-lime px-3 py-0.5 text-sm font-bold text-night">
          Trend <span className="tabular-nums">{signedKg(change)}</span>
        </p>
      }
    >
      <div
        className="h-64"
        role="img"
        aria-label="Daily weigh-ins as dots and the smoothed weight trend as a line"
      >
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart
            data={chart}
            margin={{ top: 8, right: 8, bottom: 0, left: -8 }}
          >
            <CartesianGrid stroke={GRID} vertical={false} />
            <XAxis
              dataKey="label"
              tick={axisTick}
              tickLine={false}
              axisLine={false}
              minTickGap={28}
            />
            <YAxis
              tick={axisTick}
              tickLine={false}
              axisLine={false}
              width={44}
              domain={[
                (min: number) => Math.floor(min - 1),
                (max: number) => Math.ceil(max + 1),
              ]}
            />
            <Tooltip
              formatter={(value, name) => [kg(Number(value)), name]}
              contentStyle={tooltipStyle}
            />
            <Line
              dataKey="weight_kg"
              name="Weigh-in"
              stroke="none"
              dot={{ r: 3, fill: PINK, stroke: DOT_EDGE, strokeWidth: 1 }}
              activeDot={{ r: 5 }}
              isAnimationActive={false}
            />
            <Line
              dataKey="trend_kg"
              name="Trend"
              stroke={INK}
              strokeWidth={3}
              dot={false}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-3 text-sm text-muted">
        Dots are daily weigh-ins; the line is the smoothed trend. Water and salt
        move the scale by a kilo or more from day to day, so watch the line.
      </p>
    </Card>
  );
}

// Share of later weigh-ins inside the 80% band for 500 fresh simulated users (eval/results/forecast_eval.md).
const FORECAST_TESTED_COVERAGE = "83%";

function ForecastCard({ forecast }: { forecast: Forecast | null }) {
  if (!forecast) {
    return (
      <Card title="Where your weight is heading">
        <EmptyState
          title="Not enough weigh-ins for a forecast"
          body="Weigh in on at least 4 mornings spread over 10 days, and the next 8 weeks will appear here."
        />
      </Card>
    );
  }
  const chart = [
    {
      label: "Now",
      mean: forecast.level_kg,
      band: null as [number, number] | null,
    },
    ...forecast.points.map((p) => ({
      label: formatShort(p.date),
      mean: p.mean_kg,
      band: [p.low80_kg, p.high80_kg] as [number, number],
    })),
  ];
  return (
    <Card title="Where your weight is heading">
      <p className="-mt-2 mb-3 text-sm">
        If you stick to {kcal(forecast.target_calories)} a day for the next 8
        weeks.
      </p>
      <div
        className="h-60"
        role="img"
        aria-label="Forecast weight for each of the next 8 weeks, with the range 8 in 10 weigh-ins should fall in"
      >
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart
            data={chart}
            margin={{ top: 8, right: 8, bottom: 0, left: -8 }}
          >
            <CartesianGrid stroke={GRID} vertical={false} />
            <XAxis
              dataKey="label"
              tick={axisTick}
              tickLine={false}
              axisLine={false}
              minTickGap={20}
            />
            <YAxis
              tick={axisTick}
              tickLine={false}
              axisLine={false}
              width={44}
              domain={[
                (min: number) => Math.floor(min - 0.5),
                (max: number) => Math.ceil(max + 0.5),
              ]}
            />
            <Tooltip
              formatter={(value, name) =>
                Array.isArray(value)
                  ? [
                      `${num1(Number(value[0]))} to ${num1(Number(value[1]))} kg`,
                      "8 in 10 weigh-ins",
                    ]
                  : [kg(Number(value)), name]
              }
              contentStyle={tooltipStyle}
            />
            <Area
              dataKey="band"
              name="8 in 10 weigh-ins"
              fill={BLUE_SOFT}
              stroke={BLUE}
              strokeWidth={1}
              isAnimationActive={false}
            />
            <Line
              dataKey="mean"
              name="Most likely"
              stroke={INK}
              strokeWidth={3}
              strokeDasharray="6 4"
              dot={{ r: 3, fill: INK }}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <ol className="mt-3 space-y-2 text-[15px] leading-relaxed">
        {forecast.explanation.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ol>
      <p className="mt-3 text-sm text-muted">
        Tested on 500 simulated users who kept their target:{" "}
        {FORECAST_TESTED_COVERAGE} of later weigh-ins landed inside the shaded
        band. If your eating or activity changes, the forecast will be off until
        it catches up.
      </p>
    </Card>
  );
}

function targetOn(date: string, coach: Coach): number | null {
  let target: number | null = null;
  for (const week of coach.history)
    if (week.week_start <= date) target = week.calories;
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
  const chart = days.map((d) => ({
    label: formatShort(d.date),
    kcal: Math.round(d.kcal),
    target: targetOn(d.date, coach),
  }));
  return (
    <Card
      title="Calories logged"
      action={
        <p className="text-sm font-semibold">
          Average{" "}
          <span className="font-extrabold tabular-nums">{kcal(average)}</span>{" "}
          on {days.length} logged days
        </p>
      }
    >
      <div
        className="h-56"
        role="img"
        aria-label="Calories logged each day as bars, with the weekly target as a line"
      >
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart
            data={chart}
            margin={{ top: 8, right: 8, bottom: 0, left: -8 }}
          >
            <CartesianGrid stroke={GRID} vertical={false} />
            <XAxis
              dataKey="label"
              tick={axisTick}
              tickLine={false}
              axisLine={false}
              minTickGap={28}
            />
            <YAxis
              tick={axisTick}
              tickLine={false}
              axisLine={false}
              width={52}
              tickFormatter={(v: number) => num(v)}
            />
            <Tooltip
              formatter={(value, name) => [`${num(Number(value))} kcal`, name]}
              contentStyle={tooltipStyle}
            />
            <Bar
              dataKey="kcal"
              name="Logged"
              fill={LIME}
              stroke={DOT_EDGE}
              strokeWidth={1}
              radius={[4, 4, 0, 0]}
            />
            <Line
              dataKey="target"
              name="Target"
              stroke={PINK}
              strokeWidth={3}
              dot={false}
              type="stepAfter"
              connectNulls
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-3 text-sm text-muted">
        Days with nothing logged are left out of the chart and the average.
      </p>
    </Card>
  );
}

function WeighIns({
  weights,
  onChanged,
}: {
  weights: Weight[];
  onChanged: () => void;
}) {
  const today = localToday();
  const [date, setDate] = useState(today);
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Ids being deleted right now: a second click on the same row would send a second DELETE (and 404).
  const [deleting, setDeleting] = useState<ReadonlySet<number>>(new Set());

  async function submit(e: FormEvent) {
    e.preventDefault();
    const w = Number(value);
    if (!(w >= 30 && w <= 300)) {
      setError("Enter a weight in kilograms (30 to 300).");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.saveWeight(date, w);
      setValue("");
      onChanged();
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: number) {
    if (deleting.has(id)) return;
    setError(null);
    setDeleting((s) => new Set(s).add(id));
    try {
      await api.deleteWeight(id);
      onChanged();
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setDeleting((s) => {
        const next = new Set(s);
        next.delete(id);
        return next;
      });
    }
  }

  const newestFirst = [...weights].reverse();
  return (
    <Card title="Weigh-ins" tone="pink">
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
        <p className="text-sm">
          Saving again for the same day replaces that day’s weigh-in.
        </p>
        <InlineError message={error} />
      </form>
      {newestFirst.length === 0 ? (
        <p className="mt-4 text-[15px]">No weigh-ins in this period.</p>
      ) : (
        <ul className="mt-4 max-h-[28rem] divide-y-2 divide-dashed divide-fg/15 overflow-y-auto rounded-xl border border-line bg-surface px-3">
          {newestFirst.map((w) => (
            <li
              key={w.id}
              className="flex items-center justify-between gap-3 py-2"
            >
              <span className="text-[15px] font-semibold">
                {formatShort(w.measured_on)}
              </span>
              <span className="flex items-center gap-2">
                <span className="font-extrabold tabular-nums">
                  {num1(w.weight_kg)} kg
                </span>
                <button
                  type="button"
                  onClick={() => void remove(w.id)}
                  disabled={deleting.has(w.id)}
                  aria-label={`Delete weigh-in on ${formatShort(w.measured_on)}`}
                  className="rounded-lg p-1.5 text-muted hover:bg-tomato-soft hover:text-fg disabled:opacity-40"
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
