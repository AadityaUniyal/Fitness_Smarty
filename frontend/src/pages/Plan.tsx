import { CalendarCheck, CalendarDays, Check, RefreshCw, Repeat2, UtensilsCrossed } from 'lucide-react';
import { useEffect, useState } from 'react';
import { MessMenuCard, menuCodes, readMenu, saveMenu, type MessMenu } from '@/components/MessMenu';
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  InlineError,
  PageHeader,
  ProgressBar,
  Segmented,
  Spinner,
  cx,
} from '@/components/ui';
import { ApiError, api, messageOf } from '@/lib/api';
import { addDays, formatLong, formatShort, localToday } from '@/lib/dates';
import { MEAL_LABELS, MEALS, num } from '@/lib/format';
import { outbox } from '@/lib/outbox';
import { mealLogged, portionText } from '@/lib/plan';
import { usePendingMeals, useReloadOnSync } from '@/lib/sync';
import type { LogEntry, Meal, MealPlan, PlanAdherence, PlanItem, WeekPlan } from '@/lib/types';
import { useAsync } from '@/lib/useAsync';

const VEG_KEY = 'smarty.plan.veg';
const MODE_KEY = 'smarty.plan.mode';
type Mode = 'mess' | 'anywhere';

function readMode(): Mode {
  try {
    return localStorage.getItem(MODE_KEY) === 'mess' ? 'mess' : 'anywhere';
  } catch {
    return 'anywhere';
  }
}
function notFoundAsNull(e: unknown): null {
  if (e instanceof ApiError && e.status === 404) return null;
  throw e;
}

function readVeg(): boolean {
  try {
    return localStorage.getItem(VEG_KEY) === '1';
  } catch {
    return false;
  }
}

const rupees = (n: number) => `₹${Math.round(n).toLocaleString('en-IN')}`;

/** The API numbers weekdays from Monday = 0, JavaScript from Sunday = 0. */
const apiWeekday = (iso: string) => (new Date(`${iso}T00:00:00`).getDay() + 6) % 7;

type Which = 'today' | 'tomorrow' | 'week';

export function PlanPage() {
  const today = localToday();
  const [which, setWhich] = useState<Which>('today');
  const [veg, setVegState] = useState(readVeg);
  const [making, setMaking] = useState(false);
  const [makeError, setMakeError] = useState<string | null>(null);
  const [weekIndex, setWeekIndex] = useState(0);
  const date = which === 'week' ? addDays(today, weekIndex) : which === 'today' ? today : addDays(today, 1);
  const [mode, setModeState] = useState<Mode>(readMode);
  const [menu, setMenuState] = useState<MessMenu>(() => readMenu(date));
  useEffect(() => setMenuState(readMenu(date)), [date]);
  const weekday = new Date(`${date}T00:00:00`).toLocaleDateString('en-IN', {
    weekday: 'long',
  });
  const codes = menuCodes(menu);
  const mess = mode === 'mess' && Object.keys(codes).length > 0;

  function setMode(value: Mode) {
    setModeState(value);
    try {
      localStorage.setItem(MODE_KEY, value);
    } catch {
      // Private mode: the choice just isn't remembered.
    }
  }

  function setMenu(value: MessMenu) {
    setMenuState(value);
    saveMenu(date, value);
  }

  const data = useAsync(async () => {
    const [plan, week, day, adherence] = await Promise.all([
      which === 'week' ? Promise.resolve(null) : api.mealPlan(date).catch(notFoundAsNull),
      which === 'week' ? api.weekPlan(today).catch(notFoundAsNull) : Promise.resolve(null),
      which !== 'tomorrow' ? api.day(today).catch(() => null) : Promise.resolve(null),
      api.planAdherence().catch(() => null),
    ]);
    return { plan, week, day, adherence };
  }, [which === 'week' ? 'week' : date]);
  useReloadOnSync(data.reload);

  function setVeg(value: boolean) {
    setVegState(value);
    try {
      localStorage.setItem(VEG_KEY, value ? '1' : '0');
    } catch {
      // Private mode: the choice just isn't remembered.
    }
  }

  async function make() {
    setMaking(true);
    setMakeError(null);
    try {
      if (which === 'week') {
        // Each day takes the menu remembered for its weekday; days without one plan from everyday foods.
        const menus: Record<number, { menu: Partial<Record<Meal, string[]>> }> = {};
        if (mode === 'mess') {
          for (let i = 0; i < 7; i++) {
            const day = addDays(today, i);
            const m = menuCodes(readMenu(day));
            if (Object.keys(m).length) menus[apiWeekday(day)] = { menu: m };
          }
        }
        await api.makeWeekPlan(today, veg, null, menus);
      } else {
        await (mess ? api.makeMealPlan(date, veg, codes) : api.makeMealPlan(date, veg));
      }
      data.reload();
    } catch (err) {
      setMakeError(messageOf(err));
    } finally {
      setMaking(false);
    }
  }

  const controls = (
    <div className="flex flex-wrap items-center gap-3">
      <Segmented<Which>
        label="Which day"
        value={which}
        onChange={setWhich}
        options={[
          { value: 'today', label: 'Today' },
          { value: 'tomorrow', label: 'Tomorrow' },
          { value: 'week', label: 'This week' },
        ]}
      />
      <Segmented<'veg' | 'any'>
        label="Foods"
        value={veg ? 'veg' : 'any'}
        onChange={(v) => setVeg(v === 'veg')}
        options={[
          { value: 'veg', label: 'Vegetarian' },
          { value: 'any', label: 'Eggs, fish & meat too' },
        ]}
      />
      <Segmented<Mode>
        label="Where you eat"
        value={mode}
        onChange={setMode}
        options={[
          { value: 'mess', label: 'Hostel mess' },
          { value: 'anywhere', label: 'Anywhere' },
        ]}
      />
    </div>
  );

  return (
    <div className="space-y-5">
      <PageHeader
        title="Meal plan"
        subtitle="A day of meals that hits your calorie and protein target, built mostly from foods you already eat."
      />
      {controls}
      {mode === 'mess' && <MessMenuCard menu={menu} onChange={setMenu} veg={veg} weekday={weekday} />}
      {which === 'week' && data.data?.week && (
        <WeekSummary
          week={data.data.week}
          start={today}
          selected={weekIndex}
          onSelect={setWeekIndex}
          onRemake={make}
          remaking={making}
          remakeError={makeError}
        />
      )}
      {data.loading && !data.data ? (
        <Spinner label="Loading your plan" />
      ) : data.error && !data.data ? (
        <ErrorState message={data.error} onRetry={data.reload} />
      ) : which === 'week' && data.data?.week ? (
        (() => {
          const plan = data.data.week.days.find((d) => d.day === date);
          return plan ? (
            <PlanView
              plan={plan}
              entries={date === today ? (data.data.day?.entries ?? []) : []}
              isToday={date === today}
              onRemake={make}
              remaking={making}
              remakeError={makeError}
              vegChoice={veg}
              messChoice={mode === 'mess'}
              onChanged={data.reload}
              remakeLabel="Make a new week"
            />
          ) : (
            <Card>
              <p className="text-[15px]">
                {formatLong(date)} isn&apos;t planned yet. Make a new week to plan all seven days together.
              </p>
            </Card>
          );
        })()
      ) : data.data?.plan ? (
        <PlanView
          plan={data.data.plan}
          entries={data.data.day?.entries ?? []}
          isToday={which === 'today'}
          onRemake={make}
          remaking={making}
          remakeError={makeError}
          vegChoice={veg}
          messChoice={mess}
          onChanged={data.reload}
        />
      ) : (
        <Card>
          {which === 'week' ? (
            <EmptyState
              title="No plan for this week yet"
              body="Smarty plans the next seven days together: each day on target, with what it roughly costs."
              action={
                <Button onClick={() => void make()} loading={making}>
                  <CalendarDays className="size-4" aria-hidden />
                  Make my week
                </Button>
              }
            />
          ) : (
            <EmptyState
              title={`No plan for ${which} yet`}
              body={`Smarty picks breakfast, lunch, a snack and dinner for ${formatLong(date)} to fit this week's target.`}
              action={
                <Button onClick={() => void make()} loading={making}>
                  <UtensilsCrossed className="size-4" aria-hidden />
                  Make my plan
                </Button>
              }
            />
          )}
          <InlineError message={makeError} />
        </Card>
      )}
      {data.data?.adherence && <AdherenceCard adherence={data.data.adherence} />}
      <HowItWorks />
    </div>
  );
}

function PlanView({
  plan,
  entries,
  isToday,
  onRemake,
  remaking,
  remakeError,
  vegChoice,
  messChoice,
  onChanged,
  remakeLabel = 'Make a new plan',
}: {
  plan: MealPlan;
  entries: LogEntry[];
  isToday: boolean;
  onRemake: () => Promise<void>;
  remaking: boolean;
  remakeError: string | null;
  vegChoice: boolean;
  messChoice: boolean;
  onChanged: () => void;
  remakeLabel?: string;
}) {
  const pending = usePendingMeals().filter((p) => p.body.eaten_on === plan.day);
  const { totals: t, targets: g } = plan;
  return (
    <>
      <Card
        title={`Plan for ${formatLong(plan.day)}`}
        tone={plan.meets_target ? 'lime' : 'sun'}
        action={
          plan.meets_target ? (
            <Badge tone="lime">
              <Check className="size-3.5" aria-hidden /> Hits your target
            </Badge>
          ) : (
            <Badge tone="sun">Close, see the notes</Badge>
          )
        }
      >
        <p className="text-3xl font-extrabold tabular-nums">
          {num(t.kcal)} <span className="text-lg">of {num(g.kcal)} kcal</span>
        </p>
        <div className="mt-4 grid gap-3 sm:grid-cols-3">
          {/* Red only where the plan's own success rule says it missed: carbs aren't judged, fat may reach 115%. */}
          <Macro label="Protein" value={t.protein} target={g.protein} />
          <Macro label="Carbs" value={t.carbs} target={g.carbs} />
          <Macro label="Fat" value={t.fat} target={g.fat} redAbove={1.15} />
        </div>
        <ul className="mt-4 space-y-1 text-sm">
          {plan.notes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <Button variant="secondary" size="sm" onClick={() => void onRemake()} loading={remaking}>
            <RefreshCw className="size-4" aria-hidden />
            {remakeLabel}
          </Button>
          <span className="text-xs text-muted">
            {plan.cost ? `About ${rupees(plan.cost)} · ` : ''}
            {plan.veg ? 'Vegetarian' : 'Includes eggs, fish and meat'}
            {plan.menu ? ' · from the mess menu' : ''}
            {(plan.veg !== vegChoice || Boolean(plan.menu) !== messChoice) &&
              ' · a new plan will use your current choices'}
          </span>
        </div>
        <InlineError message={remakeError} />
      </Card>

      <div className="grid gap-4 md:grid-cols-2">
        {MEALS.map((meal) => (
          <MealCard
            key={meal}
            meal={meal}
            day={plan.day}
            items={plan.items.filter((i) => i.meal === meal)}
            logged={mealLogged(meal, plan.items, entries, pending)}
            canLog={isToday}
            fromMess={Boolean(plan.menu?.[meal]?.length)}
            onSwapped={onChanged}
          />
        ))}
      </div>
    </>
  );
}

function WeekSummary({
  week,
  start,
  selected,
  onSelect,
  onRemake,
  remaking,
  remakeError,
}: {
  week: WeekPlan;
  start: string;
  selected: number;
  onSelect: (index: number) => void;
  onRemake: () => Promise<void>;
  remaking: boolean;
  remakeError: string | null;
}) {
  const byDay = new Map(week.days.map((d) => [d.day, d]));
  const onTarget = week.days.filter((d) => d.meets_target).length;
  return (
    <Card
      title="Your week"
      tone="lime"
      action={
        <Button variant="secondary" size="sm" onClick={() => void onRemake()} loading={remaking}>
          <RefreshCw className="size-4" aria-hidden />
          Make a new week
        </Button>
      }
    >
      <p className="text-3xl font-extrabold tabular-nums">
        {rupees(week.cost)} <span className="text-lg">for the week</span>
      </p>
      <p className="mt-1 text-sm">
        {onTarget} of {week.days.length} days hit your target · {week.distinct_foods} different dishes
      </p>
      <div className="mt-4 grid grid-cols-7 gap-1.5" role="tablist" aria-label="Day of the week">
        {Array.from({ length: 7 }, (_, i) => {
          const day = addDays(start, i);
          const plan = byDay.get(day);
          const name = new Date(`${day}T00:00:00`).toLocaleDateString('en-IN', { weekday: 'short' });
          return (
            <button
              key={day}
              type="button"
              role="tab"
              aria-selected={selected === i}
              aria-label={`${formatLong(day)}${plan ? (plan.meets_target ? ', hits target' : ', close') : ', not planned'}`}
              onClick={() => onSelect(i)}
              className={cx(
                'rounded-xl border px-1 py-2 text-center text-xs font-semibold transition-colors',
                selected === i ? 'border-fg bg-fg text-bg' : 'border-line bg-raised hover:border-fg/40',
              )}
            >
              {name}
              <span className="mt-0.5 block tabular-nums opacity-80">{plan?.cost ? rupees(plan.cost) : '–'}</span>
            </button>
          );
        })}
      </div>
      <p className="mt-3 text-xs text-muted">
        Prices are rough estimates for home-cooked or hostel food, not quotes from a shop.
        {week.method === 'day' && ' Each day is planned on its own, without repeating the day before.'}
      </p>
      <InlineError message={remakeError} />
    </Card>
  );
}

function Macro({
  label,
  value,
  target,
  redAbove = Infinity,
}: {
  label: string;
  value: number;
  target: number;
  /** Share of the target above which the bar turns red; by default it never does. */
  redAbove?: number;
}) {
  return (
    <div>
      <div className="mb-1 flex justify-between text-sm font-bold">
        <span>{label}</span>
        <span className="tabular-nums">
          {num(value)} / {num(target)} g
        </span>
      </div>
      <ProgressBar
        value={value}
        max={target}
        label={`${label} planned against target`}
        overIsBad={value > target * redAbove}
      />
    </div>
  );
}

function MealCard({
  meal,
  day,
  items,
  logged,
  canLog,
  fromMess,
  onSwapped,
}: {
  meal: Meal;
  day: string;
  items: PlanItem[];
  logged: boolean;
  canLog: boolean;
  /** This meal was planned from the mess menu. */
  fromMess: boolean;
  onSwapped: () => void;
}) {
  const [saving, setSaving] = useState(false);
  const [swapping, setSwapping] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function swap(code: string) {
    setSwapping(code);
    setError(null);
    try {
      await api.swapPlanDish(day, meal, code);
      onSwapped();
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setSwapping(null);
    }
  }
  const kcal = items.reduce((s, i) => s + i.kcal, 0);

  async function log() {
    setSaving(true);
    setError(null);
    try {
      const totals = items.reduce(
        (s, i) => ({
          kcal: s.kcal + i.kcal,
          protein_g: s.protein_g + i.protein_g,
          carbs_g: s.carbs_g + i.carbs_g,
          fat_g: s.fat_g + i.fat_g,
        }),
        { kcal: 0, protein_g: 0, carbs_g: 0, fat_g: 0 },
      );
      // A synced meal reloads the page through the outbox's "synced" event.
      await outbox.submit(
        {
          eaten_on: day,
          meal,
          items: items.map((i) => ({
            food_code: i.code,
            grams: i.grams,
            portion_text: portionText(i),
          })),
        },
        MEAL_LABELS[meal],
        totals,
      );
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card
      title={MEAL_LABELS[meal]}
      action={
        logged ? (
          <Badge tone="lime">
            <Check className="size-3.5" aria-hidden /> Logged
          </Badge>
        ) : (
          <span className="text-sm font-bold tabular-nums">{num(kcal)} kcal</span>
        )
      }
    >
      <ul className="space-y-3">
        {items.map((i) => (
          <li key={i.code} className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="font-bold">{i.name}</p>
              <p className="text-sm text-muted">
                {portionText(i)} · {num(i.grams)} g
                {i.addon ? (
                  <>
                    {' '}
                    <Badge tone="sun">Add-on: keep or buy</Badge>
                  </>
                ) : fromMess ? (
                  <>
                    {' '}
                    <Badge tone="lime">From the mess</Badge>
                  </>
                ) : (
                  i.familiar && (
                    <>
                      {' '}
                      <Badge tone="blue">You eat this</Badge>
                    </>
                  )
                )}
              </p>
            </div>
            <div className="flex shrink-0 items-start gap-2">
              <p className="text-right text-sm tabular-nums">
                <span className="font-bold">{num(i.kcal)} kcal</span>
                <br />
                <span className="text-muted">{num(i.protein_g)} g protein</span>
              </p>
              {!logged && (
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => void swap(i.code)}
                  loading={swapping === i.code}
                  disabled={swapping !== null}
                  aria-label={`Swap ${i.name} for something else`}
                  title="Swap for something else"
                >
                  <Repeat2 className="size-4" aria-hidden />
                </Button>
              )}
            </div>
          </li>
        ))}
      </ul>
      {canLog && !logged && (
        <Button className="mt-4" size="sm" variant="lime" onClick={() => void log()} loading={saving}>
          <CalendarCheck className="size-4" aria-hidden />
          Ate this, log it
        </Button>
      )}
      <InlineError message={error} />
    </Card>
  );
}

function AdherenceCard({ adherence }: { adherence: PlanAdherence }) {
  if (adherence.planned_days === 0 || adherence.mean === null) {
    return (
      <Card title="How closely you follow your plans" tone="cream">
        <p className="text-[15px]">
          From tomorrow, this shows how much of each planned day you actually ate, food by food, measured from what you
          log.
        </p>
      </Card>
    );
  }
  return (
    <Card title="How closely you follow your plans" tone="cream">
      <p className="text-[15px]">
        Over the last {adherence.window_days} days you planned {adherence.planned_days}{' '}
        {adherence.planned_days === 1 ? 'day' : 'days'} and logged{' '}
        <strong className="tabular-nums">{Math.round(adherence.mean * 100)}%</strong> of the planned calories on
        average.
      </p>
      <ul className="mt-3 space-y-2">
        {adherence.days.slice(-7).map((d) => (
          <li key={d.day} className="grid grid-cols-[5.5rem_1fr_3rem] items-center gap-2 text-sm">
            <span>{formatShort(d.day)}</span>
            <ProgressBar value={d.adherence} max={1} label={`Plan followed on ${d.day}`} overIsBad={false} />
            <span className="text-right tabular-nums">{Math.round(d.adherence * 100)}%</span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

function HowItWorks() {
  return (
    <Card title="How this plan is made" tone="cream">
      <ul className="list-disc space-y-1.5 pl-5 text-[15px]">
        <li>
          The target is this week&apos;s calories, protein, carbs and fat from your coach, with more carbs on training
          days and fewer on rest days if that is switched on in Train. Each meal gets a share: a quarter at breakfast,
          about a third at lunch and dinner, a tenth for the snack.
        </li>
        <li>
          Foods come from about 50 everyday Indian dishes plus what you&apos;ve logged in the last 30 days, at your
          usual portion. Foods you already eat are preferred, and yesterday&apos;s plan isn&apos;t repeated if something
          else fits as well.
        </li>
        <li>
          Smarty searches every combination of up to three foods per meal and picks the day closest to your target.
          Nutrients come from the Indian Nutrient Databank and USDA, never made up.
        </li>
        <li>
          Vegetarian plans can use tofu, soya chunks, hung curd and low-fat milk for protein. Tofu and soya values are
          raw, so add the oil you cook them in. Don&apos;t like a dish? Tap Swap: only that meal changes.
        </li>
        <li>
          Tested on 1,000 new simulated people: 100% of plans landed within 5% of calories with enough protein and not
          too much fat, vegetarian ones included (52% before the new foods). This is a simulation; how often you
          actually eat the plan is shown above as measured.
        </li>
      </ul>
    </Card>
  );
}
