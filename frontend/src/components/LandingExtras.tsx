import { Flame, Moon, Plus, Sparkles } from 'lucide-react';
import { useEffect, useRef, useState, type CSSProperties, type MouseEvent, type ReactNode } from 'react';
import { CountUp, Reveal, prefersReducedMotion, usePinnedProgress, useScrollProgress } from '@/components/motion';
import { cx } from '@/components/ui';

// ── Split showcase: the section pins and the cards slide sideways as you scroll down ─────────────────────────

const WEEK = ['M', 'T', 'W', 'T', 'F', 'S', 'S'];
interface SplitCard {
  name: string;
  tag: string;
  body: string;
  days: (string | null)[]; // one per weekday, null = rest
  color: string;
}
// Each week is a real output of the program builder for that split and day count (default weekdays).
const SPLIT_CARDS: SplitCard[] = [
  {
    name: 'Full body',
    tag: '2-4 days',
    body: 'Every muscle each session. The classic start for beginners.',
    days: ['Full A', null, 'Full B', null, 'Full C', null, null],
    color: '#d4ff3a',
  },
  {
    name: 'Upper / lower',
    tag: '2, 3, 4 or 6 days',
    body: 'Upper body one day, legs the next: each muscle twice a week.',
    days: ['Upper', 'Lower', null, 'Upper', 'Lower', null, null],
    color: '#5b84ff',
  },
  {
    name: 'Push / pull / legs',
    tag: '3 or 6 days',
    body: 'Pressing, pulling and legs on their own days.',
    days: ['Push', 'Pull', 'Legs', 'Push', 'Pull', 'Legs', null],
    color: '#ff4f9a',
  },
  {
    name: 'Bro split',
    tag: '4 or 5 days',
    body: 'A day for each body part, with enough weekly sets to count.',
    days: ['Chest', 'Back', 'Legs', 'Shldrs', 'Arms', null, null],
    color: '#ffc53d',
  },
];

export function SplitShowcase() {
  const reduced = prefersReducedMotion();
  const { ref, progress } = usePinnedProgress<HTMLElement>();
  const track = useRef<HTMLDivElement | null>(null);
  const [overflow, setOverflow] = useState(0);
  useEffect(() => {
    const measure = () => {
      const el = track.current;
      if (el) setOverflow(Math.max(0, el.scrollWidth - window.innerWidth + 32));
    };
    measure();
    window.addEventListener('resize', measure);
    return () => window.removeEventListener('resize', measure);
  }, []);

  const cards = (
    <>
      {SPLIT_CARDS.map((c, i) => (
        <SplitTile key={c.name} card={c} index={i} />
      ))}
      <BuildYourOwn />
    </>
  );

  if (reduced) {
    return (
      <section aria-label="Training splits" className="border-b border-line px-4 py-24 sm:px-6">
        <div className="mx-auto max-w-6xl">
          <ShowcaseHeading />
          <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{cards}</div>
        </div>
      </section>
    );
  }
  return (
    <section ref={ref} aria-label="Training splits" className="relative border-b border-line" style={{ height: '320svh' }}>
      <div className="sticky top-0 flex h-[100svh] flex-col justify-center overflow-hidden pt-16">
        <div className="mx-auto w-full max-w-6xl px-4 sm:px-6">
          <ShowcaseHeading />
        </div>
        <div
          ref={track}
          className="mt-8 flex w-max items-start gap-5 px-4 will-change-transform sm:px-[max(1.5rem,calc((100vw-72rem)/2+1.5rem))]"
          style={{ transform: `translate3d(${-progress * overflow}px,0,0)` }}
        >
          {cards}
        </div>
        <div className="mx-auto mt-8 h-1 w-40 overflow-hidden rounded-full bg-white/10" aria-hidden>
          <div className="h-full rounded-full bg-lime" style={{ width: `${Math.max(8, progress * 100)}%` }} />
        </div>
      </div>
    </section>
  );
}

function ShowcaseHeading() {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div>
        <p className="text-xs font-bold tracking-[0.3em] text-lime uppercase">Your split, your days</p>
        <h2 className="font-display mt-3 text-5xl sm:text-7xl">Train the way you like</h2>
      </div>
      <p className="max-w-sm text-[15px] leading-relaxed text-muted">
        Pick a split and the weekdays you train. Smarty fills each day from 67 exercises that fit your kit.
      </p>
    </div>
  );
}

function SplitTile({ card, index }: { card: SplitCard; index: number }) {
  return (
    <Spotlight
      className="w-[min(20rem,78vw)] shrink-0 rounded-[2rem] border border-line bg-surface p-6"
      color={card.color}
    >
      <div className="flex items-center justify-between">
        <span
          className="font-display flex size-11 items-center justify-center rounded-2xl text-xl text-night"
          style={{ background: card.color }}
        >
          0{index + 1}
        </span>
        <span className="rounded-full border border-line px-3 py-1 text-xs font-bold text-muted">{card.tag}</span>
      </div>
      <h3 className="font-display mt-6 text-4xl">{card.name}</h3>
      <p className="mt-2 min-h-[3rem] text-[15px] leading-relaxed text-muted">{card.body}</p>
      <div className="mt-5 grid grid-cols-7 gap-1">
        {card.days.map((d, i) => (
          <div
            key={i}
            className={cx(
              'flex h-16 flex-col items-center justify-center gap-1 rounded-xl text-center',
              d ? 'text-night' : 'border border-line/60 text-muted',
            )}
            style={d ? { background: card.color } : undefined}
          >
            <span className="text-[9px] font-extrabold">{WEEK[i]}</span>
            {d ? (
              <span className="text-[8.5px] leading-tight font-bold">{d}</span>
            ) : (
              <Moon className="size-3 opacity-60" aria-hidden />
            )}
          </div>
        ))}
      </div>
    </Spotlight>
  );
}

function BuildYourOwn() {
  const picks = ['Incline dumbbell press', 'Arnold press', 'Cable fly'];
  return (
    <Spotlight
      className="w-[min(20rem,78vw)] shrink-0 rounded-[2rem] border border-lime/40 bg-lime-soft p-6"
      color="#d4ff3a"
    >
      <div className="flex items-center justify-between">
        <span className="flex size-11 items-center justify-center rounded-2xl bg-lime text-night">
          <Sparkles className="size-5" aria-hidden />
        </span>
        <span className="rounded-full bg-lime px-3 py-1 text-xs font-extrabold text-night">New</span>
      </div>
      <h3 className="font-display mt-6 text-4xl">Build your own</h3>
      <p className="mt-2 min-h-[3rem] text-[15px] leading-relaxed text-muted">
        Name each day and pick every exercise. Smarty still sets the weights.
      </p>
      <div className="mt-5 rounded-2xl border border-line bg-bg/70 p-3">
        <p className="text-xs font-extrabold tracking-wider text-lime uppercase">Day 1 · Push</p>
        <ol className="mt-2 space-y-1.5 text-[13px]">
          {picks.map((p, i) => (
            <li key={p} className="flex items-center gap-2 rounded-lg bg-surface px-2.5 py-1.5 font-semibold">
              <span className="text-muted tabular-nums">{i + 1}</span> {p}
            </li>
          ))}
          <li className="flex items-center gap-2 rounded-lg border border-dashed border-fg/20 px-2.5 py-1.5 text-muted">
            <Plus className="size-3.5" aria-hidden /> Add an exercise
          </li>
        </ol>
      </div>
    </Spotlight>
  );
}

// ── Streak wall: a training calendar that fills in as it scrolls past ────────────────────────────────────────

const WALL_WEEKS = 18;
// An illustrative training pattern: Mon/Wed/Fri most weeks, a few extras and a couple of missed days.
const WALL = Array.from({ length: WALL_WEEKS * 7 }, (_, i) => {
  const week = Math.floor(i / 7);
  const day = i % 7;
  const planned = day === 0 || day === 2 || day === 4;
  const skipped = (week === 3 && day === 2) || (week === 9 && day === 4);
  const extra = day === 5 && week % 4 === 1;
  if ((planned && !skipped) || extra) return 1 + ((week * 7 + day * 3) % 4);
  return 0;
});
// The numbers beside the wall are counted from it, so the illustration agrees with itself.
const WALL_SESSIONS = WALL.filter(Boolean).length;
const WALL_STREAK = (() => {
  let streak = 0;
  for (let w = WALL_WEEKS - 1; w >= 0; w--) {
    if (WALL.slice(w * 7, w * 7 + 7).filter(Boolean).length < 3) break;
    streak += 1;
  }
  return streak;
})();
const FILLS = ['bg-white/[0.06]', 'bg-lime/35', 'bg-lime/55', 'bg-lime/80', 'bg-lime'];

export function StreakWall() {
  const { ref, progress } = useScrollProgress<HTMLElement>();
  // Fill from the left while the section crosses the middle of the screen.
  const filled = Math.round(Math.min(1, Math.max(0, (progress - 0.15) / 0.45)) * WALL.length);
  return (
    <section ref={ref} aria-label="Workout history" className="relative overflow-hidden border-b border-line px-4 py-24 sm:px-6">
      <div className="mx-auto grid max-w-6xl items-center gap-12 lg:grid-cols-[1fr_1.2fr]">
        <div>
          <Reveal>
            <p className="text-xs font-bold tracking-[0.3em] text-lime uppercase">History</p>
            <h2 className="font-display mt-3 text-5xl sm:text-7xl">Every set, on the record</h2>
          </Reveal>
          <Reveal delay={100}>
            <p className="mt-5 max-w-md text-lg leading-relaxed text-muted">
              A calendar of the days you trained, a streak of full weeks, sets per muscle against your usual, and
              each session with its best set.
            </p>
          </Reveal>
          <Reveal delay={180} className="mt-8 flex flex-wrap gap-3">
            <div className="flex items-center gap-3 rounded-2xl bg-lime px-5 py-3 text-night">
              <Flame className="size-7" aria-hidden />
              <p className="font-display text-4xl leading-none">
                <CountUp value={WALL_STREAK} duration={1600} /> <span className="text-lg">week streak</span>
              </p>
            </div>
            <div className="rounded-2xl border border-line bg-surface px-5 py-3">
              <p className="font-display text-4xl leading-none">
                <CountUp value={WALL_SESSIONS} duration={1600} /> <span className="text-lg text-muted">sessions</span>
              </p>
            </div>
          </Reveal>
        </div>
        <Reveal variant="scale" delay={120}>
          <div className="device-glow relative rounded-[2rem] border border-line bg-surface p-5 sm:p-6">
            <p className="mb-4 flex items-center justify-between text-xs font-bold tracking-[0.2em] text-muted uppercase">
              Last {WALL_WEEKS} weeks <span>Illustration</span>
            </p>
            <div
              className="grid grid-flow-col gap-1 sm:gap-1.5"
              style={{ gridTemplateRows: 'repeat(7, minmax(0, 1fr))' }}
              aria-hidden
            >
              {WALL.map((level, i) => (
                <span
                  key={i}
                  className={cx(
                    'aspect-square rounded-[4px] transition-all duration-500',
                    i < filled ? FILLS[level] : 'bg-white/[0.04]',
                    i < filled && level > 0 && 'scale-100',
                  )}
                />
              ))}
            </div>
            <div className="mt-5 grid grid-cols-3 gap-2 text-center text-xs font-bold">
              {[
                ['Chest', 0.8],
                ['Back', 1],
                ['Legs', 0.65],
              ].map(([m, v]) => (
                <div key={m as string} className="rounded-xl bg-bg/60 p-2">
                  <p className="text-muted">{m}</p>
                  <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-white/10">
                    <div
                      className="h-full rounded-full bg-lime transition-[width] duration-1000"
                      style={{ width: `${(filled / WALL.length) * (v as number) * 100}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>
        </Reveal>
      </div>
    </section>
  );
}

// ── Spotlight: a soft glow that follows the pointer across a card ───────────────────────────────────────────

export function Spotlight({
  children,
  className,
  color = '#d4ff3a',
  style,
}: {
  children: ReactNode;
  className?: string;
  color?: string;
  style?: CSSProperties;
}) {
  const onMove = (e: MouseEvent<HTMLDivElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    e.currentTarget.style.setProperty('--x', `${e.clientX - r.left}px`);
    e.currentTarget.style.setProperty('--y', `${e.clientY - r.top}px`);
  };
  return (
    <div
      onMouseMove={onMove}
      className={cx('spotlight relative overflow-hidden transition-transform duration-300 hover:-translate-y-1', className)}
      style={{ '--spot': color, ...style } as CSSProperties}
    >
      {children}
    </div>
  );
}
