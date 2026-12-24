import { ArrowRight, Droplet } from 'lucide-react';
import { Link } from 'react-router-dom';
import { canOpenSakhi } from '@/her/eligibility';
import { cycleToday } from '@/her/cycle/today';
import { useVaultSession } from '@/her/cycle/useVaultSession';
import { api } from '@/lib/api';
import { useUser } from '@/lib/auth';
import { localToday } from '@/lib/dates';
import { useDiscreet } from '@/lib/discreet';
import { useAsync } from '@/lib/useAsync';

/**
 * On period days, iron moves to the front: blood loss raises the need, and iron deficiency is common among Indian
 * women. Shown only while the cycle vault is unlocked in this tab; the period day is worked out in the browser.
 */
export function IronFocusCard() {
  const user = useUser();
  const vault = useVaultSession(user.id);
  const discreet = useDiscreet();
  const session = canOpenSakhi(user) ? vault : null;
  const cycle = session ? cycleToday(session.data.periods, localToday()) : null;
  if (!cycle?.onPeriod) return null;
  // Discreet mode keeps the iron advice but drops the period day from the label.
  return <IronFocus periodDay={discreet ? null : (cycle.periodDay ?? cycle.day)} />;
}

function IronFocus({ periodDay }: { periodDay: number | null }) {
  const today = useAsync(() => api.herNutrients(1));
  const iron = today.data?.nutrients.find((n) => n.key === 'iron_mg');
  const eaten = today.data?.daily.at(-1)?.iron_mg ?? 0;
  const goal = iron?.rda ?? 29;
  return (
    <section aria-label="Iron focus" className="tone-moon rounded-3xl border border-line bg-moon-soft p-5 shadow-lift">
      <div className="flex flex-wrap items-start gap-4">
        <span className="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-moon text-night">
          <Droplet className="size-5" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-xs font-bold tracking-[0.14em] text-moon uppercase">
            {periodDay === null ? 'Iron' : `Period · day ${periodDay}`}
          </p>
          <p className="mt-0.5 font-extrabold">Iron focus today</p>
          {iron && (
            <>
              <p className="mt-2 text-sm tabular-nums">
                <strong className="text-lg">{eaten.toFixed(1)} mg</strong>
                <span className="text-muted"> of {goal} mg iron so far (ICMR-NIN allowance)</span>
              </p>
              <div className="mt-2 h-2 overflow-hidden rounded-full bg-fg/10" aria-hidden>
                <div
                  className="bar-fill h-full rounded-full bg-moon"
                  style={{ width: `${Math.min(eaten / goal, 1) * 100}%` }}
                />
              </div>
            </>
          )}
          <p className="mt-3 text-sm text-muted">
            Chana, rajma, dal, leafy greens, and eggs, fish or meat if you eat them. Add vitamin C (lemon, amla, guava)
            to the same meal, and keep tea and coffee about an hour away from it. If you often feel tired or breathless,
            ask a doctor about a haemoglobin test.
          </p>
          <Link
            to="/her/nourish"
            viewTransition
            className="group mt-3 inline-flex items-center gap-1 text-sm font-bold text-moon"
          >
            Foods that close your iron gap
            <ArrowRight className="size-4 transition-transform group-hover:translate-x-1" aria-hidden />
          </Link>
        </div>
      </div>
    </section>
  );
}
