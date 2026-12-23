import { IronFocusCard } from '@/components/IronFocus';
import { Dumbbell, Moon } from 'lucide-react';
import { Reveal } from '@/components/motion';
import { PlateauCard } from '@/components/Plateau';
import { PickLookCard, RoadmapSummary } from '@/components/Roadmap';
import { ButtonLink, Card, ErrorState, InlineError, PageSkeleton } from '@/components/ui';
import { canOpenSakhi } from '@/her/eligibility';
import { api } from '@/lib/api';
import { useUser } from '@/lib/auth';
import { formatLong, localToday } from '@/lib/dates';
import { todayStatus } from '@/lib/meals';
import { useReloadOnSync } from '@/lib/sync';
import type { TrainingProgram } from '@/lib/types';
import { useAsync, useDayRollover } from '@/lib/useAsync';
import { CaloriesCard, CheckInBanner, NextActionBanner, WeightCard } from './Today';

async function loadHome() {
  const today = await api.today();
  // Everything but today's numbers is an extra: Home still works if any of them fails.
  const [goal, program, coach] = await Promise.all([
    api.goal().catch(() => null),
    api.program().catch(() => null),
    api.coach().catch(() => null),
  ]);
  return { today, goal, program, coach };
}

/** Home: the dashboard. Where the roadmap stands, today's workout and food, and the one next thing to do. */
export function HomePage() {
  const user = useUser();
  const { data, error, loading, reload } = useAsync(loadHome);
  useReloadOnSync(reload);
  useDayRollover(data?.today.date, localToday, reload);

  if (!data) {
    if (error) return <ErrorState message={error} onRetry={reload} />;
    return <PageSkeleton />;
  }
  const { today, goal, program, coach } = data;
  const { line } = todayStatus(today);

  return (
    <div aria-busy={loading} className="space-y-5">
      <header className="pt-2">
        <p className="text-xs font-bold tracking-[0.2em] text-lime uppercase">{formatLong(today.date)}</p>
        <h1 className="font-display mt-2 text-6xl sm:text-7xl">
          Namaste, <span className="text-lime">{user.name.split(' ')[0]}</span>
        </h1>
        <p className="mt-3 text-[15px] text-muted">{line}</p>
      </header>
      {error && <InlineError message={`Couldn’t refresh, so this may be out of date. ${error}`} />}
      {coach && <CheckInBanner coach={coach} today={today.date} />}
      <NextActionBanner today={today} program={program} />
      <IronFocusCard />

      <Reveal variant="scale">
        {goal?.goal && goal.roadmap ? <RoadmapSummary goal={goal.goal} roadmap={goal.roadmap} /> : <PickLookCard />}
      </Reveal>
      {coach?.plateau?.stalled && <PlateauCard plateau={coach.plateau} compact />}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-5">
        <div className="space-y-5 lg:col-span-3">
          <Reveal delay={60}>
            <CaloriesCard data={today} program={program} />
          </Reveal>
        </div>
        <div className="space-y-5 lg:col-span-2">
          <Reveal delay={100}>
            <WorkoutCard program={program} />
          </Reveal>
          <Reveal delay={140}>
            <WeightCard data={today} onSaved={reload} />
          </Reveal>
          {canOpenSakhi(user) && (
            <Reveal delay={180}>
              <Card tone="pink">
                <p className="flex items-center gap-2 text-sm font-bold tracking-[0.14em] uppercase">
                  <Moon className="size-4" aria-hidden /> Sakhi
                </p>
                <p className="mt-2 text-[15px]">
                  Cycle, pregnancy and women's nutrition, in a private space of its own. If you share the
                  water-retention week, Smarty won't read that week's scale jump as fat.
                </p>
                <ButtonLink to="/her" variant="secondary" size="sm" className="mt-3">
                  Open Sakhi
                </ButtonLink>
              </Card>
            </Reveal>
          )}
        </div>
      </div>
    </div>
  );
}

function WorkoutCard({ program }: { program: TrainingProgram | null }) {
  if (!program) {
    return (
      <Card title="Training" tone="blue">
        <p className="text-[15px]">
          Set up your trainer and Smarty builds your week of workouts to match your roadmap.
        </p>
        <ButtonLink to="/train" size="sm" className="mt-3">
          Set up training
        </ButtonLink>
      </Card>
    );
  }
  const todays = program.today_day ? program.sessions.find((s) => s.day === program.today_day) : null;
  const next = program.sessions.find((s) => s.day === program.next_day) ?? program.sessions[0];
  const session = todays ?? next;
  return (
    <Card
      title={todays ? "Today's workout" : 'Rest day'}
      tone="blue"
      className="relative overflow-hidden"
      action={
        program.week_sessions_planned ? (
          <span className="text-sm font-bold">
            {program.week_sessions_done ?? 0}/{program.week_sessions_planned} this week
          </span>
        ) : undefined
      }
    >
      <Dumbbell
        className="pointer-events-none absolute -right-6 -bottom-8 size-40 -rotate-12 text-blue opacity-10"
        aria-hidden
      />
      {session ? (
        <>
          {!!program.week_sessions_planned && (
            <div className="mb-4 flex gap-1.5" aria-hidden>
              {Array.from({ length: program.week_sessions_planned }, (_, i) => (
                <span
                  key={i}
                  className={`bar-fill h-1.5 flex-1 rounded-full ${i < (program.week_sessions_done ?? 0) ? 'bg-blue' : 'bg-fg/15'}`}
                  style={{ animationDelay: `${i * 90}ms` }}
                />
              ))}
            </div>
          )}
          <p className="flex items-center gap-2 text-2xl font-extrabold">
            <Dumbbell className="size-5" aria-hidden />
            {todays ? session.name : `Next: ${session.name}`}
          </p>
          <p className="mt-1 text-sm">
            {session.exercises.length} exercises · about {session.minutes} min
            {session.kcal ? ` · ~${session.kcal} kcal` : ''}
          </p>
          <ButtonLink to={todays ? `/train/live?day=${session.day}` : '/train'} size="sm" className="mt-3">
            {todays ? 'Start workout' : 'See the plan'}
          </ButtonLink>
        </>
      ) : (
        <p>No sessions planned.</p>
      )}
    </Card>
  );
}
