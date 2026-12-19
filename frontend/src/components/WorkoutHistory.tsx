import { CalendarDays, Flame, Trophy } from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Button, Card, EmptyState, ErrorState, Spinner, cx } from '@/components/ui';
import { api } from '@/lib/api';
import { addDays, formatShort, localToday, relativeDay } from '@/lib/dates';
import type { WorkoutLog, WorkoutLogDay } from '@/lib/types';
import { useAsync } from '@/lib/useAsync';

const WEEKS = 12;
const DAY_LETTERS = ['M', 'T', 'W', 'T', 'F', 'S', 'S'];
const MUSCLES = ['chest', 'back', 'shoulders', 'quads', 'hamstrings', 'glutes', 'biceps', 'triceps', 'calves', 'core'];
const tooltipStyle = {
  borderRadius: 14,
  border: '1px solid rgb(255 255 255 / 0.1)',
  background: '#1c1c1f',
  color: '#f3f3ef',
  fontSize: 14,
};

/** What you've done: a 12-week calendar, the week streak, sets per week and per muscle, and each session. */
export function WorkoutHistory() {
  const log = useAsync(() => api.trainingLog(WEEKS));
  if (log.error && !log.data) return <ErrorState message={log.error} onRetry={log.reload} />;
  if (!log.data) return <Spinner />;
  if (log.data.total_sessions === 0)
    return (
      <EmptyState
        title="No workouts logged yet"
        body="Log the sets of your first session on the Plan tab and your history starts here."
      />
    );
  return <History log={log.data} />;
}

function History({ log }: { log: WorkoutLog }) {
  const thisWeek = log.weeks[log.weeks.length - 1];
  const best = log.weeks.reduce((m, w) => Math.max(m, w.sessions), 0);
  return (
    <div className="space-y-5">
      <div className="grid gap-3 sm:grid-cols-3">
        <Stat
          icon={<Flame className="size-5" aria-hidden />}
          tone="lime"
          value={log.streak_weeks}
          unit={log.streak_weeks === 1 ? 'week' : 'weeks'}
          label="Streak"
          hint={`Weeks in a row with all ${log.planned_per_week} sessions done`}
        />
        <Stat
          icon={<CalendarDays className="size-5" aria-hidden />}
          tone="blue"
          value={thisWeek.sessions}
          unit={`of ${log.planned_per_week}`}
          label="This week"
          hint={
            thisWeek.sessions >= log.planned_per_week
              ? 'Week done. Rest counts too.'
              : `${log.planned_per_week - thisWeek.sessions} to go this week`
          }
        />
        <Stat
          icon={<Trophy className="size-5" aria-hidden />}
          tone="pink"
          value={log.total_sessions}
          unit={log.total_sessions === 1 ? 'session' : 'sessions'}
          label="All time"
          hint={`Best week in the last ${WEEKS}: ${best} sessions`}
        />
      </div>
      <Calendar log={log} />
      <div className="grid gap-5 md:grid-cols-2">
        <WeeklySets log={log} />
        <MuscleBalance log={log} />
      </div>
      <Sessions days={log.days} />
    </div>
  );
}

function Stat({
  icon,
  tone,
  value,
  unit,
  label,
  hint,
}: {
  icon: ReactNode;
  tone: 'lime' | 'blue' | 'pink';
  value: number;
  unit: string;
  label: string;
  hint: string;
}) {
  const tones = {
    lime: 'bg-lime text-night',
    blue: 'bg-blue-soft text-fg',
    pink: 'bg-pink-soft text-fg',
  };
  return (
    <div className={cx('animate-pop-in rounded-3xl border border-line p-5', tones[tone])}>
      <p className="flex items-center gap-2 text-xs font-extrabold tracking-[0.2em] uppercase opacity-80">
        {icon} {label}
      </p>
      <p className="font-display mt-2 text-5xl leading-none">
        {value} <span className="text-xl">{unit}</span>
      </p>
      <p className={cx('mt-2 text-sm', tone === 'lime' ? 'text-night/75' : 'text-muted')}>{hint}</p>
    </div>
  );
}

/** One square per day for the last 12 weeks, brighter for more sets. */
function Calendar({ log }: { log: WorkoutLog }) {
  const today = localToday();
  const byDate = new Map(log.days.map((d) => [d.date, d]));
  const most = Math.max(1, ...log.days.map((d) => d.sets));
  const level = (sets: number) => (sets === 0 ? 0 : Math.min(4, Math.ceil((sets / most) * 4)));
  const fills = ['bg-white/[0.06]', 'bg-lime/30', 'bg-lime/55', 'bg-lime/80', 'bg-lime'];
  const trained = log.days.length;
  return (
    <Card
      title="Last 12 weeks"
      action={<span className="text-sm font-semibold text-muted">{trained} training days</span>}
    >
      <div
        role="img"
        aria-label={`Training calendar: ${trained} training days in the last ${WEEKS} weeks.`}
        className="flex gap-1.5 overflow-x-auto pb-1"
      >
        <div className="grid shrink-0 grid-rows-7 gap-1.5 pr-1 text-[10px] font-bold text-muted">
          {DAY_LETTERS.map((l, i) => (
            <span key={i} className="flex h-4 items-center sm:h-5">
              {l}
            </span>
          ))}
        </div>
        {log.weeks.map((w, wi) => (
          <div key={w.start} className="grid flex-1 grid-rows-7 gap-1.5" style={{ minWidth: '1rem' }}>
            {DAY_LETTERS.map((_, d) => {
              const date = addDays(w.start, d);
              const entry = byDate.get(date);
              const future = date > today;
              return (
                <span
                  key={d}
                  title={future ? undefined : `${formatShort(date)}: ${entry ? `${entry.sets} sets` : 'rest'}`}
                  className={cx(
                    'h-4 rounded-[5px] transition-transform hover:scale-125 sm:h-5',
                    future ? 'bg-transparent' : fills[level(entry?.sets ?? 0)],
                    date === today && 'ring-2 ring-fg/70',
                  )}
                  style={{ animation: `pop-in 0.4s ${(wi * 7 + d) * 6}ms both cubic-bezier(0.34,1.56,0.64,1)` }}
                />
              );
            })}
          </div>
        ))}
      </div>
      <div className="mt-3 flex items-center justify-end gap-1.5 text-xs text-muted">
        Fewer sets
        {fills.map((f) => (
          <span key={f} className={cx('size-3 rounded-[4px]', f)} />
        ))}
        More
      </div>
    </Card>
  );
}

function WeeklySets({ log }: { log: WorkoutLog }) {
  const data = log.weeks.map((w, i) => ({
    week: formatShort(w.start),
    sets: w.sets,
    sessions: w.sessions,
    current: i === log.weeks.length - 1,
  }));
  return (
    <Card title="Sets per week">
      <div className="h-52" role="img" aria-label="Bar chart of working sets logged each week.">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 8, right: 4, left: 0, bottom: 0 }}>
            <CartesianGrid vertical={false} stroke="rgb(255 255 255 / 0.06)" />
            <XAxis
              dataKey="week"
              tick={{ fontSize: 11, fill: '#a3a3aa' }}
              interval={2}
              tickLine={false}
              axisLine={false}
            />
            <YAxis tick={{ fontSize: 11, fill: '#a3a3aa' }} allowDecimals={false} tickLine={false} axisLine={false} />
            <Tooltip
              cursor={{ fill: 'rgb(255 255 255 / 0.05)' }}
              contentStyle={tooltipStyle}
              itemStyle={{ color: '#f3f3ef', fontWeight: 700 }}
              formatter={(v, _n, item) => [
                `${v} sets, ${item.payload.sessions} sessions`,
                `Week of ${item.payload.week}`,
              ]}
              labelFormatter={() => ''}
            />
            <Bar dataKey="sets" radius={[6, 6, 2, 2]} animationDuration={900}>
              {data.map((d) => (
                <Cell key={d.week} fill={d.current ? '#d4ff3a' : '#5b84ff'} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-2 text-sm text-muted">This week in lime. A set counts when it has reps logged.</p>
    </Card>
  );
}

/** This week's sets per muscle against the average of the four weeks before it. */
function MuscleBalance({ log }: { log: WorkoutLog }) {
  const weeks = log.weeks;
  const current = weeks[weeks.length - 1].muscles;
  const before = weeks.slice(-5, -1);
  const avg = (m: string) => (before.length ? before.reduce((t, w) => t + (w.muscles[m] ?? 0), 0) / before.length : 0);
  const rows = MUSCLES.map((m) => ({ m, now: current[m] ?? 0, usual: avg(m) })).filter((r) => r.now || r.usual);
  const top = Math.max(10, ...rows.map((r) => Math.max(r.now, r.usual)));
  return (
    <Card title="Sets per muscle">
      {rows.length === 0 ? (
        <p className="text-[15px] text-muted">Nothing logged in the last five weeks.</p>
      ) : (
        <ul className="space-y-2">
          {rows.map((r) => (
            <li key={r.m} className="grid grid-cols-[5.5rem_1fr_3rem] items-center gap-3 text-[15px]">
              <span className="capitalize">{r.m}</span>
              <span className="relative h-3 overflow-hidden rounded-full bg-white/[0.06]">
                <span
                  className="absolute inset-y-0 left-0 rounded-full bg-lime transition-[width] duration-700"
                  style={{ width: `${(r.now / top) * 100}%` }}
                />
                {r.usual > 0 && (
                  <span
                    className="absolute inset-y-[-2px] w-0.5 bg-fg/80"
                    style={{ left: `${(r.usual / top) * 100}%` }}
                    title={`Usual: ${r.usual.toFixed(1)} sets`}
                  />
                )}
              </span>
              <span className="text-right font-bold tabular-nums">{Number(r.now.toFixed(1))}</span>
            </li>
          ))}
        </ul>
      )}
      <p className="mt-3 text-sm text-muted">
        Bars are this week; the white tick is your average over the four weeks before. Secondary muscles count half a
        set.
      </p>
    </Card>
  );
}

function Sessions({ days }: { days: WorkoutLogDay[] }) {
  const [shown, setShown] = useState(6);
  return (
    <Card title="Sessions">
      <ol className="space-y-3">
        {days.slice(0, shown).map((d) => (
          <li key={d.date} className="rounded-2xl border border-line bg-surface p-4">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <p className="font-extrabold">{relativeDay(d.date)}</p>
              <p className="flex flex-wrap gap-3 text-sm font-semibold text-muted tabular-nums">
                <span>{d.sets} sets</span>
                {d.volume_kg > 0 && <span>{d.volume_kg.toLocaleString('en-IN')} kg moved</span>}
                {d.kcal ? (
                  <span className="flex items-center gap-1 text-pink">
                    <Flame className="size-3.5" aria-hidden /> ~{d.kcal} kcal
                  </span>
                ) : null}
              </p>
            </div>
            <ul className="mt-2 grid gap-x-6 gap-y-1 text-[15px] sm:grid-cols-2">
              {d.exercises.map((x) => (
                <li key={x.key} className="flex justify-between gap-3">
                  <span className="truncate">{x.name}</span>
                  <span className="shrink-0 font-bold tabular-nums">
                    {x.sets} × {x.best.weight_kg ? `${x.best.weight_kg} kg × ${x.best.reps}` : `${x.best.reps} reps`}
                  </span>
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ol>
      {days.length > shown && (
        <Button variant="ghost" size="sm" className="mt-3" onClick={() => setShown((n) => n + 10)}>
          Show older sessions
        </Button>
      )}
      <p className="mt-3 text-sm text-muted">
        The right column is sets × your best set. Calories are a rough estimate (3.5 METs) and are already part of your
        target.
      </p>
    </Card>
  );
}
