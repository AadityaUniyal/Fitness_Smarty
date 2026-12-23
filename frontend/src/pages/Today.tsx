import { IronFocusCard } from '@/components/IronFocus';
import { ArrowRight, Dumbbell, Flame, Repeat2, Send, Sparkles } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ConfidenceBadge } from '@/components/coach';
import { ActivityCard } from '@/components/ActivityCard';
import { ActivityRings, type RingSpec } from '@/components/ActivityRings';
import { CountUp, Reveal } from '@/components/motion';
import {
  Badge,
  Button,
  ButtonLink,
  Card,
  EmptyState,
  ErrorState,
  InlineError,
  Input,
  PageSkeleton,
  ProgressBar,
} from '@/components/ui';
import { api, messageOf } from '@/lib/api';
import { addDays, defaultMeal, formatLong, formatShort, localToday } from '@/lib/dates';
import { MEAL_LABELS, MEALS, giveOrTake, kcal, kg, num } from '@/lib/format';
import { freshCheckIn, repeatItems, todayStatus } from '@/lib/meals';
import { outbox } from '@/lib/outbox';
import { mealLogged } from '@/lib/plan';
import { usePendingMeals, useReloadOnSync } from '@/lib/sync';
import type { Coach, Day, Meal, MealPlan, TodayView, TrainingProgram } from '@/lib/types';
import { useAsync, useDayRollover } from '@/lib/useAsync';

async function loadToday() {
  const today = await api.today();
  // The check-in banner, "repeat yesterday", and next workout are extras: the page still works if any fails.
  const [yesterday, program, plan] = await Promise.all([
    api.day(addDays(today.date, -1)).catch(() => null),
    api.program().catch(() => null),
    api.mealPlan(today.date).catch(() => null),
  ]);
  return { today, yesterday, program, plan };
}

export function TodayPage() {
  const { data, error, loading, reload } = useAsync(loadToday);
  useReloadOnSync(reload);
  // Left open overnight: move on to the new day instead of logging into yesterday.
  useDayRollover(data?.today.date, localToday, reload);

  if (!data) {
    if (error) return <ErrorState message={error} onRetry={reload} />;
    return <PageSkeleton />;
  }
  const { today, yesterday, program, plan } = data;
  const { line } = todayStatus(today);

  return (
    <div aria-busy={loading} className="space-y-5">
      <header className="pt-2">
        <p className="text-xs font-bold tracking-[0.2em] text-lime uppercase">{formatLong(today.date)}</p>
        <h1 className="font-display mt-2 text-6xl sm:text-7xl">Today's food</h1>
        <p className="mt-3 text-[15px] text-muted">{line}</p>
      </header>

      {error && <InlineError message={`Couldn’t refresh, so this may be out of date. ${error}`} />}
      <QuickLog />
      <IronFocusCard />

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-5">
        <div className="space-y-5 lg:col-span-3">
          <Reveal variant="scale">
            <CaloriesCard data={today} program={program} />
          </Reveal>
          <Reveal delay={80}>
            <MealsCard data={today} yesterday={yesterday} />
          </Reveal>
          <Reveal delay={100}>
            <PlanCard data={today} plan={plan} />
          </Reveal>
        </div>
        <div className="space-y-5 lg:col-span-2">
          <Reveal delay={120}>
            <WeightCard data={today} onSaved={reload} />
          </Reveal>
          <Reveal delay={160}>
            <TargetCard data={today} />
          </Reveal>
          <Reveal delay={200}>
            <ActivityCard />
          </Reveal>
        </div>
      </div>
    </div>
  );
}

/** Today's meal plan at a glance, or the way to make one. */
function PlanCard({ data, plan }: { data: TodayView; plan: MealPlan | null }) {
  const pending = usePendingMeals().filter((p) => p.body.eaten_on === data.date);
  if (!plan) {
    return (
      <Card title="Meal plan" tone="cream">
        <p className="text-[15px]">Not sure what to eat? Smarty can plan today&apos;s meals to fit your target.</p>
        <ButtonLink to="/eat?view=plan" variant="secondary" size="sm" className="mt-3">
          Plan my day
        </ButtonLink>
      </Card>
    );
  }
  const done = MEALS.filter((m) => mealLogged(m, plan.items, data.day.entries, pending)).length;
  return (
    <Card
      title="Today's plan"
      tone="cream"
      action={
        <Link to="/eat?view=plan" className="font-extrabold underline underline-offset-2">
          Open plan →
        </Link>
      }
    >
      <p className="text-[15px]">
        {num(plan.totals.kcal)} kcal and {num(plan.totals.protein)} g protein planned · {done} of {MEALS.length} meals
        logged.
      </p>
    </Card>
  );
}

export function NextActionBanner({ today, program }: { today: TodayView; program: TrainingProgram | null }) {
  const proteinLeft = Math.max(0, Math.round(today.target.protein_g - today.day.totals.protein_g));
  const nextSession = program?.sessions.find((s) => s.day === program.next_day) ?? program?.sessions[0];
  const tile =
    'press group flex items-center gap-3 rounded-2xl border border-line px-4 py-3 shadow-lift hover:border-fg/25';
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <Link to="/log" viewTransition className={`${tile} tone-pink bg-pink-soft`}>
        <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-pink text-night">
          <Flame className="size-5" aria-hidden />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-xs font-bold tracking-[0.14em] text-muted uppercase">Protein</span>
          <span className="block font-extrabold tabular-nums">
            {proteinLeft > 0 ? `${proteinLeft} g left for today’s target` : 'Target hit today'}
          </span>
        </span>
        <ArrowRight className="size-4 shrink-0 transition-transform group-hover:translate-x-1" aria-hidden />
      </Link>
      <Link to="/train" viewTransition className={`${tile} tone-blue bg-blue-soft`}>
        <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-blue text-night">
          <Dumbbell className="size-5" aria-hidden />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-xs font-bold tracking-[0.14em] text-muted uppercase">Next workout</span>
          <span className="block truncate font-extrabold">
            {nextSession ? `Day ${nextSession.day} · ${nextSession.name}` : 'Set up your trainer'}
          </span>
          {nextSession && <span className="block text-sm text-muted">about {nextSession.minutes} min</span>}
        </span>
        <ArrowRight className="size-4 shrink-0 transition-transform group-hover:translate-x-1" aria-hidden />
      </Link>
    </div>
  );
}

/** The fastest way in: type the meal here and land on Log with it already read. */
function QuickLog() {
  const navigate = useNavigate();
  const [text, setText] = useState('');
  const meal = defaultMeal();
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        const said = text.trim();
        navigate(said ? `/log?q=${encodeURIComponent(said)}&meal=${meal}` : `/log?meal=${meal}`, {
          viewTransition: true,
        });
      }}
      className="flex items-center gap-2 rounded-2xl border border-line bg-surface p-2 pl-4 shadow-lift"
    >
      <label htmlFor="quick-log" className="sr-only">
        What did you eat for {MEAL_LABELS[meal].toLowerCase()}?
      </label>
      <input
        id="quick-log"
        className="min-w-0 flex-1 bg-transparent py-2 text-lg font-semibold placeholder:font-normal placeholder:text-muted/70 focus:outline-none"
        placeholder={`Bolo, ${MEAL_LABELS[meal].toLowerCase()} mein kya khaaya?`}
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <Button type="submit" aria-label="Log it">
        <Send className="size-4" aria-hidden />
        <span className="hidden sm:inline">Log it</span>
      </Button>
    </form>
  );
}

export function CheckInBanner({ coach, today }: { coach: Coach; today: string }) {
  const fresh = freshCheckIn(coach.history, today);
  if (!fresh) return null;
  const change = fresh.current.calories - fresh.previous.calories;
  const verb =
    change === 0 ? 'stays at' : change > 0 ? `went up ${num(change)} kcal to` : `went down ${num(-change)} kcal to`;
  return (
    <Link
      to="/progress?tab=week"
      viewTransition
      className="press flex items-center gap-3 rounded-2xl border border-line bg-blue p-4 text-white shadow-lift"
    >
      <Sparkles className="size-6 shrink-0" aria-hidden />
      <p className="flex-1 text-[15px]">
        <strong className="font-extrabold">Weekly check-in.</strong> Your daily target {verb}{' '}
        <strong className="font-extrabold">{kcal(fresh.current.calories)}</strong>, based on last week’s logs and
        weigh-ins.
      </p>
      <span className="flex shrink-0 items-center gap-1 text-sm font-bold">
        Why <ArrowRight className="size-4" aria-hidden />
      </span>
    </Link>
  );
}

export function CaloriesCard({ data, program }: { data: TodayView; program: TrainingProgram | null }) {
  const { day } = data;
  // Today's calories and carbs: training days get more, rest days less, the week's total is unchanged.
  const target = data.day_target ?? data.target;
  // Meals still waiting to sync count too: they were eaten, the server just doesn't know yet.
  const waiting = usePendingMeals().filter((p) => p.body.eaten_on === data.date && p.totals);
  const eaten = waiting.reduce(
    (t, p) => ({
      kcal: t.kcal + p.totals!.kcal,
      protein_g: t.protein_g + p.totals!.protein_g,
      carbs_g: t.carbs_g + p.totals!.carbs_g,
      fat_g: t.fat_g + p.totals!.fat_g,
    }),
    day.totals,
  );
  const left = target.calories - eaten.kcal;
  const spread = giveOrTake(day.kcal_sd);
  const rings: RingSpec[] = [
    {
      key: 'eat',
      label: 'Eat',
      value: eaten.kcal,
      goal: target.calories,
      unit: 'kcal',
      color: '#c6f432',
      overIsBad: true,
    },
    {
      key: 'protein',
      label: 'Protein',
      value: eaten.protein_g,
      goal: target.protein_g,
      unit: 'g',
      color: '#ff5ca8',
    },
  ];
  if (program?.week_sessions_planned) {
    rings.push({
      key: 'train',
      label: 'Train this week',
      value: program.week_sessions_done ?? 0,
      goal: program.week_sessions_planned,
      unit: 'sessions',
      color: '#3b5bff',
    });
  }
  const macros = [
    {
      label: 'Carbs',
      eaten: eaten.carbs_g,
      goal: target.carbs_g,
      tone: 'sun' as const,
    },
    {
      label: 'Fat',
      eaten: eaten.fat_g,
      goal: target.fat_g,
      tone: 'blue' as const,
    },
  ];
  return (
    <Card tone="lime">
      <ActivityRings rings={rings}>
        <span className="text-2xl font-extrabold tabular-nums">
          <CountUp value={Math.round(Math.abs(left))} duration={900} />
        </span>
        <span className="text-xs font-bold tracking-wide uppercase opacity-80">
          {left >= 0 ? 'kcal left' : 'kcal over'}
        </span>
      </ActivityRings>
      {spread > 0 && (
        <p className="mt-3 text-center text-sm">
          <strong className="tabular-nums">
            {num(day.totals.kcal)} kcal logged, give or take {num(spread)}
          </strong>{' '}
          <span className="opacity-80">(an estimate from how the amounts were entered; grams are surest)</span>
        </p>
      )}
      <dl className="mt-5 grid grid-cols-2 gap-4">
        {macros.map((m) => (
          <div key={m.label}>
            <div className="flex justify-between text-sm">
              <dt className="font-bold">{m.label}</dt>
              <dd className="font-semibold tabular-nums">
                {num(m.eaten)} / {num(m.goal)} g
              </dd>
            </div>
            <div className="mt-1">
              <ProgressBar
                value={m.eaten}
                max={m.goal}
                tone={m.tone}
                overIsBad
                label={`${m.label} eaten against target`}
              />
            </div>
          </div>
        ))}
      </dl>
      {data.day_target?.note && (
        <p className="mt-4 rounded-xl border border-line bg-surface px-3 py-2 text-sm">{data.day_target.note}</p>
      )}
      {data.training_kcal ? (
        <p className="mt-4 flex items-center gap-2 rounded-xl border border-line bg-surface px-3 py-2 text-sm">
          <Flame className="size-4 shrink-0 text-pink" aria-hidden />
          <span>
            <strong>About {num(data.training_kcal)} kcal burned lifting today.</strong>{' '}
            <span className="text-muted">Already part of your target, so it doesn’t change.</span>
          </span>
        </p>
      ) : null}
      {!program && (
        <p className="mt-4 text-sm font-semibold">
          <Link to="/train" className="underline underline-offset-2">
            Set up training
          </Link>{' '}
          to add the Train ring.
        </p>
      )}
    </Card>
  );
}

function MealsCard({ data, yesterday }: { data: TodayView; yesterday: Day | null }) {
  const entries = data.day.entries;
  const pending = usePendingMeals().filter((p) => p.body.eaten_on === data.date);
  const [repeating, setRepeating] = useState<Meal | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function repeat(meal: Meal) {
    if (!yesterday) return;
    setRepeating(meal);
    setError(null);
    try {
      const entries = yesterday.entries.filter((e) => e.meal === meal);
      const totals = entries.reduce(
        (t, e) => ({
          kcal: t.kcal + e.kcal,
          protein_g: t.protein_g + e.protein_g,
          carbs_g: t.carbs_g + e.carbs_g,
          fat_g: t.fat_g + e.fat_g,
        }),
        { kcal: 0, protein_g: 0, carbs_g: 0, fat_g: 0 },
      );
      // A synced meal reloads the page through the outbox's "synced" event.
      await outbox.submit({ eaten_on: data.date, meal, items: repeatItems(entries) }, MEAL_LABELS[meal], totals);
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setRepeating(null);
    }
  }

  if (entries.length === 0 && pending.length === 0 && !yesterday?.entries.length) {
    return (
      <Card title="Meals">
        <EmptyState
          title="Nothing logged yet today"
          body="Type it the way you’d say it, like “2 roti, dal aur sabzi”."
          action={<ButtonLink to="/log">Log your first meal</ButtonLink>}
        />
      </Card>
    );
  }

  return (
    <Card
      title="Meals"
      action={
        <Link to="/log" viewTransition className="text-sm font-bold underline underline-offset-2">
          Add or edit
        </Link>
      }
    >
      <ul className="space-y-2.5">
        {MEALS.map((meal) => {
          const items = entries.filter((e) => e.meal === meal);
          const waiting = pending.filter((p) => p.body.meal === meal);
          const total = items.reduce((s, e) => s + e.kcal, 0);
          const yesterdays = yesterday?.entries.filter((e) => e.meal === meal) ?? [];
          return (
            <li key={meal} className="rounded-xl border border-line bg-raised px-3 py-2.5">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="font-extrabold">{MEAL_LABELS[meal]}</p>
                  <p className="truncate text-sm text-muted">
                    {items.length ? items.map((e) => e.name).join(', ') : waiting.length ? '' : 'Nothing logged'}
                  </p>
                  {waiting.length > 0 && (
                    <p className="mt-1">
                      <Badge tone="blue">
                        {waiting.length === 1 ? '1 meal' : `${waiting.length} meals`} waiting to sync
                      </Badge>
                    </p>
                  )}
                </div>
                <p className="shrink-0 font-bold tabular-nums">{items.length ? kcal(total) : '–'}</p>
              </div>
              {items.length === 0 && waiting.length === 0 && yesterdays.length > 0 && (
                <Button
                  size="sm"
                  variant="secondary"
                  className="mt-2"
                  loading={repeating === meal}
                  onClick={() => void repeat(meal)}
                >
                  <Repeat2 className="size-4" aria-hidden />
                  Same as yesterday ({num(yesterdays.reduce((s, e) => s + e.kcal, 0))} kcal)
                </Button>
              )}
            </li>
          );
        })}
      </ul>
      <div className="mt-3">
        <InlineError message={error} />
      </div>
    </Card>
  );
}

export function WeightCard({ data, onSaved }: { data: TodayView; onSaved: () => void }) {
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
      <dl className="grid grid-cols-2 gap-3">
        <div className="rounded-xl border border-line bg-raised p-3">
          <dt className="text-sm font-bold text-muted">Last weigh-in</dt>
          <dd className="text-2xl font-extrabold tabular-nums">
            {data.latest_weight ? kg(data.latest_weight.weight_kg) : '–'}
          </dd>
          {data.latest_weight && (
            <dd className="text-sm text-muted">
              {weighedToday ? 'Today' : formatShort(data.latest_weight.measured_on)}
            </dd>
          )}
        </div>
        <div className="rounded-xl border border-line bg-raised p-3">
          <dt className="text-sm font-bold text-muted">Trend</dt>
          <dd className="text-2xl font-extrabold tabular-nums">{data.trend_kg ? kg(data.trend_kg) : '–'}</dd>
          <dd className="text-sm text-muted">Daily noise smoothed out</dd>
        </div>
      </dl>
      <form onSubmit={submit} className="mt-4 space-y-2">
        <label htmlFor="today-weight" className="block text-sm font-bold">
          {weighedToday ? 'Update today’s weight' : 'Today’s weight'}
        </label>
        <div className="flex gap-2">
          <Input
            id="today-weight"
            inputMode="decimal"
            placeholder="kg"
            className="flex-1"
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
          <Button type="submit" variant="secondary" loading={busy}>
            Save
          </Button>
        </div>
        <InlineError message={error} />
        <p className="text-sm text-muted">Weigh in first thing in the morning, most days. Daily jumps are normal.</p>
      </form>
    </Card>
  );
}

function TargetCard({ data }: { data: TodayView }) {
  const t = data.target;
  return (
    <Card
      title="This week’s target"
      tone="blue"
      action={
        <Link to="/progress?tab=week" viewTransition className="text-sm font-bold underline underline-offset-2">
          How it’s set
        </Link>
      }
    >
      <p className="text-3xl font-extrabold tabular-nums">{kcal(t.calories)}</p>
      <p className="mt-1 text-sm font-semibold">
        Protein {t.protein_g} g · Carbs {t.carbs_g} g · Fat {t.fat_g} g
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <ConfidenceBadge confidence={t.confidence} />
        <span className="text-sm">
          Burn {num(t.tdee)} ± {num(t.tdee_sd)} kcal a day
        </span>
      </div>
    </Card>
  );
}
