import { Check, Dumbbell, LineChart, Repeat2, Settings2 } from 'lucide-react';
import { useEffect, useState, type FormEvent } from 'react';
import { Area, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  Field,
  InlineError,
  Input,
  PageHeader,
  Segmented,
  Select,
  Spinner,
  cx,
} from '@/components/ui';
import { ApiError, api, messageOf } from '@/lib/api';
import { formatShort } from '@/lib/dates';
import type {
  Equipment,
  ExerciseRating,
  Experience,
  PlannedExercise,
  TrainingGoal,
  TrainingProfile,
  TrainingProgram,
  WorkoutSetIn,
} from '@/lib/types';
import { useAsync } from '@/lib/useAsync';

const GOALS: { value: TrainingGoal; label: string; blurb: string }[] = [
  {
    value: 'muscle',
    label: 'Build muscle',
    blurb: '8-12 reps, about 90 s rest',
  },
  {
    value: 'strength',
    label: 'Get stronger',
    blurb: '4-6 heavy reps, about 3 min rest',
  },
  {
    value: 'fat_loss',
    label: 'Lose fat',
    blurb: '10-15 reps, short rests; diet does most of the work',
  },
  {
    value: 'fitness',
    label: 'General fitness',
    blurb: '8-12 reps, comfortable effort',
  },
];
const EXPERIENCE: { value: Experience; label: string }[] = [
  { value: 'beginner', label: 'New (under 6 months)' },
  { value: 'intermediate', label: 'Some (6 months to 2 years)' },
  { value: 'advanced', label: 'Lots (2+ years)' },
];
const EQUIPMENT: { value: Equipment; label: string }[] = [
  { value: 'none', label: 'No equipment' },
  { value: 'dumbbells', label: 'Dumbbells at home' },
  { value: 'gym', label: 'A gym' },
];
const DIET_WORDS = {
  lose: 'losing weight',
  maintain: 'keeping weight',
  gain: 'gaining weight',
};

// Chart colours for the dark theme (match index.css).
const INK = '#f3f3ef';
const BLUE = '#5b84ff';
const BLUE_SOFT = '#1d2a55';
const tooltipStyle = {
  borderRadius: 14,
  border: '1px solid rgb(255 255 255 / 0.1)',
  background: '#1c1c1f',
  color: INK,
  boxShadow: '0 18px 40px -20px rgb(0 0 0 / 0.9)',
  fontSize: 14,
};
const axisTick = { fontSize: 13, fill: '#a3a3aa', fontWeight: 600 };

export function TrainPage() {
  const [editing, setEditing] = useState(false);
  const profile = useAsync(() => api.trainingProfile().catch(notFoundAsNull));
  if (profile.loading && profile.data === undefined) return <Spinner />;
  if (profile.error) return <ErrorState message={profile.error} onRetry={profile.reload} />;

  if (!profile.data || editing) {
    return (
      <div className="space-y-5">
        <PageHeader
          title={profile.data ? 'Change your plan' : 'Your trainer'}
          subtitle="A few questions and Smarty builds a week of workouts that fits your goal, your kit and your time."
        />
        <SetupForm
          initial={profile.data ?? undefined}
          onDone={() => {
            setEditing(false);
            profile.reload();
          }}
          onCancel={profile.data ? () => setEditing(false) : undefined}
        />
      </div>
    );
  }
  return <Plan profile={profile.data} onEdit={() => setEditing(true)} />;
}

function notFoundAsNull(e: unknown): null {
  if (e instanceof ApiError && e.status === 404) return null;
  throw e;
}

function SetupForm({
  initial,
  onDone,
  onCancel,
}: {
  initial?: TrainingProfile;
  onDone: () => void;
  onCancel?: () => void;
}) {
  const [goal, setGoal] = useState<TrainingGoal>(initial?.goal ?? 'muscle');
  const [experience, setExperience] = useState<Experience>(initial?.experience ?? 'beginner');
  const [days, setDays] = useState(initial?.days_per_week ?? 3);
  const [minutes, setMinutes] = useState(initial?.session_minutes ?? 60);
  const [equipment, setEquipment] = useState<Equipment>(initial?.equipment ?? 'gym');
  const [syncDiet, setSyncDiet] = useState(!initial);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await api.saveTrainingProfile({
        goal,
        experience,
        days_per_week: days,
        session_minutes: minutes,
        equipment,
        avoid: initial?.avoid ?? [],
        sync_diet: syncDiet,
      });
      onDone();
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-5">
      <Card title="What's your aim?">
        <div role="radiogroup" aria-label="Training goal" className="grid gap-3 sm:grid-cols-2">
          {GOALS.map((g) => (
            <button
              key={g.value}
              type="button"
              role="radio"
              aria-checked={goal === g.value}
              onClick={() => setGoal(g.value)}
              className={cx(
                'rounded-xl border border-line p-3 text-left transition-transform',
                goal === g.value ? 'bg-lime shadow-lift text-night' : 'bg-surface hover:-translate-y-0.5',
              )}
            >
              <span className="block font-extrabold">{g.label}</span>
              <span className="text-sm text-muted">{g.blurb}</span>
            </button>
          ))}
        </div>
      </Card>
      <Card title="Your week">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Lifting experience" htmlFor="exp">
            <Select id="exp" value={experience} onChange={(e) => setExperience(e.target.value as Experience)}>
              {EXPERIENCE.map((x) => (
                <option key={x.value} value={x.value}>
                  {x.label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Equipment" htmlFor="kit">
            <Select id="kit" value={equipment} onChange={(e) => setEquipment(e.target.value as Equipment)}>
              {EQUIPMENT.map((x) => (
                <option key={x.value} value={x.value}>
                  {x.label}
                </option>
              ))}
            </Select>
          </Field>
          <div className="space-y-1.5">
            <p className="text-sm font-bold">Days a week</p>
            <Segmented
              label="Days a week"
              size="sm"
              value={String(days)}
              onChange={(v) => setDays(Number(v))}
              options={[2, 3, 4, 5, 6].map((d) => ({
                value: String(d),
                label: d,
              }))}
            />
          </div>
          <Field label="Minutes per session" htmlFor="mins" hint="Exercises are trimmed to fit, warm-up included.">
            <Input
              id="mins"
              type="number"
              min={20}
              max={120}
              step={5}
              value={minutes}
              onChange={(e) => setMinutes(Number(e.target.value))}
            />
          </Field>
        </div>
        <label className="mt-4 flex items-start gap-3 text-[15px]">
          <input
            type="checkbox"
            className="mt-1 size-5 accent-ink"
            checked={syncDiet}
            onChange={(e) => setSyncDiet(e.target.checked)}
          />
          <span>
            <strong>Match my eating goal to this.</strong> Sets your calorie target to suit the aim (a slow gain for
            muscle, about 0.5 kg a week loss for fat loss, maintenance otherwise). Skipped during pregnancy or
            breastfeeding.
          </span>
        </label>
      </Card>
      <InlineError message={error} />
      <div className="flex gap-3">
        <Button type="submit" loading={saving}>
          {initial ? 'Save plan' : 'Build my plan'}
        </Button>
        {onCancel && (
          <Button variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
    </form>
  );
}

function Plan({ profile, onEdit }: { profile: TrainingProfile; onEdit: () => void }) {
  const program = useAsync(api.program);
  const [day, setDay] = useState<number | null>(null);
  const [chartFor, setChartFor] = useState<PlannedExercise | null>(null);
  if (!program.data)
    return program.error ? <ErrorState message={program.error} onRetry={program.reload} /> : <Spinner />;
  const p = program.data;
  const shown = day ?? p.next_day;
  const session = p.sessions.find((s) => s.day === shown) ?? p.sessions[0];
  const goal = GOALS.find((g) => g.value === profile.goal)!;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Your trainer"
        subtitle={`${goal.label}, ${profile.days_per_week} days a week, about ${profile.session_minutes} min each.`}
        action={
          <Button variant="secondary" size="sm" onClick={onEdit}>
            <Settings2 className="size-4" aria-hidden /> Change plan
          </Button>
        }
      />
      <DietCard program={p} profile={profile} onChanged={program.reload} />

      <div className="flex flex-wrap items-center justify-between gap-2">
        <Segmented
          label="Session"
          value={String(shown)}
          onChange={(v) => setDay(Number(v))}
          options={p.sessions.map((s) => ({
            value: String(s.day),
            label: s.day === p.next_day ? `Day ${s.day} · next` : `Day ${s.day}`,
          }))}
        />
        {p.weekly_cardio_minutes !== undefined && (
          <Badge tone="sun">{p.weekly_cardio_minutes} min cardio this week</Badge>
        )}
      </div>

      <Card
        title={
          <span className="flex items-center gap-2">
            <Dumbbell className="size-5" aria-hidden /> {session.name}
          </span>
        }
        action={<Badge tone="sun">about {session.minutes} min</Badge>}
      >
        <div className="space-y-4">
          {session.exercises.map((x) => (
            <ExerciseCard
              key={`${session.day}-${x.slot}-${x.key}`}
              exercise={x}
              onSaved={program.reload}
              onChart={() => setChartFor(x)}
            />
          ))}
        </div>
      </Card>

      {chartFor && <StrengthChart exercise={chartFor} onClose={() => setChartFor(null)} />}

      <div className="grid gap-5 md:grid-cols-2">
        <Card title="Weekly hard sets per muscle">
          <ul className="space-y-1.5">
            {Object.entries(p.weekly_sets).map(([muscle, sets]) => (
              <li key={muscle} className="flex items-center gap-3 text-[15px]">
                <span className="w-28 capitalize">{muscle.replace('_', ' ')}</span>
                <span className="h-3 flex-1 overflow-hidden rounded-full border border-line bg-surface">
                  <span
                    className={cx('block h-full', sets >= 6 ? 'bg-lime text-night' : 'bg-sun text-night')}
                    style={{ width: `${Math.min(100, (sets / 20) * 100)}%` }}
                  />
                </span>
                <span className="w-10 text-right font-bold tabular-nums">{sets}</span>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-sm text-muted">
            Secondary muscles count as half a set. Studies find more weekly sets build more muscle, with the best
            evidence up to about 10 per muscle.
          </p>
        </Card>
        <Card title="How this plan was made">
          <ul className="list-disc space-y-2 pl-5 text-[15px]">
            {p.notes.map((n) => (
              <li key={n}>{n}</li>
            ))}
            <li>
              Next loads come from how many reps you had left (RIR). In our simulation test a statistical model did
              better in 4 of 5 scenarios but worse when people misjudge how many reps they have left, so the simpler
              rule is used. The model draws the strength chart.
            </li>
          </ul>
        </Card>
      </div>
      <DeletePlan onDeleted={() => window.location.reload()} />
    </div>
  );
}

function DietCard({
  program,
  profile,
  onChanged,
}: {
  program: TrainingProgram;
  profile: TrainingProfile;
  onChanged: () => void;
}) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const d = program.diet;
  async function sync() {
    setSaving(true);
    setError(null);
    try {
      const { swaps: _swaps, ...rest } = profile;
      await api.saveTrainingProfile({ ...rest, sync_diet: true });
      onChanged();
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setSaving(false);
    }
  }
  return (
    <Card tone={d.matches || d.paused ? 'lime' : 'sun'}>
      <p className="text-[15px]">
        <strong>Food and training, together. </strong>
        {d.message}
      </p>
      {!d.matches && !d.paused && (
        <Button className="mt-3" size="sm" variant="secondary" loading={saving} onClick={sync}>
          Switch my eating goal to {DIET_WORDS[d.suggested]}
        </Button>
      )}
      <InlineError message={error} />
    </Card>
  );
}

function initialRows(x: PlannedExercise): WorkoutSetIn[] {
  if (x.logged_today) return x.logged_today.sets;
  return Array.from({ length: x.sets }, () => ({
    weight_kg: x.loaded ? x.prescription.weight_kg : null,
    reps: x.prescription.reps,
    rir: x.prescription.rir,
  }));
}

function ExerciseCard({
  exercise: x,
  onSaved,
  onChart,
}: {
  exercise: PlannedExercise;
  onSaved: () => void;
  onChart: () => void;
}) {
  const [rows, setRows] = useState<WorkoutSetIn[]>(() => initialRows(x));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [swapping, setSwapping] = useState(false);
  const [rating, setRating] = useState<ExerciseRating | null>(null);
  const [feedbackNote, setFeedbackNote] = useState<string | null>(null);
  const done = Boolean(x.logged_today);

  const update = (i: number, change: Partial<WorkoutSetIn>) =>
    setRows((r) => r.map((row, j) => (j === i ? { ...row, ...change } : row)));

  async function save() {
    if (x.loaded && rows.some((r) => !r.weight_kg)) {
      setError('Enter the weight for each set.');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await api.saveSets(x.key, rows);
      onSaved();
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setSaving(false);
    }
  }

  async function swap(key: string) {
    setSwapping(true);
    try {
      await api.swapExercise(x.slot, key);
      onSaved();
    } catch (e) {
      setError(messageOf(e));
      setSwapping(false);
    }
  }

  async function rate(value: ExerciseRating) {
    setError(null);
    setFeedbackNote(null);
    try {
      const res = await api.sendExerciseFeedback(x.key, x.slot, value);
      setRating(value);
      if (res.message) setFeedbackNote(res.message);
      if (res.avoided) onSaved();
    } catch (e) {
      setError(messageOf(e));
    }
  }

  return (
    <article className={cx('rounded-xl border border-line p-3 sm:p-4', done ? 'bg-lime-soft' : 'bg-raised')}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="flex items-center gap-2 text-lg font-extrabold">
            {done && <Check className="size-5" aria-label="Logged today" />}
            {x.name}
          </h3>
          <p className="text-sm text-muted">
            {x.sets} sets of {x.reps_low}-{x.reps_high} reps, stop with {x.rir} in reserve, rest{' '}
            {Math.round(x.rest_s / 60) >= 2 ? `${Math.round(x.rest_s / 60)} min` : `${x.rest_s} s`}.{' '}
            <span className="capitalize">{x.primary.replace('_', ' ')}</span>.
          </p>
        </div>
        <div className="flex gap-2">
          {x.loaded && x.e1rm && (
            <Button size="sm" variant="ghost" onClick={onChart} aria-label={`Strength chart for ${x.name}`}>
              <LineChart className="size-4" aria-hidden /> ~{x.e1rm.e1rm} kg 1RM
            </Button>
          )}
        </div>
      </div>

      <p className="mt-2 rounded-lg border border-line bg-surface px-3 py-2 text-[15px]">
        <strong>
          Today:{' '}
          {x.prescription.weight_kg
            ? `${x.prescription.weight_kg} kg × ${x.prescription.reps}`
            : `${x.prescription.reps} reps`}
          .{' '}
        </strong>
        {x.prescription.reason}
      </p>
      {x.forecast && (
        <p className="mt-2 text-sm text-muted">
          <span className="font-semibold text-blue">Forecast today:</span> about {x.forecast.e1rm} kg 1RM, 8 in 10
          sessions land between {x.forecast.low} and {x.forecast.high} kg. From your past sessions on every lift.
        </p>
      )}
      <p className="mt-2 text-sm text-muted">Form: {x.cue}</p>

      <table className="mt-3 text-[15px]">
        <thead>
          <tr className="text-left text-sm text-muted">
            <th className="w-8 pr-2 font-bold">Set</th>
            {x.loaded && <th className="font-bold">kg</th>}
            <th className="font-bold">Reps</th>
            <th className="font-bold">
              <abbr title="Reps in reserve: how many more you could have done">Left</abbr>
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              <td className="py-1 font-bold">{i + 1}</td>
              {x.loaded && (
                <td className="py-1 pr-2">
                  <Input
                    aria-label={`Set ${i + 1} weight in kg`}
                    type="number"
                    inputMode="decimal"
                    min={0}
                    step={0.5}
                    className="w-20 px-2"
                    value={r.weight_kg ?? ''}
                    onChange={(e) =>
                      update(i, {
                        weight_kg: e.target.value ? Number(e.target.value) : null,
                      })
                    }
                  />
                </td>
              )}
              <td className="py-1 pr-2">
                <Input
                  aria-label={`Set ${i + 1} reps`}
                  type="number"
                  inputMode="numeric"
                  min={0}
                  max={100}
                  className="w-16 px-2"
                  value={r.reps}
                  onChange={(e) => update(i, { reps: Number(e.target.value) })}
                />
              </td>
              <td className="py-1">
                <Select
                  aria-label={`Set ${i + 1} reps left`}
                  className="w-[4.75rem] pl-2"
                  value={r.rir}
                  onChange={(e) => update(i, { rir: Number(e.target.value) })}
                >
                  {[0, 1, 2, 3, 4, 5].map((n) => (
                    <option key={n} value={n}>
                      {n === 5 ? '5+' : n}
                    </option>
                  ))}
                </Select>
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button size="sm" variant={done ? 'secondary' : 'lime'} loading={saving} onClick={save}>
          {done ? 'Update today' : 'Log sets'}
        </Button>
        <Button
          size="sm"
          variant="ghost"
          onClick={() => setRows((r) => [...r, { ...(r[r.length - 1] ?? initialRows(x)[0]) }])}
          disabled={rows.length >= 12}
        >
          Add set
        </Button>
        {rows.length > 1 && (
          <Button size="sm" variant="ghost" onClick={() => setRows((r) => r.slice(0, -1))}>
            Remove set
          </Button>
        )}
        {x.alternatives.length > 0 && (
          <label className="ml-auto flex items-center gap-2 text-sm font-bold">
            <Repeat2 className="size-4" aria-hidden />
            <span className="sr-only">Swap {x.name} for</span>
            <Select
              aria-label={`Swap ${x.name} for another exercise`}
              className="w-48"
              value=""
              disabled={swapping}
              onChange={(e) => e.target.value && swap(e.target.value)}
            >
              <option value="">Swap exercise…</option>
              {x.alternatives.map((a) => (
                <option key={a.key} value={a.key}>
                  {a.name}
                </option>
              ))}
            </Select>
          </label>
        )}
      </div>
      {x.last && !done && (
        <p className="mt-2 text-sm text-muted">
          Last time ({formatShort(x.last.date)}):{' '}
          {x.last.sets.map((s) => (s.weight_kg ? `${s.weight_kg}×${s.reps}` : `${s.reps}`)).join(', ')}
        </p>
      )}
      <InlineError message={error} />
      <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-line/15 pt-2.5 text-xs">
        <span className="mr-1 font-bold text-muted">How was it?</span>
        {(
          [
            ['good', 'Good'],
            ['disliked', "Didn't like"],
            ['skipped', 'Skipped'],
            ['pain', 'Pain'],
          ] as [ExerciseRating, string][]
        ).map(([val, label]) => (
          <button
            key={val}
            type="button"
            onClick={() => rate(val)}
            aria-pressed={rating === val}
            className={cx(
              'rounded-lg border border-line px-2.5 py-1 font-bold transition-colors',
              rating === val ? (val === 'pain' ? 'bg-pink text-night' : 'bg-lime text-night') : 'bg-surface hover:bg-raised',
            )}
          >
            {label}
          </button>
        ))}
      </div>
      {feedbackNote && <p className="mt-2 rounded-lg border border-line bg-pink/30 px-3 py-1.5 text-xs font-bold">{feedbackNote}</p>}
    </article>
  );
}

function StrengthChart({ exercise, onClose }: { exercise: PlannedExercise; onClose: () => void }) {
  const history = useAsync(() => api.exerciseHistory(exercise.key), [exercise.key]);
  useEffect(() => {
    document.getElementById('strength-chart')?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }, [history.data]);
  const data = (history.data?.trend ?? []).map((t) => ({
    ...t,
    band: [t.low, t.high] as [number, number],
  }));
  const lows = data.map((d) => d.low);
  const highs = data.map((d) => d.high);
  const yDomain: [number, number] = data.length
    ? [Math.floor(Math.min(...lows) / 10) * 10, Math.ceil(Math.max(...highs) / 10) * 10]
    : [0, 100];
  return (
    <div id="strength-chart">
      <Card
        title={`${exercise.name}: estimated one-rep max`}
        action={
          <Button size="sm" variant="ghost" onClick={onClose}>
            Close
          </Button>
        }
      >
        {history.error ? (
          <ErrorState message={history.error} onRetry={history.reload} />
        ) : !history.data ? (
          <Spinner />
        ) : data.length < 2 ? (
          <EmptyState title="Log a couple more sessions" body="The trend appears after your second session." />
        ) : (
          <>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -8 }}>
                  <CartesianGrid stroke="#ffffff14" vertical={false} />
                  <XAxis dataKey="date" tickFormatter={formatShort} tick={axisTick} />
                  <YAxis tick={axisTick} domain={yDomain} allowDecimals={false} unit=" kg" width={72} />
                  <Tooltip
                    contentStyle={tooltipStyle}
                    labelFormatter={(d) => formatShort(String(d))}
                    formatter={(v, name) =>
                      name === 'band' && Array.isArray(v)
                        ? [`${v[0]}-${v[1]} kg`, '80% range']
                        : [`${v} kg`, 'Estimate']
                    }
                  />
                  <Area dataKey="band" stroke="none" fill={BLUE_SOFT} isAnimationActive={false} />
                  <Line
                    dataKey="e1rm"
                    stroke={BLUE}
                    strokeWidth={3}
                    dot={{ r: 4, fill: BLUE }}
                    isAnimationActive={false}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
            <p className="mt-2 text-sm text-muted">
              From each session's top set (Epley formula), smoothed by a Kalman filter that separates real strength
              changes from day-to-day noise. The shaded band is its 80% range.
            </p>
          </>
        )}
      </Card>
    </div>
  );
}

function DeletePlan({ onDeleted }: { onDeleted: () => void }) {
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!asking)
    return (
      <button type="button" className="text-sm font-bold text-muted underline" onClick={() => setAsking(true)}>
        Delete my training plan and logged sets
      </button>
    );
  return (
    <div className="flex flex-wrap items-center gap-3 text-sm">
      <span className="font-bold">This deletes your plan and every set you logged. Can't be undone.</span>
      <Button
        size="sm"
        variant="danger"
        onClick={() => api.deleteTraining().then(onDeleted, (e) => setError(messageOf(e)))}
      >
        Delete
      </Button>
      <Button size="sm" variant="ghost" onClick={() => setAsking(false)}>
        Cancel
      </Button>
      <InlineError message={error} />
    </div>
  );
}
