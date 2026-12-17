import { Camera, Check, Dumbbell, Flame, Moon, TrendingDown } from 'lucide-react';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { ActivityRings } from '@/components/ActivityRings';
import { CountUp, prefersReducedMotion } from '@/components/motion';
import { cx } from '@/components/ui';

/** "A day with Smarty": the section pins while you scroll, a clock runs down the rail, and the phone's screen
 * changes with each moment of the day. With reduced motion it is a plain list. Screens are illustrations. */

interface Beat {
  time: string;
  kicker: string;
  title: string;
  body: string;
  glow: string;
  screen: (active: boolean) => ReactNode;
}

const BEATS: Beat[] = [
  {
    time: '6:45 AM',
    kicker: 'Your split, your days',
    title: 'Wake up to a plan',
    body: 'Full body, upper/lower, push-pull-legs or a bro split, on the weekdays you choose. Smarty fills each day from over 60 exercises that fit your kit and your experience.',
    glow: 'rgb(198 244 50 / 0.22)',
    screen: (active) => <WeekScreen active={active} />,
  },
  {
    time: '1:10 PM',
    kicker: 'Mess lunch',
    title: 'Snap the thali',
    body: 'Take a photo, or type it the way you’d say it: “2 roti, ek katori dal”. Smarty names each dish, works out the katori and the plate, and you check it before it counts.',
    glow: 'rgb(255 92 168 / 0.22)',
    screen: (active) => <PhotoScreen active={active} />,
  },
  {
    time: '7:30 PM',
    kicker: 'Gym',
    title: 'Lift. Log. Burn.',
    body: 'Every set comes with a weight, worked out from how hard your last session felt. Finish an exercise and see roughly what it burned.',
    glow: 'rgb(91 132 255 / 0.25)',
    screen: (active) => <LiftScreen active={active} />,
  },
  {
    time: '10:00 PM',
    kicker: 'Wind down',
    title: 'Close the rings',
    body: 'Food, protein and training, in three rings. Logged on a train with no signal? It saves on the phone and syncs once you’re back.',
    glow: 'rgb(198 244 50 / 0.18)',
    screen: (active) => <RingsScreen active={active} />,
  },
  {
    time: 'Monday',
    kicker: 'Every week',
    title: 'It adapts',
    body: 'Smarty sets your weight trend against what you ate, estimates what you really burn, and resets next week’s target, showing how sure it is.',
    glow: 'rgb(255 196 61 / 0.2)',
    screen: (active) => <AdaptScreen active={active} />,
  },
];

/** 0 at the moment the section pins, 1 when it unpins. */
function usePinnedProgress<T extends HTMLElement>() {
  const ref = useRef<T | null>(null);
  const [progress, setProgress] = useState(0);
  useEffect(() => {
    let frame = 0;
    const measure = () => {
      frame = 0;
      const el = ref.current;
      if (!el) return;
      const rect = el.getBoundingClientRect();
      const travel = rect.height - window.innerHeight;
      setProgress(travel > 0 ? Math.min(1, Math.max(0, -rect.top / travel)) : 0);
    };
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(measure);
    };
    measure();
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('resize', onScroll);
    };
  }, []);
  return { ref, progress };
}

export function DayStory() {
  if (prefersReducedMotion()) return <StaticStory />;
  return <PinnedStory />;
}

function PinnedStory() {
  const { ref, progress } = usePinnedProgress<HTMLElement>();
  const active = Math.min(BEATS.length - 1, Math.floor(progress * BEATS.length));
  const beat = BEATS[active];
  return (
    <section
      ref={ref}
      id="day"
      aria-label="A day with Smarty"
      className="relative border-b border-line"
      style={{ height: `${BEATS.length * 90 + 40}svh` }}
    >
      <div className="sticky top-0 flex h-[100svh] items-center overflow-hidden">
        <div
          className="pointer-events-none absolute inset-0 transition-[background] duration-700"
          style={{ background: `radial-gradient(60% 55% at 70% 50%, ${beat.glow}, transparent 70%)` }}
          aria-hidden
        />
        <div className="relative mx-auto grid w-full max-w-6xl items-center gap-6 px-4 pt-20 sm:px-6 lg:grid-cols-[auto_1fr_1fr] lg:gap-12 lg:pt-0">
          <Rail progress={progress} active={active} />
          <div className="relative min-h-[15rem] sm:min-h-[14rem] lg:min-h-[20rem]">
            {BEATS.map((b, i) => (
              <div
                key={b.time}
                aria-hidden={i !== active}
                className={cx(
                  'absolute inset-0 transition-all duration-700 ease-[cubic-bezier(0.22,1,0.36,1)]',
                  i === active ? 'translate-y-0 opacity-100' : i < active ? '-translate-y-8 opacity-0' : 'translate-y-8 opacity-0',
                )}
              >
                <p className="text-xs font-bold tracking-[0.3em] text-lime uppercase">
                  {b.time} · {b.kicker}
                </p>
                <h2 className="font-display mt-3 text-[2.6rem] leading-none sm:text-7xl">{b.title}</h2>
                <p className="mt-3 max-w-md text-[15px] leading-relaxed text-muted sm:mt-4 sm:text-lg">{b.body}</p>
              </div>
            ))}
          </div>
          <Phone>
            {BEATS.map((b, i) => (
              <div
                key={b.time}
                aria-hidden={i !== active}
                className={cx(
                  'absolute inset-0 p-4 transition-all duration-700 ease-[cubic-bezier(0.22,1,0.36,1)]',
                  i === active ? 'scale-100 opacity-100' : i < active ? 'scale-95 opacity-0 -translate-x-6' : 'scale-95 opacity-0 translate-x-6',
                )}
              >
                {b.screen(i === active)}
              </div>
            ))}
          </Phone>
        </div>
        <p className="absolute right-4 bottom-4 text-[10px] font-bold tracking-widest text-muted/70 uppercase sm:right-6">
          Screens are illustrations
        </p>
      </div>
    </section>
  );
}

function StaticStory() {
  return (
    <section id="day" aria-label="A day with Smarty" className="border-b border-line px-4 py-20 sm:px-6">
      <div className="mx-auto max-w-6xl space-y-16">
        {BEATS.map((b) => (
          <div key={b.time} className="grid items-center gap-8 lg:grid-cols-2">
            <div>
              <p className="text-xs font-bold tracking-[0.3em] text-lime uppercase">
                {b.time} · {b.kicker}
              </p>
              <h2 className="font-display mt-3 text-5xl sm:text-6xl">{b.title}</h2>
              <p className="mt-4 max-w-md text-lg leading-relaxed text-muted">{b.body}</p>
            </div>
            <Phone>
              <div className="absolute inset-0 p-4">{b.screen(true)}</div>
            </Phone>
          </div>
        ))}
      </div>
    </section>
  );
}

/** The clock down the side: a line that fills as the day passes, a dot per moment. */
function Rail({ progress, active }: { progress: number; active: number }) {
  return (
    <ol className="relative hidden h-[22rem] flex-col justify-between lg:flex" aria-label="Time of day">
      <span className="absolute inset-y-[0.45rem] left-[1.0rem] w-0.5 bg-line" aria-hidden />
      <span
        className="absolute top-[0.45rem] left-[1.0rem] w-0.5 bg-lime"
        style={{ height: `calc((100% - 0.9rem) * ${progress})` }}
        aria-hidden
      />
      {BEATS.map((b, i) => (
        <li key={b.time} className="relative flex items-center gap-3">
          <span
            className={cx(
              'size-[0.9rem] rounded-full border-2 transition-all duration-500',
              i <= active ? 'border-lime bg-lime' : 'border-line bg-bg',
              i === active && 'scale-150 shadow-[0_0_0_6px_rgb(198_244_50/0.18)]',
            )}
            style={{ marginLeft: '0.6rem' }}
          />
          <span
            className={cx(
              'text-xs font-extrabold tracking-wider uppercase transition-colors',
              i === active ? 'text-fg' : 'text-muted',
            )}
          >
            {b.time}
          </span>
        </li>
      ))}
    </ol>
  );
}

function Phone({ children }: { children: ReactNode }) {
  return (
    <div className="relative mx-auto h-[min(29rem,52svh)] w-[min(17.5rem,72vw)] shrink-0 rounded-[2.6rem] border border-white/15 bg-[#0e0e10] p-2.5 shadow-[0_40px_80px_-30px_rgb(0_0_0/0.9)] lg:h-[34rem] lg:w-[19rem]">
      <div className="relative h-full overflow-hidden rounded-[2.1rem] bg-bg">
        <div className="absolute top-2 left-1/2 z-10 h-5 w-24 -translate-x-1/2 rounded-full bg-black" aria-hidden />
        <div className="absolute inset-x-0 top-8 bottom-0">{children}</div>
      </div>
    </div>
  );
}

// ── Screens (illustrations, not live data) ───────────────────────────────────

function ScreenTitle({ children }: { children: ReactNode }) {
  return <p className="text-[10px] font-extrabold tracking-[0.25em] text-muted uppercase">{children}</p>;
}

const WEEK = [
  ['Mon', 'Chest'],
  ['Tue', 'Back'],
  ['Wed', 'Legs'],
  ['Thu', 'Shoulders'],
  ['Fri', 'Arms'],
  ['Sat', ''],
  ['Sun', ''],
];

function WeekScreen({ active }: { active: boolean }) {
  return (
    <div>
      <ScreenTitle>This week · bro split</ScreenTitle>
      <p className="font-display mt-1 text-3xl">Your trainer</p>
      <div className="mt-3 grid grid-cols-7 gap-1">
        {WEEK.map(([day, name], i) => (
          <div
            key={day}
            className={cx(
              'flex h-14 flex-col items-center justify-center gap-0.5 rounded-xl border text-center transition-all duration-500',
              i === 0 ? 'border-lime bg-lime text-night' : name ? 'border-line bg-surface' : 'border-line/40 text-muted',
              active ? 'translate-y-0 opacity-100' : 'translate-y-3 opacity-0',
            )}
            style={{ transitionDelay: active ? `${150 + i * 70}ms` : '0ms' }}
          >
            <span className="text-[8px] font-extrabold uppercase">{day}</span>
            {name ? (
              <span className="text-[7.5px] leading-tight font-bold">{name}</span>
            ) : (
              <Moon className="size-2.5 opacity-60" aria-hidden />
            )}
          </div>
        ))}
      </div>
      <div className="mt-4 rounded-2xl border border-line bg-surface p-3">
        <p className="flex items-center gap-2 text-sm font-extrabold">
          <Dumbbell className="size-4 text-lime" aria-hidden /> Chest
        </p>
        <ul className="mt-2 space-y-1.5 text-[11px]">
          {['Barbell bench press', 'Incline barbell bench press', 'Cable fly', 'Dumbbell bench press', 'Cable triceps pushdown'].map(
            (x, i) => (
              <li
                key={x}
                className={cx('flex justify-between transition-all duration-500', active ? 'opacity-100' : 'opacity-0')}
                style={{ transitionDelay: active ? `${600 + i * 90}ms` : '0ms' }}
              >
                <span className="font-semibold">{x}</span>
                <span className="text-muted">3 × 8-12</span>
              </li>
            ),
          )}
        </ul>
        <p className="mt-3 flex gap-1.5 text-[10px] font-bold">
          <span className="rounded-full bg-sun px-2 py-0.5 text-night">about 55 min</span>
          <span className="rounded-full bg-pink px-2 py-0.5 text-night">about 160 kcal</span>
        </p>
      </div>
    </div>
  );
}

const THALI = [
  { name: 'Dal tadka', amount: '1 katori', kcal: 150, color: '#f4b63d', x: 34, y: 30 },
  { name: 'Rice', amount: '1 plate', kcal: 205, color: '#f3f3ef', x: 64, y: 62 },
  { name: 'Roti', amount: '2 pieces', kcal: 146, color: '#d9a35b', x: 30, y: 66 },
  { name: 'Aloo sabzi', amount: '1 katori', kcal: 130, color: '#e6c34d', x: 66, y: 30 },
];

function PhotoScreen({ active }: { active: boolean }) {
  return (
    <div>
      <ScreenTitle>Log food · photo</ScreenTitle>
      <div className="relative mt-2 aspect-[4/3] overflow-hidden rounded-2xl bg-[#3b2a1d]">
        <svg viewBox="0 0 100 100" className="absolute inset-0 h-full w-full" aria-hidden>
          <ellipse cx="50" cy="50" rx="46" ry="44" fill="#c9ccd1" />
          <ellipse cx="50" cy="50" rx="41" ry="39" fill="#dfe2e6" />
          {THALI.map((t) => (
            <g key={t.name}>
              <circle cx={t.x} cy={t.y} r="13" fill="#b8bcc2" />
              <circle cx={t.x} cy={t.y} r="11" fill={t.color} />
            </g>
          ))}
        </svg>
        {THALI.map((t, i) => (
          <span
            key={t.name}
            className={cx(
              'absolute -translate-x-1/2 -translate-y-1/2 rounded-full bg-night/85 px-1.5 py-0.5 text-[8px] font-bold text-lime transition-all duration-500',
              active ? 'scale-100 opacity-100' : 'scale-50 opacity-0',
            )}
            style={{ left: `${t.x}%`, top: `${t.y}%`, transitionDelay: active ? `${900 + i * 150}ms` : '0ms' }}
          >
            {t.name}
          </span>
        ))}
        {active && <span className="scan-line absolute inset-x-0 h-8" aria-hidden />}
        <span className="absolute top-2 left-2 flex items-center gap-1 rounded-full bg-night/80 px-2 py-0.5 text-[9px] font-bold">
          <Camera className="size-3" aria-hidden /> Snap your plate
        </span>
      </div>
      <ul className="mt-3 space-y-1.5">
        {THALI.map((t, i) => (
          <li
            key={t.name}
            className={cx(
              'flex items-center justify-between rounded-xl border border-line bg-surface px-3 py-1.5 text-[11px] transition-all duration-500',
              active ? 'translate-x-0 opacity-100' : 'translate-x-4 opacity-0',
            )}
            style={{ transitionDelay: active ? `${1300 + i * 120}ms` : '0ms' }}
          >
            <span>
              <span className="font-bold">{t.name}</span> <span className="text-muted">· {t.amount}</span>
            </span>
            <span className="font-bold tabular-nums">{t.kcal} kcal</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function LiftScreen({ active }: { active: boolean }) {
  const sets = ['60 kg × 8', '60 kg × 8', '60 kg × 7'];
  return (
    <div>
      <ScreenTitle>Chest · today</ScreenTitle>
      <p className="font-display mt-1 text-3xl">Bench press</p>
      <p className="text-[11px] text-muted">3 sets of 8-12 · stop with 2 in reserve</p>
      <div className="mt-3 rounded-xl border border-line bg-surface px-3 py-2 text-[11px]">
        <strong>Today: 60 kg × 8.</strong> Last time had 3 in reserve, so 2.5 kg more.
      </div>
      <ul className="mt-3 space-y-1.5">
        {sets.map((s, i) => (
          <li
            key={i}
            className={cx(
              'flex items-center justify-between rounded-xl border px-3 py-2 text-xs tabular-nums transition-colors duration-500',
              active ? 'border-lime/50 bg-lime/10' : 'border-line bg-surface',
            )}
            style={{ transitionDelay: active ? `${500 + i * 450}ms` : '0ms' }}
          >
            <span className="font-bold text-muted">Set {i + 1}</span>
            <span className="font-bold">{s}</span>
            <Check
              className={cx('size-4 text-lime transition-all duration-300', active ? 'scale-100 opacity-100' : 'scale-0 opacity-0')}
              style={{ transitionDelay: active ? `${650 + i * 450}ms` : '0ms' }}
              aria-hidden
            />
          </li>
        ))}
      </ul>
      <div className="mt-4 flex items-center gap-3 rounded-2xl bg-lime p-3 text-night">
        <Flame className={cx('size-7', active && 'animate-flicker')} aria-hidden />
        <div>
          <p className="font-display text-3xl leading-none">
            {active ? <CountUp value={164} duration={1800} /> : 0} <span className="text-base">kcal</span>
          </p>
          <p className="text-[10px] font-bold">burned lifting today · already in your target</p>
        </div>
      </div>
    </div>
  );
}

function RingsScreen({ active }: { active: boolean }) {
  const k = active ? 1 : 0;
  return (
    <div className="flex h-full flex-col">
      <ScreenTitle>Today</ScreenTitle>
      <p className="font-display mt-1 text-3xl">Namaste, Aarav</p>
      <div className="mt-4 flex justify-center">
        <ActivityRings
          size={150}
          rings={[
            { key: 'eat', label: 'Eat', value: 2010 * k, goal: 2100, unit: 'kcal', color: '#c6f432', overIsBad: true },
            { key: 'protein', label: 'Protein', value: 132 * k, goal: 140, unit: 'g', color: '#ff5ca8' },
            { key: 'train', label: 'Train', value: 4 * k, goal: 5, unit: 'sessions', color: '#5b84ff' },
          ]}
        >
          <span className="font-display text-2xl">90</span>
          <span className="text-[8px] font-bold tracking-widest uppercase opacity-80">kcal left</span>
        </ActivityRings>
      </div>
    </div>
  );
}

function AdaptScreen({ active }: { active: boolean }) {
  // An illustrative weight trend: daily noise around a steady loss.
  const points = [80.6, 80.9, 80.2, 80.5, 79.9, 80.3, 79.6, 79.8, 79.3, 79.7, 79.1, 79.2, 78.8, 79.0];
  const x = (i: number) => 6 + (i * 88) / (points.length - 1);
  const y = (w: number) => 10 + ((81.2 - w) / 2.8) * 70;
  const trend = points.map((_, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)} ${y(80.7 - i * 0.135).toFixed(1)}`).join(' ');
  return (
    <div>
      <ScreenTitle>Coach · Monday</ScreenTitle>
      <p className="font-display mt-1 text-3xl">New week, new target</p>
      <div className="mt-3 rounded-2xl border border-line bg-surface p-2">
        <svg viewBox="0 0 100 90" className="h-36 w-full" aria-hidden>
          {points.map((w, i) => (
            <circle
              key={i}
              cx={x(i)}
              cy={y(w)}
              r="1.6"
              fill="#a3a3aa"
              className="transition-opacity duration-300"
              style={{ opacity: active ? 1 : 0, transitionDelay: active ? `${i * 60}ms` : '0ms' }}
            />
          ))}
          <path
            d={trend}
            fill="none"
            stroke="#c6f432"
            strokeWidth="2"
            strokeLinecap="round"
            pathLength={1}
            strokeDasharray="1"
            style={{
              strokeDashoffset: active ? 0 : 1,
              transition: active ? 'stroke-dashoffset 1.4s cubic-bezier(0.22,1,0.36,1) 0.9s' : 'none',
            }}
          />
        </svg>
        <p className="flex items-center gap-1 px-1 text-[10px] font-bold text-muted">
          <TrendingDown className="size-3 text-lime" aria-hidden /> Trend −0.45 kg a week · dots are daily weigh-ins
        </p>
      </div>
      <div
        className={cx(
          'mt-3 rounded-2xl bg-blue-soft p-3 text-[11px] transition-all duration-500',
          active ? 'translate-y-0 opacity-100' : 'translate-y-3 opacity-0',
        )}
        style={{ transitionDelay: active ? '1.9s' : '0ms' }}
      >
        <p className="font-display text-2xl text-fg">2,050 kcal</p>
        <p className="text-muted">You burn about 2,560 a day (± 150), so this keeps your steady loss.</p>
      </div>
    </div>
  );
}
