import { useEffect, useState } from 'react';
import { daysBetween, type NextPeriod } from './cycle/predict';

/**
 * Where today sits in the cycle, drawn like Smarty's goal rings: the arc runs from the last period's start to
 * today, and the brighter band near the end of the track is the window the next period likely falls in.
 */
export function CycleRing({ next, today, size = 176 }: { next: NextPeriod; today: string; size?: number }) {
  const day = daysBetween(next.lastStart, today) + 1;
  const length = Math.max(daysBetween(next.lastStart, next.likely), 1);
  const from = daysBetween(next.lastStart, next.p50.from);
  const to = daysBetween(next.lastStart, next.p50.to);
  // The track spans the likely cycle, or longer when the range or today runs past it.
  const span = Math.max(length, to, day);
  const late = today > next.p80.to;

  const stroke = Math.round(size * 0.09);
  const r = size / 2 - stroke / 2;
  const c = 2 * Math.PI * r;
  const share = (n: number) => Math.min(Math.max(n / span, 0), 1);

  const [shown, setShown] = useState(0);
  useEffect(() => {
    const frame = requestAnimationFrame(() => setShown(share(day)));
    return () => cancelAnimationFrame(frame);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [day, span]);

  const windowStart = share(from);
  const windowLength = Math.max(share(to) - windowStart, 0.02);
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-hidden>
        <g transform={`rotate(-90 ${size / 2} ${size / 2})`}>
          <circle
            cx={size / 2}
            cy={size / 2}
            r={r}
            fill="none"
            stroke="#b69cff"
            strokeOpacity={0.16}
            strokeWidth={stroke}
          />
          <circle
            cx={size / 2}
            cy={size / 2}
            r={r}
            fill="none"
            stroke="#ff4f9a"
            strokeOpacity={0.45}
            strokeWidth={stroke}
            strokeDasharray={`${c * windowLength} ${c}`}
            strokeDashoffset={-c * windowStart}
          />
          <circle
            className="cycle-arc"
            cx={size / 2}
            cy={size / 2}
            r={r}
            fill="none"
            stroke="#b69cff"
            strokeWidth={stroke}
            strokeLinecap="round"
            strokeDasharray={c}
            strokeDashoffset={c * (1 - shown)}
            style={{ filter: 'drop-shadow(0 0 6px rgb(182 156 255 / 0.45))' }}
          />
        </g>
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
        <span className="text-xs font-bold tracking-[0.18em] text-muted uppercase">Day</span>
        <span className="font-display text-5xl tabular-nums">{day}</span>
        {late ? (
          <span className="text-xs font-semibold text-sun">later than usual</span>
        ) : (
          <span className="text-xs font-semibold text-muted">of about {length}</span>
        )}
      </div>
      <p className="sr-only">
        Day {day} of a cycle that usually runs about {length} days{late ? ', later than your usual range' : ''}.
      </p>
    </div>
  );
}
