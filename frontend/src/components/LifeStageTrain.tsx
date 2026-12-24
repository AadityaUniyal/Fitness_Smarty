import { Baby, Bone, Sparkles } from 'lucide-react';
import { Link } from 'react-router-dom';
import { canOpenSakhi } from '@/her/eligibility';
import { api } from '@/lib/api';
import { useUser } from '@/lib/auth';
import { formatLong } from '@/lib/dates';
import { DISCREET_NAME, useDiscreet } from '@/lib/discreet';
import type { TrainingProgram } from '@/lib/types';
import { useAsync } from '@/lib/useAsync';

/**
 * Life-stage notes on Train, from what the user set in Sakhi's Stage page: getting back to training in the year
 * after birth (the plan itself is eased on the server), and strength for bone health around menopause.
 */
export function LifeStageTrainCard({ program }: { program: TrainingProgram }) {
  const user = useUser();
  const sakhi = canOpenSakhi(user);
  const status = useAsync(() => (sakhi ? api.herStatus() : Promise.resolve(null)), [sakhi]);
  const discreet = useDiscreet();
  const back = program.after_birth;
  if (back && !(back.phase === 'done' && back.running_ok)) {
    // Discreet mode: say the plan is eased, not why; the reason is a tap away in the women's section.
    if (discreet && back.phase !== 'done') {
      return (
        <Shell icon={<Sparkles className="size-5" aria-hidden />} eyebrow="Your plan" title="Eased for now">
          <p>
            More reps in reserve and a set fewer for a while.{' '}
            <Link to="/her/stage" className="font-bold text-moon underline underline-offset-2">
              Details in {DISCREET_NAME}
            </Link>
          </p>
        </Shell>
      );
    }
    if (!discreet) return <AfterBirth program={program} />;
  }
  const kind = status.data?.life_stage?.active ? status.data.life_stage.kind : null;
  if (kind === 'perimenopause' || kind === 'postmenopause') return <Bones program={program} discreet={discreet} />;
  return null;
}

function Shell({
  icon,
  eyebrow,
  title,
  children,
}: {
  icon: React.ReactNode;
  eyebrow: string;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section aria-label={eyebrow} className="tone-moon rounded-3xl border border-line bg-moon-soft p-5 shadow-lift">
      <div className="flex items-start gap-4">
        <span className="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-moon text-night">{icon}</span>
        <div className="min-w-0 flex-1">
          <p className="text-xs font-bold tracking-[0.14em] text-moon uppercase">{eyebrow}</p>
          <p className="mt-0.5 font-extrabold">{title}</p>
          <div className="mt-1 space-y-2 text-sm text-muted">{children}</div>
        </div>
      </div>
    </section>
  );
}

function AfterBirth({ program }: { program: TrainingProgram }) {
  const back = program.after_birth!;
  const weeks = back.weeks_since_birth;
  const eyebrow = `${weeks} week${weeks === 1 ? '' : 's'} since the birth`;
  const running = back.running_ok ? null : (
    <p>
      Running and other high-impact exercise: not before {formatLong(back.running_from)} (12 weeks after the birth), and
      a pelvic health check first is a good idea.
    </p>
  );
  if (back.phase === 'recovery') {
    return (
      <Shell icon={<Baby className="size-5" aria-hidden />} eyebrow={eyebrow} title="Gentle until your postnatal check">
        <p>
          Walking, gentle stretches and pelvic floor exercises are fine as soon as you feel up to it after a
          straightforward birth. The plan below is eased (more reps in reserve, a set fewer), but get the go-ahead at
          your postnatal check before lifting, especially after a caesarean.
        </p>
        <p>
          Been cleared?{' '}
          <Link to="/her/stage" className="font-bold text-moon underline underline-offset-2">
            Add the date in Sakhi
          </Link>{' '}
          and the plan eases you in for 6 weeks from it.
        </p>
        {running}
      </Shell>
    );
  }
  if (back.phase === 'rebuild') {
    return (
      <Shell
        icon={<Baby className="size-5" aria-hidden />}
        eyebrow={eyebrow}
        title={`Week ${back.week} of 6: easing back in`}
      >
        <p>
          Every exercise has 2 more reps in reserve and a set fewer. Lifts you last did before the birth start at about
          70% of that weight, then the usual rule takes over from what you log now. Stop and ask your doctor if anything
          hurts, leaks or feels heavy below.
        </p>
        {running}
      </Shell>
    );
  }
  return (
    <Shell icon={<Baby className="size-5" aria-hidden />} eyebrow={eyebrow} title="Back to your usual plan">
      {running}
    </Shell>
  );
}

function Bones({ program, discreet }: { program: TrainingProgram; discreet: boolean }) {
  const days = program.sessions.length;
  return (
    <Shell
      icon={<Bone className="size-5" aria-hidden />}
      eyebrow="Strength and bones"
      title="Lifting helps protect your bones now"
    >
      <p>
        {discreet
          ? 'The NHS advises weight-bearing, strengthening and balance exercise to help prevent osteoporosis.'
          : 'The NHS lists menopause as a risk factor for osteoporosis, and advises weight-bearing, strengthening and balance exercise to help prevent it.'}{' '}
        The WHO recommends muscle-strengthening on 2 or more days a week for adults.
      </p>
      <p>
        {days >= 2
          ? `Your plan has ${days} strength days a week, which meets that.`
          : `Your plan has ${days} strength day a week. A second day would meet the WHO's 2.`}{' '}
        Single-leg moves such as step-ups and split squats train balance too.
      </p>
    </Shell>
  );
}
