import { ArrowRight, Baby, CalendarHeart, Dumbbell, Leaf, Lock, Sprout } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { Reveal } from '@/components/Discreet';
import { CountUp } from '@/components/motion';
import { api } from '@/lib/api';
import { useUser } from '@/lib/auth';
import { formatShort, localToday } from '@/lib/dates';
import { useAsync } from '@/lib/useAsync';
import { CycleRing } from './CycleRing';
import { predictNextPeriod } from './cycle/predict';
import { useVaultSession } from './cycle/useVaultSession';
import { SakhiTitle, SoftCard } from './parts';

export function SakhiHomePage() {
  const user = useUser();
  const week = useAsync(() => api.herNutrients(7));
  const first = user.name.split(' ')[0];
  const iron = week.data?.nutrients.find((n) => n.key === 'iron_mg');
  // Cycle dates live only in the encrypted vault; they show here only while it is unlocked in this tab.
  const session = useVaultSession(user.id);
  const today = localToday();
  const hormonal = Boolean(session?.data.settings.hormonal);
  const status = useAsync(() => api.herStatus().catch(() => null));
  const afterMenopause = status.data?.life_stage?.active && status.data.life_stage.kind === 'postmenopause';
  const next =
    session && !hormonal && !afterMenopause ? predictNextPeriod(session.data.periods.map((p) => p.start)) : null;

  return (
    <div>
      <SakhiTitle
        title={`Namaste, ${first}`}
        mood="happy"
        subtitle="Your cycle, iron and life stage, read from the meals and workouts you already log. Nothing separate to keep up."
      />

      <div className="grid gap-5 md:grid-cols-5">
        <Link to="/her/cycle" viewTransition className="group md:col-span-3">
          <SoftCard tone="petal" className="press h-full group-hover:border-moon/40">
            <p className="flex items-center gap-2 text-sm font-bold tracking-[0.14em] text-muted uppercase">
              <CalendarHeart className="size-4 text-moon" aria-hidden /> Cycle
            </p>
            {next ? (
              <Reveal label="Hidden in discreet mode" tappable={false}>
                <div className="mt-4 flex flex-col items-center gap-5 sm:flex-row">
                  <CycleRing next={next} today={today} size={150} />
                  <div>
                    <p className="text-sm text-muted">Next period</p>
                    <p className="font-display mt-1 text-4xl">Around {formatShort(next.likely)}</p>
                    <p className="mt-2 text-sm text-muted">
                      Likely {formatShort(next.p50.from)} – {formatShort(next.p50.to)}
                    </p>
                  </div>
                </div>
              </Reveal>
            ) : (
              <div className="mt-4 flex items-start gap-4">
                <span className="flex size-12 shrink-0 items-center justify-center rounded-2xl bg-moon text-night">
                  <Lock className="size-6" aria-hidden />
                </span>
                <p className="leading-relaxed text-muted">
                  {afterMenopause
                    ? "After menopause Sakhi doesn't predict periods. Check-ins still track sleep, mood, hot flushes and energy."
                    : hormonal
                      ? 'Predictions are paused while you use hormonal contraception. Check-ins and period-day support still work.'
                      : session
                        ? 'Log your last period start and Sakhi draws your cycle here, with an honest range for the next one.'
                        : 'Unlock your cycle vault to see where you are in your cycle. Your dates are encrypted in this browser with a passphrase only you know.'}
                </p>
              </div>
            )}
            <Go>{session && !next && !hormonal && !afterMenopause ? 'Log a period' : 'Open Cycle'}</Go>
          </SoftCard>
        </Link>

        <Link to="/her/nourish" viewTransition className="group md:col-span-2">
          <SoftCard className="press h-full group-hover:border-fg/25">
            <p className="flex items-center gap-2 text-sm font-bold tracking-[0.14em] text-muted uppercase">
              <Leaf className="size-4 text-sage" aria-hidden /> Iron, last 7 days
            </p>
            {iron && iron.average !== null ? (
              <>
                <p className="font-display mt-4 text-6xl">
                  <CountUp value={iron.average} decimals={1} />
                  <span
                    className="ml-2 text-lg font-semibold text-muted normal-case"
                    style={{ fontVariationSettings: "'wdth' 100" }}
                  >
                    mg a day
                  </span>
                </p>
                <div className="mt-3 h-2 overflow-hidden rounded-full bg-fg/10">
                  <div
                    className={`bar-fill h-full rounded-full ${iron.average >= iron.ear ? 'bg-sage' : 'bg-marigold'}`}
                    style={{ width: `${Math.min(iron.average / iron.rda, 1) * 100}%` }}
                  />
                </div>
                <p className="mt-2 text-sm text-muted">
                  Average requirement {iron.ear} mg · allowance {iron.rda} mg (ICMR-NIN 2020)
                </p>
              </>
            ) : (
              <p className="mt-4 leading-relaxed text-muted">
                Iron, calcium and folate from your meals, against ICMR-NIN 2020 needs for adult women.
              </p>
            )}
            <Go>See iron, calcium and folate</Go>
          </SoftCard>
        </Link>
      </div>

      <div className="mt-5 grid gap-5 md:grid-cols-3">
        <Feature to="/her/patterns" icon={<Sprout className="size-5" aria-hidden />} title="Meal patterns">
          How regularly you eat, with protein and fibre per meal. Useful with PCOS; information only, no prescribed
          diet.
        </Feature>
        <Feature to="/her/stage" icon={<Baby className="size-5" aria-hidden />} title="Life stage">
          Pregnancy and breastfeeding targets from ICMR-NIN 2020, easing back into training after birth, and a Cycle
          page that adapts around menopause.
        </Feature>
        <Feature to="/train" icon={<Dumbbell className="size-5" aria-hidden />} title="Strength training">
          The same progressive plan as everyone: loads from how many reps you had left. Your eating goal can follow it
          (paused during pregnancy and breastfeeding).
        </Feature>
      </div>

      <SoftCard className="mt-8">
        <h2 className="text-sm font-bold tracking-[0.14em] text-muted uppercase">What Sakhi keeps</h2>
        <p className="mt-3 leading-relaxed text-muted">
          Nourish works out its numbers from the meals already in your Smarty log, each time you open it. Cycle keeps
          your period dates in an encrypted vault the server can't read; a life stage (such as pregnancy or after
          menopause) is saved with your profile. Your data export and account deletion cover both.
        </p>
      </SoftCard>
    </div>
  );
}

function Go({ children }: { children: ReactNode }) {
  return (
    <p className="mt-5 flex items-center gap-1 font-bold text-moon">
      {children} <ArrowRight className="size-4 transition-transform group-hover:translate-x-1" aria-hidden />
    </p>
  );
}

function Feature({ to, icon, title, children }: { to: string; icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <Link to={to} viewTransition className="group block">
      <SoftCard className="press h-full group-hover:border-fg/25">
        <span className="flex size-10 items-center justify-center rounded-xl bg-moon-soft text-moon">{icon}</span>
        <h3 className="mt-4 text-lg font-extrabold">{title}</h3>
        <p className="mt-2 text-[15px] leading-relaxed text-muted">{children}</p>
      </SoftCard>
    </Link>
  );
}
