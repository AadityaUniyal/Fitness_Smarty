import { LifeStageTrainCard } from '@/components/LifeStageTrain';
import { LightDayCard } from '@/components/LightDay';
import { Check, ChevronDown, Dumbbell, Flame, LineChart, Moon, Play, Repeat2, Settings2 } from 'lucide-react';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Area, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import {
  Badge,
  Button,
  ButtonLink,
  Card,
  cx,
  EmptyState,
  ErrorState,
  Field,
  InlineError,
  Input,
  PageHeader,
  PageSkeleton,
  Segmented,
  Select,
  Spinner,
} from '@/components/ui';
import { ApiError, api, messageOf } from '@/lib/api';
import { formatShort } from '@/lib/dates';
import type {
  CustomDay,
  Equipment,
  ExerciseRating,
  Experience,
  PlannedExercise,
  SplitStyle,
  TrainingGoal,
  TrainingProfile,
  TrainingProgram,
  WorkoutSetIn,
} from '@/lib/types';
import { useAsync } from '@/lib/useAsync';
import { WorkoutHistory } from '@/components/WorkoutHistory';
import { SplitBuilder, resizeDays } from '@/components/SplitBuilder';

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
// Mirrors backend/app/training/program.py SPLIT_STYLES: the days each split comes in.
const SPLITS: { value: SplitStyle; label: string; blurb: string; days: number[] }[] = [
  {
    value: 'auto',
    label: 'Let Smarty pick',
    blurb: 'Full body at 2-3 days, upper/lower at 4, push/pull/legs at 5-6',
    days: [2, 3, 4, 5, 6],
  },
  { value: 'full_body', label: 'Full body', blurb: 'Every muscle, every session', days: [2, 3, 4] },
  { value: 'upper_lower', label: 'Upper / lower', blurb: 'Upper body one day, legs the next', days: [2, 3, 4, 6] },
  { value: 'ppl', label: 'Push / pull / legs', blurb: 'Chest-shoulders-triceps, back-biceps, legs', days: [3, 6] },
  {
    value: 'bro',
    label: 'Body part (bro split)',
    blurb: 'Chest, back, legs, shoulders, arms: a day each',
    days: [4, 5],
  },
  {
    value: 'custom',
    label: 'Build my own',
    blurb: 'Name each day and pick every exercise yourself',
    days: [2, 3, 4, 5, 6],
  },
];
const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const DEFAULT_WEEKDAYS: Record<number, number[]> = {
  2: [0, 3],
  3: [0, 2, 4],
  4: [0, 1, 3, 4],
  5: [0, 1, 2, 3, 4],
  6: [0, 1, 2, 3, 4, 5],
};
/** [2, 3, 4] -> "2, 3 or 4". */
const listDays = (days: number[]) =>
  days.length > 1 ? `${days.slice(0, -1).join(', ')} or ${days[days.length - 1]}` : String(days[0]);
/** Today's weekday with Monday as 0, like the server. */
const todayWeekday = () => (new Date().getDay() + 6) % 7;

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
  // Ask for the week's plan at the same time as the profile instead of after it. The plan view takes this once, on
  // its first load; anything later (a reload, a changed plan) fetches afresh.
  const prefetched = useRef<Promise<TrainingProgram | undefined> | undefined>(undefined);
  if (prefetched.current === undefined) prefetched.current = api.program().catch(() => undefined);
  const takePrefetched = () => {
    const p = prefetched.current;
    prefetched.current = Promise.resolve(undefined);
    return p;
  };
  if (profile.loading && profile.data === undefined) return <PageSkeleton />;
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
            takePrefetched();
            setEditing(false);
            profile.reload();
          }}
          onCancel={profile.data ? () => setEditing(false) : undefined}
        />
      </div>
    );
  }
  return <PlanOrHistory profile={profile.data} onEdit={() => setEditing(true)} takePrefetched={takePrefetched} />;
}

function PlanOrHistory({
  profile,
  onEdit,
  takePrefetched,
}: {
  profile: TrainingProfile;
  onEdit: () => void;
  takePrefetched: () => Promise<TrainingProgram | undefined> | undefined;
}) {
  const [tab, setTab] = useState<'plan' | 'history'>('plan');
  return (
    <div className="space-y-5">
      <PageHeader
        title="Your trainer"
        subtitle={`${GOALS.find((g) => g.value === profile.goal)!.label} · ${
          profile.split && profile.split !== 'auto'
            ? SPLITS.find((x) => x.value === profile.split)!.label
            : 'Smarty picks the split'
        } · ${profile.days_per_week} days a week, about ${profile.session_minutes} min each.`}
        action={
          <Button variant="secondary" size="sm" onClick={onEdit}>
            <Settings2 className="size-4" aria-hidden /> Change plan
          </Button>
        }
      />
      <Segmented
        label="Trainer view"
        value={tab}
        onChange={setTab}
        options={[
          { value: 'plan', label: 'This week' },
          { value: 'history', label: 'History' },
        ]}
      />
      {tab === 'plan' ? <Plan profile={profile} takePrefetched={takePrefetched} /> : <WorkoutHistory />}
    </div>
  );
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
  const [split, setSplit] = useState<SplitStyle>(initial?.split ?? 'auto');
  const [weekdays, setWeekdays] = useState<number[]>(() =>
    initial?.weekdays?.length === (initial?.days_per_week ?? 3)
      ? initial!.weekdays!
      : DEFAULT_WEEKDAYS[initial?.days_per_week ?? 3],
  );

  const [customDays, setCustomDays] = useState<CustomDay[]>(() =>
    resizeDays(initial?.custom_days ?? [], initial?.days_per_week ?? 3),
  );
  const splitFits = (value: SplitStyle, d: number, kit: Equipment) =>
    SPLITS.find((x) => x.value === value)!.days.includes(d) && !(value === 'bro' && kit === 'none');
  function changeDays(d: number) {
    setDays(d);
    setWeekdays(DEFAULT_WEEKDAYS[d]);
    setCustomDays((list) => resizeDays(list, d));
    if (!splitFits(split, d, equipment)) setSplit('auto');
  }
  function changeEquipment(kit: Equipment) {
    setEquipment(kit);
    if (!splitFits(split, days, kit)) setSplit('auto');
  }
  function toggleWeekday(w: number) {
    setWeekdays((list) => (list.includes(w) ? list.filter((x) => x !== w) : [...list, w].sort((a, b) => a - b)));
  }
  const [syncDiet, setSyncDiet] = useState(!initial);
  const [dayCarbs, setDayCarbs] = useState(initial?.day_carbs ?? true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (weekdays.length !== days) {
      setError(`Pick ${days} training days, or change “Days a week”.`);
      return;
    }
    if (split === 'custom' && customDays.some((d) => d.exercises.length === 0)) {
      setError('Give every day of your split at least one exercise.');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await api.saveTrainingProfile({
        goal,
        experience,
        days_per_week: days,
        session_minutes: minutes,
        equipment,
        split,
        weekdays,
        custom_days: split === 'custom' ? customDays.map((d) => ({ ...d, name: d.name.trim() })) : null,
        avoid: initial?.avoid ?? [],
        day_carbs: dayCarbs,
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
              <span className={cx('text-sm', goal === g.value ? 'text-night/75' : 'text-muted')}>{g.blurb}</span>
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
            <Select id="kit" value={equipment} onChange={(e) => changeEquipment(e.target.value as Equipment)}>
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
              onChange={(v) => changeDays(Number(v))}
              options={[2, 3, 4, 5, 6].map((d) => ({
                value: String(d),
                label: d,
              }))}
            />
          </div>
          <Field
            label="Minutes per session"
            htmlFor="mins"
            hint={
              split === 'custom'
                ? "Your own days aren't trimmed; Smarty says if one runs long."
                : 'Exercises are trimmed to fit, warm-up included.'
            }
          >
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
        <div className="mt-5 space-y-1.5">
          <p className="text-sm font-bold" id="weekdays-label">
            Which days? <span className="font-semibold text-muted">Pick {days}.</span>
          </p>
          <div role="group" aria-labelledby="weekdays-label" className="flex flex-wrap gap-2">
            {WEEKDAYS.map((label, w) => {
              const on = weekdays.includes(w);
              return (
                <button
                  key={label}
                  type="button"
                  aria-pressed={on}
                  onClick={() => toggleWeekday(w)}
                  className={cx(
                    'w-14 rounded-xl border border-line py-2 text-sm font-extrabold transition-transform',
                    on ? 'bg-lime text-night shadow-lift' : 'bg-surface text-muted hover:-translate-y-0.5',
                  )}
                >
                  {label}
                </button>
              );
            })}
          </div>
          {weekdays.length !== days && (
            <p className="text-sm font-semibold text-sun">
              {weekdays.length} picked; your plan has {days} sessions.
            </p>
          )}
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
        <label className="mt-3 flex items-start gap-3 text-[15px]">
          <input
            type="checkbox"
            className="mt-1 size-5 accent-ink"
            checked={dayCarbs}
            onChange={(e) => setDayCarbs(e.target.checked)}
          />
          <span>
            <strong>More carbs on training days.</strong> Up to 10% more calories, all from carbs, on the days you
            train, and a little less on rest days. Your week’s total stays the same.
          </span>
        </label>
      </Card>
      <Card title="How do you like to split it?">
        <div role="radiogroup" aria-label="Training split" className="grid gap-3 sm:grid-cols-2">
          {SPLITS.map((x) => {
            const fits = splitFits(x.value, days, equipment);
            return (
              <button
                key={x.value}
                type="button"
                role="radio"
                aria-checked={split === x.value}
                disabled={!fits}
                onClick={() => setSplit(x.value)}
                className={cx(
                  'rounded-xl border border-line p-3 text-left transition-transform disabled:cursor-not-allowed disabled:opacity-45',
                  split === x.value ? 'bg-lime shadow-lift text-night' : 'bg-surface enabled:hover:-translate-y-0.5',
                )}
              >
                <span className="block font-extrabold">{x.label}</span>
                <span className={cx('text-sm', split === x.value ? 'text-night/75' : 'text-muted')}>
                  {fits
                    ? x.blurb
                    : x.value === 'bro' && equipment === 'none'
                      ? 'Needs dumbbells or a gym'
                      : `Works with ${listDays(x.days)} days a week`}
                </span>
              </button>
            );
          })}
        </div>
      </Card>
      {split === 'custom' && (
        <Card title="Your split, day by day">
          <SplitBuilder value={customDays} equipment={equipment} onChange={setCustomDays} />
        </Card>
      )}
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

function Plan({
  profile,
  takePrefetched,
}: {
  profile: TrainingProfile;
  takePrefetched: () => Promise<TrainingProgram | undefined> | undefined;
}) {
  const program = useAsync(async () => (await takePrefetched()) ?? api.program());
  const [day, setDay] = useState<number | null>(null);
  const [chartFor, setChartFor] = useState<PlannedExercise | null>(null);
  if (!program.data)
    return program.error ? <ErrorState message={program.error} onRetry={program.reload} /> : <Spinner />;
  const p = program.data;
  const today = todayWeekday();
  const byWeekday = new Map(p.sessions.map((s, i) => [s.weekday ?? i, s]));
  // On a rest day, the next planned session this week (or next week).
  const upcoming = p.today_day ? null : [1, 2, 3, 4, 5, 6, 7].map((n) => byWeekday.get((today + n) % 7)).find(Boolean);
  const shown = day ?? p.today_day ?? upcoming?.day ?? p.next_day;
  const session = p.sessions.find((s) => s.day === shown) ?? p.sessions[0];

  return (
    <div className="space-y-5">
      <DietCard program={p} profile={profile} onChanged={program.reload} />

      {p.kcal_today ? (
        <p
          role="status"
          className="animate-pop-in flex items-start gap-3 rounded-2xl border border-line bg-lime px-4 py-3 text-night"
        >
          <Flame className="mt-0.5 size-5 shrink-0" aria-hidden />
          <span className="text-[15px]">
            <strong>About {p.kcal_today} kcal burned lifting today.</strong> Your calorie target already counts your
            usual training, so it stays the same: eat to the target, not back the burn.
          </span>
        </p>
      ) : null}

      <LifeStageTrainCard program={p} />
      <LightDayCard program={p} onChanged={program.reload} />

      <nav aria-label="This week" className="grid grid-cols-7 gap-1.5 sm:gap-2">
        {WEEKDAYS.map((label, w) => {
          const s = byWeekday.get(w);
          const selected = s?.day === session.day;
          const doneToday = w === today && Boolean(p.kcal_today);
          return (
            <button
              key={label}
              type="button"
              disabled={!s}
              aria-pressed={selected}
              aria-label={`${label}${w === today ? ' (today)' : ''}: ${s ? s.name : 'rest'}`}
              onClick={() => s && setDay(s.day)}
              className={cx(
                'relative flex min-h-[4.5rem] flex-col items-center justify-center gap-1 rounded-2xl border px-1 py-2 text-center transition-all',
                selected
                  ? 'border-lime bg-lime text-night shadow-lift'
                  : s
                    ? 'border-line bg-surface hover:-translate-y-0.5 hover:border-lime/60'
                    : 'border-line/50 bg-transparent text-muted',
                w === today && !selected && 'ring-2 ring-lime/60',
              )}
            >
              <span className="text-[11px] font-extrabold uppercase tracking-wider">{label}</span>
              {s ? (
                <span className="line-clamp-2 text-[11px] font-bold leading-tight sm:text-xs">{s.name}</span>
              ) : (
                <Moon className="size-4 opacity-60" aria-hidden />
              )}
              {doneToday && <Check className="absolute right-1 top-1 size-3.5" aria-hidden />}
            </button>
          );
        })}
      </nav>
      <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
        <p className="font-semibold text-muted">
          {p.today_day
            ? session.day === p.today_day
              ? 'Today’s session.'
              : `Looking ahead: ${WEEKDAYS[session.weekday ?? 0]}.`
            : upcoming
              ? `Rest day today. Next up: ${upcoming.name} on ${WEEKDAYS[upcoming.weekday ?? 0]}, shown below.`
              : 'Rest day today.'}
        </p>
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
        action={
          <span className="flex flex-wrap justify-end gap-1.5">
            <Badge tone="sun">about {session.minutes} min</Badge>
            {session.kcal ? <Badge tone="pink">about {session.kcal} kcal</Badge> : null}
          </span>
        }
      >
        <ButtonLink to={`/train/live?day=${session.day}`} size="lg" className="mb-5 w-full">
          <Play className="size-5" aria-hidden /> Start live workout
        </ButtonLink>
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

export function ExerciseCard({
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
  const [open, setOpen] = useState(false);
  const done = Boolean(x.logged_today);
  const detailsId = `exercise-${x.slot}-${x.key}`;
  const burned =
    done && x.kcal_per_set ? Math.round(x.logged_today!.sets.filter((r) => r.reps > 0).length * x.kcal_per_set) : 0;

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
      else if (value === 'disliked' || value === 'skipped')
        setFeedbackNote(
          'Noted. Exercises you turn down move down the list for this slot from tomorrow. To change it now, swap it.',
        );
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
            {burned > 0 && (
              <span className="animate-pop-in inline-flex items-center gap-1 rounded-full bg-pink px-2 py-0.5 text-xs font-extrabold text-night">
                <Flame className="size-3.5" aria-hidden /> ~{burned} kcal
              </span>
            )}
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
      {x.from_ratings && (
        <p className="mt-2 text-sm text-muted">
          Picked from your ratings and what you have logged, instead of the usual first choice.
        </p>
      )}
      {x.last && !done && (
        <p className="mt-2 text-sm text-muted">
          Last time ({formatShort(x.last.date)}):{' '}
          {x.last.sets.map((s) => (s.weight_kg ? `${s.weight_kg}×${s.reps}` : `${s.reps}`)).join(', ')}
        </p>
      )}
      <button
        type="button"
        aria-expanded={open}
        aria-controls={detailsId}
        onClick={() => setOpen((o) => !o)}
        className="mt-2 inline-flex items-center gap-1 text-sm font-bold text-lime hover:underline"
      >
        {open ? 'Hide' : done ? 'Edit sets' : 'Log sets here'}
        <ChevronDown className={cx('size-4 transition-transform', open && 'rotate-180')} aria-hidden />
      </button>
      <InlineError message={error} />
      {open && (
        <div id={detailsId}>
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
                  rating === val
                    ? val === 'pain'
                      ? 'bg-pink text-night'
                      : 'bg-lime text-night'
                    : 'bg-surface hover:bg-raised',
                )}
              >
                {label}
              </button>
            ))}
          </div>
          {feedbackNote && (
            <p className="mt-2 rounded-lg border border-line bg-pink/30 px-3 py-1.5 text-xs font-bold">
              {feedbackNote}
            </p>
          )}
        </div>
      )}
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
                <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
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
