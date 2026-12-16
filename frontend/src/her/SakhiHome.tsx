import { ArrowRight, Baby, CalendarHeart, Dumbbell, Leaf, Sprout } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { cx } from '@/components/ui';
import { api } from '@/lib/api';
import { useUser } from '@/lib/auth';
import { useAsync } from '@/lib/useAsync';
import { SakhiTitle, SoftCard } from './parts';

export function SakhiHomePage() {
  const user = useUser();
  const week = useAsync(() => api.herNutrients(7));
  const first = user.name.split(' ')[0];
  const iron = week.data?.nutrients.find((n) => n.key === 'iron_mg');

  return (
    <div>
      <SakhiTitle
        title={`Namaste, ${first}`}
        mood="happy"
        subtitle="A quieter corner of Smarty for what women's bodies need. It reads the meals you already log; there's nothing separate to keep up."
      />

      <Link to="/her/nourish" className="group block">
        <SoftCard className="transition-transform group-hover:-translate-y-0.5">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="max-w-md">
              <Tag tone="live">Open now</Tag>
              <h2 className="sakhi-display mt-3 flex items-center gap-2 text-3xl font-semibold">
                <Leaf className="size-6 text-sage" aria-hidden />
                Nourish
              </h2>
              <p className="mt-2 leading-relaxed text-plum-soft">
                Iron, calcium and folate from your meals, against ICMR-NIN 2020 targets for adult women. ICMR-NIN puts
                an adult woman's iron allowance at 29 mg a day.
              </p>
            </div>
            {iron && iron.average !== null && (
              <div className="rounded-2xl bg-petal px-5 py-4 text-right">
                <p className="text-sm text-plum-soft">Iron, last 7 days</p>
                <p className="text-3xl font-bold">
                  {iron.average.toFixed(1)} <span className="text-base font-medium text-plum-soft">mg a day</span>
                </p>
                <p className="text-sm text-plum-soft">Average requirement {iron.ear} mg</p>
              </div>
            )}
          </div>
          <p className="mt-4 flex items-center gap-1 font-semibold text-rose group-hover:gap-2">
            See all three <ArrowRight className="size-4 transition-all" aria-hidden />
          </p>
        </SoftCard>
      </Link>

      <Link to="/her/cycle" className="group mt-5 block">
        <SoftCard className="transition-transform group-hover:-translate-y-0.5">
          <Tag tone="live">Open now</Tag>
          <h2 className="sakhi-display mt-3 flex items-center gap-2 text-3xl font-semibold">
            <CalendarHeart className="size-6 text-rose" aria-hidden />
            Cycle
          </h2>
          <p className="mt-2 max-w-xl leading-relaxed text-plum-soft">
            Log your periods and see when the next one is likely, with a range that narrows as Sakhi learns your
            pattern. Your dates are encrypted on this device with a passphrase only you know.
          </p>
          <p className="mt-4 flex items-center gap-1 font-semibold text-rose group-hover:gap-2">
            Open Cycle <ArrowRight className="size-4 transition-all" aria-hidden />
          </p>
        </SoftCard>
      </Link>

      <div className="mt-5 grid gap-5 md:grid-cols-2">
        <Feature to="/her/patterns" icon={<Sprout className="size-5 text-sage" aria-hidden />} title="Meal patterns">
          How regularly you eat, with protein and fibre per meal. Useful with PCOS; information only, no prescribed
          diet.
        </Feature>
        <Feature to="/her/baby" icon={<Baby className="size-5 text-rose" aria-hidden />} title="Pregnancy & baby">
          Calorie and protein targets that follow ICMR-NIN 2020's additions for pregnancy and breastfeeding, with no
          weight-loss goals.
        </Feature>
        <Feature to="/train" icon={<Dumbbell className="size-5 text-plum" aria-hidden />} title="Strength training">
          A weekly plan for your aim, kit and time, with next loads from how many reps you had left. Your eating goal
          can follow it (paused during pregnancy and breastfeeding).
        </Feature>
      </div>

      <SoftCard tone="petal" className="mt-12">
        <h2 className="sakhi-display text-2xl font-semibold">What Sakhi keeps</h2>
        <p className="mt-2 leading-relaxed text-plum-soft">
          Nourish works out its numbers from the meals already in your Smarty log, each time you open it. Cycle keeps
          your period dates in an encrypted vault the server can't read; a pregnancy or breastfeeding stage is saved
          with your profile. Your data export and account deletion cover both.
        </p>
      </SoftCard>
    </div>
  );
}

function Tag({ tone, children }: { tone: 'live' | 'planned'; children: ReactNode }) {
  return (
    <span
      className={cx(
        'inline-block rounded-full px-3 py-0.5 text-xs font-semibold tracking-wide uppercase',
        tone === 'live' ? 'bg-sage-soft text-sage' : 'bg-marigold-soft text-marigold',
      )}
    >
      {children}
    </span>
  );
}

function Feature({ to, icon, title, children }: { to: string; icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <Link to={to} className="group block">
      <SoftCard className="h-full transition-transform group-hover:-translate-y-0.5">
        <Tag tone="live">Open now</Tag>
        <h3 className="sakhi-display mt-3 flex items-center gap-2 text-xl font-semibold">
          {icon}
          {title}
        </h3>
        <p className="mt-2 text-[15px] leading-relaxed text-plum-soft">{children}</p>
      </SoftCard>
    </Link>
  );
}
