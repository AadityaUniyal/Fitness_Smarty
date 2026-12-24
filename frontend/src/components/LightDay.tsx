import { BatteryLow, Moon } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { canOpenSakhi } from '@/her/eligibility';
import { cycleToday } from '@/her/cycle/today';
import { api, messageOf } from '@/lib/api';
import { useUser } from '@/lib/auth';
import { localToday } from '@/lib/dates';
import type { TrainingProgram } from '@/lib/types';
import { useAsync } from '@/lib/useAsync';
import { useDiscreet } from '@/lib/discreet';
import { useVaultSession } from '@/her/cycle/useVaultSession';
import { Button, cx, InlineError } from './ui';

/**
 * A lighter day, open to everyone: tired, sore, unwell or on a hard period day. The plan eases and today's sets stay
 * out of progression. For someone tracking their cycle in Sakhi (unlocked in this tab), period days get a gentle
 * prompt; the cycle day is worked out in the browser and the server only ever learns "lighter day".
 */
export function LightDayCard({ program, onChanged }: { program: TrainingProgram; onChanged: () => void }) {
  const user = useUser();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const light = Boolean(program.light_today);
  const sakhi = canOpenSakhi(user);
  const discreet = useDiscreet();
  const vault = useVaultSession(user.id);
  const session = sakhi ? vault : null;
  // After menopause, logged bleeding isn't a period: no cycle day here (the Cycle page points it to a doctor).
  const status = useAsync(() => (session ? api.herStatus().catch(() => null) : Promise.resolve(null)), [!!session]);
  const afterMenopause = status.data?.life_stage?.active && status.data.life_stage.kind === 'postmenopause';
  // Discreet mode: no cycle day or period wording on this shared page; the check-in energy nudge stays neutral.
  const cycle = session && !afterMenopause && !discreet ? cycleToday(session.data.periods, localToday()) : null;
  // Today's check-in from the vault, if there is one: drained or low energy brings the offer forward.
  const energy = session?.data.days?.[localToday()]?.energy;
  const lowEnergy = energy !== undefined && energy <= 2;
  if (!program.today_day && !light) return null;

  const toggle = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.lightDay(!light);
      onChanged();
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setBusy(false);
    }
  };

  const onPeriod = !light && cycle?.onPeriod;
  const nudge = !light && (onPeriod || lowEnergy);
  return (
    <section
      aria-label="Lighter day"
      className={cx(
        'rounded-3xl border border-line p-5 shadow-lift',
        light ? 'tone-lime bg-lime-soft' : nudge ? 'tone-moon bg-moon-soft' : 'card-sheen bg-surface',
      )}
    >
      <div className="flex flex-wrap items-center gap-4">
        <span
          className={cx(
            'flex size-11 shrink-0 items-center justify-center rounded-2xl text-night',
            light ? 'bg-lime' : nudge ? 'bg-moon' : 'bg-fg/80',
          )}
        >
          {onPeriod ? <Moon className="size-5" aria-hidden /> : <BatteryLow className="size-5" aria-hidden />}
        </span>
        <div className="min-w-0 flex-1">
          {cycle && (
            <p className="text-xs font-bold tracking-[0.14em] text-moon uppercase">
              {cycle.onPeriod ? `Period · day ${cycle.periodDay}` : `Cycle day ${cycle.day}`}
            </p>
          )}
          <p className="mt-0.5 font-extrabold">
            {light
              ? 'Lighter day on'
              : lowEnergy
                ? 'You checked in low on energy today'
                : onPeriod
                  ? 'Low on energy or crampy today?'
                  : 'Short on sleep, sore or unwell?'}
          </p>
          <p className="mt-1 text-sm text-muted">
            {light
              ? "Every exercise below is eased: about 10% less weight, one set fewer, more reps in reserve. Today's sets won't change your next loads."
              : onPeriod
                ? 'Make it a lighter day and every exercise eases, without counting against your progress. Feel strong? Train as planned: studies find only small differences across the cycle, and they vary from person to person.'
                : "Make it a lighter day: every exercise eases, and today's sets won't count against your progress."}
          </p>
        </div>
        <Button variant={light ? 'secondary' : 'primary'} size="sm" loading={busy} onClick={() => void toggle()}>
          {light ? 'Back to the full plan' : 'Make it a lighter day'}
        </Button>
      </div>
      <InlineError message={error} />
      {sakhi && !session && !discreet && (
        <p className="mt-3 text-xs text-muted">
          Track your cycle in{' '}
          <Link to="/her/cycle" className="font-bold text-moon underline underline-offset-2">
            Sakhi
          </Link>{' '}
          and unlock it to see your cycle day here. It's worked out on this device.
        </p>
      )}
    </section>
  );
}
